"""Plan, run and summarise a synthetic dataset (the sim targets of the collection plan).

  python3 data_pipeline/synthetic/generate.py plan    [--out data/synthetic/SYN-v1] [--scale 1.0]
  python3 data_pipeline/synthetic/generate.py run     [--out ...] [--workers 2] [--min_free_gb 40]
  python3 data_pipeline/synthetic/generate.py summary [--out ...]

plan: samples every episode spec up front (taxonomy.py, parallel per environment), writes manifest.jsonl and
plan/<chunk>.jsonl (one environment per chunk, ~30 episodes). run: executes chunks with N parallel Isaac
processes (run_batch.py), resumable (finished episodes are skipped), stops when the disk runs low, writes
summary.json + README.md after every chunk. Pause: touch <out>/PAUSE (make synth-pause); every worker finishes
its episode in progress and exits, nothing is lost. Resume: run again (it removes PAUSE). Layout:

  <out>/README.md  summary.json  manifest.jsonl  plan/  logs/
  <out>/train/{core,long_horizon,ambiguity,no_pointing}/ep_NNNNNN/
  <out>/test/{core,long_horizon,ambiguity,ambiguity_pairs,no_pointing}/ep_NNNNNN/
Each split/category folder is a session the real pipeline reads (make export SESSION=... / deictic_export).
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import shutil
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
REPO = HERE.parents[1]

TRAIN = {"core": 3000, "long_horizon": 1000, "ambiguity": 1500, "no_pointing": 300}
TEST = {"ambiguity_pairs": 100, "core": 180, "long_horizon": 50, "ambiguity": 40, "no_pointing": 30}   # pairs x2
# SYN-v2 (plan --set v2): long tasks, a pointed or named first leg + 1-2 spoken legs (taxonomy.sample_multistep),
# and 150 more clear/ambiguous pairs for the ask-trigger evaluation (the test house had room for only 64). Those
# pairs are in training houses; the converter puts them in heldout_pairs/, never in train/.
SETS = {"v1": (TRAIN, TEST),
        "v2": ({"multistep": 800, "multistep_named": 200, "ambiguity_pairs": 150},
               {"multistep": 80, "multistep_named": 20}),
        # SYN-v3: recovery episodes (a detour off the route and back, taxonomy.sample_recovery) for the closed-loop
        # failures, plus the two thin spots of SYN-v1: doors (T6) and near "Come ..." episodes (both category core)
        "v3": ({"recovery": 1000, "core_door": 150, "core_near": 150}, {"recovery": 60})}
CHUNK = 30
STALL_S = 20 * 60          # a chunk whose log has not changed for this long is frozen: kill it, retry it later
VIDEO_EVERY = 20
ISAACLAB = Path(os.environ.get("ISAACLAB_DIR", Path.home() / "IsaacLab"))
CONDA_ENV = os.environ.get("SYNTH_ENV", "env_isaaclab")


def short(env):
    return env.replace("-GLAQ4DNUx5U", "").replace("-NBg5UqG3di3", "").replace("-CFVBbU9Rsyb", "").replace("-17DRP5sb8fy", "")


def _sample_env(job):
    """Worker: sample `n` specs of one category in one environment."""
    env, split, category, n, seed = job
    import numpy as np

    from taxonomy import Sampler
    S = Sampler(env, np.random.default_rng(seed))
    out, fails, streak = [], 0, 0
    t0 = time.time()
    while len(out) < n * (2 if category == "ambiguity_pairs" else 1) and streak < 8:
        try:
            if category == "ambiguity_pairs":
                a, b = S.sample("ambiguity", twin=True, tries=6000)
                pid = f"pair{seed}-{len(out) // 2:04d}"
                for s_, g in ((a, "ambiguous"), (b, "clear")):
                    s_.update(category="ambiguity_pairs", pair_id=pid, pair_member=g)
                out += [a, b]
            elif category.startswith("multistep"):
                out.append(S.sample_multistep(category, tries=6000))
            elif category == "recovery":
                out.append(S.sample_recovery(tries=6000))
            elif category == "core_door":
                out.append(S.sample("core", cond="door", tries=6000))
            elif category == "core_near":
                out.append(S.sample("core", near=True, tries=6000))
            else:
                out.append(S.sample(category, tries=6000))
            streak = 0
        except ValueError:            # e.g. core_door in a house without annotated doors: the others take its share
            break
        except RuntimeError:
            fails += 1
            streak += 1
    for s_ in out:
        s_["split"] = split
    print(f"[plan]   {env} {split}/{category}: {len(out)} specs, {fails} failures, {time.time() - t0:.0f} s", flush=True)
    return env, split, category, out[:n * (2 if category == "ambiguity_pairs" else 1)], fails


def plan(out: Path, scale: float, procs: int, which: str = "v1") -> None:
    TRAIN_Q, TEST_Q = SETS[which]
    import re
    m_ = re.fullmatch(r"SYN-v(\d+)", out.name)
    prefix = f"SYN{m_.group(1)}" if m_ else "SYN1"          # episode ids: SYN1-... for SYN-v1, SYN2-... for SYN-v2
    if (out / "manifest.jsonl").exists():
        raise SystemExit(f"{out} already has a plan (manifest.jsonl); use a new --out (episode folders follow the plan)")
    from scene_geom import TEST_ENVS, SceneGeom, environments
    envs = environments()
    train_envs = [e for e in envs if e not in TEST_ENVS]
    test_envs = [e for e in envs if e in TEST_ENVS]
    area = {e: SceneGeom(e).navigable_m2 for e in envs}
    jobs, seed = [], 1000
    for split, quotas, pool in (("train", TRAIN_Q, train_envs), ("test", TEST_Q, test_envs)):
        for cat, q in quotas.items():
            q = int(round(q * scale))
            p = 1.5 if cat == "long_horizon" else (1.0 if cat.startswith("multistep") else 0.5)   # long routes: big houses
            w = {e: area[e] ** p for e in pool}
            tot = sum(w.values())
            alloc = {e: int(math.floor(q * w[e] / tot)) for e in pool}
            for e in sorted(pool, key=lambda e: -w[e])[: q - sum(alloc.values())]:
                alloc[e] += 1
            for e, n in alloc.items():
                while n > 0:                      # jobs of <= 120 specs, so the pool shares the work
                    seed += 1
                    jobs.append((e, split, cat, min(n, 120), seed))
                    n -= 120
    print(f"[plan] {len(jobs)} sampling jobs over {len(envs)} environments ({len(test_envs)} held out for test)")
    with Pool(procs) as pool_:
        res = pool_.map(_sample_env, jobs)
    # deficits (an environment that could not produce its share) go to the others of the same split
    got = collections.defaultdict(list)
    deficit = collections.Counter()
    for (e, split, cat, n, sd), (_, _, _, specs, fails) in zip(jobs, res):
        got[(split, cat)] += specs
        want = n * (2 if cat == "ambiguity_pairs" else 1)
        if len(specs) < want:
            deficit[(split, cat)] += want - len(specs)
            print(f"[plan] {e} {split}/{cat}: {len(specs)} of {want} ({fails} failures)")
    for (split, cat), d in deficit.items():
        donors = [e for e in (train_envs if split == "train" else test_envs)
                  if any(s["env"] == e for s in got[(split, cat)])]
        if not donors:
            continue
        extra = [(donors[i % len(donors)], split, cat, max(1, d // len(donors) + 1), 5000 + i) for i in range(len(donors))]
        with Pool(procs) as pool_:
            for _, _, _, specs, _ in pool_.map(_sample_env, extra):
                got[(split, cat)] += specs
        got[(split, cat)] = got[(split, cat)][: sum(n * (2 if c == "ambiguity_pairs" else 1)
                                                    for (e, s, c, n, _) in jobs if s == split and c == cat)]
    # episode names, dirs, chunks
    (out / "plan").mkdir(parents=True, exist_ok=True)
    (out / "logs").mkdir(exist_ok=True)
    manifest, groups = [], collections.defaultdict(list)
    for (split, cat), specs in sorted(got.items()):
        specs.sort(key=lambda s: (s["env"], s.get("pair_id", "")))
        for i, s_ in enumerate(specs, start=1):
            s_["episode_id"] = (f"{prefix}-{split}-{cat}-{short(s_['env'])}-{s_['condition']}{s_['block']}-"
                                f"{'near' if s_['near'] else 'far'}-{i:05d}")
            s_["session"] = f"{split}_{cat}"
            s_["ep_dir"] = str(out / split / cat / f"ep_{i:06d}")
            s_["video"] = i % VIDEO_EVERY == 1
            manifest.append({k: s_.get(k) for k in ("episode_id", "split", "category", "env", "condition", "target_class",
                                                    "block", "in_view", "named", "near", "horizon", "response",
                                                    "instruction", "pair_id", "pair_member", "ep_dir")})
            # one chunk = one environment x one person (Kit crashes when a skinned person is removed from a live
            # stage, so a process never swaps people); categories mixed inside
            groups[(split, s_["env"], s_["human"]["character"])].append(s_)
    import random
    rnd = random.Random(7)
    chunks = []
    for (split, env, char), lst in sorted(groups.items()):
        rnd.shuffle(lst)
        for k in range(0, len(lst), CHUNK):
            cid = f"{split}-{short(env)}-{char[:8]}-{k // CHUNK:02d}"
            (out / "plan" / f"{cid}.jsonl").write_text("".join(json.dumps(s_) + "\n" for s_ in lst[k:k + CHUNK]))
            chunks.append((split, cid))
    # run order: test first, then shuffled, so a partial run is still balanced over places, people, categories
    order = [c for sp, c in chunks if sp == "test"] + rnd.sample([c for sp, c in chunks if sp == "train"],
                                                                 len([c for sp, c in chunks if sp == "train"]))
    (out / "plan" / "order.txt").write_text("\n".join(order) + "\n")
    (out / "manifest.jsonl").write_text("".join(json.dumps(m) + "\n" for m in manifest))
    c = collections.Counter((m["split"], m["category"]) for m in manifest)
    print(f"[plan] {len(manifest)} episodes in {len(order)} chunks: {dict(c)}")


def chunk_left(p: Path) -> int:
    return sum(1 for line in p.read_text().splitlines() if line.strip()
               and not (Path(json.loads(line)["ep_dir"]) / "episode.json").exists())


def run(out: Path, workers: int, min_free_gb: float) -> None:
    order = (out / "plan" / "order.txt").read_text().split()
    pending = [c for c in order if chunk_left(out / "plan" / f"{c}.jsonl")]
    pause = out / "PAUSE"
    if pause.exists():
        pause.unlink()
        print("[run] resuming after a pause", flush=True)
    tries = collections.Counter()
    running: dict = {}
    print(f"[run] {len(pending)} chunks with work left, {workers} workers", flush=True)
    while pending or running:
        for cid, (proc, t0) in list(running.items()):
            log = out / "logs" / f"{cid}.log"
            quiet = time.time() - max(t0, log.stat().st_mtime if log.exists() else t0)
            if proc.poll() is not None or time.time() - t0 > 3 * 3600 or quiet > STALL_S:
                if proc.poll() is None:
                    if quiet > STALL_S:       # Kit froze (seen once on SYN-v2: no output for 3 h); retried later
                        print(f"[run] {cid}: no log output for {quiet / 60:.0f} min, killing it", flush=True)
                    os.killpg(proc.pid, 9)
                left = chunk_left(out / "plan" / f"{cid}.jsonl")
                print(f"[run] {cid} exit {proc.returncode} after {(time.time() - t0) / 60:.0f} min, {left} left", flush=True)
                del running[cid]
                if left and tries[cid] < 3 and not pause.exists():
                    pending.append(cid)
                summary(out, quiet=True)
        if pause.exists():
            if not running:
                summary(out)
                print(f"[run] paused: every worker finished its episode. Resume: run again (make synth-run)", flush=True)
                return
            time.sleep(5)
            continue
        free = shutil.disk_usage(out).free / 1e9
        if free < min_free_gb:
            if not running:
                print(f"[run] stopping: {free:.0f} GB free < {min_free_gb} GB", flush=True)
                break
        elif pending and len(running) < workers:
            cid = pending.pop(0)
            tries[cid] += 1
            log = out / "logs" / f"{cid}.log"
            cmd = (f"source $(conda info --base)/etc/profile.d/conda.sh && conda activate {CONDA_ENV} && "
                   f"{ISAACLAB}/isaaclab.sh -p {HERE}/run_batch.py --chunk {out}/plan/{cid}.jsonl --headless --device cpu")
            proc = subprocess.Popen(["bash", "-lc", cmd], stdout=open(log, "a"), stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, cwd=REPO, start_new_session=True)
            running[cid] = (proc, time.time())
            print(f"[run] start {cid} (try {tries[cid]}), {free:.0f} GB free, {len(pending)} chunks queued", flush=True)
            time.sleep(20)          # stagger Kit start-ups
            continue
        time.sleep(15)
    summary(out)
    print("[run] finished", flush=True)


def summary(out: Path, quiet: bool = False) -> None:
    manifest = [json.loads(line) for line in (out / "manifest.jsonl").read_text().splitlines() if line.strip()]
    done, ok = [], 0
    for m in manifest:
        p = Path(m["ep_dir"]) / "episode.json"
        if p.exists():
            e = json.loads(p.read_text())
            m = dict(m, success=e["synthetic"]["success"], frames=e["frames"], duration_s=e["duration_s"])
            done.append(m)
            ok += m["success"]
    C = collections.Counter
    s = {"planned": len(manifest), "done": len(done), "success": ok,
         "by_split_category": {f"{a}/{b}": f"{C((m['split'], m['category']) for m in done)[(a, b)]}/{n}"
                               for (a, b), n in C((m['split'], m['category']) for m in manifest).items()},
         "condition": dict(C(m["condition"] for m in done)), "block": dict(C(m["block"] for m in done)),
         "near": dict(C("near" if m["near"] else "far" for m in done)), "horizon": dict(C(m["horizon"] for m in done)),
         "response": dict(C(m["response"] for m in done)), "env": dict(C(m["env"] for m in done)),
         "instruction": dict(C(m["instruction"] for m in done).most_common(40)),
         "hours_of_video": round(sum(m["duration_s"] for m in done) / 3600, 2),
         "updated": time.strftime("%Y-%m-%d %H:%M")}
    (out / "summary.json").write_text(json.dumps(s, indent=1) + "\n")
    (out / "README.md").write_text(readme(out, s))
    if not quiet:
        print(json.dumps(s, indent=1))


def readme(out: Path, s: dict) -> str:
    rows = "\n".join(f"| {k} | {v} |" for k, v in sorted(s["by_split_category"].items()))
    def tab(d):
        return ", ".join(f"{k}: {v}" for k, v in sorted(d.items(), key=lambda kv: str(kv[0])))
    return f"""# Synthetic pointing episodes ({out.name})

