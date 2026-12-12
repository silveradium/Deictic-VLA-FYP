"""The exported pointing set -> one set per injection method (docs/injection_study.md).

  make injection-augment                     # DATA_DIR/navila_mix/deictic -> deictic_<method>/ for every method
  python -s -m data_pipeline.injection.augment --mix data/navila_mix [--methods give_ray,text_est] [--sheet 8]

Each deictic_<method>/ has the layout of deictic/ (train.json, eval.json, export_report.json, frames/),
so training and evaluation take any of them by name. Records, split and mirrored copies are unchanged;
a visual method rewrites only the pointing frames at the front of each history, a text method only the
instruction. frames/ of raw and the text methods is a symlink to deictic/frames.

MediaPipe runs once per episode on its pointing frames; every method is written from that one analysis,
saved to injection_analysis.json next to the sets. _flip episodes are analysed on their own (mirrored)
frames with mirrored intrinsics.

An episode is pointing when at least episode_min_share of its pointing frames show an arm that passes
the pointing test; then every one of its pointing frames with a person is drawn, with that episode's
arm. Episodes marked as having no gesture in data/annotations/*.csv (column gesture: none /
not_pointing) are never augmented, whatever MediaPipe sees.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
import yaml

from data_pipeline.injection import draw, geometry as G, text as T
from data_pipeline.real.navila_input import load_params

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "configs" / "injection.yaml"
FLIP = "_flip"
VISUAL = ("give_ray", "eye_tip_2d", "highlight", "eye_tip_rgbd")
TEXT = ("text_est", "text_oracle", "text_oracle_odom")
ALL = ("raw",) + VISUAL + TEXT
_TURN = re.compile(r"turn (left|right) (\d+(?:\.\d+)?) degree")


def _np_json(o):
    """json.dumps default: numpy scalars and arrays (MediaPipe-derived values) as plain Python."""
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def episode_of(video_id: str) -> str:
    return video_id.rsplit("-", 1)[0]


def step_of(video_id: str) -> int:
    return int(video_id.rsplit("-", 1)[1])


def signed_turn(answer: str) -> float:
    m = _TURN.search(answer)
    if not m:
        return 0.0
    return float(m.group(2)) * (1 if m.group(1) == "left" else -1)


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


def intrinsics(cfg: dict) -> G.Intrinsics:
    c = cfg["camera"]
    # the same dome cut as the export and navila_node (configs/robots/roxy.yaml), or overlays land off target
    cut = load_params()["orbbec_cut_bottom"]
    return G.Intrinsics(c["fx"], c["fy"], c["cx"], c["cy"], c["width"], c["height"]).square_crop(512, cut)


def no_gesture_uids(folder: Path) -> set[str]:
    """Episodes the annotation sheets mark as having no pointing gesture."""
    out = set()
    for f in sorted(Path(folder).glob("*.csv")) if folder and Path(folder).exists() else []:
        with open(f, newline="") as fh:
            for row in csv.DictReader(fh):
                if (row.get("gesture") or "").strip().lower() in ("none", "not_pointing", "no"):
                    out.add(row["uid"].strip())
    return out


# --- analysis -------------------------------------------------------------------------------------------

def depth_at(depth: np.ndarray, uv, r: int = 2) -> float | None:
    """Median valid depth (m) in a (2r+1)^2 window; depth is uint16 millimetres."""
    h, w = depth.shape[:2]
    x, y = int(round(uv[0])), int(round(uv[1]))
    if not (0 <= x < w and 0 <= y < h):
        return None
    win = depth[max(0, y - r): y + r + 1, max(0, x - r): x + r + 1].astype(np.float32)
    win = win[win > 0]
    return float(np.median(win)) / 1000.0 if win.size else None


def analyse_frame(lm, rgb: np.ndarray, K: G.Intrinsics, cfg: dict, depth: np.ndarray | None) -> dict:
    """Everything the methods need from one pointing frame (pixels, angles, bearing)."""
    pc = cfg["pointing"]
    body = lm.body(rgb)
    if body is None:
        return {"person": False}
    arms = G.arms(body.world, body.vis, pc.get("arm_min_vis", pc["min_vis"]), pc["min_elbow_deg"],
                  pc["min_raise_deg"], pc.get("arm_by", "upper"))
    out = {"person": True, "arms": {a.side: {"elbow": round(a.elbow_deg, 1), "raise": round(a.raise_deg, 1),
                                              "pointing": a.pointing} for a in arms},
           "img": body.img.round(2).tolist(), "vis": body.vis.round(3).tolist()}
    weights = np.where(body.vis >= pc["min_vis"], body.vis, 0.0)
    try:
        t, err = G.solve_translation(body.img, body.world, weights, K)
    except ValueError as e:
        out["est"] = {"error": str(e)}
        return out
    cam = body.world + t
    y_floor = G.floor_y(cam, body.vis, pc["min_vis"], K, body.img)
    out["est"] = {"t": t.round(3).tolist(), "reproj_px": round(err, 2),
                  "floor_y": None if y_floor is None else round(y_floor, 3)}
    if y_floor is None:
        y_floor = cfg["camera"]["height_m"]
    for side in ("left", "right"):
        E, F = G.eye_point(cam, pc["eye"]), cam[G.INDEX[side]]
        tgt, kind = G.ray_floor(F, F - E, y_floor, pc["far_m"])
        out["est"][side] = {"bearing": round(G.bearing_deg(tgt, cfg["camera"]["robot_centre_behind_m"]), 1),
                            "target": tgt.round(3).tolist(), "hit": kind}
    if depth is not None:
        out["rgbd"] = analyse_depth(body, depth, K, cfg)
    out["_body"], out["_lm_rgb"] = body, rgb  # for the hand search; dropped before saving
    return out


def analyse_depth(body, depth: np.ndarray, K: G.Intrinsics, cfg: dict) -> dict:
    """Eye, fingertip and feet lifted to 3D with the aligned depth image, per arm."""
    pc = cfg["pointing"]
    eye_px = G.eye_point(body.img, pc["eye"])
    z_eye = depth_at(depth, eye_px)
    feet = [K.backproject(body.img[i], z) for i in G.FEET
            if body.vis[i] >= pc["min_vis"] and (z := depth_at(depth, body.img[i])) is not None]
    y_floor = max(p[1] for p in feet) if feet else cfg["camera"]["height_m"]
    res = {"floor_from_feet": bool(feet)}
    for side in ("left", "right"):
        z_tip = depth_at(depth, body.img[G.INDEX[side]])
        if z_eye is None or z_tip is None:
            res[side] = {"error": "no depth at the eye or fingertip"}
            continue
        E, F = K.backproject(eye_px, z_eye), K.backproject(body.img[G.INDEX[side]], z_tip)
        tgt, kind = G.ray_floor(F, F - E, y_floor, pc["far_m"])
        res[side] = {"E": E.round(3).tolist(), "F": F.round(3).tolist(), "target": tgt.round(3).tolist(), "hit": kind,
                     "bearing": round(G.bearing_deg(tgt, cfg["camera"]["robot_centre_behind_m"]), 1)}
    return res


def analyse_episode(lm, frames_dir: Path, depth_dir: Path | None, uid: str, n_point: int, K: G.Intrinsics,
                    cfg: dict, gesture: bool) -> dict:
    """Per pointing frame analysis, the episode's pointing decision and arm, the estimated bearing."""
    pc = cfg["pointing"]
    Ke = K.mirrored() if uid.endswith(FLIP) else K
    frames = []
    for j in range(n_point):
        bgr = cv2.imread(str(frames_dir / uid / f"{j:04d}.jpg"))
        if bgr is None:
            frames.append({"person": False, "error": "frame missing"})
            continue
        depth = None
        if depth_dir is not None and (depth_dir / uid / f"{j:04d}.png").exists():
            depth = cv2.imread(str(depth_dir / uid / f"{j:04d}.png"), cv2.IMREAD_UNCHANGED)
        frames.append(analyse_frame(lm, cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), Ke, cfg, depth))

    passing = Counter(side for f in frames if f.get("person") for side, a in f["arms"].items() if a["pointing"])
    n_pass = sum(1 for f in frames if f.get("person") and any(a["pointing"] for a in f["arms"].values()))
    pointing = gesture and n_point > 0 and n_pass / n_point >= pc["episode_min_share"]
    side = passing.most_common(1)[0][0] if passing else None
    ep = {"uid": uid, "gesture (annotations)": gesture, "pointing frames": n_point,
          "frames with a person": sum(1 for f in frames if f.get("person")), "frames passing": n_pass,
          "pointing": pointing, "side": side, "frames": frames}
    if pointing:
        ests = [f["est"][side]["bearing"] for f in frames if f.get("person") and side in f.get("est", {})]
        ep["est_bearing"] = G.circular_mean_deg(ests)
        for f in frames:  # the hand, for give_ray, only on the episode's arm
            if f.get("person"):
                hand, why = lm.hand(f["_lm_rgb"], f["_body"], side)
                f["hand"] = {"img": hand.img.round(2).tolist(), "score": round(hand.score, 3)} if hand else None
                f["hand_reason"] = why
    for f in frames:
        f.pop("_body", None)
        f.pop("_lm_rgb", None)
    return ep


