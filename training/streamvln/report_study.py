"""The StreamVLN injection study's comparison (docs/injection_study.md), from eval_study.py's per_episode.jsonl.

  python training/streamvln/report_study.py --eval ../runs/sinj-eval --out ../runs/sinj-report --methods "raw give_ray"

The score is the first move (left / right / forward), decided from frame 0 alone. Groups:
  synthetic, unnamed   "go there" / "come here" in the unseen house: only the gesture says where. The main one
  synthetic, named     "go to that chair": the object may be found without the gesture
  S1-R1                23 real episodes of the training room
  S2-R2, S3-R2         real sessions of round 2 (sinj2), 23 and 28 test episodes
  multi-step, recovery SYN-v2's and SYN-v3's test sets (round 2), kept apart so the two groups above stay
                       comparable with round 1
  no pointing          named object, person not pointing: plain instructions still work
"Gesture removed" is the same masked frame and original instruction for every method. The synthetic test
episodes all come from one house, so the intervals say nothing about other houses.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from injection_report import mcnemar_p, pct_ci  # noqa: E402

MAIN = "synthetic, unnamed"
REAL = ("S1-R1", "S2-R2", "S3-R2")
GROUPS = (MAIN, "synthetic, named", *REAL, "multi-step (SYN-v2)", "recovery (SYN-v3)", "no pointing")


def group(e: dict) -> str:
    sub = e["subset"].split("/", 1)[1]
    if sub in REAL:
        return sub
    if sub.endswith("_v2"):
        return "multi-step (SYN-v2)"
    if sub.endswith("_v3"):
        return "recovery (SYN-v3)"
    if sub == "no_pointing":
        return "no pointing"
    return "synthetic, named" if e["named"] else MAIN


def load(folder: Path) -> dict[str, dict]:
    f = folder / "per_episode.jsonl"
    return {e["episode_id"]: e for e in map(json.loads, f.read_text().splitlines())} if f.exists() else {}


def right(eps: dict, g: str) -> dict[str, bool]:
    return {u: e["first"]["correct"] for u, e in eps.items() if group(e) == g}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eval", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--methods", required=True)
    ap.add_argument("--title", default="SYN-v1 + S1-R1")
    args = ap.parse_args()
    methods = args.methods.replace(",", " ").split()
    runs = {}
    for m in methods:
        for d in sorted(args.eval.glob(f"{m}-s*")):
            if d.name.endswith("-nogesture") or not load(d):
                continue
            runs[(m, int(d.name.rsplit("-s", 1)[1]))] = (load(d), load(args.eval / f"{d.name}-nogesture"))
    base = {m: load(args.eval / f"base-{m}") for m in methods}
    base_ng = load(args.eval / "base-nogesture")
    anyrun = next((r for r, _ in runs.values()), None) or next((b for b in base.values() if b), None)
    if not anyrun:
        sys.exit(f"no results in {args.eval}")

    L = [f"# Gesture injection study: StreamVLN on {args.title}", "",
         "First move correct (left / right / forward), percent, 95% bootstrap interval over episodes.", ""]
    for g in GROUPS:
        gold = [e["first"]["gt"] for e in anyrun.values() if group(e) == g]
        if not gold:
            continue
        top = max(set(gold), key=gold.count)
        L += [f"## {g} (n = {len(gold)})", "",
              f"Always answering {top}: {100 * gold.count(top) / len(gold):.1f}. Base model, gesture removed: "
              f"{pct_ci(list(right(base_ng, g).values()))}.", "",
              "| method | seed | base | adapter | adapter, gesture removed | wrong way | all actions |", "|---|---|---|---|---|---|---|"]
        for m in methods:
            seeds = sorted(s for mm, s in runs if mm == m)
            for s in seeds or [None]:
                a, ng = runs.get((m, s), ({}, {}))
                es = [e for e in a.values() if group(e) == g]
                steps = sum(e["n_actions"] for e in es)
                L.append(f"| {m}{' (oracle)' if m == 'text_oracle' else ''} | {'-' if s is None else s} | "
                         f"{pct_ci(list(right(base[m], g).values()))} | {pct_ci(list(right(a, g).values()))} | "
                         f"{pct_ci(list(right(ng, g).values()))} | "
                         + (f"{100 * sum(e['wrong_way'] for e in es) / len(es):.1f} | "
                            f"{100 * sum(e['action_acc'] * e['n_actions'] for e in es) / steps:.1f} |" if es else "- | - |"))
        L.append("")
        names = [m for m in methods if (m, 0) in runs]
        if g in (MAIN, *REAL) and len(names) > 1:
            L += ["McNemar, adapters seed 0: row right & column wrong / the reverse, exact two-sided p "
                  "(not corrected for the number of pairs).", "", "| | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
            for x in names:
                row = []
                for y in names:
                    n10, n01, p = mcnemar_p(right(runs[(x, 0)][0], g), right(runs[(y, 0)][0], g))
                    row.append("" if x == y else f"{n10}/{n01} p={p:.3f}")
                L.append(f"| {x} | " + " | ".join(row) + " |")
            L.append("")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.md").write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
