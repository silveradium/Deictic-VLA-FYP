"""r1 with "?" blocked acts exactly like r1 asking until the first "?" (the block only removes "?"). So in an
episode where r1 asking never produced "?", r1 blocked must produce the same actions. Checked, not assumed:

  python3 copy_r1block.py pick    <r1ask run> <r1block run> <set.json>   5 episodes r1 asking never asked in
  python3 copy_r1block.py compare <r1ask run> <r1block run>              every model answer equal? exit 0 if 5/5
  python3 copy_r1block.py copy    <r1ask run> <r1block run> <set.json>   copy the other never-asked episodes

Copied episodes are marked in results.jsonl ("copied_from") and in episodes/<id>.json.
"""
import json
import random
import shutil
import sys
from pathlib import Path

cmd, src, dst = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])


def results(d):
    p = d / "results.jsonl"
    return {json.loads(x)["episode_id"]: json.loads(x) for x in p.read_text().splitlines() if x.strip()} if p.exists() else {}


def never_asked(r):
    return r.get("asked") is False and r.get("end_reason") != "app_closed"


if cmd == "pick":
    eps = json.loads(Path(sys.argv[4]).read_text())["episodes"]
    res = results(src)
    pool = [e for e in eps if e["episode_id"] in res and never_asked(res[e["episode_id"]])]
    rng = random.Random(18)
    rng.shuffle(pool)
    picked, groups = [], set()
    for e in pool:                       # different groups first
        if e["group"] not in groups and len(picked) < 5:
            picked.append(e["episode_id"]); groups.add(e["group"])
    for e in pool:
        if len(picked) < 5 and e["episode_id"] not in picked:
            picked.append(e["episode_id"])
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "copy_check_ids.txt").write_text("\n".join(picked) + "\n")
    print(",".join(picked))
elif cmd == "compare":
    ids = (dst / "copy_check_ids.txt").read_text().split()
    out, ok = [], 0
    for i in ids:
        a = dst / "episodes" / f"{i}.json"
        b = src / "episodes" / f"{i}.json"
        if not a.exists():
            out.append({"episode_id": i, "match": None, "why": "r1 blocked did not finish it"})
            continue
        da = [d["actions"] for d in json.loads(a.read_text())["decisions"]]
        db = [d["actions"] for d in json.loads(b.read_text())["decisions"]]
        first = next((k for k, (x, y) in enumerate(zip(da, db)) if x != y), None)
        match = da == db
        ok += match
        out.append({"episode_id": i, "match": match, "calls_blocked": len(da), "calls_asking": len(db),
                    "first_different_call": first if not match else None})
    rep = {"matched": ok, "checked": len(ids), "all_match": ok == len(ids) == 5, "episodes": out}
    (dst / "copy_check.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))
    sys.exit(0 if rep["all_match"] else 1)
elif cmd == "copy":
    if not json.loads((dst / "copy_check.json").read_text())["all_match"]:
        sys.exit("copy check did not pass: not copying")
    eps = json.loads(Path(sys.argv[4]).read_text())["episodes"]
    res, have = results(src), results(dst)
    n = 0
    (dst / "episodes").mkdir(parents=True, exist_ok=True)
    (dst / "videos").mkdir(parents=True, exist_ok=True)
    with open(dst / "results.jsonl", "a") as f:
        for e in eps:
            i = e["episode_id"]
            if i in have or i not in res or not never_asked(res[i]):
                continue
            det = json.loads((src / "episodes" / f"{i}.json").read_text())
            det["copied_from"] = str(src)
            (dst / "episodes" / f"{i}.json").write_text(json.dumps(det))
            if (src / "videos" / f"{i}.mp4").exists():
                shutil.copy(src / "videos" / f"{i}.mp4", dst / "videos" / f"{i}.mp4")
            f.write(json.dumps({**res[i], "copied_from": src.name}, ensure_ascii=False) + "\n")
            n += 1
    print(f"copied {n} never-asked episodes from {src.name}")
