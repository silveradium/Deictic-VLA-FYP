"""Annotation sheets for the injection study's breakdowns: data/annotations/<session>.csv, one row per
exported episode, and navila_mix/annotate_<session>.html to fill them in from.

  make injection-annotate                     # every session in navila_mix/deictic
  python -s -m data_pipeline.injection.annotate --mix data/navila_mix --shot-list docs/deictic_collection_plan.xlsx

Columns to fill by hand (leave a cell empty if unsure):
  in_frame          yes / no: was the target inside the robot's (cropped) view when the person pointed
  distance          near (1-2 m) / mid (2-4 m) / far (4-7 m): robot to target
  candidates_close  yes / no: another object of the same kind near the target
  gesture           point / none (language only) / stay (point at the robot's spot, palm out)
  target            what was pointed at (door, chair, box ...)

Filled in for you, never over a cell someone already filled:
  in_frame_auto     the oracle turn against half the crop's field of view (the report uses it where
                    in_frame is empty, marked "(auto)")
  from the Shot List, for sessions recorded from it (matched on Session folder + Episode #):
                    in_frame (Target direction), distance, candidates_close (C4), gesture (C6 none,
                    C7 stay), target
Running it again adds new episodes and keeps everything already in the sheets.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
from collections import defaultdict
from pathlib import Path

from data_pipeline.injection.augment import CONFIG, REPO, env_path, intrinsics, load_config

COLUMNS = ["uid", "split", "instruction", "turn group", "first turn deg", "in_frame_auto",
           "in_frame", "distance", "candidates_close", "gesture", "target", "notes", "filled from"]
HAND = ("in_frame", "distance", "candidates_close", "gesture", "target", "notes")


def session_of(uid: str) -> str:
    return uid.split("_ep_")[0]


def half_fov_deg(cfg: dict) -> float:
    K = intrinsics(cfg)
    return math.degrees(math.atan((K.width / 2) / K.fx))


def shot_list(path: Path) -> dict[tuple[str, int], dict]:
    """(session folder, episode number) -> the sheet's fields, for the rows that were recorded."""
    from openpyxl import load_workbook  # only needed with --shot-list

    ws = load_workbook(path, read_only=True, data_only=True)["Shot List"]
    rows = ws.iter_rows(values_only=True)
    head = [str(h).strip() if h else "" for h in next(rows)]
    out = {}
    for r in rows:
        d = dict(zip(head, r))
        folder, ep = d.get("Session folder"), d.get("Episode #")
        if folder and ep not in (None, ""):
            try:
                out[(str(folder).strip(), int(ep))] = d
            except (TypeError, ValueError):
                continue
    return out


def from_shot(d: dict, half_fov: float) -> dict:
    direction = str(d.get("Target direction (from Roxy)") or "").lower()
    m = re.match(r"\s*(\d+)\s*°", direction)
    in_frame = "yes" if "in view" in direction else ("yes" if m and int(m.group(1)) <= half_fov else ("no" if m else ""))
    dist = str(d.get("Distance") or "").split(" ")[0].lower()
    cat = str(d.get("Cat") or "").strip()
    gesture = "none" if cat == "C6" or str(d.get("Gesture") or "").lower().startswith("none") else (
        "stay" if cat == "C7" else "point")
    target = str(d.get("Target object") or "").strip()
    return {"in_frame": in_frame, "distance": dist if dist in ("near", "mid", "far") else "",
            "candidates_close": "yes" if cat == "C4" else "no", "gesture": gesture,
            "target": "" if target in ("-", "None") else target}


