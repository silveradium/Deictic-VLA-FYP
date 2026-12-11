"""The gesture injection study's comparison across methods (docs/injection_study.md).

  python training/injection_report.py --check --mix data/navila_mix --methods "raw give_ray"   before training
  python training/injection_report.py --runs ../runs --prefix inj --mix data/navila_mix          after eval

--check refuses sets that are not comparable: different records or split from <src>/, missing frames, a
RxR replay set that is not English-only.

The report reads what training/jobs/injection.sh eval wrote (each eval folder's report.json, whose
"rows" hold every scored answer) and needs neither the model nor NaVILA:

- the main table: per method, the base model zero-shot on the method's input and the method's adapter
  on its own input (first decision, every record, pointing frames dropped, gesture removed, blind, RxR),
  with 95% bootstrap intervals over episodes;
- pairwise McNemar tests on the first decision's direction (adapters, seed 0);
- the first decision broken down by data/annotations/*.csv (in frame, distance band, candidates close
  together, target, gesture) and by the export's turn group;
- the RGB-D comparison, when deictic_depth_* runs exist, in its own table;
- top2.txt: the two best non-oracle methods, for the second seed.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

ORACLE = ("text_oracle", "text_oracle_odom")
FIELDS = ("in_frame", "distance", "candidates_close", "gesture", "target", "turn group")
N_BOOT = 2000


# --- check ---------------------------------------------------------------------------------------------

def check(mix: Path, src: str, methods: list[str]) -> list[str]:
    problems = []
    if not (mix / src / "train.json").exists():
        return [f"{mix / src}: not exported (make injection-data; RGB-D sets need DEPTH_SESSIONS=)"]
    ref = {s: sorted(r["video_id"] for r in json.loads((mix / src / f"{s}.json").read_text()))
           for s in ("train", "eval")}
    for m in methods:
        d = mix / f"{src}_{m}"
        if not d.exists():
            problems.append(f"{d.name}: missing (make injection-augment)")
            continue
        for s in ("train", "eval"):
            recs = json.loads((d / f"{s}.json").read_text())
            if sorted(r["video_id"] for r in recs) != ref[s]:
                problems.append(f"{d.name}/{s}.json: records differ from {src}/{s}.json")
            missing = [f for r in recs for f in r["frames"] if not (d / "frames" / f).exists()]
            if missing:
                problems.append(f"{d.name}: {len(missing)} frames missing, e.g. {missing[0]}")
    rxr = mix / "rxr_report.json"
    if not rxr.exists():
        problems.append("rxr_report.json missing (make rxr-replay)")
    elif json.loads(rxr.read_text()).get("languages kept") != ["en"]:
        problems.append("the RxR replay set is not English-only: make rxr-replay (default --languages en)")
    return problems


# --- statistics ------------------------------------------------------------------------------------------

def rate(values) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


def boot_ci(values: list[bool], seed: int = 0) -> tuple[float, float] | None:
    """95% percentile bootstrap interval of a proportion, resampling episodes."""
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(N_BOOT))
    return means[int(0.025 * N_BOOT)], means[int(0.975 * N_BOOT) - 1]


def mcnemar_p(a: dict[str, bool], b: dict[str, bool]) -> tuple[int, int, float]:
    """Exact two-sided McNemar on the episodes both have: (a right b wrong, a wrong b right, p)."""
    shared = a.keys() & b.keys()
    n10 = sum(a[e] and not b[e] for e in shared)
    n01 = sum(b[e] and not a[e] for e in shared)
    n = n10 + n01
    if n == 0:
        return n10, n01, 1.0
    k = min(n10, n01)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return n10, n01, min(1.0, p)


# --- loading -------------------------------------------------------------------------------------------

def annotations(folder: Path) -> dict[str, dict]:
    """uid -> fields; in_frame falls back to in_frame_auto where nobody filled it in."""
    out = {}
    for f in sorted(folder.glob("*.csv")) if folder.exists() else []:
        with open(f, newline="") as fh:
            for row in csv.DictReader(fh):
                row = {k: (v or "").strip() for k, v in row.items()}
                if not row.get("in_frame") and row.get("in_frame_auto"):
                    row["in_frame"] = row["in_frame_auto"] + " (auto)"
                out[row["uid"]] = row
    return out


def first_decisions(report: dict, variant: str) -> dict[str, dict]:
    rows = report["scores"].get(variant, {}).get("rows", [])
    return {r["episode"]: r for r in rows if r["step"] == 0}


def load_runs(runs: Path, prefix: str) -> tuple[dict, dict]:
    """adapters[(set, seed)] and base[set] -> report.json, found by name."""
    adapters, base = {}, {}
    for rep in sorted(runs.glob(f"{prefix}-*-s*-lora/eval/report.json")):
        r = json.loads(rep.read_text())
        seed = int(rep.parent.parent.name.rsplit("-s", 1)[1].split("-")[0])
        adapters[(r.get("deictic set", "deictic"), seed)] = r
    for rep in sorted((runs / f"{prefix}-base").glob("*/report.json")):
        r = json.loads(rep.read_text())
        key = rep.parent.name if rep.parent.name in ("rxr", "nogesture") else r.get("deictic set", "deictic")
        base[key] = r
    return adapters, base


# --- the report ------------------------------------------------------------------------------------------

def pct(x) -> str:
    return "-" if x is None else f"{100 * x:.1f}"


def pct_ci(values: list[bool]) -> str:
    if not values:
        return "-"
    lo, hi = boot_ci(values)
    return f"{100 * rate(values):.1f} [{100 * lo:.0f}-{100 * hi:.0f}]"


def summary_row(reports: list[dict]) -> dict:
    """One method's adapter numbers, averaged over its seeds where there are several."""
    def avg(get):
        vals = [v for v in (get(r) for r in reports) if v is not None]
        return sum(vals) / len(vals) if vals else None
    a = lambda r, v, k, part="first decision": r["scores"].get(v, {}).get(part, {}).get(k)  # noqa: E731
    return {
        "first dir": avg(lambda r: a(r, "adapter", "direction accuracy")),
        "angle": avg(lambda r: a(r, "adapter", "angle error deg (both turns)")),
        "type all": avg(lambda r: a(r, "adapter", "action type accuracy", "all records")),
        "ablate dir": avg(lambda r: a(r, "adapter-ablate", "direction accuracy")),
        "nogesture dir": avg(lambda r: a(r, "adapter-nogesture", "direction accuracy")),
        "blind dir": avg(lambda r: a(r, "adapter-blind", "direction accuracy")),
        "rxr type": avg(lambda r: a(r, "adapter-rxr", "action type accuracy", "all records")),
    }


