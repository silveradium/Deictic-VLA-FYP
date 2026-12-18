#!/usr/bin/env bash
# The unattended mid-review queue. Resumable (re-run it: finished episodes and jobs are skipped); a failed job
# does not stop the queue.
#   queue.sh model [GPU] [PORT]   a model stream: takes the next model job nobody else is running
#   queue.sh ray                  the ray + planner method (no model), as its own Isaac stream
# Jobs, in order: all, r1ask, r1block (after r1ask is done: it copies r1ask's never-asked episodes), base,
# v4-r1ask, v4-r1block (SYN-v4 last). One job = one model on one GPU. Claims: runs/.claim-<job>/ under a
# flock, so two streams never take the same job (and so never run an episode twice).
# Stop files (checked between episodes): runs/.stop (deadline, all streams), runs/.pause-<PORT> (this stream):
# the current episode finishes, the stream stops and frees its server.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
mkdir -p runs
log() { echo "[$(date '+%a %d %b %H:%M:%S')] queue $*"; }
if [[ "${1:-model}" == ray ]]; then
  log "ray: start"; ./run_method.sh ray || log "ray exited with rc $?"
  python3 score.py > score.log 2>&1; log "ray: done"; exit 0
fi
export GPU="${2:-2}" PORT="${3:-5811}"
JOBS="all r1ask r1block base v4-r1ask v4-r1block"
# no dependencies any more (18 Dec 03:55): the copy shortcut needs a repeatable simulator, and the cross-GPU check
# showed it is not (poses differ at the first call), so r1block runs in full, in the user's order
dep() { :; }
alive() { local p; p="$(cat "runs/.claim-$1/pid" 2> /dev/null)"; [[ -n "$p" ]] && kill -0 "$p" 2> /dev/null; }
done_() { [[ -e "runs/.claim-$1/done" ]]; }
stopped() { [[ -e runs/.stop || -e "runs/.pause-$PORT" ]]; }

claim() {   # sets JOB (the job this stream takes, "" if none now) and WAIT=1 if a job waits for a dependency
  JOB=""; WAIT=0
  exec 9> runs/.claimlock
  flock 9
  for job in $JOBS; do
    done_ "$job" && continue
    alive "$job" && continue
    d="$(dep "$job")"
    if [[ -n "$d" ]] && ! done_ "$d"; then WAIT=1; continue; fi
    mkdir -p "runs/.claim-$job"
    echo $$ > "runs/.claim-$job/pid"; echo "GPU $GPU port $PORT since $(date '+%H:%M')" > "runs/.claim-$job/by"
    flock -u 9; JOB="$job"; return
  done
  flock -u 9
}

while true; do
  stopped && { log "stop file: stream GPU $GPU stops"; break; }
  claim; job="$JOB"
  if [[ -z "$job" ]]; then
    # nothing to take now: wait while a job only waits for its dependency (running in the other stream)
    if [[ "$WAIT" == 1 ]]; then log "waiting for a dependency"; sleep 120; continue; fi
    log "no job left for this stream"; break
  fi
  log "$job: start on GPU $GPU port $PORT"
  if [[ "$job" == v4-* ]]; then SET=eval_v4.json ./run_method.sh "${job#v4-}" "" "$job"; else ./run_method.sh "$job"; fi
  rc=$?
  set_file=eval_set.json; [[ "$job" == v4-* ]] && set_file=eval_v4.json
  n_set=$(python3 -c "import json; print(json.load(open('$set_file'))['meta']['n'])")
  n_done=$(cat "runs/$job/results.jsonl" "runs/$job/frozen.txt" 2> /dev/null | grep -c .)
  log "$job: rc $rc, $n_done / $n_set episodes scored or skipped as frozen"
  stopped || touch "runs/.claim-$job/done"            # ran to the end (unfinished episodes are reported as not run)
  rm -f "runs/.claim-$job/pid"                       # released (a stopped job can be resumed by any stream)
  python3 score.py > "score-$PORT.log" 2>&1
done
ssh -o BatchMode=yes agra@192.248.10.120 "tmux kill-session -t mr-policy-$PORT" 2> /dev/null && log "stopped our policy server mr-policy-$PORT (GPU $GPU free)"
log "stream GPU $GPU port $PORT done"