def write_sheets(mix: Path, out: Path, shots: dict | None, cfg: dict) -> dict[str, Path]:
    report = json.loads((mix / "deictic" / "export_report.json").read_text())
    half = half_fov_deg(cfg)
    by_session = defaultdict(list)
    for e in report["per episode"]:
        if e.get("split") in ("train", "eval"):
            by_session[session_of(e["uid"])].append(e)
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    for session, eps in sorted(by_session.items()):
        path = out / f"{session}.csv"
        old = {}
        if path.exists():
            with open(path, newline="") as fh:
                old = {r["uid"]: r for r in csv.DictReader(fh)}
        rows = []
        for e in sorted(eps, key=lambda e: e["uid"]):
            turn = e.get("first turn deg")
            row = {"uid": e["uid"], "split": e["split"], "instruction": e.get("instruction", ""),
                   "turn group": e.get("turn group", ""), "first turn deg": "" if turn is None else turn,
                   "in_frame_auto": "" if turn is None else ("yes" if abs(turn) <= half else "no")}
            prev = old.get(e["uid"], {})
            filled = {k: (prev.get(k) or "").strip() for k in HAND}
            source = prev.get("filled from", "")
            folder, ep_no = e["uid"].split("_ep_")[0], int(e["uid"].split("_ep_")[1])
            shot = (shots or {}).get((folder, ep_no))
            if shot:
                for k, v in from_shot(shot, half).items():
                    if not filled.get(k) and v:
                        filled[k] = v
                        source = "shot list"
            rows.append({**row, **filled, "filled from": source})
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        written[session] = path
        contact_page(mix, session, eps, rows, half)
    return written


def contact_page(mix: Path, session: str, eps: list[dict], rows: list[dict], half: float):
    """Pointing frame, frame at go, last frame and the sheet's row, per episode."""
    by_uid = {r["uid"]: r for r in rows}
    cards = []
    for e in sorted(eps, key=lambda e: e["uid"]):
        d = mix / "deictic" / "frames" / e["uid"]
        frames = sorted(p.name for p in d.glob("*.jpg"))
        if not frames:
            continue
        n = e.get("pointing frames", 0)
        pick = [(frames[0], "pointing"), (frames[min(n, len(frames) - 1)], "go"), (frames[-1], "last")]
        imgs = "".join(f'<figure><img src="deictic/frames/{html.escape(e["uid"])}/{f}" loading="lazy">'
                       f"<figcaption>{cap}</figcaption></figure>" for f, cap in pick)
        r = by_uid[e["uid"]]
        fields = " · ".join(f"<b>{k}</b> {html.escape(str(r.get(k) or '-'))}"
                            for k in ("in_frame_auto", "in_frame", "distance", "candidates_close", "gesture", "target"))
        cards.append(f'<section><h2>{html.escape(e["uid"])} <small>{e["split"]} · '
                     f'"{html.escape(e.get("instruction", ""))}" · oracle turn {r["first turn deg"]}°</small></h2>'
                     f'<div class="row">{imgs}</div><p>{fields}</p></section>')
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Annotate {session}</title><style>
body{{font:14px system-ui,sans-serif;margin:16px;background:#fafafa;color:#222}}
section{{background:#fff;border:1px solid #ddd;border-radius:6px;padding:8px 12px;margin:0 0 12px}}
h2{{font-size:15px;margin:4px 0}} small{{font-weight:normal;color:#666}}
.row{{display:flex;gap:8px}} figure{{margin:0}} img{{width:256px;height:256px;object-fit:cover;border-radius:4px}}
figcaption{{font-size:12px;color:#666;text-align:center}}
</style></head><body><h1>{session}: fill data/annotations/{session}.csv</h1>
<p>in_frame: was the target inside this square view when the person pointed (half the view is
{half:.1f}° each side). distance: near 1-2 m / mid 2-4 m / far 4-7 m, robot to target.
candidates_close: another object of the same kind near the target. gesture: point / none / stay.</p>
{''.join(cards)}</body></html>"""
    (mix / f"annotate_{session}.html").write_text(page)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mix", type=Path, default=env_path("DATA_DIR", "data") / "navila_mix")
    ap.add_argument("--out", type=Path, default=REPO / "data" / "annotations")
    ap.add_argument("--shot-list", type=Path, help="docs/deictic_collection_plan.xlsx, for sessions recorded from it")
    ap.add_argument("--config", type=Path, default=CONFIG)
    args = ap.parse_args()
    shots = shot_list(args.shot_list) if args.shot_list else None
    for session, path in write_sheets(args.mix, args.out, shots, load_config(args.config)).items():
        print(f"[annotate] {path}  <- fill it from {args.mix / f'annotate_{session}.html'}")


if __name__ == "__main__":
    main()
