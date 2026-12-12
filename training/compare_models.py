"""Side by side: NaVILA, StreamVLN and NaVIDA after the same fine-tuning (NaVILA run 2's records and
recipe), from each run's eval/report.json. Also adds 95% Wilson intervals and paired sign tests where
the numbers are small (23 first decisions).

  python training/compare_models.py --out ~/deictic/runs/comparison
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

RUNS = {
    "NaVILA-8B": "deictic-s1r1-dpqa-lora",
    "StreamVLN-7B": "streamvln-s1r1-dpqa-lora",
    "NaVIDA-3B": "navida-s1r1-dpqa-lora",
}
DEICTIC = ["base", "adapter", "adapter-ablate", "base-noperson", "adapter-noperson", "adapter-blind"]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, c - h), min(1, c + h))


def sign_test(b: int, c: int) -> float:
    """Exact two-sided McNemar (binomial on discordant pairs b vs c)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def first_rows(report: dict, v: str) -> dict:
    return {r["episode"]: r for r in report["scores"][v]["rows"] if r["step"] == 0}


def main():
    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, default=root / "runs")
    ap.add_argument("--out", type=Path, default=root / "runs" / "comparison")
    ap.add_argument("--tag", default="dpqa",
                    help="which runs: <family>-s1r1-<tag>-lora (dpqa: odometry stops, vstop: video stops)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    reports = {}
    for name, run in RUNS.items():
        run = run.replace("-dpqa-", f"-{args.tag}-")
        f = args.runs / run / "eval" / "report.json"
        if f.exists():
            reports[name] = json.loads(f.read_text())
    out = {"models": list(reports)}

    # first decision, per variant, with intervals
    table = {}
    for name, rep in reports.items():
        table[name] = {}
        for v in DEICTIC:
            if v not in rep["scores"]:
                continue
            fd = rep["scores"][v]["first decision"]
            rows = first_rows(rep, v)
            k = sum(r["dir_ok"] for r in rows.values())
            n = len(rows)
            table[name][v] = {"direction": fd["direction accuracy"], "k": k, "n": n, "ci95": wilson(k, n),
                              "exact": fd["exact answer"], "angle err": fd["angle error deg (both turns)"]}
    out["first decision"] = table

    # how much each model leans on the person: adapter vs noperson / blind, paired over episodes
    reliance = {}
    for name, rep in reports.items():
        a = first_rows(rep, "adapter")
        res = {}
        for v in ("adapter-noperson", "adapter-blind", "adapter-ablate"):
            if v not in rep["scores"]:
                continue
            b_ = first_rows(rep, v)
            both = [e for e in a if e in b_]
            lost = sum(a[e]["dir_ok"] and not b_[e]["dir_ok"] for e in both)
            gained = sum(b_[e]["dir_ok"] and not a[e]["dir_ok"] for e in both)
            res[v] = {"lost": lost, "gained": gained, "p (exact McNemar)": round(sign_test(lost, gained), 4),
                      "drop": round(rep["scores"]["adapter"]["first decision"]["direction accuracy"]
                                    - rep["scores"][v]["first decision"]["direction accuracy"], 4)}
        reliance[name] = res
    out["gesture reliance"] = reliance

    # model vs model on the adapter, paired over the same 23 episodes
    pairs = {}
    names = list(reports)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = first_rows(reports[names[i]], "adapter"), first_rows(reports[names[j]], "adapter")
            both = [e for e in a if e in b]
            x = sum(a[e]["dir_ok"] and not b[e]["dir_ok"] for e in both)
            y = sum(b[e]["dir_ok"] and not a[e]["dir_ok"] for e in both)
            pairs[f"{names[i]} vs {names[j]}"] = {"only first right": x, "only second right": y,
                                                  "p (exact McNemar)": round(sign_test(x, y), 4)}
    out["adapter vs adapter"] = pairs

    for key, v in (("all records", "adapter"), ("rxr", "adapter-rxr"), ("rxr base", "base-rxr")):
        out[key] = {n: rep["scores"][v]["all records"] for n, rep in reports.items() if v in rep["scores"]}
    out["dpqa"] = {n: {v: rep["scores"][v] for v in ("base-dpqa", "adapter-dpqa") if v in rep["scores"]}
                   for n, rep in reports.items()}
    out["by turn group"] = {n: rep["scores"]["adapter"].get("first decision by turn group") for n, rep in reports.items()}

    (args.out / "comparison.json").write_text(json.dumps(out, indent=1, default=str))
    pct = lambda x: "-" if x is None else f"{100 * x:.1f}%"  # noqa: E731
    lines = ["# Three models, same data, same recipe", "",
             "First decision direction accuracy (23 held-out episodes), 95% Wilson interval in brackets.", "",
             "| variant | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for v in DEICTIC:
        cells = []
        for n in names:
            t = table[n].get(v)
            cells.append("-" if not t else f"{pct(t['direction'])} ({t['k']}/{t['n']}; {pct(t['ci95'][0])}–{pct(t['ci95'][1])})")
        lines.append(f"| {v} | " + " | ".join(cells) + " |")
    lines += ["", "## Gesture reliance (paired over episodes, adapter vs treatment)", "",
              "| model | treatment | drop | lost | gained | p |", "|---|---|---|---|---|---|"]
    for n, res in reliance.items():
        for v, r in res.items():
            lines.append(f"| {n} | {v} | {pct(r['drop'])} | {r['lost']} | {r['gained']} | {r['p (exact McNemar)']} |")
    lines += ["", "## Adapter vs adapter (paired)", "", "| pair | only first right | only second right | p |", "|---|---|---|---|"]
    for k, r in pairs.items():
        lines.append(f"| {k} | {r['only first right']} | {r['only second right']} | {r['p (exact McNemar)']} |")
    (args.out / "comparison.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
