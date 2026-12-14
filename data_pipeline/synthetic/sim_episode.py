"""Isaac Sim side of episode generation: one scene (environment) per process, many episodes in it.

Import after the AppLauncher has started Kit. EpisodeSim(env, ...) builds Isaac Lab's Go2 velocity env with the
environment's scan (triangle-mesh colliders), the Orbbec camera, an IMU; EpisodeSim.run(spec, ep_dir) then swaps in
the episode's props, person and lighting, puts the robot at its start, records the episode and writes it:

  <ep_dir>/<name>_0.mcap + metadata.yaml   rosbag2, the real recorder's topics (+ depth, commands, speech, events)
  <ep_dir>/episode.json                    as the real recorder's + t_go + the taxonomy fields
  <ep_dir>/gt.json.gz                      spec, gesture, result, 50 Hz trajectory, per-frame poses/keypoints/projections
  <ep_dir>/spec.json, contact.jpg, topdown.png, preview.mp4 (when asked)

Physics runs on the CPU by default (--device cpu): props and the person's capsule are added per episode, and only
CPU PhysX keeps those and the robot current for the lidar's scene queries.
"""

from __future__ import annotations

import gzip
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from pxr import Gf, Usd, UsdGeom, UsdPhysics

import isaaclab.sim as sim_utils
from isaaclab.assets import AssetBaseCfg
from isaaclab.envs import ManagerBasedRLEnv
from isaaclab.sensors import CameraCfg, ImuCfg
from isaaclab.utils.assets import NUCLEUS_ASSET_ROOT_DIR
from isaaclab_tasks.manager_based.locomotion.velocity.config.go2.flat_env_cfg import UnitreeGo2FlatEnvCfg_PLAY

import preview
from bag import BagWriter, header, quat_xyzw, transform, vec3
from driver import Driver, GaitSupervisor, wrap
from go2_policy import DEFAULT_POLICY, Go2Policy
from human import DH_DIR, PointingHuman, smoothstep
from look import Lidar2D, add_lights, bake_scan_lighting, open_robot_view
from props import load_catalog
from scene_geom import SceneGeom, scan_usd
from taxonomy import CAMERA

BASE_H = 0.32                       # the policy's standing body height (camera mount = camera height - this)
SS = 2                              # supersampling: render 2x, downsample (thin fingers, edges)
HZ_SCAN, HZ_DEPTH = 10.0, 5.0
FEET_UNITREE = ("FR", "FL", "RR", "RL")
JOINTS_ROS = [f"{leg}_{j}_joint" for leg in ("FL", "FR", "RL", "RR") for j in ("hip", "thigh", "calf")]
R_OPTICAL = (0.5, -0.5, 0.5, -0.5)
CAM_PRIM = "/World/envs/env_0/Robot/base/orbbec_color"


def quat_to_R(w, x, y, z):
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


