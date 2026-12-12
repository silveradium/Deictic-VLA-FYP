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
import time
import traceback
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
cats = None if args.categories == "all" else set(args.categories.split(","))
specs = [json.loads(line) for line in Path(args.chunk).read_text().splitlines() if line.strip()]
specs = [s for s in specs if cats is None or s["category"] in cats]
specs.sort(key=lambda s: s["episode_id"])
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


health = json.loads(urllib.request.urlopen(args.url + "/health", timeout=30).read())
print(f"[closed-loop] policy: {health}", flush=True)

app = AppLauncher(args).app

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from driver import GaitSupervisor, wrap  # noqa: E402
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


def run_episode(sim, spec, save_frames: bool) -> dict:
    env, robot = sim.env, sim.robot
    sim.spec = spec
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
    while app.is_running():
        (px, py, _), yaw, _ = sim.pose2d()
        if t >= next_traj:
            next_traj += 0.1
            traj.append([round(t, 2), px, py, yaw])
        if phase == "wait" and t >= tl["t_go"] and frame is not None:
            post("/reset", json.dumps({"instruction": spec["instruction"], "episode_id": spec["episode_id"]}).encode(),
                 "application/json")
            goal, phase = [px, py, yaw], "decide"
        if phase == "decide":
            if len(decisions) >= args.max_calls:
                end_reason = "max_calls"
                break
            ok, jpg = cv2.imencode(".jpg", cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
            r = post("/act", jpg.tobytes(), "image/jpeg")
            if "error" in r:
                raise RuntimeError(f"policy server: {r['error']}")
            acts = [int(a) for a in r["actions"]]
            decisions.append({"t": round(t, 2), "pose": [round(px, 3), round(py, 3), round(yaw, 4)], "actions": acts,
                              "text": (r.get("text") or "")[-120:], "generate_s": r.get("generate_s")})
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
                else:
                    phase, v, w = "decide", 0.0, 0.0
            cmd = gait(np.array([v, 0.0, w]), px, py, yaw, t)
        elif phase in ("wait", "stopped"):
            cmd = np.zeros(3)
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
    (px, py, _), yaw, _ = sim.pose2d()
    traj.append([round(t, 2), px, py, yaw])
    m = metrics(spec, traj, end_reason or "app_closed", fell, decisions)
    detail = {"episode_id": spec["episode_id"], "instruction": spec["instruction"], "metrics": m,
              "goal_xy": spec["goal"]["xy"], "target_point": spec["target"]["point"],
              "start": [*spec["robot"]["start_xy"], spec["robot"]["start_yaw"]], "t_go": tl["t_go"],
              "decisions": decisions, "trajectory": [[round(v, 3) for v in s] for s in traj], "policy": health}
    (out / "episodes" / f"{spec['episode_id']}.json").write_text(json.dumps(detail))
    return m


env_id = todo[0]["env"]
assert all(s["env"] == env_id for s in todo), "a chunk is one environment"
assert len({s["human"]["character"] for s in todo}) == 1, "one person per process (swapping crashes Kit)"
sim = EpisodeSim(env_id, app, device=args.device, gui_views=not args.headless, log=lambda m: print(m, flush=True))
t_all = time.time()
for k, spec in enumerate(todo):
    t0 = time.time()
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
print(f"[closed-loop] chunk done: {len(todo)} episodes in {(time.time() - t_all) / 60:.1f} min", flush=True)
os._exit(0)
