"""What NaVIDA and StreamVLN share with NaVILA: the same training records, the same frame sampling
and the same scoring, so the three models differ only in the model.

Training records are exactly NaVILA run 2's (runs/deictic-s1r1-dpqa-lora): deictic/train.json twice,
plus the rxr_replay_subset.json and dp_qa_subset.json that run wrote, 5347 records. Each record keeps
NaVILA's answer text ("The next action is turn left 45 degree."), and every model's answer is turned
back into that text before scoring (to_navila_*), so eval_navila.score scores all three the same way.

No torch or model imports here: this file loads in any of the three conda envs.
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

NAV, QA = "nav", "qa"
QA_PROMPT = ("Imagine you are a robot. You have been given a video of historical observations {history}, "
             "and current observation {current}. {question}")  # navila_lora.QA_PROMPT, image tokens per model

_ACT = re.compile(r"(turn left|turn right|move forward|forward)\s*(\d+(?:\.\d+)?)", re.I)


# --- records -----------------------------------------------------------------------------------------

def training_records(mix: Path, navila_run: Path, deictic_repeat: int = 2, seed: int = 0) -> list[dict]:
    """[{kind, text, answer (NaVILA text), frames (absolute paths), source}], shuffled with seed."""
    out = []
    deictic = json.loads((mix / "deictic" / "train.json").read_text())
    for _ in range(deictic_repeat):
        out += [rec(r, mix / "deictic" / "frames", NAV, "deictic") for r in deictic]
    rxr = json.loads((navila_run / "rxr_replay_subset.json").read_text())
    out += [rec(r, mix / "rxr", NAV, "rxr_replay") for r in rxr]
    dpqa = navila_run / "dp_qa_subset.json"
    if dpqa.exists():
        out += [rec(r, mix / "dp_qa" / "frames", QA, "dp_qa") for r in json.loads(dpqa.read_text())]
    random.Random(seed).shuffle(out)
    return out


def rec(r: dict, folder: Path, kind: str, source: str) -> dict:
    return {"kind": kind, "text": r["q"], "answer": r["a"], "frames": [str(folder / f) for f in r["frames"]],
            "source": source, "video_id": r["video_id"]}


def uniform_sample_with_ends(data: list, n: int) -> list:
    """NaVIDA's sampler (src/train/train.py): n items, first and last kept, no repeats when len <= n."""
    if len(data) <= n:
        return list(data)
    return [data[round(i * (len(data) - 1) / (n - 1))] for i in range(n)]


def resample_exact(data: list, n: int) -> list:
    """Exactly n items spread over data, repeating when it is short (StreamVLN's memory wants num_history)."""
    if not data:
        return []
    return [data[min(len(data) - 1, int(i * len(data) / n))] for i in range(n)]


# --- answer formats ----------------------------------------------------------------------------------

def parse_navila_answer(text: str) -> tuple[str, float]:
    """("stop"|"turn_left"|"turn_right"|"forward", value in deg or cm) from NaVILA's answer text."""
    t = text.lower()
    if "stop" in t:
        return "stop", 0.0
    m = _ACT.search(t)
    if not m:
        raise ValueError(f"not an action: {text!r}")
    kind = {"turn left": "turn_left", "turn right": "turn_right"}.get(m.group(1), "forward")
    return kind, float(m.group(2))


def navila_text(kind: str, value: float) -> str:
    v = int(round(value))
    if kind == "stop":
        return "I think I should stop because I have finished the instruction."
    if kind == "forward":
        return f"The next action is move forward {v} cm."
    return f"The next action is turn {'left' if kind == 'turn_left' else 'right'} {v} degree."


# NaVIDA: "turn left 45 degree" / "forward 75 cm" / "stop" (src/data/prepare_training_data.py)
def to_navida(answer: str) -> str:
    kind, v = parse_navila_answer(answer)
    if kind == "stop":
        return "stop"
    if kind == "forward":
        return f"forward {int(round(v))} cm"
    return f"turn {'left' if kind == 'turn_left' else 'right'} {int(round(v))} degree"


def navida_to_navila(text: str) -> str:
    """The first sub-action of a NaVIDA answer ("turn left 30 degree, forward 50 cm") as NaVILA text.

    Unreadable answers become forward 25 cm, NaVILA's own fallback (mid_level.parse_navila_output)."""
    first = re.sub(r"</?answer>", "", text).split(",")[0].strip().lower()
    if "stop" in first:
        return navila_text("stop", 0)
    m = _ACT.search(first)
    if not m:
        return navila_text("forward", 25)
    kind = {"turn left": "turn_left", "turn right": "turn_right"}.get(m.group(1), "forward")
    return navila_text(kind, float(m.group(2)))


# StreamVLN: one symbol per primitive, ← → 15 degrees, ↑ 25 cm, STOP (streamvln/dataset/vln_action_dataset.py)
SYMBOL = {"turn_left": "←", "turn_right": "→", "forward": "↑"}
UNIT = {"turn_left": 15.0, "turn_right": 15.0, "forward": 25.0}


def to_streamvln(answer: str) -> str:
    kind, v = parse_navila_answer(answer)
    if kind == "stop":
        return "STOP"
    return SYMBOL[kind] * max(1, int(round(v / UNIT[kind])))


def streamvln_to_navila(text: str) -> str:
    """The leading run of one primitive in a StreamVLN answer as one NaVILA action: "→→→↑" -> turn right 45.

    StreamVLN plans four primitives per observation; the first run is the next move, which is what the
    other two models answer and what the gold holds."""
    t = text.strip()
    for sym in ("STOP", "←", "→", "↑"):
        t = t.replace(sym, f" {sym} ")
    toks = [s for s in t.split() if s in ("STOP", "←", "→", "↑")]
    if not toks:
        return navila_text("forward", 25)
    if toks[0] == "STOP":
        return navila_text("stop", 0)
    n = 1
    while n < len(toks) and toks[n] == toks[0]:
        n += 1
    kind = {v: k for k, v in SYMBOL.items()}[toks[0]]
    return navila_text(kind, n * UNIT[kind])


if __name__ == "__main__":  # self-check of the converters
    for a in ("The next action is turn left 45 degree.", "The next action is move forward 75 cm.",
              "I think I should stop because I have finished the instruction.", "The next action is turn right 15 degree."):
        assert navida_to_navila(to_navida(a)) == a, a
        assert streamvln_to_navila(to_streamvln(a)) == a, a
    assert streamvln_to_navila("→→↑↑") == "The next action is turn right 30 degree."
    assert navida_to_navila("turn left 30 degree, forward 50 cm") == "The next action is turn left 30 degree."
    print("converters ok")