class EpisodeSim:
    def __init__(self, env_id: str, app, device: str = "cpu", gui_views: bool = False, log=print):
        self.env_id, self.app, self.log = env_id, app, log
        self.G = SceneGeom(env_id)
        self.catalog = load_catalog()
        fz = self.G.floor_z
        cam = CAMERA
        cfg = UnitreeGo2FlatEnvCfg_PLAY()
        cfg.sim.device = device
        cfg.scene.num_envs, cfg.scene.env_spacing, cfg.episode_length_s = 1, 0.0, 1e5
        cfg.sim.render_interval = 13           # sane app-loop rate; raised on the live env below
        cfg.scene.light = cfg.scene.sky_light = None
        cfg.scene.scan = AssetBaseCfg(prim_path="/World/Scan", spawn=sim_utils.UsdFileCfg(usd_path=str(scan_usd(env_id))),
                                      init_state=AssetBaseCfg.InitialStateCfg(pos=(0.0, 0.0, -fz)))
        for name in ("push_robot", "base_external_force_torque"):
            if hasattr(cfg.events, name):
                setattr(cfg.events, name, None)
        cfg.events.reset_base.params = {"pose_range": {"x": (0.0, 0.0), "y": (0.0, 0.0), "yaw": (0.0, 0.0)},
                                        "velocity_range": {k: (0.0, 0.0) for k in ("x", "y", "z", "roll", "pitch", "yaw")}}
        c = cfg.commands.base_velocity
        c.resampling_time_range, c.heading_command, c.rel_standing_envs, c.debug_vis = (1e9, 1e9), False, 0.0, False
        self.pitch = math.radians(cam["pitch_deg"])
        cfg.scene.orbbec = CameraCfg(
            prim_path="{ENV_REGEX_NS}/Robot/base/orbbec_color", update_period=0.0, update_latest_camera_pose=True,
            height=cam["height"] * SS, width=cam["width"] * SS, data_types=["rgb", "distance_to_image_plane"],
            spawn=sim_utils.PinholeCameraCfg.from_intrinsic_matrix(
                intrinsic_matrix=[cam["fx"] * SS, 0.0, cam["cx"] * SS, 0.0, cam["fy"] * SS, cam["cy"] * SS, 0.0, 0.0, 1.0],
                width=cam["width"] * SS, height=cam["height"] * SS, clipping_range=(0.05, 60.0)),
            offset=CameraCfg.OffsetCfg(pos=(cam["x_offset_m"], 0.0, cam["height_m"] - BASE_H),
                                       rot=(math.cos(-self.pitch / 2), 0.0, math.sin(-self.pitch / 2), 0.0), convention="world"))
        cfg.scene.imu = ImuCfg(prim_path="{ENV_REGEX_NS}/Robot/base", update_period=0.0, gravity_bias=(0.0, 0.0, 9.81))
        t0 = time.time()
        self.env = env = ManagerBasedRLEnv(cfg=cfg)
        env.cfg.sim.render_interval = 10 ** 9
        self.stage = env.sim.stage
        self.robot, self.camera = env.scene["robot"], env.scene["orbbec"]
        self.imu, self.contact = env.scene["imu"], env.scene["contact_forces"]
        for prim in self.stage.Traverse():       # keep the flat env's collision plane (at the floor), hide its look
            if str(prim.GetPath()).startswith("/World/ground") and prim.IsA(UsdGeom.Mesh):
                UsdGeom.Imageable(prim).MakeInvisible()
        self.policy = Go2Policy(str(DEFAULT_POLICY), env.device)
        self.lidar = Lidar2D("/World/envs/env_0/Robot")
        self.cmd_term = env.command_manager.get_term("base_velocity")
        self.jidx = [self.robot.joint_names.index(n) for n in JOINTS_ROS]
        self.feet = [self.robot.body_names.index(f"{f}_foot") for f in FEET_UNITREE]
        self.feet_c = [self.contact.body_names.index(f"{f}_foot") for f in FEET_UNITREE]
        self.human, self.human_char = None, None
        self.gui = env.sim.has_gui()
        if self.gui and gui_views:
            open_robot_view(CAM_PRIM, cam["width"], cam["height"])
        self.obs, _ = env.reset()
        log(f"[sim] {env_id} ready in {time.time() - t0:.0f} s (device {device}, policy {self.policy.describe()})")

    # ---------------------------------------------------------------- per-episode scene
    def _clear(self, path):
        if self.stage.GetPrimAtPath(path):
            self.stage.RemovePrim(path)

    def _spawn_props(self, props):
        self._clear("/World/Props")
        UsdGeom.Scope.Define(self.stage, "/World/Props")
        for i, p in enumerate(props):
            e = self.catalog[p["name"]]
            lo, hi = np.array(e["placed_bbox_min"]), np.array(e["placed_bbox_max"])
            c = 0.5 * (lo + hi)
            yaw = p["yaw"]
            cy, sy = math.cos(yaw), math.sin(yaw)
            off = np.array([cy * c[0] - sy * c[1], sy * c[0] + cy * c[1]])
            prim = UsdGeom.Xform.Define(self.stage, f"/World/Props/P{i}_{p['role']}")
            prim.GetPrim().GetReferences().AddReference(e["usd"])
            xf = UsdGeom.Xformable(prim)
            xf.ClearXformOpOrder()
            xf.AddTranslateOp().Set(Gf.Vec3d(p["xy"][0] - off[0], p["xy"][1] - off[1], -lo[2] + 0.003))
            xf.AddRotateZOp().Set(math.degrees(yaw))
            xf.AddRotateXOp(opSuffix="lie").Set(e["lie_deg"])
            xf.AddScaleOp(opSuffix="fix").Set(Gf.Vec3f(e["scale"]))
            xf.AddRotateXOp().Set(e["rot_x_deg"])
            xf.AddScaleOp().Set(Gf.Vec3f(e["meters_per_unit"]))
            for q in Usd.PrimRange(prim.GetPrim()):   # static colliders, never dynamic bodies
                if q.HasAPI(UsdPhysics.RigidBodyAPI):
                    UsdPhysics.RigidBodyAPI(q).CreateRigidBodyEnabledAttr(False)
                if q.IsA(UsdGeom.Mesh) and not q.HasAPI(UsdPhysics.CollisionAPI):
                    UsdPhysics.CollisionAPI.Apply(q)
                    UsdPhysics.MeshCollisionAPI.Apply(q).CreateApproximationAttr("convexHull")
            try:
                from isaacsim.core.utils.semantics import add_labels
                add_labels(prim.GetPrim(), [e["category"]])
            except Exception:   # noqa: BLE001
                pass

    def _spawn_person_collider(self, xy):
        self._clear("/World/PersonCollider")
        cap = UsdGeom.Capsule.Define(self.stage, "/World/PersonCollider")
        cap.CreateRadiusAttr(0.22)
        cap.CreateHeightAttr(1.25)
        cap.CreateAxisAttr("Z")
        UsdGeom.XformCommonAPI(cap).SetTranslate(Gf.Vec3d(xy[0], xy[1], 0.85))
        UsdPhysics.CollisionAPI.Apply(cap.GetPrim())
        UsdGeom.Imageable(cap).MakeInvisible()

    def _person(self, spec):
        char = spec["human"]["character"]
        if char != self.human_char:
            url = f"{NUCLEUS_ASSET_ROOT_DIR}{DH_DIR}/{char}/{char}.usd"
            self.human = PointingHuman(self.stage, url, "/World/Human")
            self.human_char = char
        h = self.human
        h.place(np.array([*spec["human"]["xy"], 0.0]), spec["human"]["yaw"])
        rng = np.random.default_rng(abs(hash(spec.get("episode_id", ""))) % (2 ** 32))
        self.target = np.array(spec["target"]["point"], float)
        gesture = h.setup_gesture(self.target, spec["human"]["arm"], rng, spec["human"]["extension"],
                                  spec["human"]["intent_noise_deg"])
        h.write(h.blend(0.0))
        return gesture

    def _lights(self, spec):
        look = spec["look"]
        self._clear("/World/SynthLights")
        bake_scan_lighting(self.stage, "/World/Scan", look["emissive_gain"], look["diffuse_gain"])
        r, hxy = spec["robot"]["start_xy"], spec["human"]["xy"]
        add_lights(self.stage, look["dome_intensity"], look["color_temp_k"],
                   (0.5 * (r[0] + hxy[0]), 0.5 * (r[1] + hxy[1]), 2.2), look["key_light_intensity"])

    # ---------------------------------------------------------------- stepping
    def pose2d(self):
        p = self.robot.data.root_pos_w[0].tolist()
        w, x, y, z = self.robot.data.root_quat_w[0].tolist()
        return p, math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)), (w, x, y, z)

    def camera_pose(self):
        """Optical-frame pose of the Orbbec in the world, from the base pose and the mount. (With CPU physics the
        base's pose goes to Fabric only, and Isaac Lab's camera reports its spawn pose; the render itself is right.)"""
        (x, y, z), _, q = self.pose2d()
        Rb = quat_to_R(*q)
        th = self.pitch
        Ry = np.array([[math.cos(-th), 0, math.sin(-th)], [0, 1, 0], [-math.sin(-th), 0, math.cos(-th)]])
        R0 = np.array([[0.0, 0.0, 1.0], [-1.0, 0.0, 0.0], [0.0, -1.0, 0.0]])   # optical axes in the base frame
        pos = np.array([x, y, z]) + Rb @ np.array([CAMERA["x_offset_m"], 0.0, CAMERA["height_m"] - BASE_H])
        return pos, Rb @ Ry @ R0

    def step(self, cmd):
        v = torch.tensor([cmd[0], 0.0, cmd[2]], dtype=torch.float32, device=self.env.device)
        self.cmd_term.vel_command_b[0] = v
        o = self.obs["policy"].clone()
        o[:, 9:12] = v
        with torch.inference_mode():
            actions = self.policy(o)
        self.obs, _, terminated, _, _ = self.env.step(actions)
        return bool(terminated[0])

    def follow_view(self):
        (x, y, _), yaw, _ = self.pose2d()
        f = np.array([math.cos(yaw), math.sin(yaw)])
        eye = np.array([x, y]) - 1.6 * f + 0.5 * np.array([-f[1], f[0]])
        hx, hy = self.spec["human"]["xy"]
        look_at = (np.array([hx, hy]) + self.target[:2] + np.array([x, y])) / 3
        self.env.sim.set_camera_view(eye=(eye[0], eye[1], 1.75), target=(look_at[0], look_at[1], 0.7))

    def reset_robot(self, spec):
        x0, y0 = spec["robot"]["start_xy"]
        yaw0 = spec["robot"]["start_yaw"]
        st = self.robot.data.default_root_state.clone()
        st[0, :3] = torch.tensor([x0, y0, 0.42], device=st.device)
        st[0, 3:7] = torch.tensor([math.cos(yaw0 / 2), 0.0, 0.0, math.sin(yaw0 / 2)], device=st.device)
        st[0, 7:] = 0.0
        self.robot.data.default_root_state[:] = st
        self.obs, _ = self.env.reset()

    # ---------------------------------------------------------------- one episode
    def human_pose(self, t, cam_world):
        """The person's pose at time t (gesture blend, gaze, wave, idle life, speech)."""
        tl, h, sp = self.spec["timeline"], self.human, self.spec["human"]
        speaking = tl["t_speak"] <= t <= tl["t_speech_end"]
        if sp["gesture"] == "point":
            if t < tl["t_raise"]:
                a = 0.0
            elif t < tl["t_up"]:
                a = smoothstep((t - tl["t_raise"]) / (tl["t_up"] - tl["t_raise"]))
            elif t < tl["t_lower"]:
                a = 1.0
            else:
                a = 1.0 - smoothstep((t - tl["t_lower"]) / (tl["t_down"] - tl["t_lower"]))
            # eyes on the target while the arm goes up and for the first words, then on the robot
            w = smoothstep((t - (tl["t_raise"] - 0.15)) / 0.5) * (1.0 - smoothstep((t - (tl["t_speak"] + 0.5)) / 0.4))
            L = h.blend(a)
        else:
            a, w = 0.0, 0.0
            L = h.key["relaxed"]
            if sp["gesture"] == "wave" and tl["wave"][0] <= t <= tl["wave"][1]:
                L = h.waving(L, sp["arm"], t - tl["wave"][0])
        L = h.animate(L, t, speaking)
        eye = h.keypoints(L)["eye"]
        d_r, d_t = cam_world - eye, self.target - eye
        d = (1 - w) * d_r / np.linalg.norm(d_r) + w * d_t / np.linalg.norm(d_t)
        return h.gaze(L, eye + d), a, w

    def run(self, spec: dict, ep_dir: Path, session: str, write_video: bool = False, realtime: bool = False,
            max_s: float = 60.0) -> dict:
        self.spec = spec
        env, cam = self.env, CAMERA
        t_setup = time.time()
        self._spawn_props(spec["props"])
        self._spawn_person_collider(spec["human"]["xy"])
        gesture = self._person(spec)
        self._lights(spec)
        self.reset_robot(spec)
        for i in range(75):                   # 1.5 s: the robot stands up, assets stream in
            self.step((0.0, 0.0, 0.0))
            if i % 5 == 0:
                if self.gui:
                    self.follow_view()
                env.sim.render()
        self.camera.update(0.0, force_recompute=True)
        (p0, yaw_s, _) = self.pose2d()
        c0, s0 = math.cos(yaw_s), math.sin(yaw_s)
        tl = spec["timeline"]
        ep_dir.mkdir(parents=True, exist_ok=True)
        bag = BagWriter(ep_dir)
        t0_ns = time.time_ns()

        def ns(t):
            return t0_ns + int(round(t * 1e9))

        def stamp_s(t):
            return round(ns(t) / 1e9, 3)

        def ev(t, name, **kw):
            bag.write("/episode/event", "std_msgs/msg/String",
                      {"data": json.dumps({"t": stamp_s(t), "event": name, **kw})}, ns(t))

        bag.write("/tf_static", "tf2_msgs/msg/TFMessage", {"transforms": [
            transform(ns(0), "map", "odom", (p0[0], p0[1], 0.0), (math.cos(yaw_s / 2), 0, 0, math.sin(yaw_s / 2))),
            transform(ns(0), "base_link", "orbbec_link", (cam["x_offset_m"], 0.0, cam["height_m"] - BASE_H),
                      (math.cos(-self.pitch / 2), 0.0, math.sin(-self.pitch / 2), 0.0)),
            transform(ns(0), "orbbec_link", "orbbec_color_frame", (0, 0, 0), (1, 0, 0, 0)),
            transform(ns(0), "orbbec_color_frame", "orbbec_color_optical_frame", (0, 0, 0), R_OPTICAL)]}, ns(0))
        ev(0, "start", session=session)
        K = [cam["fx"], 0.0, cam["cx"], 0.0, cam["fy"], cam["cy"], 0.0, 0.0, 1.0]
        cam_info = {"height": cam["height"], "width": cam["width"], "distortion_model": "plumb_bob", "d": [0.0] * 5,
                    "k": K, "r": [1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0],
                    "p": [cam["fx"], 0.0, cam["cx"], 0.0, 0.0, cam["fy"], cam["cy"], 0.0, 0.0, 0.0, 1.0, 0.0]}
        dw, dh = cam["width"] // 2, cam["height"] // 2
        depth_info = dict(cam_info, width=dw, height=dh, k=[v / 2 if i in (0, 2, 4, 5) else v for i, v in enumerate(K)],
                          p=[cam["fx"] / 2, 0.0, cam["cx"] / 2, 0.0, 0.0, cam["fy"] / 2, cam["cy"] / 2, 0.0, 0.0, 0.0, 1.0, 0.0])
        face = spec["goal"]["face_point"]
        driver = Driver(spec["goal"]["waypoints"], face, tl["t_go"], spec["robot"]["lin_speed"], spec["robot"]["ang_speed"])
        kicks: list = []
        gait = GaitSupervisor(kicks)
        frames, video, traj = [], [], []
        done_ev = set()
        fell = False
        t, next_cam, next_scan, next_depth = 0.0, 0.0, 0.0, 0.0
        dt = env.step_dt
        wall0 = time.time()
        cam_world, _ = self.camera_pose()
        t_asked = None
        robot, imu, contact = self.robot, self.imu, self.contact
        while self.app.is_running() and t < max_s:
            (px, py, pz), yaw, q = self.pose2d()
            cmd = driver(t, px, py, yaw)
            v = gait(np.array([cmd[0], 0.0, cmd[1]]), px, py, yaw, t)
            if self.step(v):
                fell = True
                self.log(f"[sim] robot fell / body contact at t={t:.2f}")
                break
            t += dt
            (px, py, pz), yaw, q = self.pose2d()
            dx, dy = px - p0[0], py - p0[1]
            ox, oy = c0 * dx + s0 * dy, -s0 * dx + c0 * dy
            oyaw = wrap(yaw - yaw_s)
            w_, x_, y_, z_ = q
            roll = math.atan2(2 * (w_ * x_ + y_ * z_), 1 - 2 * (x_ * x_ + y_ * y_))
            pit = math.asin(max(-1.0, min(1.0, 2 * (w_ * y_ - z_ * x_))))
            cr, sr, cp, sp_, cy, sy = (math.cos(roll / 2), math.sin(roll / 2), math.cos(pit / 2), math.sin(pit / 2),
                                       math.cos(oyaw / 2), math.sin(oyaw / 2))
            oq = (cr * cp * cy + sr * sp_ * sy, sr * cp * cy - cr * sp_ * sy, cr * sp_ * cy + sr * cp * sy, cr * cp * sy - sr * sp_ * cy)
            lv, av = robot.data.root_lin_vel_b[0].tolist(), robot.data.root_ang_vel_b[0].tolist()
            tn = ns(t)
            traj.append([round(t, 3), px, py, pz, yaw, float(v[0]), float(v[2]), driver.state])
            bag.write("/odom", "nav_msgs/msg/Odometry", {
                "header": header(tn, "odom"), "child_frame_id": "base_link",
                "pose": {"pose": {"position": vec3((ox, oy, pz)), "orientation": quat_xyzw(oq)}},
                "twist": {"twist": {"linear": vec3(lv), "angular": vec3(av)}}}, tn)
            bag.write("/tf", "tf2_msgs/msg/TFMessage", {"transforms": [transform(tn, "odom", "base_link", (ox, oy, pz), oq)]}, tn)
            bag.write("/imu", "go2_interfaces/msg/IMU", {"quaternion": list(oq), "gyroscope": imu.data.ang_vel_b[0].tolist(),
                                                         "accelerometer": imu.data.lin_acc_b[0].tolist(),
                                                         "rpy": [roll, pit, oyaw], "temperature": 40}, tn)
            Rb = quat_to_R(*q)
            fp_b = (robot.data.body_pos_w[0, self.feet].cpu().numpy() - np.array([px, py, pz])) @ Rb
            fv_b = (robot.data.body_lin_vel_w[0, self.feet].cpu().numpy() - np.array(robot.data.root_lin_vel_w[0].tolist())) @ Rb
            ff = contact.data.net_forces_w[0, self.feet_c].norm(dim=-1).tolist()
            bag.write("/go2_states", "go2_interfaces/msg/Go2State", {
                "mode": 1, "progress": 0, "gait_type": 1 if (abs(v[0]) > 0.05 or abs(v[2]) > 0.05) else 0,
                "foot_raise_height": 0.08, "position": [ox, oy, pz], "body_height": pz, "velocity": lv,
                "range_obstacle": [0.0] * 4, "foot_force": [int(min(f, 32767)) for f in ff],
                "foot_position_body": fp_b.flatten().tolist(), "foot_speed_body": fv_b.flatten().tolist()}, tn)
            bag.write("/joint_states", "sensor_msgs/msg/JointState", {
                "header": header(tn, ""), "name": JOINTS_ROS, "position": robot.data.joint_pos[0, self.jidx].tolist(),
                "velocity": robot.data.joint_vel[0, self.jidx].tolist(), "effort": robot.data.applied_torque[0, self.jidx].tolist()}, tn)
            bag.write("/cmd_vel_out", "geometry_msgs/msg/Twist", {"linear": vec3((v[0], 0.0, 0.0)), "angular": vec3((0.0, 0.0, v[2]))}, tn)
            # ---- events: gesture, speech (the transcript arrives when the sentence ends, as STT delivers it), go
            for name, key in (("point_start", "t_raise"), ("point_held", "t_up"), ("speech_start", "t_speak"),
                              ("speech_end", "t_speech_end"), ("go", "t_go"), ("point_end", "t_lower")):
                if tl.get(key) is not None and name not in done_ev and t >= tl[key]:
                    done_ev.add(name)
                    ev(t, name, **({"text": spec["instruction"]} if name.startswith("speech") else {}))
                    if name == "speech_end":
                        bag.write("/stt/transcript", "std_msgs/msg/String", {"data": spec["instruction"]}, tn)
            if spec["response"] == "ask" and driver.done and t_asked is None and t >= driver.t_stopped + 0.3:
                t_asked = t
                bag.write("/voice/say", "std_msgs/msg/String", {"data": spec["question"]}, tn)
                ev(t, "ask", text=spec["question"])
            # ---- lidar 10 Hz
            if t >= next_scan:
                next_scan += 1.0 / HZ_SCAN
                rr = self.lidar.scan(px, py, yaw)
                bag.write("/scan", "sensor_msgs/msg/LaserScan", {
                    "header": header(tn, "base_link"), "angle_min": -math.pi, "angle_max": math.pi,
                    "angle_increment": 2 * math.pi / (len(rr) - 1), "time_increment": 0.0, "scan_time": 1.0 / HZ_SCAN,
                    "range_min": 0.0, "range_max": float("inf"), "ranges": rr}, tn)
            # ---- camera 15 Hz (+ depth 5 Hz)
            if t >= next_cam:
                next_cam += 1.0 / cam["hz"]
                L, a_arm, w_gaze = self.human_pose(t, cam_world)
                self.human.write(L)
                if self.gui:
                    self.follow_view()
                env.sim.render()
                self.camera.update(0.0, force_recompute=True)
                big = self.camera.data.output["rgb"][0, ..., :3].cpu().numpy()
                rgb = cv2.resize(big, (cam["width"], cam["height"]), interpolation=cv2.INTER_AREA)
                cam_world, R_wc = self.camera_pose()
                ok, jpg = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
                bag.write("/orbbec/color/image_raw/compressed", "sensor_msgs/msg/CompressedImage",
                          {"header": header(tn, "orbbec_color_optical_frame"), "format": "jpeg", "data": jpg.tobytes()}, tn)
                bag.write("/orbbec/color/camera_info", "sensor_msgs/msg/CameraInfo",
                          dict(cam_info, header=header(tn, "orbbec_color_optical_frame")), tn)
                depth_big = self.camera.data.output["distance_to_image_plane"][0, ..., 0].cpu().numpy()
                depth = cv2.resize(depth_big, (cam["width"], cam["height"]), interpolation=cv2.INTER_NEAREST)
                if t >= next_depth:
                    next_depth += 1.0 / HZ_DEPTH
                    d4 = depth_big.reshape(dh, 2 * SS, dw, 2 * SS).min(axis=(1, 3))
                    dmm = np.where(np.isfinite(d4) & (d4 < 20.0), d4 * 1000.0, 0.0).astype(np.uint16)
                    bag.write("/orbbec/depth/image_raw", "sensor_msgs/msg/Image", {
                        "header": header(tn, "orbbec_color_optical_frame"), "height": dh, "width": dw,
                        "encoding": "16UC1", "is_bigendian": 0, "step": dw * 2, "data": dmm.tobytes()}, tn)
                    bag.write("/orbbec/depth/camera_info", "sensor_msgs/msg/CameraInfo",
                              dict(depth_info, header=header(tn, "orbbec_color_optical_frame")), tn)
                frames.append(self._frame_gt(t, tn, (px, py, pz), yaw, q, ox, oy, oyaw, cam_world, R_wc, depth, v,
                                             driver.state, a_arm, w_gaze, L))
                video.append(rgb)
            if realtime:
                lag = t - (time.time() - wall0)
                if lag > 0:
                    time.sleep(lag)
            if driver.done and t >= driver.t_stopped + tl["end_hold"] + (2.0 if spec["response"] == "ask" else 0.0):
                break
        ev(t, "end", session=session)
        bag.close()
        wall = time.time() - wall0
        return self._finish(spec, ep_dir, session, bag, frames, video, traj, kicks, driver, fell, t, wall, p0, gesture,
                            stamp_s, write_video, time.time() - t_setup, max_s)

    def _frame_gt(self, t, tn, pos, yaw, q, ox, oy, oyaw, cam_world, R_wc, depth, v, dstate, a_arm, w_gaze, L):
        cam = CAMERA

        def project(p):
            pc = R_wc.T @ (np.asarray(p, float) - cam_world)
            if pc[2] < 0.05:
                return None, float(pc[2]), None
            uv = [float(cam["fx"] * pc[0] / pc[2] + cam["cx"]), float(cam["fy"] * pc[1] / pc[2] + cam["cy"])]
            vis = None
            if 0 <= uv[0] < cam["width"] and 0 <= uv[1] < cam["height"]:
                vis = bool(float(depth[int(uv[1]), int(uv[0])]) >= pc[2] - 0.15)
            return uv, float(pc[2]), vis

        kp = self.human.keypoints(L)
        kp_img = {}
        for n, p in kp.items():
            uv, z, vis = project(p)
            kp_img[n] = {"uv": uv, "depth": z, "visible": vis}
        tuv, tz, tvis = project(self.target)
        props_img = []
        for p in self.spec["props"]:
            e = self.catalog[p["name"]]
            hgt = e["placed_bbox_max"][2] - e["placed_bbox_min"][2]
            uv, z, vis = project([p["xy"][0], p["xy"][1], 0.5 * hgt])
            props_img.append({"role": p["role"], "uv": uv, "depth": z, "visible": vis})
        return {"i": None, "t": round(t, 4), "stamp_ns": tn,
                "robot_world": {"xyz": list(pos), "yaw": yaw, "quat_wxyz": list(q)},
                "robot_odom": {"xy": [ox, oy], "yaw": oyaw},
                "camera_world": {"xyz": cam_world.tolist(), "R_world_from_optical": R_wc.tolist()},
                "cmd": {"vx": float(v[0]), "wz": float(v[2])}, "driver": dstate,
                "gesture": {"arm_blend": round(a_arm, 4), "gaze_on_target": round(w_gaze, 4)},
                "human_keypoints_world": {n: p.tolist() for n, p in kp.items()}, "human_keypoints_image": kp_img,
                "target_image": {"uv": tuv, "depth": tz, "visible": tvis}, "props_image": props_img}

    def _finish(self, spec, ep_dir, session, bag, frames, video, traj, kicks, driver, fell, t_end, wall, p0, gesture,
                stamp_s, write_video, total_wall, max_s):
        for i, f in enumerate(frames):
            f["i"] = i
        (px, py, pz), yaw, _ = self.pose2d()
        goal = np.array(spec["goal"]["xy"])
        d_goal = float(np.hypot(px - goal[0], py - goal[1]))
        face = spec["goal"]["face_point"]
        head_err = None if face is None else float(np.degrees(abs(wrap(math.atan2(face[1] - py, face[0] - px) - yaw))))
        P = np.array([[r[1], r[2]] for r in traj]) if traj else np.zeros((1, 2))
        path_m = float(np.sum(np.linalg.norm(np.diff(P, axis=0), axis=1))) if len(P) > 1 else 0.0
        yaws = np.unwrap([r[4] for r in traj]) if traj else np.zeros(1)
        success = (not fell) and driver.done and d_goal < 0.35 and (head_err is None or head_err < 20)
        result = {"success": bool(success), "fell": fell, "driver_finished": driver.done, "timeout": t_end >= max_s,
                  "final_xy": [px, py], "final_yaw": yaw, "dist_to_goal_m": d_goal, "face_heading_err_deg": head_err,
                  "dist_to_target_m": float(np.hypot(px - self.target[0], py - self.target[1])),
                  "path_driven_m": path_m, "turned_deg": float(np.degrees(yaws[-1] - yaws[0])),
                  "t_stopped": driver.t_stopped, "duration_s": t_end, "gait_kicks": kicks,
                  "sim_wall_s": round(wall, 1), "episode_wall_s": round(total_wall, 1),
                  "camera_height_measured_m": float(frames[0]["camera_world"]["xyz"][2]) if frames else None,
                  "pointing_frames": sum(1 for f in frames if f["gesture"]["arm_blend"] > 0.99)}
        tl = spec["timeline"]
        episode = {"session": session, "episode": ep_dir.name, "episode_id": spec.get("episode_id"),
                   "instruction": spec["instruction"], "t_start": stamp_s(0), "t_end": stamp_s(t_end),
                   "duration_s": round(t_end, 2), "frames": len(frames), "odom_msgs": bag.counts.get("/odom", 0),
                   "path_m": round(path_m, 3), "displacement_m": round(float(np.hypot(px - p0[0], py - p0[1])), 3),
                   "turned_deg": round(result["turned_deg"], 1), "topics": bag.counts, "t_go": stamp_s(tl["t_go"]),
                   "taxonomy": {k: spec.get(k) for k in ("split", "category", "condition", "target_class", "block",
                                                          "in_view", "named", "near", "response", "horizon", "n_legs")},
                   "synthetic": {"generator": "data_pipeline/synthetic", "env": spec["env"], "scene": spec["scene"],
                                 "character": spec["human"]["character"], "gesture": spec["human"]["gesture"],
                                 "success": result["success"],
                                 "t_point_held": stamp_s(tl["t_up"]) if tl.get("t_up") else None,
                                 "t_speech": [stamp_s(tl["t_speak"]), stamp_s(tl["t_speech_end"])],
                                 "question": spec.get("question")}}
        (ep_dir / "spec.json").write_text(json.dumps(spec, indent=1) + "\n")
        gt = {"spec": spec, "gesture": gesture, "result": result, "hidden_gear": self.human.hidden,
              "conventions": {"world": "scan x, y; z above the storey floor (scan z - floor_z_hm3d)",
                              "camera": "R_world_from_optical: OpenCV optical axes (x right, y down, z forward)",
                              "go2_states_feet": "Unitree leg order FR, FL, RR, RL; foot_force = contact force norm in N",
                              "odom": "start pose of the recording = odom origin; /tf_static map->odom places it in the world",
                              "depth": "/orbbec/depth/image_raw 16UC1 mm, 320x240 (2x2 min-pooled), 5 Hz, registered to colour"},
              "camera_intrinsics": {k: CAMERA[k] for k in ("width", "height", "fx", "fy", "cx", "cy")},
              "trajectory_50hz": traj, "frames": frames}
        with gzip.open(ep_dir / "gt.json.gz", "wt") as f:
            json.dump(gt, f)
        try:
            preview.write_all(ep_dir, spec, gt, video, self.G, video_file=write_video)
        except Exception as e:  # noqa: BLE001
            self.log(f"[sim] preview failed: {e!r}")
        # last: episode.json is the "finished" marker (run_batch / generate skip episodes that have it), so an
        # episode interrupted while writing its files is redone instead of counted as done
        (ep_dir / "episode.json").write_text(json.dumps(episode, indent=2) + "\n")
        return result
