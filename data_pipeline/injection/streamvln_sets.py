"""The injection methods as StreamVLN trajectories, from SYN-v1 (Isaac Sim) and S1-R1 (docs/injection_study.md).

  python -s -m data_pipeline.injection.streamvln_sets [--workers 8] [--limit 20] [--sheet 8]

Round 2 (sinj2): every synthetic set and every real session with a pointing export, written apart from round 1
  python -s -m data_pipeline.injection.streamvln_sets --round 2
  = --syn SYN-v1,SYN-v2,SYN-v3 --real S1-R1=deictic,S2-R2=deictic_s2s3,S3-R2=deictic_s2s3 --out <streamvln>/inj2
    --real-out <streamvln>/inj2/real

Reads   data/streamvln/SYN-v1/          the converted synthetic set (640 x 480, one frame per 25 cm / 15 deg)
        data/sessions/S1-R1/            the real recordings, split as in navila_mix/deictic/export_report.json
Writes  data/streamvln/S1-R1/           the real episodes as the same kind of trajectory (+ _flip train copies)
        data/streamvln/inj/<method>/{train,test}/<set>/annotations.json  and  <method>/frame0/<id>.jpg
        data/streamvln/inj/analysis.json, summary.json

StreamVLN's first move is decided from frame 0, the person holding the point, so frame 0 is the only
frame a visual method redraws; a text method changes only the instruction. Everything else is shared on
disk: an entry names its original frames ("video") and, if redrawn, its own first frame ("frame0"), which
training/streamvln/study_dataset.py reads.

Real episodes. The robot stands still until t_go, so frame 0 can be any frame before it: the latest one in
which MediaPipe sees a pointing arm, else the frame at t_go (the same choice for every method). Where the
odometry ends before the robot stopped, the trajectory ends there and is marked "no_stop": StreamVLN's
loader would otherwise teach STOP in the middle of the walk. Ask episodes of SYN-v1 are left out.

text_oracle's bearing is the robot's leading turn (as in the NaVILA study), not the true target direction.
text_oracle_odom has no place here: a StreamVLN sample has one instruction for up to 32 steps.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np

from data_pipeline.injection import geometry as G, text as T
from data_pipeline.injection.augment import _np_json, analyse_frame, draw_frame, env_path, load_config
from data_pipeline.real.navila_input import kept_rows, load_params

REPO = Path(__file__).resolve().parents[2]
METHODS = ("raw", "give_ray", "eye_tip_2d", "highlight", "text_est", "text_oracle")
VISUAL = ("give_ray", "eye_tip_2d", "highlight")
TRAIN = ("core", "long_horizon", "no_pointing", "ambiguity")
TEST = ("core", "long_horizon", "no_pointing", "ambiguity", "ambiguity_pairs")
SYN_SETS = {  # version -> split -> its folders; set names outside SYN-v1 carry the version (SYN-v3 has a core too)
    "SYN-v1": {"train": TRAIN, "test": TEST},
    "SYN-v2": {"train": ("multistep", "multistep_named"), "test": ("multistep", "multistep_named")},
    "SYN-v3": {"train": ("core", "recovery"), "test": ("recovery",)},
}
ROUNDS = {2: {"syn": "SYN-v1,SYN-v2,SYN-v3", "real": "S1-R1=deictic,S2-R2=deictic_s2s3,S3-R2=deictic_s2s3",
              "out": "inj2"}}


def set_name(version: str, folder: str) -> str:
    return folder if version == "SYN-v1" else f"{folder}_{version.split('-')[1]}"
FORWARD, LEFT, RIGHT = 1, 2, 3
K_SYN = G.Intrinsics(461.3, 461.3, 320.0, 240.0, 640, 480)  # taxonomy.py CAMERA on systhetic-data


def study_config() -> dict:
    cfg = load_config()
    cfg["pointing"].update(cfg["streamvln"]["pointing"])
    return cfg


def k_real(cfg: dict) -> G.Intrinsics:
    """The Orbbec after the dome cut (roxy.yaml orbbec_cut_bottom: rows off the bottom, so cy stays put)."""
    c = cfg["camera"]
    h = kept_rows(c["height"], load_params()["orbbec_cut_bottom"])
    return G.Intrinsics(c["fx"], c["fy"], c["cx"], c["cy"], c["width"], h)


def leading_deg(actions: list[int]) -> float:
    """The turn before the first forward step, + left / - right; actions as StreamVLN stores them (-1 first)."""
    deg = 0.0
    for a in actions[1:]:
        if a not in (LEFT, RIGHT):
            break
        deg += 15.0 if a == LEFT else -15.0
    return deg


def with_period(text: str) -> str:
    text = " ".join(text.split())
    return text if text.endswith((".", "!", "?")) else text + "."


# --- one frame, in a worker ---------------------------------------------------------------------------------

_LM = _CFG = None


def _init():
    global _LM, _CFG
    from data_pipeline.injection.landmarks import Landmarks
    cv2.setNumThreads(1)
    _CFG = study_config()
    _LM = Landmarks(_CFG["mediapipe"], REPO)


def analyse(bgr: np.ndarray, K: G.Intrinsics) -> dict:
    """analyse_frame on one frame, with the pointing arm and (for give_ray) its hand."""
    f = analyse_frame(_LM, cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), K, _CFG, None)
    f["side"] = next((s for s, a in f.get("arms", {}).items() if a["pointing"]), None)
    body, rgb = f.pop("_body", None), f.pop("_lm_rgb", None)
    if body is None:  # no person, or the pinhole fit failed (too few visible landmarks): nothing to draw on
        f["side"] = None
    if f["side"]:
        hand, why = _LM.hand(rgb, body, f["side"])
        f["hand"] = {"img": hand.img.round(2).tolist()} if hand else None
        f["hand_reason"] = why
    return f


def render(job) -> tuple[str, dict]:
    """(id, frame-0 path, intrinsics, gesture?, out) -> analysis; writes every visual method's frame 0."""
    uid, path, K, gesture, out = job
    bgr = cv2.imread(str(path))
    f = analyse(bgr, K)
    f["pointing"] = bool(gesture and f["side"])
    f["drawn"] = {}
    for m in VISUAL:
        dst = out / m / "frame0" / f"{uid}.jpg"
        dst.unlink(missing_ok=True)
        if f["pointing"]:
            im = bgr.copy()
            what = draw_frame(m, im, f, f["side"], K, _CFG)
            if what:
                cv2.imwrite(str(dst), im, [cv2.IMWRITE_JPEG_QUALITY, 95])
                f["drawn"][m] = what
    return uid, f


