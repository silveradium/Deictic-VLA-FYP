"""What the visual methods draw on a pointing frame (BGR, as cv2 reads it). Same colour and line width
for every overlay (configs/injection.yaml draw:), so the methods differ in geometry only."""

from __future__ import annotations

import cv2
import numpy as np

from data_pipeline.injection.geometry import to_edge
from data_pipeline.injection.landmarks import HAND_CONNECTIONS


def _pt(p) -> tuple[int, int]:
    return int(round(p[0])), int(round(p[1]))


def ray(img: np.ndarray, origin, through, cfg: dict, start=None) -> bool:
    """A line from `start` (default: origin) along origin -> through, to the frame edge."""
    h, w = img.shape[:2]
    end = to_edge(origin, through, w, h)
    if end is None:
        return False
    cv2.line(img, _pt(origin if start is None else start), _pt(end), tuple(cfg["color_bgr"]), cfg["thickness"],
             cv2.LINE_AA)
    return True


def hand_skeleton(img: np.ndarray, pts: np.ndarray, cfg: dict):
    for a, b in HAND_CONNECTIONS:
        cv2.line(img, _pt(pts[a]), _pt(pts[b]), tuple(cfg["skeleton_bgr"]), 1, cv2.LINE_AA)
    for p in pts:
        cv2.circle(img, _pt(p), 2, tuple(cfg["skeleton_bgr"]), -1, cv2.LINE_AA)


def dim_outside(img: np.ndarray, box, factor: float):
    """Darken everything outside box = (x0, y0, x1, y1) to `factor` brightness, in place."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    keep = img[y0:y1, x0:x1].copy()
    img[:] = (img.astype(np.float32) * factor).astype(np.uint8)
    img[y0:y1, x0:x1] = keep


def target_marker(img: np.ndarray, start, target_px, cfg: dict):
    """RGB-D: the ray from the fingertip to its floor hit, and the hit marked with a ring."""
    color, t = tuple(cfg["color_bgr"]), cfg["thickness"]
    cv2.line(img, _pt(start), _pt(target_px), color, t, cv2.LINE_AA)
    cv2.circle(img, _pt(target_px), 4 * t, color, t, cv2.LINE_AA)


def edge_arrow(img: np.ndarray, start, through, cfg: dict) -> bool:
    """RGB-D, target out of view: the ray to the frame edge, with an arrowhead there."""
    h, w = img.shape[:2]
    end = to_edge(start, through, w, h)
    if end is None:
        return False
    cv2.arrowedLine(img, _pt(start), _pt(end), tuple(cfg["color_bgr"]), cfg["thickness"], cv2.LINE_AA,
                    tipLength=min(0.3, 30.0 / max(np.linalg.norm(end - np.asarray(start)), 1.0)))
    return True