Generated in Isaac Sim 5.1 by `data_pipeline/synthetic` (see its README). Updated {s['updated']}:
**{s['done']} of {s['planned']} episodes done, {s['success']} successful**, {s['hours_of_video']} h of camera video.

Each episode is a person (NVIDIA digital human) in a scanned house (HM3D / MP3D) who points and says the
instruction, then the Go2 (PhysX legs, RL walking policy) drives to the target, recorded like `make collect`.

## Layout
```
train/<category>/ep_NNNNNN/   test/<category>/ep_NNNNNN/      each <split>/<category> folder = one session
  ep_NNNNNN_0.mcap + metadata.yaml   rosbag2: Orbbec JPEG 15 Hz + camera_info, depth 320x240 5 Hz, /odom /tf /imu
                                     /go2_states /joint_states 50 Hz, /scan 10 Hz, /cmd_vel_out, /stt/transcript,
                                     /voice/say (ask episodes), /episode/event (start, point_start, point_held,
                                     speech_start, speech_end, go, point_end, ask, end)
  episode.json                       like the real recorder's + t_go + taxonomy + synthetic block
  gt.json.gz                         spec, gesture, result, 50 Hz trajectory, per frame: robot/camera pose, person
                                     keypoints 3D + image, target and props in the image
  spec.json  contact.jpg  topdown.png  [preview.mp4 every {VIDEO_EVERY}th episode]
manifest.jsonl    every planned episode with its taxonomy fields      summary.json   the counts below
```
`episode_id` reads like the real IDs: SYN1-<split>-<category>-<env>-<T><block>-<near|far>-<n>.

