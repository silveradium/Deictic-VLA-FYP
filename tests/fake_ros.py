"""Enough of ROS to run navila_node and wake_router in a test: stub messages, one in-process bus, a fake clock and a
robot that follows cmd_vel exactly. Needs the NaVILA fork's navila_go2 (NAVILA_DIR, as in .env)."""

import math
import os
import sys
import types
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NAVILA = next((p for p in (Path(os.environ.get("NAVILA_DIR", "/nonexistent")), ROOT / "NaVila/NaVILA",
                           ROOT.parent / "NaVILA") if (p / "navila_go2/common/mid_level.py").exists()), None)


class Msg:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Twist:
    def __init__(self):
        self.linear, self.angular = SimpleNamespace(x=0.0, y=0.0, z=0.0), SimpleNamespace(x=0.0, y=0.0, z=0.0)


class Bus:
    def __init__(self):
        self.subs, self.log, self.latched = {}, [], {}

    def publish(self, topic, msg):
        self.log.append((topic, msg))
        self.latched[topic] = msg
        for cb in list(self.subs.get(topic, [])):
            cb(msg)


BUS, PARAMS = Bus(), {}


class Node:
    def __init__(self, name):
        self.timers = []

    def declare_parameters(self, ns, params):
        return [SimpleNamespace(name=n, value=PARAMS.get(n, v)) for n, v in params]

    def declare_parameter(self, name, value):
        return SimpleNamespace(value=PARAMS.get(name, value))

    def get_logger(self):
        say = lambda text, **kw: BUS.log.append(("log", text))  # noqa: E731
        return SimpleNamespace(info=say, warn=say, error=say)

    def create_publisher(self, typ, topic, qos):
        return SimpleNamespace(publish=lambda msg: BUS.publish(topic, msg))

    def create_subscription(self, typ, topic, cb, qos):
        BUS.subs.setdefault(topic, []).append(cb)

    def create_timer(self, period, cb):
        self.timers.append(cb)


def install():
    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
    any_attr = type("Any", (), {"__getattr__": lambda s, n: n})()
    mod("rclpy")
    mod("rclpy.node", Node=Node)
    mod("rclpy.executors", ExternalShutdownException=Exception)
    mod("rclpy.qos", qos_profile_sensor_data=None, QoSProfile=lambda **k: None, DurabilityPolicy=any_attr,
        ReliabilityPolicy=any_attr)
    mod("rclpy.signals", SignalHandlerOptions=any_attr)
    for pkg, names in {"geometry_msgs": {"Twist": Twist}, "go2_interfaces": {"WebRtcReq": Msg},
                       "nav_msgs": {"Odometry": Msg}, "sensor_msgs": {"Image": Msg},
                       "std_msgs": {"String": Msg, "Bool": Msg}}.items():
        mod(pkg)
        mod(pkg + ".msg", **names)
    for p in (NAVILA, ROOT / "ros_ws/src/navila_node", ROOT / "ros_ws/src/audio_stt"):
        if p and str(p) not in sys.path:
            sys.path.insert(0, str(p))


def newer_controller(nn):
    """navila_node needs a NaVILA fork with carry_heading, max_hold_ang_speed and target. For an older copy, stand in:
    without carry_heading each action starts from the current yaw (the heading cap is not imitated)."""
    if "carry_heading" in nn.MidLevelConfig.__dataclass_fields__:
        return
    old_config, old_controller = nn.MidLevelConfig, nn.MidLevelController

    class Controller(old_controller):
        def start(self, action, pose):
            self.reset_heading(pose[2])
            super().start(action, pose)
            self.target = action.value
    nn.MidLevelConfig = lambda carry_heading, max_hold_ang_speed, **kw: old_config(**kw)
    nn.MidLevelController = Controller


def done(value) -> Future:
    f = Future()
    f.set_exception(value) if isinstance(value, Exception) else f.set_result(value)
    return f


