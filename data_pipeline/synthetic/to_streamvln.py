"""Synthetic episodes (SYN-v1 ...) -> StreamVLN trajectory data, for fine-tuning and open-loop evaluation.

  python3 data_pipeline/synthetic/to_streamvln.py data/synthetic/SYN-v1 data/streamvln/SYN-v1 [--workers 16] [--limit 20]

StreamVLN trains on Habitat trajectories: one RGB frame per discrete step and the action taken after it
(1 = MOVE FORWARD 25 cm, 2 = TURN LEFT 15 deg, 3 = TURN RIGHT 15 deg), STOP appended after the last frame
(streamvln/streamvln_trajectory_generation.py writes them; streamvln/dataset/vln_action_dataset.py reads them).
Each episode here becomes one such trajectory:

  frame 0      the Orbbec frame at t_go: the robot has not moved yet, the person is holding the point and has
               just finished the command. StreamVLN's first model call sees this frame, and it stays in the
               context (or the history memory) for the whole episode.
  actions      the driven path after t_go, rounded to 25 cm / 15 deg units exactly like the real-robot export
               (odom_to_units in data_pipeline/real/odom_actions.py on branch data/deictic-finetune: a unit is
               emitted once the pose is half a unit past the reference, which then moves a whole unit).
               Then adjacent LEFT/RIGHT pairs are cancelled (gait wobble at the rounding boundary).
  frame k      the first recorded frame after unit k was completed (a few units completed between two frames
               share it: hard links, so no extra disk).

Output, StreamVLN's own layout (every <split>/<category> folder is one --video_folder entry):

  <out>/train/<category>/annotations.json            [{id, video, instructions, actions, meta}, ...]
  <out>/train/<category>/images/<episode_id>/rgb/001.jpg ...
  <out>/test/<category>/...                           unseen house, every episode (ask ones included, meta says so)
  <out>/heldout_ask/ambiguity/...                     train-split ask episodes: kept OUT of training on purpose
                                                      (uncertainty / ask-trigger evaluation, or an ask-trained variant)
  <out>/excluded.jsonl                                train episodes left out and why (robot missed the goal, ...)
  <out>/stats.json, <out>/README.md

Resumable: every converted episode leaves images/<episode_id>/entry.json; a rerun reuses it (--redo: convert again).
Pure Python + the mcap readers in data_pipeline/synthetic/.deps (no Isaac, no ROS).
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FORWARD, LEFT, RIGHT, STOP = 1, 2, 3, 0      # StreamVLN / Habitat action ids
FORWARD_UNIT_M, TURN_UNIT_DEG = 0.25, 15.0
MAX_ACTIONS = 498                            # StreamVLN's trajectory generation drops longer episodes
CAMERA_TOPIC = "/orbbec/color/image_raw/compressed"


def wrap_deg(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def odom_to_units(poses, forward_unit=FORWARD_UNIT_M, turn_unit=TURN_UNIT_DEG):
    """poses [(t, x, y, yaw_deg), ...] -> ([(action_id, t_completed), ...], max_lateral_m, backward_m).
    Same rounding as the real-robot export (odom_to_units on data/deictic-finetune), so sim and real
    episodes get identical labels for identical motion."""
    _, rx, ry, ryaw = poses[0]
    units, max_lat, backward = [], 0.0, 0.0
    for t, x, y, yaw in poses:
        dyaw = wrap_deg(yaw - ryaw)
        while dyaw >= turn_unit / 2 or dyaw < -turn_unit / 2:
            step = math.copysign(turn_unit, dyaw)
            units.append((LEFT if step > 0 else RIGHT, t))
            ryaw = wrap_deg(ryaw + step)
            dyaw -= step
        c, s = math.cos(math.radians(ryaw)), math.sin(math.radians(ryaw))
        fwd = (x - rx) * c + (y - ry) * s
        max_lat = max(max_lat, abs(-(x - rx) * s + (y - ry) * c))
        while fwd >= forward_unit / 2:
            units.append((FORWARD, t))
            rx, ry = rx + forward_unit * c, ry + forward_unit * s
            fwd -= forward_unit
        if fwd <= -forward_unit:
            backward += -fwd
            rx, ry = x, y
    return units, max_lat, backward


def cancel_opposite_turns(units):
    """Drop LEFT,RIGHT / RIGHT,LEFT pairs with nothing in between. The trot wobbles the heading by a few
    degrees, so a heading sitting near the half-unit boundary emits a turn and its undo (about 0.7 pairs per
    episode on SYN-v1, mostly while stopping). Removing them leaves the end pose unchanged and stops the
    model learning to dither."""
    out = []
    for a, t in units:
        if a in (LEFT, RIGHT) and out and out[-1][0] in (LEFT, RIGHT) and out[-1][0] != a:
            out.pop()
        else:
            out.append((a, t))
    return out


def relabel_detour(units, poses, rec, radius: float = 0.35):
    """SYN-v3 recovery episodes: the robot was sent off the route on purpose (p -> q, taxonomy.add_detour). Every
    step that starts between reaching p and reaching q is relabelled with the expert's move from the state it
    starts in: turn toward the rejoin point R until the heading is within half a turn unit, else forward. The
    frames stay as driven (the off-course views), only the labels change - DAgger-style, as StreamVLN's own
    correction data. Returns (units, n_changed, (t_p, t_q))."""
    P, Q, R = (np.asarray(rec[k], float)[:2] for k in ("p", "q", "rejoin"))
    T = np.array([r[0] for r in poses])
    XY = np.array([(r[1], r[2]) for r in poses])

    def first_near(pt, after):
        d = np.linalg.norm(XY - pt, axis=1)
        ok = np.nonzero((T >= after) & (d <= radius))[0]
        if len(ok):
            return float(T[ok[0]])
        later = np.nonzero(T >= after)[0]
        return float(T[later[np.argmin(d[later])]])

    t_p = float(T[0]) if rec.get("at_start") else first_near(P, T[0])
    t_q = first_near(Q, t_p)
    starts = [float(T[0])] + [t for _, t in units[:-1]]
    out, n = [], 0
    for (a, t_end), t0 in zip(units, starts):
        if t_p <= t0 < t_q:
            k = min(int(np.searchsorted(T, t0)), len(T) - 1)
            _, x, y, yaw = poses[k]
            err = wrap_deg(math.degrees(math.atan2(R[1] - y, R[0] - x)) - yaw)
            e = LEFT if err >= TURN_UNIT_DEG / 2 else RIGHT if err < -TURN_UNIT_DEG / 2 else FORWARD
            n += e != a
            out.append((e, t_end))
        else:
            out.append((a, t_end))
    return out, n, (t_p, t_q)


def replay(start, units):
    """Where a Habitat agent doing these discrete actions from the start pose ends up: (x, y, yaw_deg)."""
    x, y, yaw = start
    for a, _ in units:
        if a == FORWARD:
            x += FORWARD_UNIT_M * math.cos(math.radians(yaw))
            y += FORWARD_UNIT_M * math.sin(math.radians(yaw))
        else:
            yaw = wrap_deg(yaw + (TURN_UNIT_DEG if a == LEFT else -TURN_UNIT_DEG))
    return x, y, yaw


def read_jpegs(mcap_path: Path) -> dict:
    from mcap_ros2.reader import read_ros2_messages
    out = {}
    for m in read_ros2_messages(str(mcap_path), topics=[CAMERA_TOPIC]):
        st = m.ros_msg.header.stamp
        out[st.sec * 1_000_000_000 + st.nanosec] = bytes(m.ros_msg.data)
    return out


def subset_of(split: str, category: str, response: str) -> str:
    if split == "train" and category == "ambiguity_pairs":     # SYN-v2: evaluation pairs in training houses
        return "heldout_pairs/" + category
    if split == "train" and response == "ask":
        return "heldout_ask/" + category
    return f"{split}/{category}"


def convert(job) -> dict:
    """One episode -> its rgb/ folder + annotation entry. Returns {"entry": ...} or {"excluded": reason}."""
    ep_dir, out_root, ep_id_num, pair_id, pair_member, redo = job
    ep_dir, out_root = Path(ep_dir), Path(out_root)
    try:
        ep = json.loads((ep_dir / "episode.json").read_text())
        tax, syn = ep["taxonomy"], ep["synthetic"]
        split, category = tax["split"], tax["category"]
        subset = subset_of(split, category, tax["response"])
        vid = ep["episode_id"]
        img_dir = out_root / subset / "images" / vid
        done = img_dir / "entry.json"
        if done.exists() and not redo:
            return {"subset": subset, "entry": json.loads(done.read_text())}

        if split == "train" and not syn.get("success", False):
            return {"subset": subset, "excluded": "robot did not reach the goal", "episode_id": vid}

        gt = json.load(gzip.open(ep_dir / "gt.json.gz", "rt"))
        t_go = ep["t_go"] - ep["t_start"]
        traj = gt["trajectory_50hz"]                       # [t, x, y, z, yaw_rad, vx, wz, driver]
        poses = [(r[0], r[1], r[2], math.degrees(r[4])) for r in traj if r[0] >= t_go]
        if not poses:
            return {"subset": subset, "excluded": "no poses after t_go", "episode_id": vid}
        units, max_lat, backward = odom_to_units(poses)
        n_raw = len(units)
        units = cancel_opposite_turns(units)

        frames = gt["frames"]
        jpegs = read_jpegs(next(ep_dir.glob("*.mcap")))
        ft = [f["t"] for f in frames]
        missing = [f["i"] for f in frames if f["stamp_ns"] not in jpegs]
        if missing:
            return {"subset": subset, "excluded": f"{len(missing)} frames missing from the bag", "episode_id": vid}

        # frame 0: last frame at or before t_go; frame k: first frame at or after unit k completed
        f0 = max(i for i, t in enumerate(ft) if t <= t_go + 1e-6)
        idx = [f0]
        j = f0
        for _, tu in units:
            while j < len(ft) - 1 and ft[j] < tu - 1e-6:
                j += 1
            idx.append(j)
        if len(units) + 1 > MAX_ACTIONS:
            return {"subset": subset, "excluded": f"{len(units)} actions (> {MAX_ACTIONS})", "episode_id": vid}

        rgb = img_dir / "rgb"
        rgb.mkdir(parents=True, exist_ok=True)
        width = max(3, len(str(len(idx))))
        written = {}
        for k, fi in enumerate(idx):
            dst = rgb / f"{k + 1:0{width}d}.jpg"
            if dst.exists():
                dst.unlink()
            if fi in written:
                os.link(written[fi], dst)
            else:
                dst.write_bytes(jpegs[frames[fi]["stamp_ns"]])
                written[fi] = dst

        start = poses[0]
        ex, ey, eyaw = replay((start[1], start[2], start[3]), units)    # as driven (before any relabelling)
        rec_meta = None
        spec_f = ep_dir / "spec.json"
        rec = json.loads(spec_f.read_text()).get("recovery") if category == "recovery" and spec_f.exists() else None
        if rec:
            units, n_changed, (t_p, t_q) = relabel_detour(units, poses, rec)
            rec_meta = dict(rec, n_relabelled=n_changed, detour_t_s=[round(t_p, 2), round(t_q, 2)],
                            n_steps_in_detour=sum(t_p <= t0 < t_q for t0 in [poses[0][0]] + [t for _, t in units[:-1]]))
        res = gt["result"]
        end_err = math.hypot(ex - poses[-1][1], ey - poses[-1][2])
        yaw_err = abs(wrap_deg(eyaw - poses[-1][3]))

        fr0 = frames[f0]
        kp = fr0.get("human_keypoints_image", {})
        arm = gt.get("gesture", {}).get("arm", "right")[0]          # "r" / "l"
        f0_view = {                                                  # what frame 0 shows (ray-tested, own body occludes)
            "arm_raised": round(fr0.get("gesture", {}).get("arm_blend", 0.0), 2),
            "pointing_hand": bool(kp.get(f"{arm}_index_tip", {}).get("visible", False)),
            "pointing_elbow": bool(kp.get(f"{arm}_elbow", {}).get("visible", False)),
            "head": bool(kp.get("head", {}).get("visible", False)),
            "target": bool((fr0.get("target_image") or {}).get("visible", False)),
        }

        instr = ep["instruction"].strip()
        if not instr.endswith((".", "!", "?")):
            instr += "."
        entry = {
            "id": ep_id_num,
            "video": f"images/{vid}",
            "instructions": [instr],
            "actions": [-1] + [a for a, _ in units],
            "meta": {
                "episode_id": vid, "source": str(ep_dir), "split": split, "category": category,
                "condition": tax["condition"], "target_class": tax.get("target_class"), "block": tax["block"],
                "in_view": tax["in_view"], "named": tax["named"], "near": tax["near"], "response": tax["response"],
                "horizon": tax["horizon"], "n_legs": tax.get("n_legs"), "env": syn["env"], "character": syn["character"],
                "question": syn.get("question"), "success": syn.get("success"),
                "pair_id": pair_id, "pair_member": pair_member,
                "dist_to_goal_m": round(res.get("dist_to_goal_m", float("nan")), 3),
                "n_forward": sum(a == FORWARD for a, _ in units), "n_turn": sum(a != FORWARD for a, _ in units),
                "n_cancelled_turns": n_raw - len(units),
                "frame0_t_s": round(ft[f0], 3), "t_go_s": round(t_go, 3), "frame0_visible": f0_view,
                "max_lateral_m": round(max_lat, 3), "backward_m": round(backward, 3),
                "discrete_end_err_m": round(end_err, 3), "discrete_end_yaw_err_deg": round(yaw_err, 1),
                "recovery": rec_meta,
            },
        }
        done.write_text(json.dumps(entry))
        return {"subset": subset, "entry": entry}
    except Exception as e:  # one bad episode must not stop a 6,000-episode conversion
        return {"subset": "?", "excluded": f"error: {type(e).__name__}: {e}", "episode_id": str(ep_dir)}


README = """# {name}: StreamVLN trajectories from {src}

