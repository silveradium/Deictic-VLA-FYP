"""Control page for StreamVLN on Roxy, served by the Pi: http://<pi>:8080 (compose service web, pi-nav.yml).

Type an instruction, watch the Orbbec and each decision, stop the robot. One page (index.html), no internet
needed by the browser.

  GET  /        the page            POST /instruction {"text": ...}  -> navila/instruction
  GET  /frame   Orbbec, one JPEG    POST /stop                       -> navila/instruction "stop"
  GET  /events  Server-Sent Events  POST /motion {"on": bool}        -> navila/motion
                                    POST /alive                      -> navila/operator

The page asks for the next frame when it has shown the last one, so a slow link gets fewer frames. An endless
MJPEG stream hung: a browser on a laptop with slow Wi-Fi stopped reading it, and its STOP was gone (2026-12-12).

/alive is the page answering the status event it gets every second. navila_node stops a moving robot when
those end (operator_timeout): a closed tab or a lost Wi-Fi link must not leave it walking with no STOP button.

No login: anyone on the Pi's network can open the page and drive the robot. POSTs must be JSON, so that a page
on another site can't send them from your browser.
"""

import argparse
import json
import queue
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import rclpy
from nav_msgs.msg import Odometry
from rcl_interfaces.msg import Log
from rclpy.node import Node
from rclpy.qos import QoSProfile, qos_profile_sensor_data
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import Bool, Empty, String

PAGE = Path(__file__).parent / "index.html"
RATE_WINDOW = 2.0  # s
MAX_TEXT = 500


class Web(Node):
    def __init__(self):
        super().__init__("nav_web")
        self.lock = threading.Lock()
        self.pages = set()
        self.history = deque(maxlen=60)  # log lines, for a page opened later
        self.last_decision = None
        self.n_frames = 9  # real frames in the request in flight
        self.logged = {}  # warning text -> when it was last shown
        self.frame = threading.Condition()
        self.jpeg, self.jpeg_n = None, 0
        self.stamps = {"camera": deque(), "odom": deque()}
        self.stamps_lock = threading.Lock()  # read by the HTTP threads too
        self.state, self.state_t = {}, 0.0

        self.create_subscription(CompressedImage, "orbbec/color/image_raw/compressed", self.on_camera,
                                 qos_profile_sensor_data)
        self.create_subscription(Odometry, "odom", lambda _: self.tick("odom"), qos_profile_sensor_data)
        self.create_subscription(String, "navila/state", self.on_state, 10)
        self.create_subscription(String, "navila/step", self.on_step, 50)
        self.create_subscription(Log, "/rosout", self.on_log, QoSProfile(depth=100))
        self.instruction_pub = self.create_publisher(String, "navila/instruction", 10)
        self.motion_pub = self.create_publisher(Bool, "navila/motion", 10)
        self.operator_pub = self.create_publisher(Empty, "navila/operator", 10)
        self.create_timer(1.0, lambda: self.send({"ev": "status", **self.status()}))

    # ---------------- ROS in ----------------
    def tick(self, name):
        with self.stamps_lock:
            self.stamps[name].append(time.monotonic())
        self.rate(name)

    def rate(self, name):
        with self.stamps_lock:
            q, now = self.stamps[name], time.monotonic()
            while q and q[0] < now - RATE_WINDOW:
                q.popleft()
            return round(len(q) / RATE_WINDOW)

    def on_camera(self, msg):
        self.tick("camera")
        with self.frame:
            self.jpeg, self.jpeg_n = bytes(msg.data), self.jpeg_n + 1
            self.frame.notify_all()

    def on_state(self, msg):
        changed = self.state.get("motion"), self.state.get("mode")
        self.state, self.state_t = json.loads(msg.data), time.monotonic()
        if changed != (self.state["motion"], self.state["mode"]):  # don't wait for the next second
            self.send({"ev": "status", **self.status()})

    def on_step(self, msg):
        step = json.loads(msg.data)
        kind = step["type"]
        if kind == "query":
            self.n_frames = step["history"]
        elif kind == "decision":
            # without the black padding in front of a short history (the server drops it too)
            self.last_decision = {"ev": "decision", **step, "frames": step["frames"][-self.n_frames:]}
            self.send(self.last_decision)
        elif kind == "instruction":
            self.log("instruction", ("Exact moves: " if step.get("exact") else "StreamVLN: ") + step["text"])
        elif kind == "outcome":
            self.log("outcome", f"#{step['n']} {step['action']}: moved {step['measured']} of {step['asked']} "
                                f"{step['unit']} in {step['seconds']} s" + (", timed out" if step["timed_out"] else ""))
        elif kind == "finished":
            self.log("instruction", "finished")
        elif kind == "stopped":
            self.log("instruction", "stopped")
        elif kind == "error":
            self.log("error", step["error"])

    def on_log(self, msg):
        """Warnings and errors, short, and the same one at most once a minute: the Go2 driver repeats a long
        traceback every 15 s while the robot is off."""
        if msg.level < 30 or msg.name not in ("navila_node", "go2_driver_node"):
            return
        if msg.msg.startswith(("Error in robot connections", "Task failed")):
            return  # the driver's second and third line about the same failed connection
        text = f"{msg.name}: {msg.msg.strip()}".split("(Caused by")[0].split(": HTTPConnectionPool")[0][:200]
        if "Media sections in answer do not match offer" in text:  # what its SDP answer "reject" turns into
            text = "The Go2 is busy: another app holds its only connection. Close the Unitree app; retrying."
        now = time.monotonic()
        if now - self.logged.get(text, -60.0) >= 60.0:
            self.logged = {k: t for k, t in self.logged.items() if now - t < 60.0} | {text: now}
            self.log("error" if msg.level >= 40 else "warn", text)

    # ---------------- to the pages ----------------
    def log(self, kind, text):
        event = {"ev": "log", "t": time.time(), "kind": kind, "text": text}
        self.history.append(event)
        self.send(event)

    def send(self, event):
        with self.lock:
            for q in list(self.pages):
                try:
                    q.put_nowait(event)
                except queue.Full:  # a stalled page: drop it, its browser reconnects
                    self.pages.discard(q)

    def status(self):
        nav_up = time.monotonic() - self.state_t < 2.0
        return {"camera_fps": self.rate("camera"), "odom_hz": self.rate("odom"), "nav_up": nav_up,
                **(self.state if nav_up else {"motion": False, "mode": "idle", "server_ok": False})}

    def open_events(self):
        q = queue.Queue(maxsize=200)
        with self.lock:
            self.pages.add(q)
        for event in [{"ev": "status", **self.status()}, *self.history, self.last_decision]:
            if event:
                q.put_nowait(event)
        return q