# --- S1-R1 -> trajectories --------------------------------------------------------------------------------------

def real_episode(job) -> list[dict] | dict:
    """One recording -> its trajectory entry (and the mirrored one for train), frames written."""
    from data_pipeline.export.deictic_export import FLIP_SUFFIX, TURN_LEFT, TURN_RIGHT, plan_episode, swap_left_right
    from data_pipeline.export.navila_data import units
    from data_pipeline.real.odom_actions import STOP

    ep_dir, uid, split, params, first_turn, out = job
    p = plan_episode(ep_dir, uid, params)
    if p.problems or not p.actions:
        return {"uid": uid, "left out": p.problems}
    if abs(p.first_turn_deg - first_turn) > 1:
        return {"uid": uid, "left out": [f"first turn {p.first_turn_deg} here, {first_turn} in the NaVILA export"]}
    ids = {TURN_LEFT: LEFT, TURN_RIGHT: RIGHT}
    acts = [ids.get(a.kind, FORWARD) for a in p.actions if a.kind != STOP for _ in range(units(a))]
    if not acts:
        return {"uid": uid, "left out": ["no move before the stop"]}
    standing = p.history[: p.n_pointing + 1]                                   # pointing frames, frame at t_go
    driving = p.history[p.n_pointing + 1: p.n_pointing + 1 + len(acts)]
    assert len(driving) == len(acts), uid
    K, pick = k_real(_CFG), len(standing) - 1
    decode = lambda j: cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR)[: K.height]  # noqa: E731
    for i in range(len(standing) - 1, -1, -1):
        if analyse(decode(standing[i]), K)["side"]:
            pick = i
            break
    frames = [decode(j) for j in [standing[pick]] + driving]
    entries = []
    for flip in (False, True) if split == "train" else (False,):
        vid = uid + (FLIP_SUFFIX if flip else "")
        d = out / "images" / vid / "rgb"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        for k, im in enumerate(frames, 1):
            cv2.imwrite(str(d / f"{k:03d}.jpg"), cv2.flip(im, 1) if flip else im, [cv2.IMWRITE_JPEG_QUALITY, 95])
        a = [{LEFT: RIGHT, RIGHT: LEFT}.get(x, x) for x in acts] if flip else acts
        instr = with_period(swap_left_right(p.instruction) if flip else p.instruction)
        entries.append({
            "video": f"images/{vid}", "instructions": [instr], "actions": [-1] + a, "no_stop": not p.complete,
            "split": split,
            "meta": {"episode_id": vid, "source": uid.split("_ep_")[0], "category": uid.split("_ep_")[0], "response": "go",
                     "named": first_named(p.instruction), "frame0_back": len(standing) - 1 - pick}})
    return entries