Made by `data_pipeline/synthetic/to_streamvln.py` on {date}. Same layout as StreamVLN's own
`data/trajectory_data/<dataset>/`: each folder below is one `--video_folder` entry (comma-separated).

| folder | episodes | use |
|---|---|---|
{rows}

- One frame per 25 cm / 15 degree step; `actions` = `[-1, a1, ..., an]`, StreamVLN appends STOP itself
  (1 forward, 2 left, 3 right). Frame 0 = the person holding the point, the moment the robot starts.
- `meta` in each annotation entry carries the taxonomy (condition T0-T6/TX, block A-D, near/far, response,
  horizon, env, character) and conversion checks (`discrete_end_err_m`: where the discrete actions end vs
  where the robot really stopped). StreamVLN ignores it.
- `heldout_ask/` = train-split episodes where the right response is to ask (look-alike objects within 10 deg
  of the pointing line). Kept out of training on purpose; use them to evaluate an ask trigger.
- `test/` = unseen house (mp3d-17DRP5sb8fy), all categories; `test/ambiguity*` include ask episodes
  (`meta.response`).
- Excluded from train: {n_excl} episodes, listed in `excluded.jsonl`.
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src", help="synthetic dataset root, e.g. data/synthetic/SYN-v1")
    ap.add_argument("out", help="output root, e.g. data/streamvln/SYN-v1")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--limit", type=int, default=0, help="per split/category, for quick tests")
    ap.add_argument("--redo", action="store_true", help="convert again even if entry.json exists")
    args = ap.parse_args()
    sys.path.insert(0, str(HERE / ".deps"))

    src, out = Path(args.src), Path(args.out)
    manifest = [json.loads(l) for l in (src / "manifest.jsonl").open()]
    jobs, per = [], Counter()
    for n, m in enumerate(manifest):
        # works wherever the dataset was moved; the folder can differ from the category (SYN-v3 core_door/, core_near/)
        ep_dir = src / m["split"] / Path(m["ep_dir"]).parent.name / Path(m["ep_dir"]).name
        key = (m["split"], m["category"])
        if args.limit and per[key] >= args.limit:
            continue
        if not (ep_dir / "episode.json").exists():
            continue
        per[key] += 1
        jobs.append((str(ep_dir), str(out), n, m.get("pair_id"), m.get("pair_member"), args.redo))
    print(f"{len(jobs)} episodes -> {out} ({args.workers} workers)", flush=True)

    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    entries, excluded = defaultdict(list), []
    with Pool(args.workers) as pool:
        for i, r in enumerate(pool.imap_unordered(convert, jobs, chunksize=4), 1):
            if "entry" in r:
                entries[r["subset"]].append(r["entry"])
            else:
                excluded.append(r)
            if i % 250 == 0 or i == len(jobs):
                rate = i / max(time.time() - t0, 1e-6)
                print(f"  {i}/{len(jobs)}  {rate:.1f} ep/s  eta {(len(jobs) - i) / rate / 60:.1f} min", flush=True)

    stats = {"source": str(src), "episodes": sum(len(v) for v in entries.values()), "excluded": len(excluded),
             "subsets": {}}
    for subset, es in sorted(entries.items()):
        es.sort(key=lambda e: e["id"])
        (out / subset / "annotations.json").write_text(json.dumps(es))
        n_act = [len(e["actions"]) - 1 for e in es]
        errs = sorted(e["meta"]["discrete_end_err_m"] for e in es)
        stats["subsets"][subset] = {
            "episodes": len(es),
            "steps_mean": round(sum(n_act) / len(n_act), 1), "steps_max": max(n_act),
            "under_4_steps": sum(n < 3 for n in n_act),      # StreamVLN's loader skips these
            "discrete_end_err_m_p50": errs[len(errs) // 2], "discrete_end_err_m_p95": errs[int(len(errs) * 0.95)],
            "frame0_arm_raised": round(sum(e["meta"]["frame0_visible"]["arm_raised"] > 0.9 for e in es) / len(es), 3),
            "frame0_pointing_hand_visible": round(sum(e["meta"]["frame0_visible"]["pointing_hand"] for e in es) / len(es), 3),
            "frame0_target_visible": round(sum(e["meta"]["frame0_visible"]["target"] for e in es) / len(es), 3),
            "response": dict(Counter(e["meta"]["response"] for e in es)),
            "condition": dict(sorted(Counter(e["meta"]["condition"] for e in es).items())),
        }
    with (out / "excluded.jsonl").open("w") as f:
        for r in excluded:
            f.write(json.dumps(r) + "\n")
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    use = {"train": "fine-tuning", "test": "open-loop evaluation (unseen house)",
           "heldout_ask": "NOT for training: ask-trigger evaluation",
           "heldout_pairs": "NOT for training: ambiguity-pair evaluation (training houses)"}
    rows = "\n".join(f"| `{s}/` | {v['episodes']} | {use[s.split('/')[0]]} |" for s, v in stats["subsets"].items())
    (out / "README.md").write_text(README.format(name=out.name, src=src, date=time.strftime("%Y-%m-%d"), rows=rows,
                                                 n_excl=len(excluded)))
    print(json.dumps(stats, indent=1))
    print(f"done in {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
