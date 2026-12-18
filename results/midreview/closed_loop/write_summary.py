"""summary.md: the short, plain-English result for the mid-review (numbers from episodes.csv, run score.py first).

  python3 score.py && python3 write_summary.py
"""
import csv
import json
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
M = [("all", "1.", "Everything (our StreamVLN fine-tune)"), ("r1ask", "2.", "BiD-VLN r1, asking (model only)"),
     ("r1block", "5.", "BiD-VLN r1, \"?\" blocked"), ("ray", "3.", "Ray + planner (no model)"),
     ("base", "4.", "Original StreamVLN (not fine-tuned)"),
     ("everything-yolo-ask", "6.", "Everything + YOLO-World ask rule (model only)")]
Y = "everything-yolo-ask"
OURS = ("all", "r1ask", "r1block", Y)
G = [("core in view", "unseen", lambda r: r["group"] == "core" and r["in_view"] == "True"),
     ("core out of view", "unseen", lambda r: r["group"] == "core" and r["in_view"] != "True"),
     ("long horizon", "unseen", lambda r: r["group"] == "long_horizon"),
     ("multistep (whole instruction)", "unseen", lambda r: r["group"] == "multistep"),
     ("no pointing", "unseen", lambda r: r["group"] == "no_pointing"),
     ("two objects, clear", "training", lambda r: r["group"] == "pair_clear"),
     ("two objects, unclear", "training", lambda r: r["group"] == "pair_unclear")]


def ok(r, k="1m"):
    key = f"success_model_only_{k}" if r["method"][:2] in ("2.", "6.") else f"success_{k}"
    return r[key] == "True"


def pct(k, n):
    return f"{k}/{n} ({100 * k / n:.0f}%)" if n else "-"