def first_named(text: str) -> bool:
    from data_pipeline.export.deictic_export import instruction_tags
    return instruction_tags(text)["named"]


def build_real(session: str, report_path: Path, out: Path, sessions: Path, pool, limit: int) -> dict[str, list[dict]]:
    """One session's episodes, split as its NaVILA export split them -> <out>/images, train.json, test.json."""
    report = json.loads(report_path.read_text())
    eps = [e for e in report["per episode"] if e["split"] != "left out" and e["uid"].startswith(session + "_ep_")]
    assert eps, f"no {session} episodes in {report_path}"
    if limit:
        eps = eps[:limit]
    jobs = [(sessions / e["uid"].split("_ep_")[0] / ("ep_" + e["uid"].split("_ep_")[1]), e["uid"], e["split"],
             report["inference settings"], e["first turn deg"], out) for e in eps]
    sets, left = {"train": [], "test": []}, []
    for r in pool.imap(real_episode, jobs):
        if isinstance(r, dict):
            left.append(r)
            continue
        for e in r:
            sets["test" if e.pop("split") == "eval" else "train"].append(e)
    for split, entries in sets.items():
        (out / split).mkdir(parents=True, exist_ok=True)
        for i, e in enumerate(entries):
            e["id"] = i
        (out / f"{split}.json").write_text(json.dumps(entries, indent=1))
    print(f"[{session}] {len(sets['train'])} train (mirrored included), {len(sets['test'])} test; left out: {left}", flush=True)
    return sets


# --- every method --------------------------------------------------------------------------------------------------

def sentence_for(method: str, f: dict, gesture: bool, actions: list[int], cfg: dict) -> str | None:
    if method == "text_oracle" and gesture:
        return T.sentence(leading_deg(actions), cfg["text"], "pointing")
    if method == "text_est" and f["pointing"] and f["side"] in f.get("est", {}):
        return T.sentence(f["est"][f["side"]]["bearing"], cfg["text"], "pointing")
    return None


def summarise(groups: dict, analysis: dict) -> dict:
    out = {}
    for name, entries in groups.items():
        fs = [(analysis[e["meta"]["episode_id"]], e) for e in entries]
        hit = [(f, e) for f, e in fs if f["pointing"] and f["side"] in f.get("est", {})]
        errs = [abs(G.wrap_deg(f["est"][f["side"]]["bearing"] - leading_deg(e["actions"]))) for f, e in hit]
        out["/".join(name)] = {
            "episodes": len(fs), "gesture": sum(f["gesture"] for f, _ in fs),
            "pointing arm found": sum(f["pointing"] for f, _ in fs),
            "drawn": dict(Counter(f"{m}: {w}" for f, _ in fs for m, w in f["drawn"].items())),
            "est vs leading turn, median abs deg": round(float(np.median(errs)), 1) if errs else None,
            "within 30 deg": round(float(np.mean([x <= 30 for x in errs])), 3) if errs else None}
    return out


