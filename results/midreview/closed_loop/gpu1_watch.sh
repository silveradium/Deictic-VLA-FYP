#!/usr/bin/env bash
# Start stream B on aberdeen GPU 1 once the open-loop job has freed it (user, 18 Dec):
#   every 10 min: results/midreview/open_loop/GPU1_FREE exists on aberdeen AND nvidia-smi shows GPU 1 empty;
#   then wait until a third Isaac fits on this workstation's GPU (>= 7 GB free) or the ray stream has ended;
#   then the cross-GPU check: 3 episodes stream A already finished, re-run on GPU 1, every model answer compared
#   (gpucheck.json); then queue.sh model 1 5812. Jobs stay one model per GPU either way.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
AB=agra@192.248.10.120
log() { echo "[$(date '+%a %d %b %H:%M:%S')] gpu1-watch: $*"; }
while true; do
  [[ -e runs/.stop ]] && { log "deadline stop file: not starting stream B"; exit 0; }
  st=$(ssh -o BatchMode=yes "$AB" 'f=0; [ -e ~/deictic/Diectic-VLA-FYP/results/midreview/open_loop/GPU1_FREE ] && f=1;
        m=$(nvidia-smi -i 1 --query-gpu=memory.used --format=csv,noheader,nounits | tr -d " ");
        u=$(nvidia-smi -i 1 --query-gpu=uuid --format=csv,noheader);
        n=$(nvidia-smi --query-compute-apps=gpu_uuid --format=csv,noheader | grep -c "$u");
        echo "$f $m $n"')
  read -r flag mem napps <<< "$st"
  if [[ "$flag" == 1 && -n "$mem" && "$mem" -lt 1000 && "$napps" == 0 ]]; then
    log "GPU1_FREE found and nvidia-smi confirms GPU 1 empty ($mem MiB, $napps processes)"; break
  fi
  log "GPU 1 not free yet (GPU1_FREE file: $flag, $mem MiB used, $napps processes)"
  sleep 600
done
while true; do
  free=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1 | tr -d ' ')
  if grep -q "ray: done" queue-ray.log 2> /dev/null; then log "ray stream ended"; break; fi
  if [[ "$free" -ge 7000 ]]; then log "workstation GPU has $free MiB free: a third Isaac fits"; break; fi
  log "workstation GPU only $free MiB free: waiting for the ray stream to end"
  sleep 300
done
# cross-GPU check on 3 episodes stream A finished with "all"
ids=$(python3 -c "
import json
r=[json.loads(l) for l in open('runs/all/results.jsonl') if l.strip()]
print(','.join(x['episode_id'] for x in r[:3]))")
log "cross-GPU check: re-running $ids with 'all' on GPU 1"
GPU=1 PORT=5812 ./run_method.sh all "$ids" gpucheck-all
python3 - <<'EOF' > runs/gpucheck-all/gpucheck.txt
import json
from pathlib import Path
rep = []
for p in sorted(Path("runs/gpucheck-all/episodes").glob("*.json")):
    a = [d["actions"] for d in json.loads(p.read_text())["decisions"]]
    b = [d["actions"] for d in json.loads(Path("runs/all/episodes", p.name).read_text())["decisions"]]
    first = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), None)
    rep.append({"episode_id": p.stem, "identical": a == b, "calls_gpu1": len(a), "calls_gpu2": len(b),
                "first_different_call": first})
n = sum(r["identical"] for r in rep)
Path("runs/gpucheck-all/gpucheck.json").write_text(json.dumps({"identical": n, "checked": len(rep), "episodes": rep}, indent=1))
print(f"GPU 1 vs GPU 2, same model (all), same episodes: {n}/{len(rep)} identical action sequences; {rep}")
EOF
log "$(cat runs/gpucheck-all/gpucheck.txt)"
log "starting stream B on GPU 1 (jobs stay one model per GPU)"
setsid nohup ./queue.sh model 1 5812 > queue-5812.log 2>&1 < /dev/null &
log "stream B started"