# --- methods ----------------------------------------------------------------------------------------------

def draw_frame(method: str, bgr: np.ndarray, f: dict, side: str, K: G.Intrinsics, cfg: dict) -> str | None:
    """Draws `method` on one pointing frame in place. Returns what was drawn, None if nothing."""
    dc = cfg["draw"]
    if not f.get("person"):
        return None
    img = np.array(f["img"])
    elbow, wrist, index = img[G.ELBOW[side]], img[G.WRIST[side]], img[G.INDEX[side]]
    if method == "give_ray":
        if f.get("hand"):
            hp = np.array(f["hand"]["img"])
            draw.hand_skeleton(bgr, hp, dc)
            draw.ray(bgr, hp[8], hp[8] + (hp[8] - hp[5]), dc)
            return "hand"
        draw.ray(bgr, index, index + (index - elbow), dc)
        return "forearm"
    if method == "eye_tip_2d":
        eye = G.eye_point(img, cfg["pointing"]["eye"])
        return "eye_tip" if draw.ray(bgr, eye, index, dc) else None
    if method == "highlight":
        pts = [img[j[side]] for j in (G.ELBOW, G.WRIST, G.INDEX, G.PINKY, G.THUMB)]
        if f.get("hand"):
            pts += list(np.array(f["hand"]["img"]))
        pts = np.array(pts)
        pad = max(12.0, dc["highlight_pad"] * float(np.linalg.norm(wrist - elbow)))
        draw.dim_outside(bgr, (*(pts.min(0) - pad), *(pts.max(0) + pad)), dc["dim"])
        return "box"
    if method == "eye_tip_rgbd":
        r = (f.get("rgbd") or {}).get(side)
        if not r or "error" in r:
            return None
        Fp, tgt = np.array(r["F"]), np.array(r["target"])
        tgt_px = K.project(tgt)
        h, w = bgr.shape[:2]
        if tgt_px is not None and 0 <= tgt_px[0] < w and 0 <= tgt_px[1] < h:
            draw.target_marker(bgr, index, tgt_px, dc)
            return "target in view"
        far = K.project(Fp + 0.5 * (Fp - np.array(r["E"])))
        if far is None:  # the ray leaves towards the camera: point the arrow to the side of the bearing
            far = index + np.array([-1.0 if r["bearing"] > 0 else 1.0, 0.0])
        return "edge arrow" if draw.edge_arrow(bgr, index, far, dc) else None
    raise ValueError(method)


