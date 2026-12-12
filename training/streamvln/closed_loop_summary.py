"""Summarise closed-loop runs (data_pipeline/synthetic/closed_loop.py), one column group per run.

  python3 training/streamvln/closed_loop_summary.py data/streamvln/closed_loop/base data/streamvln/closed_loop/run2

Only episodes that every given run finished are compared (so a partial run doesn't skew the comparison); the
count is in each row label. Metrics are defined in closed_loop.py's docstring. Standard library only.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

COLS = [("success", "success (STOP within 1 m)"), ("right_object", "stopped at the pointed object"),
        ("oracle", "reached within 1 m"), ("success_0.5", "success 0.5 m"), ("success_1.5", "success 1.5 m"),
        ("chose_target", "nearer target than other candidate"), ("stopped", "said STOP"), ("fell", "fell / hit"),
        ("d_goal", "median distance to goal (m)"), ("spl", "SPL")]
GROUPS = ["category", "condition", "block", "in_view", "near", "horizon"]


def load(d: Path) -> dict:
    out = {}
    for line in (d / "results.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["episode_id"]] = r
    return out


def stat(rows: list, key: str):
    vals = [r[key] for r in rows if r.get(key) is not None]
    if not vals:
        return None
    if key == "d_goal":
        return statistics.median(vals)
    return sum(float(v) for v in vals) / len(vals)


def main(dirs: list) -> str:
    runs = {Path(d).name: load(Path(d)) for d in dirs}
    common = set.intersection(*(set(r) for r in runs.values()))
    names = list(runs)
    lines = [f"# Closed-loop results: {', '.join(names)}", "",
             f"{len(common)} episodes finished by every run. "
             "Success = the model said STOP within 1 m of where the scripted route stops.", ""]

    def table(title, groups, cols):
        lines.extend([f"## {title}", "", "| | " + " | ".join(f"{n}: {c[1]}" for c in cols for n in names) + " |",
                      "|---" * (1 + len(cols) * len(names)) + "|"])
        for label, ids in groups:
            vals = []
            for key, _ in cols:
                for n in names:
                    v = stat([runs[n][i] for i in ids], key)
                    vals.append("" if v is None else f"{v:.2f}" if key in ("d_goal", "spl") else f"{v:.0%}")
            lines.append(f"| {label} ({len(ids)}) | " + " | ".join(vals) + " |")
        lines.append("")

    ref = runs[names[0]]
    all_ids = sorted(common)
    by_cat = defaultdict(list)
    for i in all_ids:
        by_cat[ref[i]["category"]].append(i)
    table("Overall", [("all", all_ids)] + sorted(by_cat.items()), COLS)
    pointing = [i for i in all_ids if ref[i]["category"] != "no_pointing"]
    short = [c for c in COLS if c[0] in ("success", "right_object", "oracle", "d_goal")]
    for g in GROUPS[1:]:
        groups = defaultdict(list)
        for i in pointing:
            groups[str(ref[i].get(g))].append(i)
        table(f"Pointing episodes by {g}", sorted(groups.items()), short)
    ends = defaultdict(lambda: defaultdict(int))
    for n in names:
        for i in all_ids:
            ends[n][runs[n][i]["end_reason"]] += 1
    lines.append("## How episodes ended")
    lines.append("")
    for n in names:
        lines.append(f"- {n}: " + ", ".join(f"{k} {v}" for k, v in sorted(ends[n].items())))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(main(sys.argv[1:]))