def sheet(path: Path, sets: dict, n: int, out: Path):
    """Frame 0 of n test episodes (half synthetic, half real), every visual method side by side."""
    syn, real = sets[("test", "core")], sets[("test", "S1-R1")]
    pick = [e for s in (syn, real) for e in s[:: max(1, len(s) // max(1, n // 2))][: n // 2]]
    rows = []
    for e in pick:
        uid = e["meta"]["episode_id"]
        base = cv2.imread(str(Path(e["_dir"]) / e["video"] / "rgb" / "001.jpg"))
        cells = [base] + [cv2.imread(str(p)) if (p := out / m / "frame0" / f"{uid}.jpg").exists() else base for m in VISUAL]
        rows.append(np.hstack([cv2.resize(c, (400, 300), interpolation=cv2.INTER_AREA) for c in cells]))
    cv2.imwrite(str(path), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])


def main():
    data = env_path("DATA_DIR", "data")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--streamvln", type=Path, default=data / "streamvln")
    ap.add_argument("--mix", type=Path, default=data / "navila_mix", help="the NaVILA exports, for the real splits")
    ap.add_argument("--round", type=int, choices=sorted(ROUNDS), help="a preset for --syn, --real and --out")
    ap.add_argument("--syn", default="SYN-v1", help="synthetic sets, comma-separated")
    ap.add_argument("--real", default="S1-R1=deictic",
                    help="session=export under --mix whose split it takes, comma-separated")
    ap.add_argument("--real-out", type=Path, help="where the real trajectories go, one folder per session "
                    "(default: <streamvln>; round presets: <out>/real)")
    ap.add_argument("--sessions", type=Path, default=data / "sessions")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="episodes per set, to try it")
    ap.add_argument("--out", type=Path, help="default: <streamvln>/inj")
    ap.add_argument("--sheet", type=int, default=8, metavar="N")
    args = ap.parse_args()
    sv, cfg = args.streamvln.resolve(), study_config()
    if args.round:
        r = ROUNDS[args.round]
        args.syn, args.real, args.out = r["syn"], r["real"], args.out or sv / r["out"]
        args.real_out = args.real_out or args.out / "real"
    out = (args.out or sv / "inj").resolve()
    real_out = (args.real_out or sv).resolve()
    real = dict(x.split("=") for x in args.real.split(","))
    for m in VISUAL:
        (out / m / "frame0").mkdir(parents=True, exist_ok=True)

    sets = {}
    for v in args.syn.split(","):
        for split, cats in SYN_SETS[v].items():
            for c in cats:
                d = sv / v / split / c
                es = [e for e in json.loads((d / "annotations.json").read_text()) if e["meta"]["response"] == "go"]
                sets[(split, set_name(v, c))] = [{**e, "_dir": str(d)} for e in (es[: args.limit] if args.limit else es)]

    with Pool(args.workers, initializer=_init) as pool:
        for session, export in real.items():
            d = real_out / session
            for split, es in build_real(session, args.mix / export / "export_report.json", d, args.sessions, pool,
                                        args.limit).items():
                sets[(split, session)] = [{**e, "_dir": str(d)} for e in es]
        jobs, gesture = [], {}
        for (_, c), es in sets.items():
            for e in es:
                uid = e["meta"]["episode_id"]
                assert uid not in gesture, f"{uid} twice"
                gesture[uid] = c != "no_pointing"
                K = K_SYN if c not in real else k_real(cfg)
                jobs.append((uid, Path(e["_dir"]) / e["video"] / "rgb" / "001.jpg",
                             K.mirrored() if uid.endswith("_flip") else K, gesture[uid], out))
        analysis = {}
        for i, (uid, f) in enumerate(pool.imap_unordered(render, jobs, chunksize=4), 1):
            f["gesture"] = gesture[uid]
            analysis[uid] = f
            if i % 500 == 0 or i == len(jobs):
                print(f"[frames] {i}/{len(jobs)}", flush=True)

    for m in METHODS:
        for (split, c), es in sets.items():
            d = out / m / split / c
            d.mkdir(parents=True, exist_ok=True)
            recs = []
            for e in es:
                uid = e["meta"]["episode_id"]
                f = analysis[uid]
                r = {k: v for k, v in e.items() if k != "_dir"}
                r["video"] = os.path.relpath(Path(e["_dir"]) / e["video"], d)
                if m in f["drawn"]:
                    r["frame0"] = os.path.relpath(out / m / "frame0" / f"{uid}.jpg", d)
                s = sentence_for(m, f, gesture[uid], e["actions"], cfg)
                if s:
                    r["instructions"] = [T.with_sentence(i, s) for i in e["instructions"]]
                recs.append(r)
            (d / "annotations.json").write_text(json.dumps(recs))

    (out / "analysis.json").write_text(json.dumps(analysis, default=_np_json))
    summary = summarise(sets, analysis)
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    if args.sheet:
        sheet(out / "sheet.jpg", sets, args.sheet, out)
        print(f"-> {out / 'sheet.jpg'}")


if __name__ == "__main__":
    main()