def link_or_copy(src: Path, dst: Path):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def write_visual(method: str, src: Path, out: Path, analysis: dict, K: G.Intrinsics, cfg: dict) -> dict:
    stats, per_ep = Counter(), {}
    frames_out = out / "frames"
    if frames_out.is_symlink() or frames_out.is_file():
        frames_out.unlink()
    for uid, ep in sorted(analysis.items()):
        d_in, d_out = src / "frames" / uid, frames_out / uid
        if d_out.exists():
            shutil.rmtree(d_out)
        d_out.mkdir(parents=True)
        Ke = K.mirrored() if uid.endswith(FLIP) else K
        drawn = []
        for p in sorted(d_in.glob("*.jpg")):
            j = int(p.stem)
            if ep["pointing"] and j < ep["pointing frames"]:
                bgr = cv2.imread(str(p))
                what = draw_frame(method, bgr, ep["frames"][j], ep["side"], Ke, cfg)
                if what:
                    cv2.imwrite(str(d_out / p.name), bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])
                    drawn.append(what)
                    stats[f"frames: {what}"] += 1
                    continue
            link_or_copy(p, d_out / p.name)
        stats["episodes drawn"] += bool(drawn)
        per_ep[uid] = drawn
    stats["episodes"] = len(analysis)
    return {"counts": dict(stats), "per episode": per_ep}


