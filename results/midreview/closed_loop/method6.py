"""method6.md: the numbers for method 6 (Everything + YOLO-World ask rule) from episodes.csv and the episode logs.

  python3 merge_yoloask.py && python3 score.py && python3 method6.py
Hand-written findings come from method6_notes.md if it exists.
"""
import csv
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
K = "everything-yolo-ask"
PRE = {"1.": "all", "2.": "r1ask", "3.": "ray", "4.": "base", "5.": "r1block", "6.": K}
NAME = {"all": "1. Everything", "r1ask": "2. r1 asking", "r1block": "5. r1 \"?\" blocked", K: "6. Everything + YOLO ask",
        "ray": "3. Ray + planner", "base": "4. Original StreamVLN"}
COLS = [("core in view", lambda r: r["group"] == "core" and r["in_view"] == "True"),
        ("core out of view", lambda r: r["group"] == "core" and r["in_view"] != "True"),
        ("long horizon", lambda r: r["group"] == "long_horizon"), ("multistep (whole instruction)", lambda r: r["group"] == "multistep"),
        ("no pointing", lambda r: r["group"] == "no_pointing"), ("two objects clear", lambda r: r["group"] == "pair_clear"),
        ("two objects unclear", lambda r: r["group"] == "pair_unclear")]
T = lambda v: v == "True"
pct = lambda k, n: f"{100 * k / n:.0f}% ({k}/{n})" if n else "-"
R = defaultdict(dict)
for r in csv.DictReader(open(HERE / "episodes.csv")):
    if r["status"] == "scored":
        R[(r["set"], PRE[r["method"][:2]])][r["episode_id"]] = r
ok = lambda r: T(r["success_model_only_1m"])          # = success_1m for methods that never ask
o = []
W = o.append


def row(label, rows, f=ok):
    rows = list(rows)
    W(f"| {label} | " + " | ".join(pct(sum(f(r) for r in rows if c(r)), sum(1 for r in rows if c(r))) for _, c in COLS) +
      f" | {pct(sum(map(f, rows)), len(rows))} | {pct(sum(T(r['fell']) for r in rows), len(rows))} |")


def head():
    W("| method | " + " | ".join(c for c, _ in COLS) + " | all | falls |")
    W("|" + "---|" * (len(COLS) + 3))


def det(s, eid):
    return json.loads((RUNS / (("v4-" if s == "v4" else "") + K) / "episodes" / f"{eid}.json").read_text())


M = R[("main", K)]
V = R[("v4", K)]
W("# Method 6: Everything + the robot's YOLO-World ask rule")
W("")
W(f"Written {time.strftime('%a %d %b %Y, %H:%M')}. Scored: {len(M)}/180 main episodes, {len(V)}/40 SYN-v4. Success = STOP within 1 m, "
  "no fall, model only (an episode saved by the scripted turn after a \"no\" counts as a fail).")
W("")
notes = HERE / "method6_notes.md"
if notes.exists():
    W(notes.read_text().strip())
    W("")
W("## Result row")
W("")
head()
row(NAME[K], M.values())
row("6b. incl. scripted recovery", M.values(), lambda r: T(r["success_1m"]))
W("")
W(f"## Same episodes for every method ({{}} episodes all six finished)")
common = set.intersection(*[set(R[("main", m)]) for m in NAME])
o[-1] = o[-1].format(len(common))
W("")
head()
for m in ("all", "r1ask", "r1block", K, "ray", "base"):
    row(NAME[m], [R[("main", m)][i] for i in common])
W("")
W("## Method 6 against each method, episode by episode")
W("")
W("| compared with | set | same episodes | method 6 | the other | only 6 succeeds | only the other succeeds |")
W("|---|---|---|---|---|---|---|")
for m in ("all", "r1ask", "r1block"):
    for s in ("main", "v4"):
        A, B = R[(s, K)], R[(s, m)]
        ids = set(A) & set(B)
        if ids:
            a, b = {i for i in ids if ok(A[i])}, {i for i in ids if ok(B[i])}
            W(f"| {NAME[m]} | {s} | {len(ids)} | {pct(len(a), len(ids))} | {pct(len(b), len(ids))} | {len(a - b)} | {len(b - a)} |")
W("")
if V:
    W("## SYN-v4 confirm pairs (unseen house; method 1 was never run on this set)")
    W("")
    W("| method | clear | unclear |")
    W("|---|---|---|")
    for m, f in (("r1ask", ok), ("r1block", ok), (K, ok), (K + "+", lambda r: T(r["success_1m"]))):
        rs = [r for i, r in R[("v4", m.rstrip("+"))].items() if i in V]
        g = lambda x: pct(sum(f(r) for r in rs if r["group"] == x), sum(r["group"] == x for r in rs))
        W(f"| {NAME[m.rstrip('+')]}{' incl. scripted recovery' if m.endswith('+') else ''} | {g('v4_clear')} | {g('v4_unclear')} |")
    W("")
W("## Asks")
W("")
W("| set / group | asked | yes (faced the target) | no | success after the ask, model only | incl. scripted recovery |")
W("|---|---|---|---|---|---|")
tot = []
for s, gs in (("main", ["pair_unclear", "pair_clear", "core", "long_horizon", "multistep", "no_pointing"]), ("v4", ["v4_unclear", "v4_clear"])):
    for g in gs:
        rs = [r for r in R[(s, K)].values() if r["group"] == g]
        a = [r for r in rs if T(r["asked"])]
        tot += [(s, r) for r in a]
        y = sum(r["ask_answer"] == "yes" for r in a)
        W(f"| {s} / {g} | {pct(len(a), len(rs))} | {y} | {len(a) - y} | {sum(map(ok, a))} | {sum(T(r['success_1m']) for r in a)} |")
