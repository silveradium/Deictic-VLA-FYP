"""eval set -> one Isaac run per (house, person): writes merged plan chunks, prints "<chunk file> <ids>" per line.

  python3 chunks.py <eval_set.json> [ids] [out dir]
    ids      comma list or a file with one id per line (default: all)
    out dir  where the merged chunk files go (default: runs/_chunks)

closed_loop.py runs one environment and one person per process (swapping people crashes Kit), so episodes from
different plan chunks (SYN-v1 / v2 / v4) with the same house and person share one process: fewer Isaac start-ups.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
eps = json.loads(Path(sys.argv[1]).read_text())["episodes"]
want = None
if len(sys.argv) > 2 and sys.argv[2]:
    a = sys.argv[2]
    want = set(Path(a).read_text().split()) if Path(a).is_file() else set(a.split(","))
out = Path(sys.argv[3]) if len(sys.argv) > 3 else HERE / "runs" / "_chunks"
out.mkdir(parents=True, exist_ok=True)
by = defaultdict(list)
for e in eps:
    if want is None or e["episode_id"] in want:
        by[(e["env"], e["person"])].append(e)
# Order the Isaac runs so the groups stay mixed: always take the run that keeps the cumulative group mix closest to
# the whole set's (a partial run is then still a fair sample of every group).
grp = lambda e: e["group"] + ("_in" if e["group"] == "core" and e["in_view"] else "")
total = defaultdict(int)
for es in by.values():
    for e in es:
        total[grp(e)] += 1
N = sum(total.values())
order, cum, left = [], defaultdict(int), dict(by)
while left:
    def cost(k):
        c = dict(cum)
        for e in left[k]:
            c[grp(e)] = c.get(grp(e), 0) + 1
        n = sum(c.values())
        return sum((c.get(g, 0) / n - total[g] / N) ** 2 for g in total), k
    k = min(left, key=cost)
    for e in left.pop(k):
        cum[grp(e)] += 1
    order.append(k)
for env, person in order:
    es = by[(env, person)]
    ids = {e["episode_id"] for e in es}
    lines = {}
    for chunk in sorted({e["chunk"] for e in es}):
        for line in (REPO / chunk).read_text().splitlines():
            if line.strip() and json.loads(line)["episode_id"] in ids:
                lines[json.loads(line)["episode_id"]] = line
    assert set(lines) == ids, ids - set(lines)
    f = out / f"{env}-{person[:8]}.jsonl"
    f.write_text("\n".join(lines[i] for i in sorted(lines)) + "\n")
    print(f, ",".join(sorted(ids)))
