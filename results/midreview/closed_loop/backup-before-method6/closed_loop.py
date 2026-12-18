"""Closed-loop test: StreamVLN drives the simulated Go2 in the test house. Where does it stop?

  ~/IsaacLab/isaaclab.sh -p data_pipeline/synthetic/closed_loop.py --chunk <plan chunk.jsonl> --out <dir> \
      --url http://127.0.0.1:5801 [--categories core,ambiguity_pairs] [--limit 10] [--headless]

Normally started by training/streamvln/closed_loop.sh, which also starts the policy server
(training/streamvln/policy_server.py) and writes the summary.

Per episode: the scene, person (pointing, speaking, then lowering the arm) and props are exactly SYN-v1's
(the spec comes from the plan chunk). The robot stands until t_go, the moment the recorded episodes start
moving. From then on it is the loop StreamVLN runs on its own real Go2 (realworld/go2_vln_client.py):

  1. send the newest camera frame to the policy server, get its next actions (normally 4);
  2. add them to the goal pose: forward = +25 cm along the goal's heading, left/right = +-15 deg. The goal
     moves from the previous goal, not from where the robot actually is, as in the real client;
  3. drive there with the same PD controller (realworld/pid_controller.py gains, 10 Hz) through the Go2
     walking policy, until within 10 cm and 0.1 rad (the real client's replan test), then go to 1.

It ends at STOP, a fall, max_s seconds after t_go, or max_calls model calls. The controller differs from the
real one in two ways, both for the simulated gait: speeds are capped (0.6 m/s, 1.0 rad/s), and a minimum
command (0.15 m/s, 0.3 rad/s) applies while outside the tolerance (the walking policy ignores tiny
commands). A goal not reached in chunk_timeout seconds is given up and the model is asked again.

Output in --out:
  results.jsonl                       one line per episode: taxonomy labels + metrics (closed_loop_summary.py)
  episodes/<episode_id>.json          trajectory (10 Hz), every decision (pose, actions, model text, latency)
  frames/<episode_id>/NN.jpg          the frame behind each decision (first --frames episodes of each chunk)

Metrics (distances on the floor plane):
  d_goal      final distance to where the scripted route stopped (spec goal.xy, in front of the target)
  success     the model said STOP and d_goal <= 1.0 m (also 0.5 / 1.5 m); falls never succeed
  right_object  the pointed target is the nearest object (target, distractors, clutter) to the stop position
  oracle      came within 1.0 m of the goal at some point (reached it, whether or not it stopped there)
  chose_target  ambiguity episodes: ended nearer the target than the other candidate
  spl         success weighted by expert path length / max(path length, expert path length)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / ".deps")]

from isaaclab.app import AppLauncher  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--chunk", required=True, help="a plan chunk (one environment, one person), e.g. SYN-v1-specs/plan/test-*.jsonl")
ap.add_argument("--out", required=True)
ap.add_argument("--url", default="http://127.0.0.1:5801")
ap.add_argument("--categories", default="core", help="comma-separated; all = every category")
ap.add_argument("--limit", type=int, default=0, help="episodes from this chunk (0 = all)")
ap.add_argument("--max_s", type=float, default=60.0, help="seconds after t_go")
ap.add_argument("--max_calls", type=int, default=40, help="model calls (each up to 4 actions)")
ap.add_argument("--chunk_timeout", type=float, default=8.0, help="seconds to reach one goal pose")
ap.add_argument("--frames", type=int, default=3, help="save the decision frames of the first N episodes")
ap.add_argument("--episodes", default="", help="comma-separated episode ids: run only these (from --chunk)")
ap.add_argument("--mode", default="model", choices=["model", "ray"],
                help="ray: no model. The person's eye->fingertip ray to the floor, A* on the house map, drive there")
ap.add_argument("--ask", action="store_true",
                help='action 4 ("?", BiD-VLN): stop, a simulated person answers about the object closest to the heading')
ap.add_argument("--answer", default="Yes, that one", help="the confirmation line sent to the model after an ask")
ap.add_argument("--stop_file", default="",
                help="comma-separated files: if one exists, finish the current episode and stop (pause / deadline)")
ap.add_argument("--label", default="StreamVLN", help="method name for the video caption")
ap.add_argument("--video", action="store_true",
                help="write videos/<episode>.mp4: the robot camera at 15 Hz, a caption, the top-down map")
AppLauncher.add_app_launcher_args(ap)
args = ap.parse_args()
args.enable_cameras = True
if not getattr(args, "rendering_mode", None):
    args.rendering_mode = "quality"
args.kit_args = ((args.kit_args or "") + " --/rtx-transient/resourcemanager/enableTextureStreaming=false"
                 " --/app/runLoops/main/rateLimitEnabled=false"
                 " --/log/channels/omni.physx.plugin=error").strip()
if args.device in (None, "cuda:0") and "--device" not in sys.argv:
    args.device = "cpu"

out = Path(args.out)
(out / "episodes").mkdir(parents=True, exist_ok=True)
results_path = out / "results.jsonl"
done = set()
if results_path.exists():
    done = {json.loads(line)["episode_id"] for line in results_path.read_text().splitlines() if line.strip()}
frozen_path = out / "frozen.txt"   # episodes that froze Kit (closed_loop.sh writes them): skipped, not scored
if frozen_path.exists():
    done |= set(frozen_path.read_text().split())
cats =None if args.categories == "all" else set(args.categories.split(","))
specs = [json.loads(line) for line in Path(args.chunk).read_text().splitlines() if line.strip()]
specs = [s for s in specs if cats is None or s["category"] in cats]
specs.sort(key=lambda s: s["episode_id"])
if args.episodes:
    want = set(args.episodes.split(","))
    specs = [s for s in specs if s["episode_id"] in want]
if args.limit:
    specs = specs[:args.limit]
todo = [s for s in specs if s["episode_id"] not in done]
print(f"[closed-loop] {args.chunk}: {len(todo)} of {len(specs)} episodes to run", flush=True)
if not todo:
    sys.exit(0)


def post(path: str, data: bytes, ctype: str) -> dict:
    req = urllib.request.Request(args.url + path, data=data, headers={"Content-Type": ctype}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())


health = ({"mode": "ray", "model": None} if args.mode == "ray" else
          json.loads(urllib.request.urlopen(args.url + "/health", timeout=30).read()))
print(f"[closed-loop] policy: {health}", flush=True)

app = AppLauncher(args).app

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from driver import Driver, GaitSupervisor, wrap  # noqa: E402
from sim_episode import EpisodeSim  # noqa: E402
from taxonomy import CAMERA  # noqa: E402

STEP_M, TURN = 0.25, math.radians(15.0)
CTRL_DT = 0.1                                     # the real client's control loop: 10 Hz
TOL_P, TOL_YAW = 0.1, 0.1                         # its replan test
KP_T, KD_T, KP_Y, KD_Y = 3.0, 0.5, 3.0, 0.5       # realworld/go2_vln_client.py PID_controller(...)
MAX_V, MAX_W, MIN_V, MIN_W = 0.6, 1.0, 0.15, 0.3


def pd(pose, goal, vel):
    """realworld/pid_controller.py: error along the current heading + yaw error, PD, clamped."""
    x, y, yaw = pose
    e_p = (goal[0] - x) * math.cos(yaw) + (goal[1] - y) * math.sin(yaw)
    e_y = wrap(goal[2] - yaw)
    v = KP_T * max(-1.0, min(1.0, e_p)) - KD_T * vel[0]
    w = KP_Y * max(-1.0, min(1.0, e_y)) - KD_Y * vel[1]
    v, w = max(-MAX_V, min(MAX_V, v)), max(-MAX_W, min(MAX_W, w))
    if abs(e_p) >= TOL_P and abs(v) < MIN_V:
        v = math.copysign(MIN_V, e_p)
    if abs(e_y) >= TOL_YAW and abs(w) < MIN_W:
        w = math.copysign(MIN_W, e_y)
    return v, w, e_p, e_y


def apply_actions(goal, actions):
    gx, gy, gyaw = goal
    for a in actions:
        if a == 1:
            gx, gy = gx + STEP_M * math.cos(gyaw), gy + STEP_M * math.sin(gyaw)
        elif a == 2:
            gyaw = wrap(gyaw + TURN)
        elif a == 3:
            gyaw = wrap(gyaw - TURN)
    return [gx, gy, gyaw]


def metrics(spec, traj, end_reason, fell, decisions):
    px, py = traj[-1][1], traj[-1][2]
    gx, gy = spec["goal"]["xy"]
    tx, ty = spec["target"]["point"][:2]
    d_goal = math.hypot(px - gx, py - gy)
    stopped = end_reason == "stop"
    objs = [("target", tx, ty)] + [(p["role"], *p["xy"]) for p in spec["props"] if p["role"] != "target"]
    nearest = min(objs, key=lambda o: math.hypot(px - o[1], py - o[2]))
    path = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(traj, traj[1:]))
    expert = spec["goal"]["path_length_m"]
    m = {
        "end_reason": end_reason, "fell": fell, "stopped": stopped,
        "d_goal": round(d_goal, 3), "d_target": round(math.hypot(px - tx, py - ty), 3),
        "success": stopped and not fell and d_goal <= 1.0,
        "success_0.5": stopped and not fell and d_goal <= 0.5,
        "success_1.5": stopped and not fell and d_goal <= 1.5,
        "within_1m_at_end": not fell and d_goal <= 1.0,
        "oracle": min(math.hypot(s[1] - gx, s[2] - gy) for s in traj) <= 1.0,
        "right_object": nearest[0] == "target", "nearest_role": nearest[0],
        "path_m": round(path, 2), "expert_path_m": round(expert, 2),
        "n_calls": len(decisions), "n_actions": sum(len(d["actions"]) for d in decisions),
        "first_actions": decisions[0]["actions"] if decisions else None,
    }
    m["spl"] = round(m["success"] * expert / max(path, expert, 1e-6), 3)
    amb = spec.get("ambiguity") or {}
    if amb.get("candidates"):
        cx, cy = amb["candidates"][0]["point"][:2]
        m["d_other_candidate"] = round(math.hypot(px - cx, py - cy), 3)
        m["chose_target"] = m["d_target"] < m["d_other_candidate"]
    return m


ACT_NAMES = {0: "STOP", 1: "fwd", 2: "left", 3: "right", 4: "ASK?"}


def pointing_ray(sim, spec):
    """The person's eye -> index fingertip line at full extension (the simulator's skeleton, exact), to the floor
    (z = 0). None without a pointing gesture."""
    h = spec["human"]
    if h.get("gesture") != "point":
        return None
    kp = sim.human.keypoints(sim.human.blend(1.0))
    eye, tip = np.asarray(kp["eye"], float), np.asarray(kp[f"{h['arm'][0]}_index_tip"], float)
    d = (tip - eye) / np.linalg.norm(tip - eye)
    hit = eye + d * (-eye[2] / d[2]) if d[2] < -1e-3 and -eye[2] / d[2] <= 25.0 else None
    tx, ty = spec["target"]["point"][:2]
    ang = math.degrees(abs(wrap(math.atan2(d[1], d[0]) - math.atan2(ty - eye[1], tx - eye[0]))))
    return {"eye": eye.round(3).tolist(), "tip": tip.round(3).tolist(), "dir": d.round(4).tolist(),
            "floor_hit": None if hit is None else hit.round(3).tolist(),
            "hit_to_target_m": None if hit is None else round(math.hypot(hit[0] - tx, hit[1] - ty), 3),
            "angle_to_target_deg": round(ang, 2)}


def ask_objects(spec):
    """What a "This one?" can be about: the target and its look-alikes (ambiguity candidates); in scenes without
    look-alikes every other prop."""
    objs = [{"name": "TARGET", "xy": list(spec["target"]["point"][:2]), "target": True}]
    amb = spec.get("ambiguity") or {}
    if amb.get("candidates"):
        objs += [{"name": c["name"], "xy": list(c["point"][:2]), "target": False} for c in amb["candidates"]]
    else:
        objs += [{"name": p["name"], "xy": list(p["xy"]), "target": False} for p in spec["props"] if p["role"] != "target"]
    return objs


def simulated_person(spec, ray, px, py, yaw):
    """The robot asks about the object closest to its heading. Yes if that is the intended target. No: the robot
    turns (scripted) to the remaining object closest to the pointing direction (seen from the person's eye; without
    pointing, the intended target). That can be the wrong one when there are 3 objects."""
    objs = ask_objects(spec)
    off = lambda o: abs(wrap(math.atan2(o["xy"][1] - py, o["xy"][0] - px) - yaw))
    faced = min(objs, key=off)
    ev = {"pose": [round(px, 3), round(py, 3), round(yaw, 4)], "faced": faced["name"],
          "faced_off_deg": round(math.degrees(off(faced)), 1), "answer": "yes" if faced["target"] else "no",
          "n_objects": len(objs)}
    if not faced["target"]:
        rest = [o for o in objs if o is not faced]
        if ray is not None:
            e, d = ray["eye"], ray["dir"]
            turn_to = min(rest, key=lambda o: abs(wrap(math.atan2(o["xy"][1] - e[1], o["xy"][0] - e[0]) - math.atan2(d[1], d[0]))))
        else:
            turn_to = next(o for o in rest if o["target"])
        ev.update(turned_to=turn_to["name"], turned_to_target=turn_to["target"],
                  new_yaw=round(math.atan2(turn_to["xy"][1] - py, turn_to["xy"][0] - px), 4))
    return ev


def plan_ray(sim, spec, ray, px, py):
    """A* on the house's navigable grid (props and the person blocked) from the robot to the free cell nearest the
    ray's floor point. -> (waypoints, why)"""
    G = sim.G
    if ray is None:
        return None, "no pointing gesture"
    if ray["floor_hit"] is None:
        return None, "ray does not reach the floor"
    G.clear_blocks()
    for p in spec["props"]:
        G.block_disc(p["xy"], 0.45)
    G.block_disc(spec["human"]["xy"], 0.6)
    try:
        goal = G.snap_to_nav(ray["floor_hit"][:2], max_r=3.0)
        path = None if goal is None or not G.is_nav((px, py)) else G.astar((px, py), goal)
        if path is None:                                   # retry on the bare map
            G.clear_blocks()
            goal = G.snap_to_nav(ray["floor_hit"][:2], max_r=3.0)
            path = None if goal is None else G.astar((px, py), goal)
        if path is None:
            return None, "no path to the ray's floor point"
        return [[float(a), float(b)] for a, b in G.simplify(path)], None
    finally:
        G.clear_blocks()


