"""NaVILA on the real Go2: camera frames + instruction -> NaVILA server -> cmd_vel.

ROS 2 port of navila_go2/real/navila_go2_node.py (NaVILA fork), with ROS parameters instead
of argparse so bringup can launch it. The client (frame history, HTTP) and the mid-level
controller (NaVILA text -> closed-loop velocity on odometry) are imported from the fork's
navila_go2.common, copied into the ROS image, so sim and robot share one implementation.

Instruction: publish std_msgs/String on navila/instruction (`make instruct TEXT="..."`).
"stop" or an empty string ends the episode and holds still. An exact move ("forward 1 m",
"go forward 75 cm", "turn left 90", "turn right 45 degrees") runs straight on the mid-level
controller, without NaVILA: reliable scripted moves and a robot-side self-test.

Velocity goes to cmd_vel, twist_mux priority 5: the joystick (priority 10) always overrides.
Dry run unless enable_motion is true: commands are logged, not published.

Stopping: the go2 driver drops zero velocities, so the robot would only stop on its own
timeout. Whenever this node's command drops to zero (step done, stop, stale sensors,
shutdown) it also sends Unitree's StopMove through webrtc_req.

Each finished action is logged with what was asked vs. what odometry measured, to tune
the mid-level speeds (min_ang_speed_deg etc.) for the real Go2.

navila/step (std_msgs/String, JSON) narrates each episode for the dashboard (scripts/dashboard):
instruction, every decision with the frames actually sent (thumbnails, oldest first), the
model's text, the parsed action and latency, then what odometry measured for it.

policy:=streamvln drives with the trained StreamVLN adapter instead (streamvln_client.py, `make demo-gpu
POLICY=streamvln` on the workstation): the server keeps the episode's memory, so each request carries only the
current view (whole frame, 640x480, as in training), and every action of the reply is carried out before the next
frame goes out. A STOP anywhere in the reply ends the episode. Same controller, stops, joystick and dashboard.
"""

import base64
import json
import math
import re
import time

import cv2
import numpy as np
import rclpy
from geometry_msgs.msg import Twist
from go2_interfaces.msg import WebRtcReq
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Image
from std_msgs.msg import String

from navila_go2.common.client import FrameHistory, NaVilaClient, sample_frames
from navila_go2.common.mid_level import (FORWARD, STOP, TURN_LEFT, TURN_RIGHT, MidLevelAction, MidLevelConfig,
                                         MidLevelController)

from navila_node.streamvln_client import StreamVlnClient, describe, merge_actions, to_streamvln_view

SPORT_TOPIC = "rt/api/sport/request"
STOP_MOVE = 1003  # Unitree sport API: StopMove
THUMB_SIZE = 192  # px, frames in navila/step
# Exact moves, the whole instruction: "forward 1 m", "go forward 75 cm and stop", "turn left 90 degrees".
# Numbers may come from STT as words ("forward one meter").
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45,
                "fifty": 50, "sixty": 60, "seventy-five": 75, "ninety": 90, "half a": 0.5, "a": 1}
_NUM = r"(\d+(?:\.\d+)?|" + "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True)) + ")"
_TAIL = r"\s*(?:,?\s*(?:and|then)\s+stop)?\s*[.!]?\s*$"
EXACT_FORWARD = re.compile(r"^\s*(?:(?:go|walk|move)\s+)?forwards?\s+" + _NUM
                           + r"\s*(m|meters?|metres?|cm|centimet(?:er|re)s?)\b" + _TAIL, re.IGNORECASE)
EXACT_TURN = re.compile(r"^\s*turn\s+(left|right)\s+(?:by\s+)?" + _NUM
                        + r"\s*(?:deg|degrees?|°)?" + _TAIL, re.IGNORECASE)


def parse_exact_move(text: str):
    """MidLevelAction for an exact-move instruction, None for anything NaVILA should handle."""
    def number(tok):
        tok = tok.lower()
        return float(NUMBER_WORDS[tok]) if tok in NUMBER_WORDS else float(tok)
    m = EXACT_FORWARD.match(text)
    if m:
        dist = number(m.group(1)) / (100.0 if m.group(2).lower().startswith("c") else 1.0)
        return MidLevelAction(FORWARD, dist, text) if 0 < dist <= 5.0 else None
    m = EXACT_TURN.match(text)
    if m:
        deg = number(m.group(2))
        kind = TURN_LEFT if m.group(1).lower() == "left" else TURN_RIGHT
        return MidLevelAction(kind, deg, text) if 0 < deg <= 360 else None
    return None


