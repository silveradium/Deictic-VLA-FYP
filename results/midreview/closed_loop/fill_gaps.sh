#!/usr/bin/env bash
# After a queue stream ends, fill its gaps on the SAME GPU the method used (user rule: each model on one GPU only).
#   fill_gaps.sh A <queue pid>   GPU 2 / 5811: r1block, v4-r1ask, v4-r1block episodes left unrun
#   fill_gaps.sh B <queue pid>   GPU 1 / 5812: the original StreamVLN's first 32 episodes + 1 frozen ran on GPU 2
#                                (03:04-03:55) before it was paused and resumed on GPU 1: move them aside to
#                                runs/base-gpu2-first/ (kept, not scored) and re-run them on GPU 1; plus base gaps
# Stops at the stop file like everything else. Our own processes only.
cd "$(dirname "$0")"
S=$1; QPID=$2
log() { echo "[$(date '+%a %d %b %H:%M:%S')] fill_gaps $S: $*" | tee -a fill_gaps.log; }
stopped() { [[ -e runs/.stop ]]; }
missing() {   # <set file> <run dir> -> comma list of episodes neither scored nor frozen twice
  python3 - "$1" "$2" << 'EOF'
import json, sys
from pathlib import Path
es = [e["episode_id"] for e in json.load(open(sys.argv[1]))["episodes"]]
d = Path("runs") / sys.argv[2]
done = {json.loads(l)["episode_id"] for l in (d / "results.jsonl").read_text().splitlines() if l.strip()} \
    if (d / "results.jsonl").exists() else set()
fr = {l.split()[0] for l in (d / "frozen.txt").read_text().splitlines() if l.strip()} if (d / "frozen.txt").exists() else set()
print(",".join(e for e in es if e not in done and e not in fr))
EOF
}
log "waiting for queue stream pid $QPID to end"
QLOG="queue-$([[ $S == A ]] && echo 5811 || echo 5812).log"; L0=$(wc -l < "$QLOG")   # only lines written from now on
t0=0
while kill -0 "$QPID" 2> /dev/null; do
  sleep 30
  if tail -n +$((L0 + 1)) "$QLOG" | grep -q "no job left for this stream\|stop file: stream"; then
    t0=$((t0 + 30))
    if (( t0 > 600 )); then log "queue stuck after its last job (ssh?): stopping its children"; pkill -P "$QPID"; sleep 5; fi
  fi
done
stopped && { log "stop file: nothing to do"; exit 0; }
if [[ $S == A ]]; then
  export GPU=2 PORT=5811
  for job in r1block v4-r1ask v4-r1block; do
    stopped && break
    set_file=eval_set.json; [[ $job == v4-* ]] && set_file=eval_v4.json
    ids=$(missing $set_file $job)
    [[ -z "$ids" ]] && { log "$job: no gaps"; continue; }
    log "$job: re-running $(tr ',' '\n' <<< "$ids" | wc -l) unrun episodes on GPU 2: $ids"
    if [[ $job == v4-* ]]; then SET=eval_v4.json ./run_method.sh "${job#v4-}" "$ids" "$job"; else ./run_method.sh "$job" "$ids"; fi
  done
else
  export GPU=1 PORT=5812
  if [[ ! -d runs/base-gpu2-first ]]; then
    python3 - << 'EOF'
import json, os, shutil, datetime
from pathlib import Path
src, dst = Path("runs/base"), Path("runs/base-gpu2-first")
cut = datetime.datetime(2026, 12, 18, 6, 0).timestamp()      # GPU 2 part: 03:04-03:55; GPU 1 from 06:00
(dst / "episodes").mkdir(parents=True); (dst / "videos").mkdir()
keep, move = [], []
for l in (src / "results.jsonl").read_text().splitlines():
    if not l.strip():
        continue
    eid = json.loads(l)["episode_id"]
    (move if os.path.getmtime(src / "episodes" / f"{eid}.json") < cut else keep).append((eid, l))
for eid, _ in move:
    for sub, ext in (("episodes", "json"), ("videos", "mp4")):
        p = src / sub / f"{eid}.{ext}"
        if p.exists():
            shutil.move(str(p), str(dst / sub / p.name))
(dst / "results.jsonl").write_text("".join(l + "\n" for _, l in move))
(src / "results.jsonl").write_text("".join(l + "\n" for _, l in keep))
fr = src / "frozen.txt"
if fr.exists():           # the one frozen-twice episode was also on GPU 2: give it its GPU 1 chance
    shutil.move(str(fr), str(dst / "frozen.txt"))
(dst / "README.txt").write_text("The original StreamVLN's first episodes, run on aberdeen GPU 2 (03:04-03:55) before the "
                                 "job was paused and resumed on GPU 1. Moved here and re-run on GPU 1 so the whole "
                                 "method runs on one GPU. Kept for reference; not scored.\n")
print(f"moved {len(move)} GPU-2 episodes to {dst}, kept {len(keep)}")
EOF
    log "$(ls runs/base-gpu2-first/episodes | wc -l) GPU-2 base episodes moved to runs/base-gpu2-first/"
  fi
  ids=$(missing eval_set.json base)
  [[ -n "$ids" ]] && { log "base: re-running $(tr ',' '\n' <<< "$ids" | wc -l) episodes on GPU 1"; ./run_method.sh base "$ids"; }
fi
timeout 60 ssh -o BatchMode=yes -o ConnectTimeout=20 agra@192.248.10.120 "tmux kill-session -t mr-policy-$PORT" 2> /dev/null \
  && log "stopped our policy server mr-policy-$PORT"
python3 score.py > score-fill-$S.log 2>&1
log "done"