def write_video(spec: dict, rec: list, m: dict, G, path: Path) -> None:
    """rec: (rgb, t, phase, last model chunk, (x, y, yaw)) per camera frame -> mp4: camera | top-down map, caption."""
    import imageio.v2 as imageio
    import preview
    base = preview.topdown(spec, {}, G)            # BGR, no path: drawn as it is driven
    pts = [spec["robot"]["start_xy"], spec["human"]["xy"], spec["target"]["point"][:2], spec["goal"]["xy"]]
    P = np.array(pts + spec["goal"]["waypoints"], float)
    lo, hi, ppm = P.min(0) - 1.5, P.max(0) + 1.5, 60     # preview.topdown's frame

    def uv(x, y):
        return int((x - lo[0]) * ppm), int((hi[1] - y) * ppm)
    H = rec[0][0].shape[0]
    s = min(H / base.shape[0], 1.2 * H / base.shape[1])
    tl = spec["timeline"]
    result = (f"{'SUCCESS' if m['success'] else 'FAIL'}: {m['end_reason']}, {m['d_goal']:.2f} m from the goal, "
              f"{m['n_calls']} model calls")
    path.parent.mkdir(parents=True, exist_ok=True)
    with imageio.get_writer(path, fps=CAMERA["hz"], codec="libx264", quality=8, macro_block_size=8) as w:
        drawn = []
        for k, (rgb, t, phase, acts, (x, y, yaw)) in enumerate(rec):
            drawn.append(uv(x, y))
            mp = base.copy()
            if len(drawn) > 1:
                cv2.polylines(mp, [np.array(drawn, np.int32)], False, (60, 190, 60), 2)
            tri = np.array([[0.35, 0], [-0.25, 0.18], [-0.25, -0.18]]) @ np.array(
                [[math.cos(yaw), math.sin(yaw)], [-math.sin(yaw), math.cos(yaw)]]) + np.array([x, y])
            cv2.fillPoly(mp, [np.array([uv(*p) for p in tri], np.int32)], (60, 190, 60))
            mp = cv2.cvtColor(cv2.resize(mp, (int(base.shape[1] * s), int(base.shape[0] * s))), cv2.COLOR_BGR2RGB)
            pad = np.zeros((H, mp.shape[1], 3), np.uint8)
            pad[: mp.shape[0]] = mp[:H]
            img = np.hstack([rgb, pad])
            band = np.full((80, img.shape[1], 3), 24, np.uint8)
            what = {"wait": f"person points + speaks; the model starts at t_go {tl['t_go']:.1f} s",
                    "decide": "model deciding", "drive": "driving the model's actions",
                    "stopped": "STOP", "asking": "robot asks: This one?", "ray": "ray + planner driving"}.get(phase, phase)
            lines = [f'"{spec["instruction"]}"   {spec["episode_id"]}',
                     f"t {t:5.1f} s   {what}" + (f"   last chunk: {' '.join(ACT_NAMES[a] for a in acts)}" if acts else ""),
                     result if k >= len(rec) - CAMERA["hz"] * 2 else
                     f"{args.label} driving the Go2 in Isaac Sim. Map: start (black), person (orange), "
                     "target (star), goal (x), scripted route (blue), driven (green)"]
            for i, s_ in enumerate(lines):
                col = (120, 230, 120) if (i == 2 and s_ is result and m["success"]) else (235, 235, 235)
                cv2.putText(band, s_, (8, 22 + 24 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1, cv2.LINE_AA)
            w.append_data(np.vstack([img, band]))


def run_episode(sim, spec, save_frames: bool) -> dict:
    env, robot = sim.env, sim.robot
    sim.spec = spec
    sim.answer_span = None                               # sim_episode.human_pose: when the person speaks an answer
    sim._spawn_props(spec["props"])
    sim._spawn_person_collider(spec["human"]["xy"])
    sim._person(spec)
    sim._lights(spec)
    sim.reset_robot(spec)
    for i in range(75):                                  # 1.5 s: the robot stands up, assets stream in
        sim.step((0.0, 0.0, 0.0))
        if i % 5 == 0:
            env.sim.render()
    sim.camera.update(0.0, force_recompute=True)
    tl, dt = spec["timeline"], env.step_dt
    cam_world, _ = sim.camera_pose()
    gait = GaitSupervisor([])
    fdir = out / "frames" / spec["episode_id"]
    t, next_cam, next_ctrl, next_traj = 0.0, 0.0, 0.0, 0.0
    frame, phase, goal, stop_pending, t_chunk, t_stop = None, "wait", None, False, 0.0, 0.0
    decisions, traj, cmd = [], [], np.zeros(3)
    end_reason, fell = None, False
    rec, last_chunk = [], []                             # --video
    ray = pointing_ray(sim, spec)
    asks, ask_pending, answer_next, t_ask = [], False, None, 0.0
    driver, ray_plan, ray_why = None, None, None
    while app.is_running():
        (px, py, _), yaw, _ = sim.pose2d()
        if t >= next_traj:
            next_traj += 0.1
            traj.append([round(t, 2), px, py, yaw])
        if phase == "wait" and t >= tl["t_go"] and frame is not None:
            if args.mode == "ray":
                ray_plan, ray_why = plan_ray(sim, spec, ray, px, py)
                if ray_plan is None:
                    end_reason = "no_ray_plan"
                    break
                driver = Driver(ray_plan, ray["floor_hit"][:2], t, spec["robot"]["lin_speed"], spec["robot"]["ang_speed"])
                phase = "ray"
            else:
                instr = spec["instruction"].strip()            # as to_streamvln.py writes it for training
                instr += "" if instr.endswith((".", "!", "?")) else "."
                post("/reset", json.dumps({"instruction": instr, "episode_id": spec["episode_id"]}).encode(),
                     "application/json")
                goal, phase = [px, py, yaw], "decide"
        if phase == "ray":
            c = driver(t, px, py, yaw)
            cmd = gait(np.array([c[0], 0.0, c[1]]), px, py, yaw, t)
            if driver.done:
                phase, t_stop, cmd = "stopped", t, np.zeros(3)
        if phase == "decide":
            if len(decisions) >= args.max_calls:
                end_reason = "max_calls"
                break
            ok, jpg = cv2.imencode(".jpg", cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
            q = "?answer=" + urllib.parse.quote(answer_next) if answer_next else ""
            r = post("/act" + q, jpg.tobytes(), "image/jpeg")
            if "error" in r:
                raise RuntimeError(f"policy server: {r['error']}")
            acts = [int(a) for a in r["actions"]]
            last_chunk = list(acts)
            decisions.append({"t": round(t, 2), "pose": [round(px, 3), round(py, 3), round(yaw, 4)], "actions": acts,
                              "text": (r.get("text") or "")[-120:], "generate_s": r.get("generate_s"),
                              "answer_in": answer_next, **{k: r[k] for k in ("p_ask", "p_first", "ask_blocked") if k in r}})
            answer_next = None
            if 4 in acts:                                # ask: drive the turns before it, then stop and ask
                ask_pending = args.ask and not asks
                acts = acts[:acts.index(4)]
            if save_frames:
                fdir.mkdir(parents=True, exist_ok=True)
                (fdir / f"{len(decisions) - 1:02d}.jpg").write_bytes(jpg.tobytes())
            if 0 in acts:
                stop_pending, acts = True, acts[:acts.index(0)]
            goal = apply_actions(goal, acts)
            phase, t_chunk = "drive", t
        if phase == "drive" and t >= next_ctrl:
            next_ctrl = t + CTRL_DT
            vel = (float(robot.data.root_lin_vel_b[0, 0]), float(robot.data.root_ang_vel_b[0, 2]))
            v, w, e_p, e_y = pd((px, py, yaw), goal, vel)
            if (abs(e_p) < TOL_P and abs(e_y) < TOL_YAW) or t - t_chunk > args.chunk_timeout:
                if stop_pending:
                    phase, t_stop, v, w = "stopped", t, 0.0, 0.0
                elif ask_pending:
                    ev = simulated_person(spec, ray, px, py, yaw)
                    ev["t"] = round(t, 2)
                    asks.append(ev)
                    sim.answer_span = (t + 0.4, t + 1.3)          # the person answers (mouth moves)
                    ask_pending, phase, t_ask, v, w = False, "asking", t, 0.0, 0.0
                else:
                    phase, v, w = "decide", 0.0, 0.0
            cmd = gait(np.array([v, 0.0, w]), px, py, yaw, t)
        elif phase in ("wait", "stopped", "asking"):
            cmd = np.zeros(3)
        if phase == "asking" and t - t_ask >= 1.5:       # question + answer; after a no, a scripted turn first
            answer_next = args.answer
            if asks[-1]["answer"] == "no":
                goal, phase, t_chunk = [goal[0], goal[1], asks[-1]["new_yaw"]], "drive", t
            else:
                phase = "decide"
        if phase == "stopped" and t - t_stop > 1.0:
            end_reason = "stop"
            break
        if t >= tl["t_go"] + args.max_s:
            end_reason = "timeout"
            break
        if sim.step(cmd):
            fell, end_reason = True, "fell"
            break
        t += dt
        if t >= next_cam:                                # the camera at 15 Hz, the person animated, as in SYN-v1
            next_cam += 1.0 / CAMERA["hz"]
            L, _, _ = sim.human_pose(t, cam_world)
            sim.human.write(L)
            env.sim.render()
            sim.camera.update(0.0, force_recompute=True)
            big = sim.camera.data.output["rgb"][0, ..., :3].cpu().numpy()
            frame = cv2.resize(big, (CAMERA["width"], CAMERA["height"]), interpolation=cv2.INTER_AREA)
            cam_world, _ = sim.camera_pose()
            if args.video:
                (vx, vy, _), vyaw, _ = sim.pose2d()
                ph = phase
                if asks and t - asks[-1]["t"] < 4.0:
                    a = asks[-1]
                    ph = (f"robot asks 'This one?' ({a['faced']}); person: {a['answer'].upper()}" +
                          (f"; scripted turn to {a['turned_to']}" if a["answer"] == "no" else ""))
                rec.append((frame.copy(), t, ph, last_chunk, (vx, vy, vyaw)))
    (px, py, _), yaw, _ = sim.pose2d()
    traj.append([round(t, 2), px, py, yaw])
    m = metrics(spec, traj, end_reason or "app_closed", fell, decisions)
    m.update(asked=bool(asks), ask_answer=asks[0]["answer"] if asks else None,
             corrected_after_no=bool(asks) and asks[0]["answer"] == "no",
             ray_why=ray_why, ray_hit_to_target_m=(ray or {}).get("hit_to_target_m"))
    detail = {"episode_id": spec["episode_id"], "instruction": spec["instruction"], "metrics": m,
              "goal_xy": spec["goal"]["xy"], "target_point": spec["target"]["point"],
              "start": [*spec["robot"]["start_xy"], spec["robot"]["start_yaw"]], "t_go": tl["t_go"],
              "decisions": decisions, "trajectory": [[round(v, 3) for v in s] for s in traj], "policy": health,
              "mode": args.mode, "asks": asks, "ray": ray, "ray_plan": ray_plan, "ray_why": ray_why}
    (out / "episodes" / f"{spec['episode_id']}.json").write_text(json.dumps(detail))
    if args.video and rec:
        rec += [rec[-1]] * int(CAMERA["hz"] * 2)          # hold the last frame 2 s under the result
        for th in WRITERS:                                # at most one video encoding behind the sim
            th.join()
        WRITERS.clear()

        def _write(spec=spec, rec=rec, m=m, path=out / "videos" / f"{spec['episode_id']}.mp4"):
            try:
                write_video(spec, rec, m, sim.G, path)
            except Exception:   # noqa: BLE001
                traceback.print_exc()
        th = threading.Thread(target=_write)
        th.start()
        WRITERS.append(th)
    return m


WRITERS: list = []                                       # --video: the encoder thread of the last episode


env_id = todo[0]["env"]
assert all(s["env"] == env_id for s in todo), "a chunk is one environment"
assert len({s["human"]["character"] for s in todo}) == 1, "one person per process (swapping crashes Kit)"
sim = EpisodeSim(env_id, app, device=args.device, gui_views=not args.headless, log=lambda m: print(m, flush=True))
t_all = time.time()
for k, spec in enumerate(todo):
    stops = [f for f in args.stop_file.split(",") if f and Path(f).exists()]
    if stops:
        print(f"[closed-loop] stop file {stops[0]}: stopping before {spec['episode_id']}", flush=True)
        break
    t0 = time.time()
    (out / "current.txt").write_text(spec["episode_id"] + "\n")   # for closed_loop.sh's stall watchdog
    try:
        m = run_episode(sim, spec, save_frames=k < args.frames)
        line = {"episode_id": spec["episode_id"], "chunk": Path(args.chunk).name, "category": spec["category"],
                **{key: spec.get(key) for key in ("condition", "target_class", "block", "in_view", "named", "near",
                                                  "horizon", "response", "instruction")},
                **m, "wall_s": round(time.time() - t0, 1)}
        with open(results_path, "a") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        print(f"[closed-loop] {k + 1}/{len(todo)} {spec['episode_id']} '{spec['instruction']}' -> "
              f"{'SUCCESS' if m['success'] else 'fail'} ({m['end_reason']}, {m['d_goal']:.2f} m from goal, "
              f"{m['n_calls']} calls, first {m['first_actions']}) {time.time() - t0:.0f} s", flush=True)
    except Exception:   # noqa: BLE001  (one bad episode must not stop the chunk; it is retried on the next run)
        traceback.print_exc()
for th in WRITERS:
    th.join()
print(f"[closed-loop] chunk done: {len(todo)} episodes in {(time.time() - t_all) / 60:.1f} min", flush=True)
os._exit(0)