def name_of(deictic_set: str, src: str) -> str:
    return deictic_set[len(src) + 1:] if deictic_set.startswith(src + "_") else deictic_set


def build(runs: Path, prefix: str, mix: Path, ann_dir: Path) -> tuple[str, list[str]]:
    adapters, base = load_runs(runs, prefix)
    ann = annotations(ann_dir)
    export = {e["uid"]: e for e in json.loads((mix / "deictic" / "export_report.json").read_text())["per episode"]} \
        if (mix / "deictic" / "export_report.json").exists() else {}
    summary = json.loads((mix / "injection_summary.json").read_text()) if (mix / "injection_summary.json").exists() else {}

    def meta(uid: str, field: str) -> str:
        if field == "turn group":
            return str(export.get(uid, {}).get("turn group", "?"))
        return ann.get(uid, {}).get(field) or "not annotated"

    L = ["# Gesture injection study", "",
         f"Runs `{prefix}-*` in `{runs}`. First decision = the first answer of each eval episode, the one "
         "made from the pointing alone. Percentages with a 95% bootstrap interval over episodes in brackets.", ""]
    top2 = []
    for src, title in (("deictic", "Main comparison"), ("deictic_depth", "RGB-D comparison (depth sessions only)")):
        def ours(s: str, src=src) -> bool:  # deictic_depth_* sets belong to the RGB-D table only
            return s.startswith(src + "_") and (src != "deictic" or not s.startswith("deictic_depth_"))

        sets = sorted({s for s, _ in adapters if ours(s)} | {s for s in base if ours(s)})
        if not sets:
            continue
        L += [f"## {title}", "",
              "| method | base zero-shot, first dir | adapter first dir (seed 0) | seeds | adapter first dir, mean "
              "| angle err deg | action type, all | first dir, pointing frames dropped | first dir, gesture removed "
              "| first dir, blind | RxR action type |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        ranking = []
        for s in sets:
            m = name_of(s, src)
            b = first_decisions(base[s], "base") if s in base else {}
            seeds = sorted(sd for st, sd in adapters if st == s)
            reps = [adapters[(s, sd)] for sd in seeds]
            a0 = first_decisions(adapters[(s, 0)], "adapter") if (s, 0) in adapters else {}
            row = summary_row(reps) if reps else {}
            ranking.append((m, row.get("first dir"), row.get("angle")))
            label = m + (" (oracle)" if m in ORACLE else "")
            angle = "-" if row.get("angle") is None else "%.1f" % row["angle"]
            cells = [label, pct_ci([r["dir_ok"] for r in b.values()]), pct_ci([r["dir_ok"] for r in a0.values()]),
                     ",".join(map(str, seeds)) or "-", pct(row.get("first dir")), angle, pct(row.get("type all")),
                     pct(row.get("ablate dir")), pct(row.get("nogesture dir")), pct(row.get("blind dir")),
                     pct(row.get("rxr type"))]
            L.append("| " + " | ".join(cells) + " |")
        n_eps = max((len(first_decisions(adapters[(s, 0)], "adapter")) for s in sets if (s, 0) in adapters), default=0)
        if n_eps:
            L += ["", f"{n_eps} eval episodes: one episode is {100 / n_eps:.1f} points. Methods whose intervals "
                      "overlap widely are not ranked by this table; see the McNemar tests."]
        if "rxr" in base and src == "deictic":
            r = base["rxr"]["scores"]["base-rxr"]["all records"]
            L += ["", f"RxR action type, base model: {pct(r.get('action type accuracy'))} ({r.get('n')} records)."]
        if src == "deictic":
            L += ["", "Gesture removed: the raw frames with the person under a symmetric grey box "
                      "(deictic/frames_noperson) and the original instruction, the same input for every method, so "
                      "a text method loses its sentence too. Blind: every frame grey, each method's own instruction "
                      "(a text method keeps its sentence). A method still well above chance with the gesture "
                      "removed reads the direction from the room, not the arm."]
            if "nogesture" in base:
                b = first_decisions(base["nogesture"], "base-nogesture")
                L += ["", f"Base model zero-shot, gesture removed: {pct_ci([r['dir_ok'] for r in b.values()])}."]
        L.append("")

        # pairwise tests, adapters seed 0
        firsts = {name_of(s, src): {e: r["dir_ok"] for e, r in first_decisions(adapters[(s, 0)], "adapter").items()}
                  for s in sets if (s, 0) in adapters}
        if len(firsts) > 1:
            names = list(firsts)
            L += ["### McNemar, first-decision direction, adapters seed 0", "",
                  "Cell: row right & column wrong / row wrong & column right, exact two-sided p.", "",
                  "| | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
            for x in names:
                cells = []
                for y in names:
                    if x == y:
                        cells.append("")
                        continue
                    n10, n01, p = mcnemar_p(firsts[x], firsts[y])
                    cells.append(f"{n10}/{n01} p={p:.2f}")
                L.append(f"| {x} | " + " | ".join(cells) + " |")
            L.append("")

        # breakdowns
        for field in FIELDS:
            groups = defaultdict(lambda: defaultdict(list))
            for s in sets:
                m = name_of(s, src)
                if (s, 0) in adapters:
                    for e, r in first_decisions(adapters[(s, 0)], "adapter").items():
                        groups[meta(e, field)][m].append(r["dir_ok"])
                if s in base and field == "in_frame":  # base zero-shot only where it matters most
                    for e, r in first_decisions(base[s], "base").items():
                        groups[meta(e, field)][m + " (base)"].append(r["dir_ok"])
            if not groups or set(groups) == {"not annotated"}:
                continue
            cols = sorted({c for g in groups.values() for c in g}, key=lambda c: (c.endswith("(base)"), c))
            L += [f"### First decision by {field}, direction correct (adapters, seed 0)", "", "| " + field + " | n | " + " | ".join(cols) + " |",
                  "|---|---|" + "---|" * len(cols)]
            for g in sorted(groups):
                n = max(len(v) for v in groups[g].values())
                L.append(f"| {g} | {n} | " + " | ".join(pct(rate(groups[g].get(c, []))) for c in cols) + " |")
            L.append("")

        if src == "deictic":
            ranked = sorted((r for r in ranking if r[0] not in ORACLE and r[1] is not None),
                            key=lambda r: (-r[1], r[2] if r[2] is not None else 1e9))
            top2 = [r[0] for r in ranked[:2]]
            if top2:
                L += [f"Second seed next for: {', '.join(top2)} (best first-decision direction, oracles left out).", ""]

    if summary.get("episodes"):
        e = summary["episodes"]
        L += ["## What MediaPipe saw (make injection-augment)", "",
              f"- Pointing episodes: {e.get('pointing')} of {e.get('episodes')}; no person in any pointing frame: "
              f"{e.get('no person in any pointing frame')}.",
              f"- Estimated vs oracle bearing: median error {e.get('est vs oracle bearing, median abs error deg')} deg, "
              f"{pct(e.get('est vs oracle, share within 30 deg'))}% within 30 deg.",
              f"- Hand search on pointing frames: {e.get('hand search')}."]
        gr = summary.get("give_ray", {})
        if gr:
            L.append(f"- give_ray frames from the hand: {gr.get('frames: hand', 0)}, from the forearm fallback: "
                     f"{gr.get('frames: forearm', 0)}.")
        L.append("")
    if not ann:
        L += ["No data/annotations/*.csv yet: the in-frame, distance and candidate breakdowns are missing "
              "(make injection-annotate).", ""]
    return "\n".join(L), top2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mix", type=Path, required=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--src", default="deictic")
    ap.add_argument("--methods", default="", help="space- or comma-separated (--check)")
    ap.add_argument("--runs", type=Path)
    ap.add_argument("--prefix", default="inj")
    ap.add_argument("--annotations", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "annotations")
    args = ap.parse_args()

    if args.check:
        methods = args.methods.replace(",", " ").split()
        problems = check(args.mix, args.src, methods)
        for p in problems:
            print("[check]", p)
        if problems:
            sys.exit(1)
        print(f"[check] {len(methods)} sets comparable to {args.src}/; RxR replay English-only")
        return
    if not args.runs:
        sys.exit("--runs is needed for the report")
    text, top2 = build(args.runs, args.prefix, args.mix, args.annotations)
    out = args.runs / f"{args.prefix}-report"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(text)
    (out / "top2.txt").write_text(" ".join(top2) + "\n")
    print(text)
    print(f"[report] {out}/report.md; second seed for: {' '.join(top2) or '-'}")


if __name__ == "__main__":
    main()