def text_for(method: str, records: list[dict], analysis: dict, oracle: dict, cfg: dict) -> tuple[list[dict], dict]:
    """Records with the method's sentence after the instruction; unchanged where it has nothing to say."""
    tc, out, stats = cfg["text"], [], Counter()
    by_ep = defaultdict(list)
    for r in records:
        by_ep[episode_of(r["video_id"])].append(r)
    turned = {}  # video_id -> signed degrees turned before that record
    for uid, recs in by_ep.items():
        acc, seen = 0.0, {}
        for r in sorted(recs, key=lambda r: step_of(r["video_id"])):
            k = step_of(r["video_id"])
            if k not in seen:
                seen[k] = acc
                acc += signed_turn(r["a"])
            turned[r["video_id"]] = seen[k]
    for r in records:
        uid = episode_of(r["video_id"])
        ep = analysis.get(uid, {})
        s = None
        if method == "text_est" and ep.get("pointing") and ep.get("est_bearing") is not None:
            s = T.sentence(ep["est_bearing"], tc, "pointing")
        elif method in ("text_oracle", "text_oracle_odom") and ep.get("gesture (annotations)", True) \
                and oracle.get(uid) is not None:
            if method == "text_oracle":
                s = T.sentence(oracle[uid], tc, "pointing")
            else:
                s = T.sentence(oracle[uid] - turned[r["video_id"]], tc, "target_now")
        out.append({**r, "q": T.with_sentence(r["q"], s)} if s else dict(r))
        stats["records with a sentence" if s else "records unchanged"] += 1
    return out, dict(stats)


def oracle_bearings(report: dict, uids) -> dict[str, float | None]:
    """The leading turn from the odometry (export_report 'first turn deg'), negated for _flip."""
    first = {e["uid"]: e.get("first turn deg") for e in report["per episode"]}
    out = {}
    for uid in uids:
        base = uid[: -len(FLIP)] if uid.endswith(FLIP) else uid
        v = first.get(base)
        out[uid] = None if v is None else (-v if uid.endswith(FLIP) else v)
    return out


# --- main -----------------------------------------------------------------------------------------------------

def run(mix: Path, methods: list[str], cfg: dict, annotations: Path | None, src_name: str = "deictic") -> dict:
    src = mix / src_name
    report = json.loads((src / "export_report.json").read_text())
    records = {s: json.loads((src / f"{s}.json").read_text()) for s in ("train", "eval")}
    n_point = {e["uid"]: e["pointing frames"] for e in report["per episode"]}
    uids = sorted({episode_of(r["video_id"]) for recs in records.values() for r in recs})
    K = intrinsics(cfg)
    absent = no_gesture_uids(annotations)
    depth_dir = src / "depth" if (src / "depth").exists() else None

    needs_mp = any(m in VISUAL or m == "text_est" for m in methods)
    analysis = {}
    if needs_mp:
        from data_pipeline.injection.landmarks import Landmarks

        lm = Landmarks(cfg["mediapipe"], REPO)
        print(f"[augment] MediaPipe {lm.name} on {len(uids)} episodes", flush=True)
        for i, uid in enumerate(uids, 1):
            base = uid[: -len(FLIP)] if uid.endswith(FLIP) else uid
            analysis[uid] = analyse_episode(lm, src / "frames", depth_dir, uid, n_point.get(base, 0), K, cfg,
                                            base not in absent and uid not in absent)
            if i % 20 == 0 or i == len(uids):
                print(f"    {i}/{len(uids)}", flush=True)
        (mix / "injection_analysis.json").write_text(json.dumps(
            {"config": cfg, "intrinsics (crop)": K.__dict__, "mediapipe": lm.name, "episodes": analysis}, default=_np_json))
    else:
        analysis = {u: {"uid": u, "gesture (annotations)": u not in absent} for u in uids}
    oracle = oracle_bearings(report, uids)

    summary = {}
    for m in methods:
        out = mix / f"{src_name}_{m}"
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / "export_report.json", out / "export_report.json")
        info = {"method": m}
        if m in VISUAL:
            if m == "eye_tip_rgbd" and depth_dir is None:
                print(f"[augment] {m}: no depth/ in {src}, skipped", flush=True)
                shutil.rmtree(out)
                continue
            info.update(write_visual(m, src, out, analysis, K, cfg))
            recs = records
        else:
            link = out / "frames"
            if link.is_symlink() or link.is_file():
                link.unlink()
            elif link.exists():
                shutil.rmtree(link)
            link.symlink_to(Path("..") / src_name / "frames")
            recs, info["records"] = records, {}
            if m in TEXT:
                recs = {}
                for s, rs in records.items():
                    recs[s], info["records"][s] = text_for(m, rs, analysis, oracle, cfg)
        for s, rs in recs.items():
            (out / f"{s}.json").write_text(json.dumps(rs, default=_np_json))
        (out / "augment_report.json").write_text(json.dumps(info, indent=1, default=_np_json))
        summary[m] = info.get("counts") or info.get("records") or {}
        print(f"[augment] {m}: {summary[m]}", flush=True)

    if needs_mp:
        summary["episodes"] = episode_summary(analysis, oracle)
        print("[augment] episodes:", summary["episodes"], flush=True)
    return summary