## Counts (done / planned)
| split/category | episodes |
|---|---|
{rows}

- condition: {tab(s['condition'])}
- block (A IV gesture, B IV gesture+name, C OV gesture, D OV gesture+name): {tab(s['block'])}
- distance: {tab(s['near'])}; horizon (path < 2 m / 2-4.5 m / >= 4.5 m): {tab(s['horizon'])}
- response: {tab(s['response'])}
- environments: {tab(s['env'])}

## Instructions used
{chr(10).join(f'- "{k}": {v}' for k, v in s['instruction'].items())}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "run", "summary"])
    ap.add_argument("--out", default=str(REPO / "data" / "synthetic" / "SYN-v1"))
    ap.add_argument("--scale", type=float, default=1.0, help="multiply every quota (0.01 = a tiny test plan)")
    ap.add_argument("--set", default="v1", choices=list(SETS), help="plan: which quotas (v1 = SYN-v1, v2 = SYN-v2)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--procs", type=int, default=12)
    ap.add_argument("--min_free_gb", type=float, default=40.0)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    {"plan": lambda: plan(out, a.scale, a.procs, a.set), "run": lambda: run(out, a.workers, a.min_free_gb),
     "summary": lambda: summary(out)}[a.cmd]()


if __name__ == "__main__":
    main()
