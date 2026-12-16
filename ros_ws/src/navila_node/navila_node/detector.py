"""Client of the YOLO-World server (scripts/yoloworld_server.py) for the "This one?" check (ask.py).

Adds each box's colours, measured from its pixels: YOLO-World itself called Roxy's yellow bins grey and brown.
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor

import cv2
import numpy as np
import requests


def colours_of(rgb: np.ndarray, xyxy, share: float = 0.3) -> list[str]:
    """Every colour that covers at least `share` of the middle of the box (the edges are mostly background)."""
    x0, y0, x1, y1 = xyxy
    w, h = x1 - x0, y1 - y0
    patch = rgb[max(0, int(y0 + 0.2 * h)): int(y1 - 0.2 * h) + 1, max(0, int(x0 + 0.2 * w)): int(x1 - 0.2 * w) + 1]
    if patch.size == 0:
        return []
    hsv = cv2.cvtColor(np.ascontiguousarray(patch), cv2.COLOR_RGB2HSV).reshape(-1, 3).astype(int)
    hue, sat, val = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    vivid = (sat > 100) & (val > 60)
    warm = (hue < 18) | (hue > 165)
    masks = {
        "red": vivid & ((hue < 6) | (hue > 172)),
        "orange": vivid & (hue >= 5) & (hue < 18) & (val > 140),
        "yellow": vivid & (hue >= 18) & (hue < 35),
        "green": vivid & (hue >= 35) & (hue < 85),
        "blue": vivid & (hue >= 85) & (hue < 130),
        "purple": vivid & (hue >= 130) & (hue < 160),
        "pink": (sat > 50) & (val > 120) & (hue >= 155) & (hue <= 175),
        "brown": warm & (sat > 40) & (val > 25) & (val <= 150),
        "black": val <= 55,
        "white": (sat < 60) & (val > 130),
        "grey": (sat < 60) & (val > 55) & (val <= 170),
    }
    return [name for name, m in masks.items() if m.mean() >= share]


class DetectorClient:
    def __init__(self, url: str, timeout: float = 3.0):
        self.url = url.rstrip("/")
        self.timeout = timeout  # s: Roxy stands still meanwhile, so give up soon and walk on
        self._pool = ThreadPoolExecutor(max_workers=1)

    def health(self) -> dict:
        r = requests.get(f"{self.url}/health", timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def detect(self, rgb: np.ndarray, classes: list[str]) -> dict:
        ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            raise RuntimeError("JPEG encoding failed")
        r = requests.post(f"{self.url}/detect", params={"classes": ",".join(classes)}, data=buf.tobytes(),
                          headers={"Content-Type": "image/jpeg"}, timeout=self.timeout)
        out = r.json() if r.headers.get("Content-Type", "").startswith("application/json") else {}
        if not r.ok or "boxes" not in out:
            raise RuntimeError(f"detector: {out.get('error') or r.status_code}")
        for b in out["boxes"]:
            b["colours"] = colours_of(rgb, b["xyxy"])
        return out

    def detect_async(self, rgb: np.ndarray, classes: list[str]) -> Future:
        return self._pool.submit(self.detect, rgb.copy(), classes)