def episode_summary(analysis: dict, oracle: dict) -> dict:
    eps = list(analysis.values())
    errs = [abs(G.wrap_deg(e["est_bearing"] - oracle[e["uid"]])) for e in eps
            if e.get("est_bearing") is not None and oracle.get(e["uid"]) is not None]
    hands = Counter(f.get("hand_reason") for e in eps for f in e["frames"] if "hand_reason" in f)
    return {"episodes": len(eps), "pointing": sum(e["pointing"] for e in eps),
            "no person in any pointing frame": sum(e["frames with a person"] == 0 for e in eps),
            "est vs oracle bearing, median abs error deg": round(float(np.median(errs)), 1) if errs else None,
            "est vs oracle, share within 30 deg": round(float(np.mean([e <= 30 for e in errs])), 3) if errs else None,
            "hand search": dict(hands.most_common())}


def env_path(name: str, default: str) -> Path:
    """A path from the environment or .env, relative to the repo root (as rxr_replay.env_path)."""
    value = os.environ.get(name)
    if value is None and (REPO / ".env").exists():
        for line in (REPO / ".env").read_text().splitlines():
            if line.startswith(f"{name}="):
                value = line.split("=", 1)[1].strip()
    p = Path(value or default)
    return p if p.is_absolute() else REPO / p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mix", type=Path, default=env_path("DATA_DIR", "data") / "navila_mix")
    ap.add_argument("--src", default="deictic", help="the exported set inside --mix")
    ap.add_argument("--methods", default=None,
                    help=f"comma-separated, of {', '.join(ALL)} (default: the config's methods, no depth ones)")
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--annotations", type=Path, default=REPO / "data" / "annotations")
    ap.add_argument("--backend", choices=("tasks", "solutions"), help="override mediapipe.backend")
    ap.add_argument("--sheet", type=int, default=0, metavar="N",
                    help="also write <mix>/injection_sheet.jpg: N episodes, every method side by side")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.backend:
        cfg["mediapipe"]["backend"] = args.backend
    # depth methods only when named: they belong to the depth sessions' own set (--src deictic_depth)
    methods = [m.strip() for m in args.methods.split(",")] if args.methods else list(cfg["methods"])
    unknown = [m for m in methods if m not in ALL]
    if unknown:
        sys.exit(f"unknown method(s) {unknown}; pick from {ALL}")
    summary = run(args.mix, methods, cfg, args.annotations, args.src)
    (args.mix / "injection_summary.json").write_text(json.dumps(summary, indent=1, default=_np_json))
    if args.sheet:
        from data_pipeline.injection.sheet import contact_sheet

        path = contact_sheet(args.mix, args.src, methods, args.sheet)
        print(f"[augment] {path}")


if __name__ == "__main__":
    main()