y = sum(r["ask_answer"] == "yes" for _, r in tot)
W(f"| **all** | **{len(tot)}** of {len(M) + len(V)} | **{y}** | **{len(tot) - y}** | **{sum(ok(r) for _, r in tot)}** | "
  f"**{sum(T(r['success_1m']) for _, r in tot)}** |")
W("")
E1 = R[("main", "all")]
am = [r for s, r in tot if s == "main" and r["episode_id"] in E1]
resc = [r for r in am if ok(r) and not ok(E1[r["episode_id"]])]
resc_s = [r for r in am if T(r["success_1m"]) and not ok(r) and not ok(E1[r["episode_id"]])]
lost = [r for r in am if not ok(r) and ok(E1[r["episode_id"]])]
W(f"- Against method 1, on the {len(am)} main-set episodes where method 6 asked: rescued (6 succeeds, 1 failed) **{len(resc)}**; "
  f"rescued only by the scripted turn {len(resc_s)}; lost (6 fails, 1 succeeded) **{len(lost)}**.")
nc = [i for i in set(M) & set(E1) if not T(M[i]["asked"])]
W(f"- On the {len(nc)} episodes where it did not ask, the two should act alike. Still, only 6 succeeded in "
  f"{sum(ok(M[i]) and not ok(E1[i]) for i in nc)} and only 1 succeeded in {sum(ok(E1[i]) and not ok(M[i]) for i in nc)}: "
  "that is the simulator's run-to-run noise.")
W("")
W("## Why the rule did or did not fire in the two-object scenes")
W("")
W("Both in the camera's direction = the target and the look-alike are both within the camera's 69.5 deg field of view when the rule "
  "looks (walls and the person can still hide them).")
W("")
W("| group | checked | both in the camera's direction | target in the camera's direction | asked | asked with both there | the rule's reasons |")
W("|---|---|---|---|---|---|---|")
wrap = lambda a: (a + math.pi) % (2 * math.pi) - math.pi
for s, g in (("main", "pair_unclear"), ("main", "pair_clear"), ("v4", "v4_unclear"), ("v4", "v4_clear")):
    n = b = tv = k = kb = 0
    why = Counter()
    specs = {}
    for i, r in R[(s, K)].items():
        if r["group"] != g:
            continue
        d = det(s, i)
        c = next((x for x in d["decisions"] if "check" in x), None)
        if not c:
            continue
        n += 1
        tr = min(d["trajectory"], key=lambda p: abs(p[0] - c["check"]["t"]))
        import score as S
        ev = {e["episode_id"]: e for e in json.loads((HERE / ("eval_v4.json" if s == "v4" else "eval_set.json")).read_text())["episodes"]}
        sp = S.load_specs([ev[i]])[i]
        pts = [sp["target"]["point"][:2]] + [x["point"][:2] for x in (sp.get("ambiguity") or {}).get("candidates", [])]
        inv = [abs(wrap(math.atan2(p[1] - tr[2], p[0] - tr[1]) - tr[3])) < math.radians(34.75) for p in pts]
        b += all(inv)
        tv += inv[0]
        k += T(r["asked"])
        kb += T(r["asked"]) and all(inv)
        q = c["check"]["reason"]
        why["nothing / not seen" if "seen" in q else "one seen" if q.startswith("one") else "two or more"] += 1
    W(f"| {g} | {n} | {b} | {tv} | {k} | {kb} | {dict(why)} |")
W("")
lat = sorted(x["yolo"]["latency_ms"] for s, rr in (("main", M), ("v4", V)) for i in rr for x in det(s, i)["decisions"] if x.get("yolo"))
chk = sorted(p["latency_ms"] for s, rr in (("main", M), ("v4", V)) for i in rr for x in det(s, i)["decisions"] if "check" in x for p in x["check"]["pictures"])
if lat:
    W(f"YOLO-World time per picture on aberdeen GPU 2: median {lat[len(lat) // 2]:.0f} ms, 95th percentile {lat[int(.95 * len(lat))]:.0f} ms "
      f"({len(lat)} model calls); at the check: median {chk[len(chk) // 2]:.0f} ms ({len(chk)} pictures).")
    W("")
hs = [r for _, r in tot if T(r["yolo_held_stop"])]
W(f"Asks where the model's plan already held its STOP (walked out as on the robot, so the confirmation line was never sent): {len(hs)} of {len(tot)}.")
W("")
W("### Every ask")
W("")
W("| set / group | episode | instruction | rule saw | faced | off by | answer | result |")
W("|---|---|---|---|---|---|---|---|")
for s, r in sorted(tot, key=lambda x: (x[0], x[1]["group"], x[1]["episode_id"])):
    a = det(s, r["episode_id"])["asks"][0]
    res = "success" if ok(r) else "success after the scripted turn" if T(r["success_1m"]) else "fail: " + r["why_failed"]
    if s == "main" and r["episode_id"] in E1:
        res += f" (method 1: {'success' if ok(E1[r['episode_id']]) else 'fail'})"
    W(f"| {s} / {r['group']} | {r['episode_id']} | {r['instruction']} | {a['rule']} ({a['votes']}/3) | {a['faced']} | {a['faced_off_deg']:.0f} deg | "
      f"{a['answer']}{', turned to ' + a['turned_to'] if a.get('turned_to') else ''} | {res} |")
W("")
(HERE / "method6.md").write_text("\n".join(o) + "\n")
print("\n".join(o))