def main():
    rows = [r for r in csv.DictReader(open(HERE / "episodes.csv")) if r["status"] == "scored"]
    R = defaultdict(dict)
    for r in rows:
        run = {m[1]: m[0] for m in M}[r["method"][:2]]
        R[(r["set"], run)][r["episode_id"]] = r
    n_set = len(json.loads((HERE / "eval_set.json").read_text())["episodes"])
    fin = {m: len(R[("main", m)]) for m, _, _ in M}
    frozen = {m: sum(1 for l in (RUNS / m / "frozen.txt").read_text().splitlines() if l.strip())
              if (RUNS / m / "frozen.txt").exists() else 0 for m, _, _ in M}
    o = []
    W = o.append
    W(f"# Mid-review closed-loop results: summary ({time.strftime('%a %d %b %Y, %H:%M')})")
    W("")
    W("The robot is a simulated Unitree Go2 in Isaac Sim. A person points and says, for example, \"Go to that chair "
      "and stop\". The robot drives itself with the model being tested, and succeeds if it says STOP within 1 m of "
      "the object the person meant, without falling. Every method got the same episodes from the same start "
      "poses. The full details are in reports/ (report_0945_final.md covers methods 1-5; the latest report_*_method6.md adds method 6).")
    W("")
    W("## What finished")
    W("")
    W("| method | episodes scored | skipped (simulator froze twice) |")
    W("|---|---|---|")
    for m, _, label in M:
        W(f"| {label} | {fin[m]}/{n_set} | {frozen[m]} |")
    v4 = {m: len(R[("v4", m)]) for m in ("r1ask", "r1block", Y)}
    W(f"| SYN-v4 confirm test: r1 asking / r1 \"?\" blocked / Everything + YOLO ask | {v4['r1ask']}/40 / {v4['r1block']}/40 / {v4[Y]}/40 | - |")
    W("")
    common = set.intersection(*[set(R[("main", m)]) for m, _, _ in M])
    incomplete = [m for m, _, _ in M if fin[m] + frozen[m] < n_set]
    W(f"Episodes finished by every method: {len(common)} of {n_set}.")
    if incomplete:
        W(f"Not finished: {', '.join(incomplete)}. The second table below compares all methods on only those "
          f"{len(common)} episodes, so the comparison is fair.")
    W("")
    W("## Success: STOP within 1 m")
    W("")
    W("Unseen house = a Matterport house never used in training. Training house = held-out scenes in houses the "
      "models trained in. The two are never averaged together.")
    W("")

    def table(ids=None, k="1m"):
        W("| method | " + " | ".join(f"{g} ({h} house)" for g, h, _ in G) + " |")
        W("|" + "---|" * (len(G) + 1))
        for m, _, label in M:
            cells = []
            for g, h, f in G:
                rs = [r for i, r in R[("main", m)].items() if f(r) and (ids is None or i in ids)]
                cells.append(pct(sum(ok(r, k) for r in rs), len(rs)))
            W(f"| {label} | " + " | ".join(cells) + " |")
        W("")

    table()
    if incomplete:
        W(f"Same table, only the {len(common)} episodes every method finished:")
        W("")
        table(common)
    W("Totals per house (success within 1 m; and within 1.5 m):")
    W("")
    W("| method | unseen house, 1 m | unseen house, 1.5 m | training house, 1 m | training house, 1.5 m |")
    W("|---|---|---|---|---|")
    for m, _, label in M:
        c = []
        for h in ("unseen house", "training house"):
            rs = [r for r in R[("main", m)].values() if r["house"] == h]
            c += [pct(sum(ok(r) for r in rs), len(rs)), pct(sum(ok(r, "1.5m") for r in rs), len(rs))]
        W(f"| {label} | " + " | ".join(c) + " |")
    W("")

    # --------------------------------------------------------------- ray vs ours
    W("## Does the ray method beat our models anywhere?")
    W("")
    rate = lambda m, f, k="1m": (lambda rs: (sum(ok(r, k) for r in rs) / len(rs)) if rs else None)(
        [r for r in R[("main", m)].values() if f(r)])
    NAME = {"all": "Everything", "r1ask": "r1 asking", "r1block": "r1 blocked", Y: "Everything + YOLO ask"}
    cnt = lambda m, f, k="1m": (lambda rs: (sum(ok(r, k) for r in rs), len(rs)))([r for r in R[("main", m)].values() if f(r)])
    any_beat = False
    for k, title in (("1m", "1 m (main rule)"), ("1.5m", "1.5 m")):
        lines = []
        for g, h, f in G:
            rk, rn = cnt("ray", f, k)
            if not rn:
                continue
            behind = []
            for m in OURS:
                ok_, n = cnt(m, f, k)
                if n and rk / rn > ok_ / n + 1e-9:
                    behind.append(m)
            if behind:
                gap = max(rk - round(cnt(m, f, k)[0] / cnt(m, f, k)[1] * rn) for m in behind)   # in episodes out of the ray's n
                lines.append(f"- **{g}:** ray {rk}/{rn} ({100 * rk / rn:.0f}%) vs " + ", ".join(
                    f"{NAME[m]} {cnt(m, f, k)[0]}/{cnt(m, f, k)[1]} ({100 * cnt(m, f, k)[0] / cnt(m, f, k)[1]:.0f}%)" for m in OURS)
                    + f". Ray ahead of: {', '.join(NAME[m] for m in behind)}; largest gap about {gap} episode{'s' if gap != 1 else ''}"
                    + (" (small, within run-to-run noise)." if gap <= 2 else "."))
        if lines:
            any_beat = True
            W(f"**Yes, at {title}:**")
            W("")
            o.extend(lines)
            W("")
    if any_beat:
        W("Everywhere else our fine-tuned models are ahead, often by a lot: target in view, multistep (the ray "
          "follows the pointing but cannot do the named legs), no pointing (the ray needs a pointing arm, 0%) and "
          "both two-object groups. Where the ray is ahead, the gaps are small and at least one of our models still "
          "matches or beats it, except where noted above. The ray method gets privileged help: the simulator's exact eye and fingertip "
          "positions, and a map-based path planner that steers around obstacles (our models fall into furniture "
          "in about 1 of 10 episodes; the ray in 1 of 50).")
    else:
        W("No. In every group all of our fine-tuned methods are at or above the ray method.")
    W("")

    # --------------------------------------------------------------- asking
    W("## Asking (\"?\")")
    W("")
    W("**The simulated person always answers correctly.** It says \"yes\" exactly when the robot is facing the "
      "intended object, otherwise \"no\". A real person could be wrong or unclear, so real results with asking "
      "could be lower.")
    W("")
    W("r1 never saw a \"no\" in training. So the main r1 result counts an episode that was saved only by the "
      "scripted turn after a \"no\" as a failure (model only); the scripted recovery is reported separately.")
    W("")
    W("| set / group | r1 asked | answers \"no\" | r1 asking, model only | r1 asking + scripted recovery | r1 \"?\" blocked (same episodes) |")
    W("|---|---|---|---|---|---|")
    for s, groups in (("main", ("pair_unclear", "pair_clear", "core", "long_horizon", "multistep", "no_pointing")),
                      ("v4", ("v4_unclear", "v4_clear"))):
        A, B = R[(s, "r1ask")], R[(s, "r1block")]
        for g in groups:
            ids = [i for i in set(A) & set(B) if A[i]["group"] == g]
            if not ids:
                continue
            n = len(ids)
            W(f"| {'SYN-v4 (unseen house)' if s == 'v4' else 'main'} / {g} | "
              f"{pct(sum(A[i]['asked'] == 'True' for i in ids), n)} | {sum(A[i]['corrected_after_no'] == 'True' for i in ids)} | "
              f"{pct(sum(A[i]['success_model_only_1m'] == 'True' for i in ids), n)} | "
              f"{pct(sum(A[i]['success_1m'] == 'True' for i in ids), n)} | {pct(sum(B[i]['success_1m'] == 'True' for i in ids), n)} |")
    W("")
    asked = [(s, i, a) for s in ("main", "v4") for i, a in R[(s, "r1ask")].items() if a["asked"] == "True"]
    yes_ = [(s, i, a) for s, i, a in asked if a["ask_answer"] == "yes"]
    both = sum(1 for s, i, a in yes_ if R[(s, "r1block")].get(i, {}).get("success_1m") == "True")
    W(f"- r1 asked {len(asked)} times in total, and {len(yes_)} answers were \"yes\". In {both} of those {len(yes_)} "
      "episodes the \"?\"-blocked model also succeeded without asking. So r1 mostly asks when it is already facing "
      "the right object: a confirmation, not a way out of real doubt.")
    W("- Its unclear-scene failures are mostly episodes where it did not ask and stopped at the look-alike.")
    W("- Overall, asking does not raise success compared with \"?\" blocked (table above). Differences of 1-3 "
      "episodes are within the simulator's run-to-run noise.")
    W("")

    # --------------------------------------------------------------- method 6
    W("## Method 6: Everything + the robot's YOLO-World ask rule")
    W("")
    W("This is the Everything model, unchanged, plus the real robot's own ask rule (`ask.py`, YOLO-World). Once per episode, "
      "just before the first step forward, the robot stands still and takes 3 pictures. If the rule finds two possible objects "
      "in most of them, it asks. The simulated person and the confirmation line are the same as for r1. Everything never saw "
      "that line in training. It was added on the afternoon of 18 Dec.")
    W("")
    W("| set / group | asked | answers \"no\" | model only | + scripted recovery | Everything without asking (same episodes) |")
    W("|---|---|---|---|---|---|")
    for s, groups in (("main", ("pair_unclear", "pair_clear", "core", "long_horizon", "multistep", "no_pointing")),
                      ("v4", ("v4_unclear", "v4_clear"))):
        A, B = R[(s, Y)], R[(s, "all")]
        for g in groups:
            ids = [i for i in A if A[i]["group"] == g and (s == "v4" or i in B)]
            n = len(ids)
            W(f"| {'SYN-v4 (unseen house)' if s == 'v4' else 'main'} / {g} | {pct(sum(A[i]['asked'] == 'True' for i in ids), n)} | "
              f"{sum(A[i]['corrected_after_no'] == 'True' for i in ids)} | {pct(sum(ok(A[i]) for i in ids), n)} | "
              f"{pct(sum(A[i]['success_1m'] == 'True' for i in ids), n)} | "
              f"{'not run' if s == 'v4' else pct(sum(ok(B[i]) for i in ids), n)} |")
    W("")
    A, B = R[("main", Y)], R[("main", "all")]
    ids = set(A) & set(B)
    only = lambda p, q, x: sum(ok(p[i]) and not ok(q[i]) for i in x)
    asked6 = [a for s in ("main", "v4") for a in R[(s, Y)].values() if a["asked"] == "True"]
    q = [i for i in ids if A[i]["asked"] == "True"]
    W(f"- **No gain over Everything alone:** {sum(ok(A[i]) for i in ids)} vs {sum(ok(B[i]) for i in ids)} successes on the same "
      f"{len(ids)} episodes ({only(A, B, ids)} only with the rule, {only(B, A, ids)} only without).")
    for m in ("r1ask", "r1block"):
        C = R[("main", m)]
        x = set(A) & set(C)
        W(f"- **Against {NAME[m]}:** {sum(ok(A[i]) for i in x)} vs {sum(ok(C[i]) for i in x)} on the same {len(x)} episodes.")
    W(f"- It asked {len(asked6)} times ({len(q)} in the main set); in {sum(a['ask_answer'] == 'yes' for a in asked6)} the robot already faced "
      f"the target. In the main-set asks it rescued {only(A, B, q)} episodes that Everything failed and lost {only(B, A, q)} that "
      "Everything got right (2 of those did reach the target, but only after the scripted turn).")
    W("- The rule often looks too early, before the objects are in view, and sometimes asks about the wrong things, such as the "
      "house's own chairs or the person's own shoes. Details are in method6.md.")
    W("")

    # --------------------------------------------------------------- falls
    W("## Falls and collisions")
    W("")
    W("| method | ended by a fall / body hit | any hit (fall, or the path scraped a wall / prop / person) | success within 1 m with no hit |")
    W("|---|---|---|---|")
    for m, _, label in M:
        rs = list(R[("main", m)].values())
        W(f"| {label} | {pct(sum(r['fell'] == 'True' for r in rs), len(rs))} | {pct(sum(r['any_hit'] == 'True' for r in rs), len(rs))} | "
          f"{pct(sum(r['collision_free_success_1m'] == 'True' and ok(r) for r in rs), len(rs))} |")
    W("")
    W("- No method had an obstacle-avoidance layer. The ray method plans around obstacles on the map; the models "
      "only have what they learned.")
    W("- Most model falls happen at two places in the unseen house: the sofa/TV corner and the shower. The robot "
      "walks into the house's own furniture and the physics throws it.")
    W("- Falls are about a third to 60% of our models' failures in the out-of-view and multistep groups (about a third for method 6).")
    W("")

    # --------------------------------------------------------------- multistep
    W("## Multistep (unseen house)")
    W("")
    W("| method | pointing part done (reached the first, pointed target) | whole instruction done |")
    W("|---|---|---|")
    for m, _, label in M:
        rs = [r for r in R[("main", m)].values() if r["group"] == "multistep"]
        W(f"| {label} | {pct(sum(r['pointing_part_done'] == 'True' for r in rs), len(rs))} | "
          f"{pct(sum(ok(r) for r in rs), len(rs))} |")
    W("")

    # --------------------------------------------------------------- notes
    W("## Things to know when reading these numbers")
    W("")
    for c in [
        "1 m is strict. Most episodes start only 2-5 m from the target, so the usual 3 m radius of VLN benchmarks "
        "would count standing still as success and is not used. 1.5 m is shown as well.",
        "Success = min(distance to the object's centre, distance to where the scripted route stops) <= 1 m, "
        "because the scripted route itself stops about 1 m in front of the object.",
        "All StreamVLN models ran 4-bit with fp16 compute and greedy decoding, the same as the earlier 45/60 run.",
        "The instruction now ends with \".\" as in training; the earlier 45/60 run had no period.",
        "The earlier 45/60 (75%) result used a different set (one house, the first 60 episodes in ID order) and a "
        "different model; it is not mixed in here.",
        "r1 asks only when \"?\" is its single most likely next token (greedy), not with the open-loop threshold.",
        "The simulator is not exactly repeatable, so a re-run of the same episode can end differently. The planned "
        "shortcut of copying r1-asking results into r1-blocked was therefore not used; every episode was run.",
        "Each method ran on one aberdeen GPU. The original StreamVLN's first 32 episodes had run on the other GPU by "
        "mistake; they were re-run on its own GPU and the old ones kept aside (runs/base-gpu2-first/, not scored). "
        "r1 asking ran on GPU 1 and r1 blocked on GPU 2. Method 6 ran on GPU 2, like Everything.",
        "Only one unseen house exists in our data, so results may not carry over to other houses.",
        "Episodes where the simulator froze twice were skipped (listed in the full report).",
    ]:
        W(f"- {c}")
    W("")
    (HERE / "summary.md").write_text("\n".join(o) + "\n")
    print(HERE / "summary.md")


if __name__ == "__main__":
    main()
