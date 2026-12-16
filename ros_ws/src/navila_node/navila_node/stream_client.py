"""Client of training/streamvln/policy_server.py: StreamVLN in the format it was trained on.

One dialogue per episode, its memory lives on the server. Each request sends one new frame and gets the next (up to)
4 moves back; all of them are carried out before the next frame, and a STOP anywhere among them ends the episode.
"""

import time
from concurrent.futures import Future, ThreadPoolExecutor

import cv2
import numpy as np
import requests

from navila_go2.common.mid_level import (FORWARD, FORWARD_UNIT_M, STOP, TURN_LEFT, TURN_RIGHT, TURN_UNIT_DEG,
                                         MidLevelAction)

SYMBOLS = ["STOP", "↑", "←", "→"]  # index = StreamVLN action id
UNITS = {1: (FORWARD, FORWARD_UNIT_M), 2: (TURN_LEFT, TURN_UNIT_DEG), 3: (TURN_RIGHT, TURN_UNIT_DEG)}


def plan_moves(actions: list) -> list:
    """Action ids -> moves, repeats merged: [3, 3, 1, 0] -> turn right 30, forward 0.25, stop. Nothing after a stop."""
    moves = []
    for a in actions:
        if a == 0:
            return moves + [MidLevelAction(STOP, 0.0, SYMBOLS[0])]
        kind, unit = UNITS[a]
        if moves and moves[-1].kind == kind:
            moves[-1] = MidLevelAction(kind, moves[-1].value + unit, moves[-1].text + SYMBOLS[a])
        else:
            moves.append(MidLevelAction(kind, unit, SYMBOLS[a]))
    return moves


class StreamClient:
    def __init__(self, url: str, timeout: float):
        self.url, self.timeout = url.rstrip("/"), timeout
        self._pool = ThreadPoolExecutor(max_workers=1)  # in order: an old episode's frame never follows a new reset

    def _act(self, instruction: str, rgb: np.ndarray, first: bool):
        t0 = time.time()
        if first:
            # the training instructions are sentences; the prompt goes on right behind this one
            text = instruction if instruction[-1] in ".!?" else instruction + "."
            requests.post(f"{self.url}/reset", json={"instruction": text, "episode_id": f"{t0:.0f}"},
                          timeout=self.timeout).raise_for_status()
        ok, jpeg = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            raise RuntimeError("JPEG encoding failed")
        r = requests.post(f"{self.url}/act", data=jpeg.tobytes(), timeout=self.timeout)
        if not r.ok:
            raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        out = r.json()
        if not out["actions"]:
            raise RuntimeError(f"empty plan: {out}")
        return out["actions"], {"actions": out["actions"], "text": "".join(SYMBOLS[a] for a in out["actions"]),
                                "latency_s": out.get("generate_s", 0.0), "roundtrip_s": time.time() - t0}

    def act_async(self, instruction: str, rgb: np.ndarray, first: bool) -> Future:
        return self._pool.submit(self._act, instruction, rgb, first)