def make_handler(web):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"  # keep-alive: a frame or a STOP costs one round trip, not three
        timeout = 20  # s: a browser that vanished must not hold its thread for ever

        def log_message(self, *args):
            pass

        def reply(self, body, ctype="application/json", code=200):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                if self.path == "/":
                    self.reply(PAGE.read_bytes(), "text/html; charset=utf-8")
                elif self.path == "/status":
                    self.reply(json.dumps(web.status()).encode())
                elif self.path.split("?")[0] == "/frame":
                    self.frame()
                elif self.path == "/events":
                    self.events()
                else:
                    self.send_error(404)
            except OSError:
                pass  # tab closed

        def frame(self):
            with web.frame:
                n = web.jpeg_n
                jpeg = web.jpeg if web.frame.wait_for(lambda: web.jpeg_n > n, timeout=2.0) else None
            if jpeg:
                self.reply(jpeg, "image/jpeg")
            else:
                self.reply(b'{"error": "no camera"}', code=503)

        def events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")  # no length: it ends with the connection
            self.end_headers()
            q = web.open_events()
            try:
                while q in web.pages:
                    self.wfile.write(b"data: " + json.dumps(q.get(timeout=10)).encode() + b"\n\n")
            except queue.Empty:
                pass
            finally:
                with web.lock:
                    web.pages.discard(q)

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
                self.close_connection = self.close_connection or length > 10_000  # the rest is never read
                body = self.rfile.read(min(length, 10_000))
                if not self.headers.get("Content-Type", "").startswith("application/json"):
                    return self.reply(b'{"error": "JSON only"}', code=415)
                body = json.loads(body or b"{}")
                if self.path == "/alive":
                    web.operator_pub.publish(Empty())
                elif self.path == "/stop":
                    web.instruction_pub.publish(String(data="stop"))
                elif self.path == "/motion":
                    web.operator_pub.publish(Empty())
                    web.motion_pub.publish(Bool(data=body["on"] is True))
                elif self.path == "/instruction":
                    text = " ".join(str(body["text"]).split())[:MAX_TEXT]
                    if not text:
                        return self.reply(b'{"error": "empty instruction"}', code=400)
                    if not web.status()["nav_up"]:
                        return self.reply(b'{"error": "the navigation node is not running"}', code=503)
                    web.operator_pub.publish(Empty())
                    web.instruction_pub.publish(String(data=text))
                else:
                    return self.reply(b'{"error": "unknown path"}', code=404)
                self.reply(b'{"ok": true}')
            except (ValueError, KeyError, TypeError):
                self.reply(b'{"error": "bad request"}', code=400)
            except OSError:
                pass

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):  # OSError: the browser closed a connection, normal
            super().handle_error(request, client_address)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    rclpy.init()
    web = Web()
    threading.Thread(target=rclpy.spin, args=(web,), daemon=True).start()
    server = Server(("0.0.0.0", args.port), make_handler(web))
    web.get_logger().info(f"control page on port {args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
