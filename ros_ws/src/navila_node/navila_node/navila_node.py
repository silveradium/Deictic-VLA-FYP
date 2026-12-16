"""NaVILA on the real Go2: camera frames + instruction -> NaVILA server -> cmd_vel.

ROS 2 port of navila_go2/real/navila_go2_node.py (NaVILA fork), with ROS parameters instead
of argparse so bringup can launch it. The client (frame history, HTTP) and the mid-level
controller (NaVILA text -> closed-loop velocity on odometry) are imported from the fork's
navila_go2.common, copied into the ROS image, so sim and robot share one implementation.

Instruction: publish std_msgs/String on navila/instruction (`make instruct TEXT="..."`).
"stop" or an empty string ends the episode and holds still. An exact move ("forward 1 m",
"go forward 75 cm", "turn left 90", "turn right 45 degrees") runs straight on the mid-level
controller, without NaVILA: reliable scripted moves and a robot-side self-test. Several in one line work
too ("forward 50 cm, then turn left 90"); if any part is something else, the whole line goes to the model.

Servers: navila_server.py answers a frame history with one move (text). StreamVLN answers with a plan of up to 4
steps ("actions"), all carried out before the next question; a STOP anywhere in it ends the episode there.
robot_server.py is asked with the frame history too; policy_server.py ("protocol": "stream" in /health) keeps
StreamVLN's own dialogue instead and gets one new frame per question (stream_client.py).

Pointing: the gesture is made while the instruction is given, before the robot moves, so the frames
of the last gesture_window_s seconds are kept and gesture_frames of them start the history. The
training data is exported with the same rule and values (data_pipeline/real/navila_input.py).

Velocity goes to cmd_vel, twist_mux priority 5: the joystick (priority 10) always overrides.
Dry run unless enable_motion is true: commands are logged, not published. navila/motion (std_msgs/Bool)
switches it while running and ends the episode in progress.

operator_timeout > 0 (Pi-only stack, where a browser is the only way to stop the robot): with motion on,
the episode ends when navila/operator (std_msgs/Empty, sent while a page is open) goes quiet that long.

navila/state (std_msgs/String, JSON, 2 Hz): mode, instruction, motion, and whether the server answers.

Stopping: the go2 driver drops zero velocities, so the robot would only stop on its own
timeout. Whenever this node's command drops to zero (step done, stop, stale sensors,
shutdown) it also sends Unitree's StopMove through webrtc_req.

Each finished action is logged with what was asked vs. what odometry measured, to tune
the mid-level speeds (min_ang_speed_deg etc.) for the real Go2.

navila/step (std_msgs/String, JSON) narrates each episode for the dashboard (scripts/dashboard):
instruction, every decision with the frames actually sent (thumbnails, oldest first), the
model's text, the parsed action and latency, then what odometry measured for it.
"""

import base64
import json
import math
import re
import threading
import time
from collections import deque

import cv2
import numpy as np
import rclpy
import requests
from geometry_msgs.msg import Twist
from go2_interfaces.msg import WebRtcReq
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Image
from std_msgs.msg import Bool, Empty, String

from navila_go2.common.client import FrameHistory, NaVilaClient, sample_frames
from navila_go2.common.mid_level import (FORWARD, STOP, TURN_LEFT, TURN_RIGHT, MidLevelAction, MidLevelConfig,
                                         MidLevelController)

from navila_node.stream_client import StreamClient, plan_moves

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


