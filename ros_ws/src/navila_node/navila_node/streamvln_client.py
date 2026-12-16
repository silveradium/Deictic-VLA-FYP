"""Client of the trained StreamVLN policy server (training/streamvln/policy_server_fp16.py on feat/streamvln-real-train).

That server speaks StreamVLN's own real-robot protocol, not NaVILA's:

  POST /reset  {"instruction": ..., "episode_id": ...}   new episode: the server clears its streaming memory
  POST /act    body = one JPEG frame                      -> {"actions": [1, 1, 3, 0], "text": ..., "generate_s": ...}
  GET  /health                                            -> {"ok": true, "adapter": ..., ...}

The memory (KV cache, history frames) lives on the server, so each request carries only the current view, one per
chunk of actions: send a frame, carry out every action it returns, then send the next frame. Actions: 0 stop,
1 forward 25 cm, 2 left 15 deg, 3 right 15 deg. After a 0 the server answers [0] until the next reset.

Frames as in training (SYN-v1..v3 and the real sessions S1-S3): the whole 640x480 view, no square crop and no dome
cut. The training camera is 640x480 with fx 461 (about 69 deg wide), like the Orbbec.
"""

from __future__ import annotations

import time
from concurrent.futures import Future, ThreadPoolExecutor

import cv2
import numpy as np
import requests

from navila_go2.common.mid_level import FORWARD, STOP, TURN_LEFT, TURN_RIGHT, MidLevelAction

FRAME_SIZE = (640, 480)  # (width, height) of every training frame
FORWARD_M, TURN_DEG = 0.25, 15.0
KINDS = {0: STOP, 1: FORWARD, 2: TURN_LEFT, 3: TURN_RIGHT}
GLYPHS = {0: "STOP", 1: "↑", 2: "←", 3: "→"}


def to_streamvln_view(rgb: np.ndarray, cut_bottom: float = 0.0) -> np.ndarray:
    """The frame as StreamVLN was trained on it: whole view, 640x480 (cut_bottom only if you retrain with a cut)."""
    if cut_bottom > 0:
        rgb = rgb[: int(round(rgb.shape[0] * (1 - cut_bottom)))]
    if (rgb.shape[1], rgb.shape[0]) != FRAME_SIZE:
        rgb = cv2.resize(rgb, FRAME_SIZE, interpolation=cv2.INTER_AREA)
    return rgb


def merge_actions(ids: list[int]) -> list[MidLevelAction]:
    """StreamVLN's unit steps -> mid-level actions, runs of one kind merged (3 x forward = 75 cm), ending at a stop.

    Merging only saves the stop-and-start between unit steps: the controller closes the loop on odometry either way.
    """
    out: list[MidLevelAction] = []
    for a in ids:
        kind = KINDS.get(int(a))
        if kind is None:
            raise ValueError(f"unknown StreamVLN action {a!r} in {ids}")
        if kind == STOP:
            out.append(MidLevelAction(STOP, 0.0, "STOP"))
            break
        unit = FORWARD_M if kind == FORWARD else TURN_DEG
        if out and out[-1].kind == kind:
            out[-1].value += unit
        else:
            out.append(MidLevelAction(kind, unit, ""))
    for m in out:
        if m.kind != STOP:
            m.text = f"move forward {m.value * 100:.0f} cm" if m.kind == FORWARD else \
                f"turn {'left' if m.kind == TURN_LEFT else 'right'} {m.value:.0f} degree"
    return out


def encode_jpeg(rgb: np.ndarray, quality: int = 90) -> bytes:
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buf.tobytes()


class StreamVlnClient:
    """Blocking and async calls to the policy server; one request at a time, in order (the server is stateful)."""

    num_frames = 1  # frames per request, for the dashboard

    def __init__(self, url: str, timeout: float = 120.0):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self._pool = ThreadPoolExecutor(max_workers=1)  # one worker: a reset always lands before the next act
        self.info = None

    def wait_ready(self, max_wait: float = 900.0, poll: float = 2.0) -> dict:
        t0 = time.time()
        while True:
            try:
                r = requests.get(f"{self.url}/health", timeout=5)
                if r.ok:
                    self.info = r.json()
                    return self.info
            except requests.RequestException:
                pass
            if time.time() - t0 > max_wait:
                raise TimeoutError(f"StreamVLN server at {self.url} not reachable after {max_wait:.0f}s")
            time.sleep(poll)

    def reset(self, instruction: str, episode_id: str):
        r = requests.post(f"{self.url}/reset", json={"instruction": instruction, "episode_id": episode_id},
                          timeout=self.timeout)
        r.raise_for_status()

    def act(self, rgb: np.ndarray, reset: tuple[str, str] | None = None) -> tuple[list[int], dict]:
        """(action ids, reply); reset = (instruction, episode_id) starts a new episode first."""
        if reset is not None:
            self.reset(*reset)
        t0 = time.time()
        r = requests.post(f"{self.url}/act", data=encode_jpeg(rgb), headers={"Content-Type": "image/jpeg"},
                          timeout=self.timeout)
        out = r.json() if r.headers.get("Content-Type", "").startswith("application/json") else {}
        if not r.ok or "error" in out:
            raise RuntimeError(f"StreamVLN server: {out.get('error') or r.status_code}")
        out["roundtrip_s"] = time.time() - t0
        out["latency_s"] = out.get("generate_s", 0.0)
        actions = [int(a) for a in out.get("actions") or []]
        if not actions:
            raise ValueError(f"no actions in the reply: {out}")
        return actions, out

    def act_async(self, rgb: np.ndarray, reset: tuple[str, str] | None = None) -> Future:
        return self._pool.submit(self.act, rgb.copy(), reset)


def describe(ids: list[int]) -> str:
    return "".join(GLYPHS.get(a, "?") for a in ids)