def thumbnail(rgb: np.ndarray) -> str:
    small = cv2.resize(rgb, (THUMB_SIZE, THUMB_SIZE), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 75])
    return base64.b64encode(buf.tobytes()).decode("ascii") if ok else ""


def image_to_rgb(msg: Image) -> np.ndarray:
    """sensor_msgs/Image (bgr8 / rgb8) -> HxWx3 uint8 RGB, without cv_bridge."""
    buf = np.frombuffer(msg.data, dtype=np.uint8).reshape(msg.height, msg.step)[:, : msg.width * 3]
    img = buf.reshape(msg.height, msg.width, 3)
    return img[:, :, ::-1].copy() if msg.encoding.lower().startswith("bgr") else img.copy()


def to_navila_view(rgb: np.ndarray, mode: str, size: int = 512, cut_bottom: float = 0.0) -> np.ndarray:
    """NaVILA squares every frame (trained on 512x512, 90 deg HFOV).
    crop:   center square (no distortion, but narrower: ~55 deg on the 69 deg Orbbec)
    squash: whole frame squeezed to a square (full width, stretched vertically)
    pad:    whole frame letterboxed onto a black square (full width, undistorted)
    cut_bottom: fraction of rows dropped from the bottom first (the robot's own body in view)"""
    if cut_bottom > 0:
        rgb = rgb[: int(round(rgb.shape[0] * (1 - cut_bottom)))]
    h, w = rgb.shape[:2]
    if mode == "crop":
        s = min(h, w)
        rgb = rgb[(h - s) // 2 : (h + s) // 2, (w - s) // 2 : (w + s) // 2]
    elif mode == "pad":
        s = max(h, w)
        square = np.zeros((s, s, 3), dtype=rgb.dtype)
        square[(s - h) // 2 : (s - h) // 2 + h, (s - w) // 2 : (s - w) // 2 + w] = rgb
        rgb = square
    return cv2.resize(rgb, (size, size), interpolation=cv2.INTER_AREA)


def yaw_from_quat(q) -> float:
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class NavilaNode(Node):
    def __init__(self):
        super().__init__("navila_node")
        p = self.declare_parameters("", [
            ("server_url", "http://127.0.0.1:8000"),
            # navila: NaVILA's server (8 frames per request, one action back); streamvln: the trained
            # StreamVLN policy server (one frame per request, a chunk of actions back)
            ("policy", "navila"),
            # StreamVLN was trained on whole, uncut frames (the dome included): keep 0 unless you retrain with a cut
            ("streamvln_cut_bottom", 0.0),
            ("camera_topic", "camera/image_raw"),
            ("odom_topic", "odom"),
            ("cmd_topic", "cmd_vel"),
            ("image_mode", "crop"),
            # the Orbbec sees the robot's grey dome in its bottom ~quarter; NaVILA reads it as an
            # obstacle dead ahead and only turns. Cut it off (Orbbec topics only; 0 = keep)
            ("orbbec_cut_bottom", 0.0),
            ("instruction", ""),
            ("lin_speed", 0.3),
            ("ang_speed_deg", 30.0),
            # closed-loop slow-down floor near the target; the Go2 may not move below some speed
            ("min_lin_speed", 0.15),
            ("min_ang_speed_deg", 9.0),
            ("timeout_factor", 3.0),
            # True: Habitat-style heading grid (sim); false on the real robot: each action from the current yaw
            ("carry_heading", True),
            ("max_hold_ang_speed_deg", 0.0),  # cap on the forward heading-hold; 0 = ang_speed_deg
            ("max_lin", 0.5),
            ("max_ang", 0.8),
            ("max_actions", 60),
            ("rate", 20.0),
            ("enable_motion", False),
        ])
        self.cfg = {param.name: param.value for param in p}
        self.streamvln = self.cfg["policy"] == "streamvln"
        if self.cfg["policy"] not in ("navila", "streamvln"):
            raise ValueError(f"policy must be navila or streamvln, not {self.cfg['policy']!r}")
        self.cut_bottom = self.cfg["orbbec_cut_bottom"] if "orbbec" in self.cfg["camera_topic"] else 0.0
        if self.streamvln:
            self.cut_bottom = self.cfg["streamvln_cut_bottom"]

        name = "StreamVLN" if self.streamvln else "NaVILA"
        self.client = (StreamVlnClient if self.streamvln else NaVilaClient)(self.cfg["server_url"])
        self.get_logger().info(f"waiting for {name} server {self.cfg['server_url']} ...")
        self.get_logger().info(f"{name} server: {self.client.wait_ready()}")
        self.ctrl = MidLevelController(MidLevelConfig(
            lin_speed=self.cfg["lin_speed"],
            ang_speed=math.radians(self.cfg["ang_speed_deg"]),
            min_lin_speed=self.cfg["min_lin_speed"],
            min_ang_speed=math.radians(self.cfg["min_ang_speed_deg"]),
            timeout_factor=self.cfg["timeout_factor"],
            carry_heading=self.cfg["carry_heading"],
            max_hold_ang_speed=math.radians(self.cfg["max_hold_ang_speed_deg"]) or None,
        ))
        self.history = FrameHistory()
        self.frame, self.frame_t = None, 0.0
        self.pose, self.pose_t = None, 0.0
        self.instruction = self.cfg["instruction"] or None
        self.mode = "idle"
        self.future = None
        self.n_actions = 0
        self.units_recorded = 0
        self.moving = False  # last published command was non-zero
        self.action_t0 = 0.0
        self.exact = None  # an exact move waiting to start (no NaVILA)
        self.exact_running = False
        self.queue = []  # streamvln: the rest of the last reply's actions, carried out before the next request
        self.pending_reset = None  # streamvln: (instruction, episode id) sent with the episode's first request

        self.cmd_pub = self.create_publisher(Twist, self.cfg["cmd_topic"], 10)
        self.decision_pub = self.create_publisher(String, "navila/decision", 10)
        self.step_pub = self.create_publisher(String, "navila/step", 10)
        self.sent_frames = []  # thumbnails of the frames in the request in flight
        self.webrtc_pub = self.create_publisher(WebRtcReq, "webrtc_req", 10)
        self.create_subscription(Image, self.cfg["camera_topic"], self.on_image, qos_profile_sensor_data)
        self.create_subscription(Odometry, self.cfg["odom_topic"], self.on_odom, 10)
        self.create_subscription(String, "navila/instruction", self.on_instruction, 10)
        self.create_timer(1.0 / self.cfg["rate"], self.tick)
        self.get_logger().info(
            f"mid level: {self.cfg['lin_speed']} m/s, {self.cfg['ang_speed_deg']} deg/s, "
            f"floor {self.cfg['min_lin_speed']} m/s / {self.cfg['min_ang_speed_deg']} deg/s")
        view = "whole frame 640x480" if self.streamvln else self.cfg["image_mode"]
        self.get_logger().info(f"policy {name}, camera: {self.cfg['camera_topic']} ({view}, "
                               f"bottom {self.cut_bottom:.0%} cut), "
                               f"waiting for an instruction on navila/instruction")
        if not self.cfg["enable_motion"]:
            self.get_logger().warn("DRY RUN: velocity commands are logged, not published (enable_motion:=true)")

    # ---------------- callbacks ----------------
    def on_image(self, msg):
        rgb = image_to_rgb(msg)
        self.frame = (to_streamvln_view(rgb, self.cut_bottom) if self.streamvln
                      else to_navila_view(rgb, self.cfg["image_mode"], cut_bottom=self.cut_bottom))
        self.frame_t = time.time()

    def on_odom(self, msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        self.pose, self.pose_t = (p.x, p.y, yaw_from_quat(q)), time.time()

    def on_instruction(self, msg):
        text = msg.data.strip()
        self.ctrl.active = False
        self.future = None  # a reply still in flight is ignored
        self.exact, self.exact_running = None, False
        self.queue = []
        if not text or text.lower() == "stop":
            self.instruction, self.mode = None, "done"
            self.get_logger().info("stopped by instruction")
            self.emit("stopped")
        elif parse_exact_move(text) is not None:
            self.exact, self.instruction, self.mode = parse_exact_move(text), None, "exact"
            self.get_logger().info(f"exact move: {self.exact} (no NaVILA)")
        else:
            self.instruction, self.mode = text, "idle"  # restarts in tick()

    # ---------------- control loop ----------------
    def start_episode(self):
        self.history.reset()
        self.ctrl.reset_heading(self.pose[2])
        self.n_actions = 0
        self.queue = []
        self.pending_reset = (self.instruction_for_model(), time.strftime("live-%Y%m%d-%H%M%S"))
        self.get_logger().info(f"new instruction: {self.instruction!r}")
        self.emit("instruction", text=self.instruction)
        self.query()

    def instruction_for_model(self) -> str:
        """StreamVLN's training instructions end with a period ("Go to that door and stop."); NaVILA's as given."""
        text = " ".join(self.instruction.split())
        return text if not self.streamvln or text.endswith((".", "!", "?")) else text + "."

    def query(self):
        if self.streamvln:
            self.sent_frames = [thumbnail(self.frame)]
            self.future = self.client.act_async(self.frame, reset=self.pending_reset)
            self.pending_reset = None
        else:
            self.history.add(self.frame)
            self.sent_frames = [thumbnail(f) for f in sample_frames(self.history.frames, self.client.num_frames)]
            self.future = self.client.act_async(self.instruction, self.history)
        self.mode = "thinking"
        self.emit("query", n=self.n_actions + 1, instruction=self.instruction, history=len(self.history))

    def emit(self, event, /, **fields):
        self.step_pub.publish(String(data=json.dumps(
            {"type": event, "t": round(time.time(), 3), "motion": self.cfg["enable_motion"], **fields})))

    def publish(self, vx, vy, wz):
        vx = max(-self.cfg["max_lin"], min(self.cfg["max_lin"], vx))
        wz = max(-self.cfg["max_ang"], min(self.cfg["max_ang"], wz))
        msg = Twist()
        msg.linear.x, msg.linear.y, msg.angular.z = float(vx), float(vy), float(wz)
        moving = abs(vx) + abs(vy) + abs(wz) > 0
        if self.cfg["enable_motion"]:
            self.cmd_pub.publish(msg)
            if self.moving and not moving:
                self.stop_move()
        elif moving:
            self.get_logger().info(f"[dry run] cmd vx={vx:.2f} wz={wz:.2f}", throttle_duration_sec=1.0)
        self.moving = moving

    def stop_move(self):
        """Explicit stop: zero velocities never reach the robot (the driver drops them)."""
        self.webrtc_pub.publish(WebRtcReq(topic=SPORT_TOPIC, api_id=STOP_MOVE, parameter="", priority=1))

    def start_exact(self):
        action, self.exact = self.exact, None
        self.emit("instruction", text=action.text, exact=True)
        self.ctrl.reset_heading(self.pose[2])
        self.n_actions = 1
        self.emit("decision", n=1, instruction=action.text, text="exact move (no NaVILA)", action=str(action),
                  kind=action.kind, value=action.value, latency_s=0.0, roundtrip_s=0.0, frames=[])
        self.ctrl.start(action, self.pose)
        self.units_recorded = 0
        self.action_t0 = time.time()
        self.exact_running = True
        self.mode = "executing"

    def log_outcome(self):
        a, c = self.ctrl.action, self.ctrl
        # target: what the controller actually aimed for (differs from NaVILA's value with carry_heading)
        asked, done, unit = ((c.target * 100, c.progress * 100, "cm") if a.kind == FORWARD
                             else (c.target, c.progress, "deg"))
        self.get_logger().info(
            f"   done {a}: measured {done:.0f} {unit} of {asked:.0f} in {time.time() - self.action_t0:.1f}s"
            + ("  TIMED OUT" if c.timed_out else ""))
        self.emit("outcome", n=self.n_actions, action=str(a), asked=round(asked), measured=round(done),
                  unit=unit, seconds=round(time.time() - self.action_t0, 1), timed_out=c.timed_out)

    def run_action(self, action: MidLevelAction, out: dict, frames: list):
        """Log and show one decided action, then start it, or end the episode on a stop / the action cap."""
        self.n_actions += 1
        self.get_logger().info(f"#{self.n_actions:02d} {out['text']!r} -> {action} ({out.get('latency_s', 0.0):.2f}s)")
        self.decision_pub.publish(String(data=out["text"]))
        self.emit("decision", n=self.n_actions, instruction=self.instruction, text=out["text"],
                  action=str(action), kind=action.kind, value=action.value,
                  latency_s=round(out.get("latency_s", 0.0), 2),
                  roundtrip_s=round(out.get("roundtrip_s", 0.0), 2), frames=frames)
        if action.kind == STOP or self.n_actions >= self.cfg["max_actions"]:
            self.queue = []
            self.mode, self.instruction = "done", None
            self.get_logger().info("episode finished" + ("" if action.kind == STOP else " (max_actions)"))
            self.emit("finished", n=self.n_actions)
        else:
            self.ctrl.start(action, self.pose)
            self.units_recorded = 0
            self.action_t0 = time.time()
            self.mode = "executing"

    def tick(self):
        now = time.time()
        stale = self.frame is None or self.pose is None or now - self.frame_t > 0.5 or now - self.pose_t > 0.5
        if stale:
            if self.mode in ("thinking", "executing"):
                self.get_logger().warn("camera/odom stale: holding still", throttle_duration_sec=2.0)
            elif self.instruction:
                self.get_logger().warn("waiting for camera and odom before starting", throttle_duration_sec=5.0)
            self.publish(0.0, 0.0, 0.0)
            return
        if self.mode == "idle" and self.instruction:
            self.start_episode()
        if self.mode == "exact" and self.exact is not None:
            self.start_exact()

        if self.mode == "thinking" and self.future is not None and self.future.done():
            fut, self.future = self.future, None
            try:
                reply = fut.result()
            except Exception as e:  # never keep moving on a failed decision
                self.get_logger().error(f"{'StreamVLN' if self.streamvln else 'NaVILA'} request failed: {e}; stopping")
                self.emit("error", error=str(e))
                self.mode, self.instruction = "done", None
                reply = None
            if reply is not None and self.streamvln:
                ids, out = reply
                actions = merge_actions(ids)
                out["text"] = f"{describe(ids)}  ({out.get('text') or ''})".replace("  ()", "")
                self.queue = actions[1:]
                self.run_action(actions[0], out, self.sent_frames)
            elif reply is not None:
                self.run_action(reply[0], reply[1], self.sent_frames)

        cmd = (0.0, 0.0, 0.0)
        if self.mode == "executing":
            cmd = self.ctrl.step(self.pose, 1.0 / self.cfg["rate"])
            while not self.streamvln and self.units_recorded < self.ctrl.units_done and self.ctrl.active:
                self.history.add(self.frame)  # one frame per 25 cm / 15 deg, as in NaVILA's training data
                self.units_recorded += 1
            if not self.ctrl.active:
                self.log_outcome()
                if self.exact_running:
                    self.exact_running, self.mode = False, "done"
                    self.get_logger().info("exact move finished")
                    self.emit("finished", n=1)
                elif self.queue:  # streamvln: the rest of the reply, without a new request
                    nxt = self.queue.pop(0)
                    self.run_action(nxt, {"text": f"(same reply) {nxt.text or nxt.kind}"}, [])
                    if self.mode == "executing":
                        cmd = self.ctrl.step(self.pose, 1.0 / self.cfg["rate"])
                else:
                    self.query()
        # publish every tick (zeros too): twist_mux drops the input after 0.5 s of silence
        self.publish(*cmd)


def main():
    # Python's own SIGINT handling (KeyboardInterrupt) instead of rclpy's, which would shut
    # the context down before the final StopMove could be published
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = NavilaNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            node.publish(0.0, 0.0, 0.0)  # sends StopMove if the robot was moving
        except Exception:
            pass  # context already shut down by the signal
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
