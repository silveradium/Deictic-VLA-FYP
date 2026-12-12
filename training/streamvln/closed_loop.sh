#!/usr/bin/env bash
# Closed-loop test in Isaac Sim: start the policy server, drive the test episodes, summarise.
#
#   NAME=replay REPLAY=1 LIMIT=3 training/streamvln/closed_loop.sh                    # ceiling: scripted actions
#   NAME=base LIMIT=10 training/streamvln/closed_loop.sh                               # base StreamVLN
#   NAME=run2 ADAPTER=data/streamvln/runs/run2-syn-v1 LIMIT=10 training/streamvln/closed_loop.sh
#   NAME=run1 ADAPTER=data/streamvln/runs/run1-syn-v1 VISION=siglip LIMIT=10 training/streamvln/closed_loop.sh
#
# Results: data/streamvln/closed_loop/<NAME>/ (results.jsonl, summary.md, episodes/, frames/, logs). Resumable:
# finished episodes are skipped. Settings (environment variables):
#   CATEGORIES  core (default) | core,ambiguity_pairs,... | all
#   LIMIT       episodes per chunk (0 = all). The test house has 21 chunks (one person each).
#   CHUNKS      space-separated chunk files; default: the 6 test chunks with the most core episodes when LIMIT>0,
#               every test chunk otherwise
#   PORT        policy server port (5801)
# Needs the GPU for itself (policy ~7 GB + Isaac ~4 GB): don't run it next to training.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"
NAME="${NAME:?set NAME}"
OUT="$REPO/data/streamvln/closed_loop/$NAME"
PY="${PY:-$HOME/miniconda3/envs/streamvln/bin/python}"
ISAACLAB="${ISAACLAB_DIR:-$HOME/IsaacLab}"
SYNTH_ENV="${SYNTH_ENV:-env_isaaclab}"
PLAN="${PLAN:-$REPO/data/synthetic/SYN-v1-specs/plan}"
CATEGORIES="${CATEGORIES:-core}"
LIMIT="${LIMIT:-0}"
PORT="${PORT:-5801}"
mkdir -p "$OUT"

if [[ -z "${CHUNKS:-}" ]]; then
  if [[ "$LIMIT" -gt 0 ]]; then   # most core episodes first: fewer Isaac start-ups for a quick read
    CHUNKS="$(for f in "$PLAN"/test-*.jsonl; do [[ "$f" == *.done.jsonl ]] && continue
               echo "$(grep -c '"category": "core"' "$f") $f"; done | sort -rn | head -6 | cut -d' ' -f2)"
  else
    CHUNKS="$(ls "$PLAN"/test-*.jsonl | grep -v '\.done\.jsonl$')"
  fi
fi

SERVER_ARGS=(--port "$PORT" --vision "${VISION:-checkpoint}")
[[ -n "${ADAPTER:-}" ]] && SERVER_ARGS+=(--adapter "$(realpath "$ADAPTER")")
[[ -n "${REPLAY:-}" ]] && SERVER_ARGS+=(--replay "$REPO/data/streamvln/SYN-v1")
echo "[closed_loop] $NAME: server ${SERVER_ARGS[*]}; categories $CATEGORIES, limit $LIMIT per chunk"
PYTHONNOUSERSITE=1 TOKENIZERS_PARALLELISM=false "$PY" "$REPO/training/streamvln/policy_server.py" "${SERVER_ARGS[@]}" \
  >> "$OUT/server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2> /dev/null' EXIT
for i in $(seq 1 120); do
  curl -sf "http://127.0.0.1:$PORT/health" > /dev/null && break
  kill -0 $SERVER 2> /dev/null || { echo "[closed_loop] policy server died, see $OUT/server.log"; exit 1; }
  sleep 5
done
curl -sf "http://127.0.0.1:$PORT/health" > /dev/null || { echo "[closed_loop] policy server not up after 10 min"; exit 1; }
echo "[closed_loop] policy server up"

for chunk in $CHUNKS; do
  echo "[closed_loop] $(date '+%H:%M') $(basename "$chunk")"
  bash -lc "source \$(conda info --base)/etc/profile.d/conda.sh && conda activate $SYNTH_ENV && \
    $ISAACLAB/isaaclab.sh -p $REPO/data_pipeline/synthetic/closed_loop.py --chunk $chunk --out $OUT \
      --url http://127.0.0.1:$PORT --categories $CATEGORIES --limit $LIMIT --headless --device cpu" \
    >> "$OUT/isaac.log" 2>&1 < /dev/null
  grep -h "^\[closed-loop\] [0-9]" "$OUT/isaac.log" | tail -n "$( [[ $LIMIT -gt 0 ]] && echo "$LIMIT" || echo 30 )" | cut -c1-200 | tail -3
done
python3 "$REPO/training/streamvln/closed_loop_summary.py" "$OUT" > "$OUT/summary.md" && echo "[closed_loop] -> $OUT/summary.md"
