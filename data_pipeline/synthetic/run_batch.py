"""Run a chunk of episode specs (one environment) in one Isaac Sim process.

  ~/IsaacLab/isaaclab.sh -p data_pipeline/synthetic/run_batch.py --chunk <chunk.jsonl> [--headless] [--device cpu]

The chunk (written by generate.py) is one spec per line, each with "env", "ep_dir", "session", "video".
Episodes whose ep_dir already has episode.json are skipped (resumable). One status line per episode goes to
<chunk>.done.jsonl. If <out>/PAUSE exists (make synth-pause), it exits after the episode in progress.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / ".deps")]

from isaaclab.app import AppLauncher  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--chunk", required=True)
ap.add_argument("--realtime", action="store_true")
ap.add_argument("--keep_open", action="store_true")
AppLauncher.add_app_launcher_args(ap)
args = ap.parse_args()
args.enable_cameras = True
if not getattr(args, "rendering_mode", None):
    args.rendering_mode = "quality"
args.kit_args = ((args.kit_args or "") + " --/rtx-transient/resourcemanager/enableTextureStreaming=false"
                 " --/app/runLoops/main/rateLimitEnabled=false"
                 " --/log/channels/omni.physx.plugin=error").strip()   # lidar ray hits on meshes spam warnings
if args.device in (None, "cuda:0") and "--device" not in sys.argv:
    args.device = "cpu"

specs = [json.loads(line) for line in Path(args.chunk).read_text().splitlines() if line.strip()]
todo = [s for s in specs if not (Path(s["ep_dir"]) / "episode.json").exists()]
done_log = Path(args.chunk).with_suffix(".done.jsonl")
print(f"[batch] {args.chunk}: {len(todo)} of {len(specs)} episodes to run", flush=True)
if not todo:
    sys.exit(0)

app = AppLauncher(args).app

from sim_episode import EpisodeSim  # noqa: E402

env_id = todo[0]["env"]
assert all(s["env"] == env_id for s in todo), "a chunk is one environment"
todo.sort(key=lambda s: s["human"]["character"])        # fewer person swaps (each loads a new asset)
sim = EpisodeSim(env_id, app, device=args.device, gui_views=not args.headless,
                 log=lambda m: print(m, flush=True))
t_all = time.time()
pause_flag = Path(args.chunk).resolve().parent.parent / "PAUSE"      # <out>/plan/<chunk>.jsonl -> <out>/PAUSE
for k, spec in enumerate(todo):
    if pause_flag.exists():
        print(f"[batch] paused ({pause_flag}) before episode {k + 1}/{len(todo)}", flush=True)
        break
    ep = Path(spec["ep_dir"])
    t0 = time.time()
    try:
        res = sim.run(spec, ep, spec["session"], write_video=spec.get("video", False), realtime=args.realtime,
                      max_s=90.0)
        line = {"episode_id": spec["episode_id"], "ep_dir": str(ep), "success": res["success"], "fell": res["fell"],
                "timeout": res["timeout"], "dist_to_goal_m": round(res["dist_to_goal_m"], 3),
                "duration_s": round(res["duration_s"], 2), "wall_s": round(time.time() - t0, 1)}
    except Exception as e:   # noqa: BLE001  (one bad episode must not stop the chunk)
        traceback.print_exc()
        line = {"episode_id": spec["episode_id"], "ep_dir": str(ep), "error": repr(e)[:300]}
        (ep / "episode.json").unlink(missing_ok=True)
    with open(done_log, "a") as f:
        f.write(json.dumps(line) + "\n")
    print(f"[batch] {k + 1}/{len(todo)} {spec['episode_id']} {spec['category']} '{spec['instruction']}' -> "
          f"{'OK' if line.get('success') else 'FAIL'} {line.get('dist_to_goal_m', '')} m, {line.get('wall_s', '?')} s wall",
          flush=True)
print(f"[batch] chunk done: {len(todo)} episodes in {(time.time() - t_all) / 60:.1f} min", flush=True)
if args.keep_open and not args.headless:
    while app.is_running():
        sim.env.sim.render()
os._exit(0)
