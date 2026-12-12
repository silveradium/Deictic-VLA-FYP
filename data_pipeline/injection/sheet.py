"""A contact sheet of the injection methods, to check them by eye before training.

One row per episode: the first pointing frame raw, then each visual method's version of it, a top-down
view of the estimated geometry (robot at the bottom centre, person, ray, estimated target; the oracle
direction dashed), and the sentence each text method adds to the first record.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

from data_pipeline.injection.augment import FLIP, TEXT, VISUAL, episode_of, oracle_bearings

TILE = 256


def _label(img, text, y=16, scale=0.45):
    cv2.rectangle(img, (0, y - 14), (img.shape[1], y + 5), (0, 0, 0), -1)
    cv2.putText(img, text, (4, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 255, 255), 1, cv2.LINE_AA)


def top_down(ep: dict, oracle: float | None, size: int = TILE, metres: float = 6.0) -> np.ndarray:
    """x right, z forward (up in the tile), robot at the bottom centre, `metres` across."""
    img = np.full((size, size, 3), 30, np.uint8)
    k = size / metres
    o = np.array([size / 2, size - 24.0])

    def px(x, z):
        return int(o[0] + x * k), int(o[1] - z * k)

    for r in range(1, int(metres) + 1):
        cv2.circle(img, px(0, 0), int(r * k), (60, 60, 60), 1)
    cv2.circle(img, px(0, 0), 6, (255, 255, 255), -1)
    if oracle is not None:
        a = math.radians(oracle)
        end = px(-math.sin(a) * metres, math.cos(a) * metres)
        for t in np.linspace(0, 1, 24)[::2]:
            p0 = np.array(px(0, 0)) + t * (np.array(end) - np.array(px(0, 0)))
            p1 = np.array(px(0, 0)) + (t + 1 / 24) * (np.array(end) - np.array(px(0, 0)))
            cv2.line(img, tuple(int(v) for v in p0), tuple(int(v) for v in p1), (0, 200, 0), 2)
    side = ep.get("side")
    for f in ep.get("frames", []):
        est = f.get("est", {})
        if not side or "t" not in est or side not in est:
            continue
        t, tgt = np.array(est["t"]), np.array(est[side]["target"])
        cv2.circle(img, px(t[0], t[2]), 5, (255, 200, 0), -1)
        cv2.line(img, px(t[0], t[2]), px(tgt[0], tgt[2]), (255, 0, 255), 1, cv2.LINE_AA)
        cv2.circle(img, px(tgt[0], tgt[2]), 4, (255, 0, 255), 1)
    est = ep.get("est_bearing")
    _label(img, f"oracle {oracle:+.0f}" if oracle is not None else "oracle -", 14)
    _label(img, f"est {est:+.0f}" if est is not None else "est -", 34)
    return img


def contact_sheet(mix: Path, src: str, methods: list[str], n: int, uids: list[str] | None = None) -> Path:
    analysis = json.loads((mix / "injection_analysis.json").read_text())["episodes"]
    report = json.loads((mix / src / "export_report.json").read_text())
    if uids is None:
        evals = sorted({episode_of(r["video_id"]) for r in json.loads((mix / src / "eval.json").read_text())})
        uids = [u for u in evals if not u.endswith(FLIP)][:n]
    oracle = oracle_bearings(report, uids)
    visual = [m for m in methods if m in VISUAL and (mix / f"{src}_{m}").exists()]
    texts = [m for m in methods if m in TEXT and (mix / f"{src}_{m}").exists()]
    q0 = {m: {r["video_id"]: r["q"] for r in json.loads((mix / f"{src}_{m}" / "eval.json").read_text())}
          for m in texts}
    rows = []
    for u in uids:
        tiles = []
        for name, d in [("raw", mix / src)] + [(m, mix / f"{src}_{m}") for m in visual]:
            im = cv2.imread(str(d / "frames" / u / "0000.jpg"))
            im = cv2.resize(im, (TILE, TILE)) if im is not None else np.zeros((TILE, TILE, 3), np.uint8)
            _label(im, f"{u[-6:]} {name}")
            tiles.append(im)
        tiles.append(top_down(analysis.get(u, {}), oracle.get(u)))
        row = np.hstack(tiles)
        strip = np.full((22 * max(1, len(texts)) + 6, row.shape[1], 3), 255, np.uint8)
        for i, m in enumerate(texts):
            q = q0[m].get(f"{u}-0", "")
            cv2.putText(strip, f"{m}: {q}"[:150], (4, 18 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1,
                        cv2.LINE_AA)
        rows.append(np.vstack([row, strip]))
    width = max(r.shape[1] for r in rows)
    sheet = np.vstack([np.pad(r, ((0, 4), (0, width - r.shape[1]), (0, 0)), constant_values=255) for r in rows])
    path = mix / "injection_sheet.jpg"
    cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return path
