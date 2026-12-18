"""threshold_test.md + threshold_episodes.csv: BiD-VLN r1 with ask threshold 0.15 against r1 asking (greedy) and r1
with "?" blocked, on the same episodes. Reads episodes.csv for the two earlier runs and does not change it.

  python3 threshold.py          (any time: scores what is finished)
Hand-written findings come from threshold_notes.md if it exists.
"""
import csv
import json
import time
from pathlib import Path

import score as S

HERE = Path(__file__).resolve().parent
LOW, ASK, BLOCK = "r1ask-low", "r1ask", "r1block"
NAME = {ASK: "r1 asking, as before (\"?\" must be the top choice)", BLOCK: "r1 with \"?\" blocked",
        LOW: "**r1, ask threshold 0.15 (new)**"}
PRE = {"2.": ASK, "5.": BLOCK}
T = lambda v: v in (True, "True")
ok = lambda r: T(r["success_model_only_1m"])
R = {}
for r in csv.DictReader(open(HERE / "episodes.csv")):
    if r["status"] == "scored" and r["method"][:2] in PRE:
        R.setdefault((r["set"], PRE[r["method"][:2]]), {})[r["episode_id"]] = r
new, todo = [], {}
for s, f, sub in (("main", "eval_set.json", ""), ("v4", "eval_v4.json", "v4-")):
    eps = json.loads((HERE / f).read_text())["episodes"]
    specs, d = S.load_specs(eps), HERE / "runs" / f"{sub}{LOW}"
    res = ({j["episode_id"]: j for j in map(json.loads, filter(str.strip, (d / "results.jsonl").read_text().splitlines()))}
           if (d / "results.jsonl").exists() else {})
    R[(s, LOW)] = {}
    for e in eps:
        p, spot = d / "episodes" / f"{e['episode_id']}.json", None
        det = json.loads(p.read_text()) if p.exists() else None
        if e["group"] == "pair_unclear":
            twin = next(x for x in eps if x.get("pair_id") == e["pair_id"] and x["group"] == "pair_clear")
            spot = specs[twin["episode_id"]]["goal"]["xy"]
        r = S.score(e, specs[e["episode_id"]], res.get(e["episode_id"]), det, spot)
        r.update(set=s, method=LOW, why_failed=None if r.get("success_1m") else S.reason(r))
        if r["status"] == "scored":
            dec = next((x for x in det["decisions"] if x.get("decision")), {})
            r.update(p_ask_at_decision=dec.get("p_ask"),
                     asked_because=None if not r["asked"] else "threshold" if dec.get("ask_by_threshold") else "top choice")
            R[(s, LOW)][e["episode_id"]] = r
        new.append(r)
    todo[s] = (len(R[(s, LOW)]), len(eps))
keys = list(dict.fromkeys(k for r in new for k in r))
with open(HERE / "threshold_episodes.csv", "w", newline="") as f:
    w = csv.DictWriter(f, keys)
    w.writeheader()
    w.writerows(new)

pct = lambda k, n: f"{k}/{n} ({100 * k / n:.0f}%)" if n else "-"
G = [("core in view", lambda r: r["group"] == "core" and T(r["in_view"])),
     ("core out of view", lambda r: r["group"] == "core" and not T(r["in_view"])),
     ("long horizon", lambda r: r["group"] == "long_horizon"), ("multistep", lambda r: r["group"] == "multistep"),
     ("no pointing", lambda r: r["group"] == "no_pointing"), ("two objects, clear", lambda r: r["group"] == "pair_clear"),
     ("two objects, unclear", lambda r: r["group"] == "pair_unclear"), ("**all main**", lambda r: r["set"] == "main"),
     ("SYN-v4 clear", lambda r: r["group"] == "v4_clear"), ("SYN-v4 unclear", lambda r: r["group"] == "v4_unclear")]
MS = (ASK, BLOCK, LOW)
common = {s: set.intersection(*[set(R[(s, m)]) for m in MS]) for s in ("main", "v4")}
rows = {m: [R[(s, m)][i] for s in common for i in sorted(common[s])] for m in MS}
o = []
W = o.append
W("# Closed-loop test: BiD-VLN r1 with a lower ask threshold (0.15)\n")
W(f"Written {time.strftime('%a %d %b %Y, %H:%M')}. New run: {todo['main'][0]}/{todo['main'][1]} main episodes and "
  f"{todo['v4'][0]}/{todo['v4'][1]} SYN-v4 episodes scored. Success = STOP within 1 m, no fall, the model's own work "
  "(an episode saved by the scripted turn after a \"no\" counts as a fail).\n")