def parse_exact_moves(text: str) -> list:
    """The moves of a line made only of exact moves, in order; [] for anything the model should handle."""
    parts = [p for p in re.split(r"\s*(?:[,;]|\.(?=\s|$)|\band\b|\bthen\b)\s*", text, flags=re.IGNORECASE) if p]
    if len(parts) > 1 and parts[-1].lower().rstrip("!") == "stop":
        parts.pop()
    moves = [parse_exact_move(p) for p in parts]
    return moves if all(moves) else []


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
            ("camera_topic", "camera/image_raw"),
            ("odom_topic", "odom"),
            ("cmd_topic", "cmd_vel"),
            ("image_mode", "crop"),
            # the Orbbec sees the robot's grey dome in its bottom ~quarter; NaVILA reads it as an
            # obstacle dead ahead and only turns. Cut it off (Orbbec topics only; 0 = keep)
            ("orbbec_cut_bottom", 0.0),
            ("gesture_frames", 4),
            ("gesture_window_s", 3.0),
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
            ("request_timeout", 120.0),  # s; requests run one at a time, a stuck one holds up the next
            ("operator_timeout", 0.0),  # s without navila/operator before a moving episode ends; 0 = off
        ])
        self.cfg = {param.name: param.value for param in p}
        self.cut_bottom = self.cfg["orbbec_cut_bottom"] if "orbbec" in self.cfg["camera_topic"] else 0.0

        self.client = NaVilaClient(self.cfg["server_url"], timeout=self.cfg["request_timeout"])
        self.stream = StreamClient(self.cfg["server_url"], self.cfg["request_timeout"])
        self.streaming = False  # this episode's protocol
        self.server_ok = False
        threading.Thread(target=self.poll_server, daemon=True).start()
        self.ctrl = MidLevelController(MidLevelConfig(
            lin_speed=self.cfg["lin_speed"],
            ang_speed=math.radians(self.cfg["ang_speed_deg"]),
            min_lin_speed=self.cfg["min_lin_speed"],
            min_ang_speed=math.radians(self.cfg["min_ang_speed_deg"]),
            timeout_factor=self.cfg["timeout_factor"],
        ))
        self.history = FrameHistory()
        self.frame, self.frame_t = None, 0.0
        self.recent = deque()  # (t, frame) of the last gesture_window_s + 1 s, for the pointing frames
        self.pose, self.pose_t = None, 0.0
        self.instruction = self.cfg["instruction"] or None
        self.instruction_t = time.time()
        self.mode = "idle"
        self.future = None
        self.n_actions = 0
        self.units_recorded = 0
        self.moving = False  # last published command was non-zero
        self.action_t0 = 0.0
        self.exact, self.exact_text = [], ""  # moves waiting to start (an exact line's, or a plan's), and that line
        self.settle_t, self.settle_pose = 0.0, None
        self.exact_running = False
        self.operator_t = 0.0

        self.cmd_pub = self.create_publisher(Twist, self.cfg["cmd_topic"], 10)
        self.decision_pub = self.create_publisher(String, "navila/decision", 10)
        self.step_pub = self.create_publisher(String, "navila/step", 10)
        self.sent_frames = []  # thumbnails of the frames in the request in flight
        self.webrtc_pub = self.create_publisher(WebRtcReq, "webrtc_req", 10)
        self.create_subscription(Image, self.cfg["camera_topic"], self.on_image, qos_profile_sensor_data)
        self.create_subscription(Odometry, self.cfg["odom_topic"], self.on_odom, 10)
        self.create_subscription(String, "navila/instruction", self.on_instruction, 10)
        self.create_subscription(Bool, "navila/motion", self.on_motion, 10)
        self.create_subscription(Empty, "navila/operator", self.on_operator, 10)
        self.state_pub = self.create_publisher(String, "navila/state", 10)
        self.create_timer(0.5, self.publish_state)
        self.create_timer(1.0 / self.cfg["rate"], self.tick)
        self.get_logger().info(
            f"mid level: {self.cfg['lin_speed']} m/s, {self.cfg['ang_speed_deg']} deg/s, "
            f"floor {self.cfg['min_lin_speed']} m/s / {self.cfg['min_ang_speed_deg']} deg/s")
        self.get_logger().info(f"camera: {self.cfg['camera_topic']} ({self.cfg['image_mode']}, "
                               f"bottom {self.cut_bottom:.0%} cut), "
                               f"waiting for an instruction on navila/instruction")
        if not self.cfg["enable_motion"]:
            self.get_logger().warn("DRY RUN: velocity commands are logged, not published (enable_motion:=true)")

    # ---------------- server and operator ----------------
    def poll_server(self):
        """Keeps client.info (num_frames) and server_ok current, so the server may start, restart or drop
        out at any time. Its own thread: the control loop never waits for the network."""
        was_ok = None
        while rclpy.ok():
            try:
                r = requests.get(f"{self.client.url}/health", timeout=5)
                r.raise_for_status()
                self.client.info = r.json()
                self.server_ok = True
            except (requests.RequestException, ValueError):
                self.server_ok = False
            if self.server_ok != was_ok and rclpy.ok():
                if self.server_ok:
                    self.get_logger().info(f"server up at {self.client.url}: {self.client.info}")
                else:
                    self.get_logger().warn(f"server not answering at {self.client.url}")
                was_ok = self.server_ok
            time.sleep(3.0)

    @property
    def busy(self):
        return (self.mode in ("thinking", "executing", "settling") or self.instruction is not None
                or bool(self.exact))

    def halt(self):
        """Ends the episode. StopMove goes out now, and again from publish() if the robot was moving:
        it travels on another topic than the velocities, so the last one could overtake it."""
        self.ctrl.active = False
        self.future = None  # a reply still in flight is ignored
        self.exact, self.exact_running = [], False
        self.instruction, self.mode = None, "done"
        self.stop_move()

    def on_motion(self, msg):
        if msg.data == self.cfg["enable_motion"]:
            return
        if self.busy or self.moving:
            self.halt()
            self.emit("stopped", reason="motion switched")
        if not msg.data:
            self.publish(0.0, 0.0, 0.0)  # still with motion on, so a moving robot gets its StopMove
        self.moving = False
        self.cfg["enable_motion"] = msg.data
        self.get_logger().warn("MOTION ON: instructions move the robot" if msg.data else "motion off: dry run")
        self.publish_state()

    def on_operator(self, _):
        self.operator_t = time.time()

    def publish_state(self):
        self.state_pub.publish(String(data=json.dumps({
            "mode": self.mode if self.busy else "idle",
            "instruction": self.instruction or (self.exact_text if self.busy else ""),
            "exact": self.busy and self.instruction is None,
            "motion": self.cfg["enable_motion"], "n": self.n_actions, "server_ok": self.server_ok,
            "server": self.client.info})))

    # ---------------- callbacks ----------------
    def on_image(self, msg):
        self.frame = to_navila_view(image_to_rgb(msg), self.cfg["image_mode"], cut_bottom=self.cut_bottom)
        self.frame_t = time.time()
        self.recent.append((self.frame_t, self.frame))
        while self.recent[0][0] < self.frame_t - self.cfg["gesture_window_s"] - 1.0:
            self.recent.popleft()

    def on_odom(self, msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        self.pose, self.pose_t = (p.x, p.y, yaw_from_quat(q)), time.time()

    def on_instruction(self, msg):
        text = msg.data.strip()
        self.ctrl.active = False
        self.future = None  # a reply still in flight is ignored
        self.exact, self.exact_running = [], False
        if not text or text.lower().rstrip(".!") == "stop":
            self.halt()
            self.get_logger().info("stopped by instruction")
            self.emit("stopped")
        elif parse_exact_moves(text):
            self.exact, self.instruction, self.mode = parse_exact_moves(text), None, "exact"
            self.exact_text, self.n_actions = text, 0
            self.get_logger().info(f"exact moves: {', '.join(map(str, self.exact))} (no NaVILA)")
            self.emit("instruction", text=text, exact=True)
        else:
            self.instruction, self.mode = text, "idle"  # restarts in tick()
            self.instruction_t = time.time()

    # ---------------- control loop ----------------
    def gesture_frames(self, t_end):
        """Frames nearest gesture_frames times spread over the gesture_window_s s before t_end, the last
        window / n before it, each within 0.5 s and used once. Same rule as
        data_pipeline/real/navila_input.py pick_gesture, which builds the training data: change both."""
        n, window = self.cfg["gesture_frames"], self.cfg["gesture_window_s"]
        before = [(t, f) for t, f in self.recent if t < t_end]
        picked = []
        for k in range(n):
            target = t_end - window * (n - k) / n
            t, frame = min(before, key=lambda tf: abs(tf[0] - target), default=(None, None))
            if t is not None and abs(t - target) <= 0.5 and not any(frame is p for p in picked):
                picked.append(frame)
        return picked

    def start_episode(self):
        self.history.reset()
        pointing = self.gesture_frames(self.instruction_t)
        for frame in pointing:
            self.history.add(frame)
        self.ctrl.reset_heading(self.pose[2])
        self.n_actions = 0
        self.get_logger().info(f"new instruction: {self.instruction!r} "
                               f"({len(pointing)} of {self.cfg['gesture_frames']} pointing frames)")
        self.emit("instruction", text=self.instruction)
        self.query()

    def query(self):
        if self.client.info is None:  # never answered yet: num_frames is unknown
            self.get_logger().error(f"no server at {self.client.url}: instruction dropped")
            self.emit("error", error=f"the model server at {self.client.url} is not answering")
            self.mode, self.instruction = "done", None
            return
        if self.n_actions == 0:
            self.streaming = self.client.info.get("protocol") == "stream"
        if self.streaming:
            self.sent_frames = [thumbnail(self.frame)]
            self.future = self.stream.act_async(self.instruction, self.frame, first=self.n_actions == 0)
            self.mode = "thinking"
            self.emit("query", n=self.n_actions + 1, instruction=self.instruction, history=1)
            return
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

    def start_action(self, action):
        """carry_heading and the heading-hold cap are applied here, not in MidLevelConfig: the controller in the
        NaVILA fork's main has neither (2026-12-12)."""
        if not self.cfg["carry_heading"]:
            self.ctrl.reset_heading(self.pose[2])
        self.ctrl.start(action, self.pose)

    def start_exact(self):
        action = self.exact.pop(0)
        if action.kind == STOP:  # the end of a plan
            self.finish()
            return
        self.ctrl.reset_heading(self.pose[2])
        if self.instruction is None:  # a plan has already been announced as one decision
            self.n_actions += 1
            self.emit("decision", n=self.n_actions, instruction=action.text, text="exact move (no NaVILA)",
                      action=str(action), kind=action.kind, value=action.value, latency_s=0.0, roundtrip_s=0.0, frames=[])
        self.start_action(action)
        self.units_recorded = 0
        self.action_t0 = time.time()
        self.exact_running = True
        self.mode = "executing"

    def finish(self):
        self.exact_running, self.mode, self.instruction = False, "done", None
        self.get_logger().info("episode finished")
        self.emit("finished", n=self.n_actions)

    def start_plan(self, moves, out):
        self.n_actions += 1
        text = ", ".join(map(str, moves))
        raw = out.get("raw") or out["text"]
        self.get_logger().info(f"#{self.n_actions:02d} {raw} -> {text} ({out['roundtrip_s']:.2f}s)")
        self.decision_pub.publish(String(data=raw))
        self.emit("decision", n=self.n_actions, instruction=self.instruction, text=raw, action=text,
                  kind=moves[0].kind, value=moves[0].value, latency_s=round(out["latency_s"], 2),
                  roundtrip_s=round(out["roundtrip_s"], 2), frames=self.sent_frames)
        self.exact = moves
        self.start_exact()

    def after_move(self):
        """The move that just ended has settled: the next one, or the next question, or the end."""
        if self.ctrl.timed_out and self.instruction and self.exact:
            # blocked: the rest of the plan was made for a place the robot did not reach. Its STOP still counts
            self.get_logger().warn(f"blocked: rest of the plan dropped ({', '.join(map(str, self.exact))})")
            self.exact = [m for m in self.exact if m.kind == STOP]
        if self.exact:
            if self.instruction:
                self.history.add(self.frame)  # the last step's frame; query() adds it after a plan's last move
            self.start_exact()
        elif self.instruction and self.n_actions < self.cfg["max_actions"]:
            self.exact_running = False
            self.query()
        else:
            self.finish()

    def coast(self):
        """What the robot still did after its StopMove, in the action's own direction and unit (cm or deg)."""
        a, (x0, y0, yaw0), (x, y, yaw) = self.ctrl.action, self.settle_pose, self.pose
        if a.kind == FORWARD:
            return ((x - x0) * math.cos(yaw0) + (y - y0) * math.sin(yaw0)) * 100
        turned = math.degrees((yaw - yaw0 + math.pi) % (2 * math.pi) - math.pi)
        return turned if a.kind == TURN_LEFT else -turned

    def log_outcome(self, coast=0.0):
        a, c = self.ctrl.action, self.ctrl
        # target: what the controller actually aimed for (differs from NaVILA's value with carry_heading)
        target = getattr(c, "target", a.value)  # newer controllers only
        asked, done, unit = ((target * 100, c.progress * 100, "cm") if a.kind == FORWARD
                             else (target, c.progress, "deg"))
        done += coast
        self.get_logger().info(
            f"   done {a}: measured {done:.0f} {unit} of {asked:.0f} in {time.time() - self.action_t0:.1f}s"
            + ("  TIMED OUT" if c.timed_out else ""))
        self.emit("outcome", n=self.n_actions, action=str(a), asked=round(asked), measured=round(done),
                  unit=unit, seconds=round(time.time() - self.action_t0, 1), timed_out=c.timed_out)

    def tick(self):
        now = time.time()
        timeout = self.cfg["operator_timeout"]
        if timeout > 0 and self.cfg["enable_motion"] and self.busy and now - self.operator_t > timeout:
            self.get_logger().error(f"no operator page for {timeout:.0f} s: stopping")
            self.halt()
            self.emit("error", error="stopped: the control page lost its connection")
        stale = self.frame is None or self.pose is None or now - self.frame_t > 0.5 or now - self.pose_t > 0.5
        if stale:
            if self.mode in ("thinking", "executing", "settling"):
                self.get_logger().warn("camera/odom stale: holding still", throttle_duration_sec=2.0)
            elif self.instruction:
                self.get_logger().warn("waiting for camera and odom before starting", throttle_duration_sec=5.0)
            self.publish(0.0, 0.0, 0.0)
            return
        if self.mode == "idle" and self.instruction:
            self.start_episode()
        if self.mode == "exact" and self.exact:
            self.start_exact()
        elif self.mode == "settling" and now - self.settle_t > 0.8:
            self.log_outcome(self.coast())
            self.after_move()

        if self.mode == "thinking" and self.future is not None and self.future.done():
            fut, self.future = self.future, None
            try:
                action, out = fut.result()
            except Exception as e:  # never keep moving on a failed decision
                self.get_logger().error(f"NaVILA request failed: {e}; stopping")
                self.emit("error", error=str(e))
                self.mode, self.instruction = "done", None
                action = None
            if action is not None and out.get("actions"):
                self.start_plan(plan_moves(out["actions"]), out)
            elif action is not None:
                self.n_actions += 1
                self.get_logger().info(f"#{self.n_actions:02d} {out['text']!r} -> {action} ({out['latency_s']:.2f}s)")
                self.decision_pub.publish(String(data=out["text"]))
                self.emit("decision", n=self.n_actions, instruction=self.instruction, text=out["text"],
                          action=str(action), kind=action.kind, value=action.value,
                          latency_s=round(out.get("latency_s", 0.0), 2),
                          roundtrip_s=round(out.get("roundtrip_s", 0.0), 2), frames=self.sent_frames)
                if action.kind == STOP or self.n_actions >= self.cfg["max_actions"]:
                    self.mode, self.instruction = "done", None
                    self.get_logger().info("episode finished")
                    self.emit("finished", n=self.n_actions)
                else:
                    self.start_action(action)
                    self.units_recorded = 0
                    self.action_t0 = time.time()
                    self.mode = "executing"

        cmd = (0.0, 0.0, 0.0)
        if self.mode == "executing":
            cmd = self.ctrl.step(self.pose, 1.0 / self.cfg["rate"])
            hold = math.radians(self.cfg["max_hold_ang_speed_deg"])
            if hold and self.ctrl.action.kind == FORWARD:
                cmd = (cmd[0], cmd[1], max(-hold, min(hold, cmd[2])))
            while self.units_recorded < self.ctrl.units_done and self.ctrl.active:
                self.history.add(self.frame)  # one frame per 25 cm / 15 deg, as in NaVILA's training data
                self.units_recorded += 1
            if not self.ctrl.active:
                if self.exact_running:  # measured once it stands still; the next one starts from there
                    self.mode, self.settle_t, self.settle_pose = "settling", now, self.pose
                else:
                    self.log_outcome()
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
