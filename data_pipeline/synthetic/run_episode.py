"""One synthetic episode, usually with the GUI (to watch it): sampled from the taxonomy, or an exact spec.

  make synth-episode CATEGORY=core ENV=00770-NBg5UqG3di3@0 SEED=3        # GUI, real time, window stays open
  make synth-episode SPEC=data/synthetic/SYN-v1/train/core/ep_000012/spec.json
  ~/IsaacLab/isaaclab.sh -p data_pipeline/synthetic/run_episode.py --category ambiguity --headless --out <dir>

The GUI shows an over-the-shoulder view following the robot and a window with the robot's Orbbec camera.
Bulk generation: generate.py (plan / run / summary).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE / ".deps")]

import numpy as np  # noqa: E402

ap = argparse.ArgumentParser(description="Generate (and watch) one synthetic pointing episode.")
ap.add_argument("--spec", help="an episode spec (spec.json of an episode, or a line of a plan chunk)")
ap.add_argument("--env", default="00770-NBg5UqG3di3@0", help="environment (data/synthetic/_assets/scenes/<env>)")
ap.add_argument("--category", default="core", choices=["core", "long_horizon", "ambiguity", "no_pointing"])
ap.add_argument("--condition", default=None, help="floor|dustbin|chair|shoes|fan|broom|door|basket|...")
ap.add_argument("--block", default=None, choices=["A", "B", "C", "D"])
ap.add_argument("--near", default=None, choices=["near", "far"])
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default=str(REPO / "data" / "synthetic" / "SYN-gui"))
ap.add_argument("--realtime", action="store_true")
ap.add_argument("--keep_open", action="store_true")
from isaaclab.app import AppLauncher  # noqa: E402

AppLauncher.add_app_launcher_args(ap)
args = ap.parse_args()
args.enable_cameras = True
if not getattr(args, "rendering_mode", None):
    args.rendering_mode = "quality"
args.kit_args = ((args.kit_args or "") + " --/rtx-transient/resourcemanager/enableTextureStreaming=false"
                 " --/app/runLoops/main/rateLimitEnabled=false"
                 " --/log/channels/omni.physx.plugin=error").strip()   # lidar ray hits on meshes spam warnings
if "--device" not in sys.argv:
    args.device = "cpu"

if args.spec:
    spec = json.loads(Path(args.spec).read_text().splitlines()[0])
else:
    from taxonomy import Sampler
    spec = Sampler(args.env, np.random.default_rng(args.seed)).sample(
        args.category, cond=args.condition, block=args.block, near=None if args.near is None else args.near == "near")
    spec.update(split="gui", episode_id=f"GUI-{args.category}-{args.seed}")
out = Path(args.out)
n = 1 + max([int(p.name[3:]) for p in out.glob("ep_[0-9]*")] or [0])
ep_dir = out / f"ep_{n:06d}"
print(f"[synth] {ep_dir.name}: {spec['category']} {spec['condition']}{spec['block']} '{spec['instruction']}' -> "
      f"{spec['response']} in {spec['env']}", flush=True)

app = AppLauncher(args).app
from sim_episode import EpisodeSim  # noqa: E402

sim = EpisodeSim(spec["env"], app, device=args.device, gui_views=not args.headless, log=lambda m: print(m, flush=True))
res = sim.run(spec, ep_dir, out.name, write_video=True, realtime=args.realtime)
print(f"[synth] {'SUCCESS' if res['success'] else 'FAILED'} {ep_dir}: {res['dist_to_goal_m']:.2f} m from the goal, "
      f"{res['pointing_frames']} pointing frames, {res['duration_s']:.1f} s", flush=True)
print(f"[synth] EPISODE_DIR {ep_dir}", flush=True)
if args.keep_open and not args.headless:
    print("[synth] the window stays open (close it to exit)", flush=True)
    while app.is_running():
        sim.env.sim.render()
os._exit(0)