if (HERE / "threshold_notes.md").exists():
    W((HERE / "threshold_notes.md").read_text().strip() + "\n")
W("## Success, on the episodes all three runs finished\n")
W("| group | " + " | ".join(NAME[m] for m in MS) + " |\n|---|---|---|---|")
for g, f in G:
    W(f"| {g} | " + " | ".join(pct(sum(ok(r) for r in rows[m] if f(r)), sum(1 for r in rows[m] if f(r))) for m in MS) + " |")
W("| falls (main + SYN-v4) | " + " | ".join(pct(sum(T(r["fell"]) for r in rows[m]), len(rows[m])) for m in MS) + " |")
W("\n## How often it asked\n")
W(f"| group | {NAME[ASK]} | {NAME[LOW]} | of those only because of the threshold |\n|---|---|---|---|")
for g, f in G:
    a, b = [r for r in rows[ASK] if f(r)], [r for r in rows[LOW] if f(r)]
    W(f"| {g} | {pct(sum(T(r['asked']) for r in a), len(a))} | {pct(sum(T(r['asked']) for r in b), len(b))} | "
      f"{sum(r['asked_because'] == 'threshold' for r in b)} |")
W("\n## What the answer was, and how the episode ended\n")
W("\"Yes\" = the robot was facing the right object when it asked. After a \"no\" the test turns it to the right one by script.\n")
W("| run | asks | yes | no | succeeded after a yes | succeeded after a no (scripted turn) |\n|---|---|---|---|---|---|")
for m in (ASK, LOW):
    a = [r for r in rows[m] if T(r["asked"])]
    y, n = [r for r in a if r["ask_answer"] == "yes"], [r for r in a if r["ask_answer"] == "no"]
    W(f"| {NAME[m]} | {len(a)} | {len(y)} | {len(n)} | {pct(sum(T(r['success_1m']) for r in y), len(y))} | "
      f"{pct(sum(T(r['success_1m']) for r in n), len(n))} |")
W("\n## Episode by episode\n")
W("| new run against | episodes | only the new run succeeds | only the earlier run succeeds |\n|---|---|---|---|")
for m in (ASK, BLOCK):
    z = list(zip(rows[LOW], rows[m]))
    for lab, sel in (("all", lambda a, b: True), ("where the new run asked", lambda a, b: T(a["asked"])),
                     ("where neither asked (simulator noise)", lambda a, b: not T(a["asked"]) and not T(b["asked"]))):
        q = [(a, b) for a, b in z if sel(a, b)]
        W(f"| {NAME[m]}: {lab} | {len(q)} | {sum(ok(a) and not ok(b) for a, b in q)} | {sum(ok(b) and not ok(a) for a, b in q)} |")
W("\n## Unclear scenes that ended at the wrong object\n")
W("| run | unclear scenes | wrong object | of those without a question |\n|---|---|---|---|")
for m in MS:
    u = [r for r in rows[m] if r["group"] in S.UNCLEAR]
    x = [r for r in u if T(r["wrong_object"])]
    W(f"| {NAME[m]} | {len(u)} | {len(x)} | {sum(not T(r['asked']) for r in x)} |")
W("\n## Every ask caused by the threshold\n")
W("| episode | group | ask score | answer | success | earlier run (asking) |\n|---|---|---|---|---|---|")
for r in rows[LOW]:
    if r["asked_because"] == "threshold":
        e = R[(r["set"], ASK)][r["episode_id"]]
        W(f"| {r['episode_id']} | {r['group']} | {r['p_ask_at_decision']} | {r['ask_answer']} | "
          f"{'yes' if ok(r) else 'only after the scripted turn' if T(r['success_1m']) else 'no: ' + r['why_failed']} | "
          f"{'success' if ok(e) else 'fail'} |")
(HERE / "threshold_test.md").write_text("\n".join(o) + "\n")
print("\n".join(o))