class World:
    """navila_node + wake_router + a robot on a fake clock. `policy`: list of StreamVLN replies (action ids)."""

    def __init__(self, policy, detect, frame=None, **params):
        install()
        BUS.__init__()
        PARAMS.clear()
        PARAMS.update({"policy": "streamvln", "camera_topic": "orbbec/color/image_decoded", "enable_motion": True,
                       "ask": True, "lin_speed": 0.5, "ang_speed_deg": 45.0, "min_ang_speed_deg": 30.0,
                       "carry_heading": False, "max_hold_ang_speed_deg": 15.0, **params})
        import navila_node.navila_node as nn
        import audio_stt.wake_router as wr
        self.t = 1000.0
        self.x = self.y = self.yaw = 0.0
        self.path = []  # what moved, in order: "turn" / "walk"
        self.requests = []
        self.frame = frame if frame is not None else (lambda w: np.zeros((480, 640, 3), np.uint8))
        world = self

        class Policy:
            info, num_frames = {}, 1

            def __init__(self, url):
                pass

            def wait_ready(self):
                return {}

            def act_async(self, rgb, reset=None):
                world.requests.append((reset, math.degrees(world.yaw)))
                if callable(policy):
                    return done(policy(rgb, reset))
                ids = policy.pop(0) if policy else [0]
                return done((ids, {"text": ""}))

        class Detector:
            def __init__(self, url):
                pass

            def health(self):
                return {"ok": True}

            def detect_async(self, rgb, classes):
                try:
                    return done(detect(world, rgb, classes))
                except Exception as e:  # noqa: BLE001
                    return done(e)

        clock = SimpleNamespace(time=lambda: self.t, monotonic=lambda: self.t, strftime=lambda f: "now")
        nn.time, wr.time = clock, clock
        nn.StreamVlnClient, nn.DetectorClient = Policy, Detector
        if not hasattr(nn, "_checked"):
            newer_controller(nn)
            nn._checked = True
        self.node, self.router = nn.NavilaNode(), wr.WakeRouter()
        BUS.subs.setdefault("cmd_vel", []).append(self.on_cmd)
        self.cmd = (0.0, 0.0)

    def on_cmd(self, msg):
        self.cmd = (msg.linear.x, msg.angular.z)

    def run(self, seconds, until=None):
        for _ in range(int(seconds * 20)):
            self.t += 0.05
            v, w = self.cmd
            self.yaw += w * 0.05
            self.x += v * 0.05 * math.cos(self.yaw)
            self.y += v * 0.05 * math.sin(self.yaw)
            kind = "walk" if v else "turn" if w else None
            if kind and (not self.path or self.path[-1] != kind):
                self.path.append(kind)
            rgb = self.frame(self)
            BUS.publish("orbbec/color/image_decoded", Msg(data=rgb.tobytes(), height=480, width=640, step=1920,
                                                          encoding="rgb8"))
            q = SimpleNamespace(w=math.cos(self.yaw / 2), z=math.sin(self.yaw / 2), x=0.0, y=0.0)
            BUS.publish("odom", Msg(pose=SimpleNamespace(pose=SimpleNamespace(
                position=SimpleNamespace(x=self.x, y=self.y), orientation=q))))
            for cb in self.node.timers:
                cb()
            if until and until():
                return True
        return until is None

    def hear(self, text):
        BUS.publish("stt/transcript", Msg(data=text))

    def type(self, text):
        BUS.publish("stt/typed", Msg(data=text))

    def mute(self, on):
        BUS.publish("stt/mute", Msg(data=on))

    @property
    def mode(self):
        return self.node.mode

    @property
    def degrees(self):
        return math.degrees(self.yaw)

    def paws(self):
        return sum(t == "webrtc_req" and m.api_id == 1016 for t, m in BUS.log)

    def said(self):
        import json
        return [json.loads(m.data)["text"] for t, m in BUS.log if t == "voice/speak"]

    def sent(self, topic):
        return [m.data for t, m in BUS.log if t == topic]
