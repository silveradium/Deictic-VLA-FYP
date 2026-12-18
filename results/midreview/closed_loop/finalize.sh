#!/usr/bin/env bash
# Wait for the last job (base re-run on GPU 1), then: failures videos, summary.md, final report, copy to aberdeen,
# stop our policy server. Runs at the stop time at the latest (deadline.sh writes runs/.stop at 10:20).
cd "$(dirname "$0")"
WAITPID=$1
log() { echo "[$(date '+%a %d %b %H:%M:%S')] finalize: $*" | tee -a finalize.log; }
log "waiting for pid $WAITPID (base re-run)"
while kill -0 "$WAITPID" 2> /dev/null; do sleep 20; done
log "last job ended: scoring with videos"
/home/rysera/miniconda3/envs/env_isaaclab/bin/python score.py --videos > finalize_score.log 2>&1 || log "score.py --videos failed (see finalize_score.log)"
python3 write_summary.py >> finalize_score.log 2>&1 || log "write_summary failed"
python3 make_report.py --final >> finalize_score.log 2>&1 || log "make_report failed"
./deliver.sh && log "final report delivered to aberdeen" || log "delivery failed"
timeout 60 ssh -o BatchMode=yes -o ConnectTimeout=20 agra@192.248.10.120 "tmux kill-session -t mr-policy-5812; tmux kill-session -t mr-policy-5811" 2> /dev/null
log "policy servers stopped; done"
