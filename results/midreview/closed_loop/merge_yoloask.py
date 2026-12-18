"""Method 6 ran as two simulators (runs/parts-yoloask/{A,B,v4-A,v4-B}): build runs/everything-yolo-ask and
runs/v4-everything-yolo-ask from them, with the same files as every other method. Safe to run at any time."""
import json
import os
import shutil
from pathlib import Path

RUNS = Path(__file__).resolve().parent / "runs"
for pre in ("", "v4-"):
    parts = [RUNS / "parts-yoloask" / f"{pre}{s}" for s in "AB"]
    parts = [p for p in parts if (p / "results.jsonl").exists()]
    if not parts:
        continue
    out = RUNS / f"{pre}everything-yolo-ask"
    (out / "episodes").mkdir(parents=True, exist_ok=True)
    (out / "videos").mkdir(exist_ok=True)
    res, logs, frozen = {}, [], []
    for p in parts:
        for line in (p / "results.jsonl").read_text().splitlines():
            if line.strip():
                j = json.loads(line)
                assert j["episode_id"] not in res or res[j["episode_id"]][0] == p, j["episode_id"]
                res.setdefault(j["episode_id"], (p, line))
        if (p / "run.log").exists():
            logs += (p / "run.log").read_text().splitlines()
        if (p / "frozen.txt").exists():
            frozen += (p / "frozen.txt").read_text().split()
        for f in ("server_check.txt", "server.json", "server_end.json"):
            if (p / f).exists():
                shutil.copy2(p / f, out / f)
    for eid, (p, _) in res.items():
        shutil.copy2(p / "episodes" / f"{eid}.json", out / "episodes" / f"{eid}.json")
        v, w = p / "videos" / f"{eid}.mp4", out / "videos" / f"{eid}.mp4"
        if v.exists() and not w.exists():
            w.symlink_to(os.path.relpath(v, w.parent))
    (out / "results.jsonl").write_text("".join(line + "\n" for _, line in res.values()))
    (out / "run.log").write_text("\n".join(sorted(logs, key=lambda s: s[s.find(":") - 2:][:8] if s[:1] == "[" else "")) + "\n")
    frozen = [f for f in dict.fromkeys(frozen) if f not in res]
    (out / "frozen.txt").write_text("".join(f + "\n" for f in frozen))
    print(out.name, len(res), "episodes, frozen", len(frozen))
