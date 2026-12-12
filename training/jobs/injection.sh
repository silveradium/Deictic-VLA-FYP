#!/usr/bin/env bash
# Gesture injection study on aberdeen (docs/injection_study.md): every method trained and evaluated
# with the same settings, one after the other. Run inside tmux; each step skips what is already done,
# so after adding sessions (new navila_mix from the workstation, new run PREFIX) the same commands redo
# everything, and after an interruption they carry on.
#
#   training/jobs/injection.sh check      the sets are comparable (same records, English RxR); no GPU
#   training/jobs/injection.sh train      every method x seed -> $ROOT/runs/$PREFIX-<method>-s<seed>-lora
#   training/jobs/injection.sh eval       base zero-shot on every method's input, every adapter on its own,
#                                         and all with the gesture removed (training/mask_person.py first)
#   training/jobs/injection.sh report     one comparison -> $ROOT/runs/$PREFIX-report/report.md
#
#   SEEDS=1 METHODS="$(cat $ROOT/runs/inj-report/top2.txt)" training/jobs/injection.sh train   second seed
#   SRC=deictic_depth METHODS="eye_tip_2d eye_tip_rgbd" ...   the RGB-D comparison, on the depth sessions
#
# Settings come from the environment: METHODS (default: configs/injection.yaml methods), SEEDS (0),
# SRC (deictic: sets are $MIX/$SRC_<method>), PREFIX (inj), MIX, ROOT, GPUS (training), GPU (evaluation).
# Everything else (LoRA, steps, mix ratio) is aberdeen_lora.sh's defaults, the same for every method.
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
ROOT=${ROOT:-$(dirname "$REPO")}
MIX=${MIX:-$REPO/data/navila_mix}
SRC=${SRC:-deictic}
PREFIX=${PREFIX:-inj}
SEEDS=${SEEDS:-0}
STEP=${1:-}
export ROOT MIX

# shellcheck disable=SC1091
source "$ROOT/miniforge3/etc/profile.d/conda.sh"
conda activate "${ENV_NAME:-navila-train}"
if [ -z "${METHODS:-}" ]; then
    METHODS=$(python -c "import yaml; print(' '.join(yaml.safe_load(open('$REPO/configs/injection.yaml'))['methods']))")
fi

tag() { local s=${SRC#deictic}; echo "${s#_}${s:+_}$1"; }     # deictic -> give_ray, deictic_depth -> depth_give_ray
done_run() { [ -f "$1/non_lora_trainables.bin" ] && [ -f "$1/adapter_config.json" ]; }

check() {
    python "$REPO/training/injection_report.py" --check --mix "$MIX" --src "$SRC" --methods "$METHODS"
}

case "$STEP" in
check)
    check ;;
train)
    check
    for m in $METHODS; do
        for s in $SEEDS; do
            run="$PREFIX-$(tag "$m")-s$s"
            if done_run "$ROOT/runs/$run-lora"; then
                echo "[injection] $run: trained already"
                continue
            fi
            echo "[injection] $run: training on ${SRC}_$m, seed $s"
            DEICTIC_SET="${SRC}_$m" SEED="$s" RUN="$run" bash "$REPO/training/jobs/aberdeen_lora.sh"
        done
    done ;;
eval)
    base="$ROOT/runs/$PREFIX-base"
    ARGS="--variants base-rxr --out $base/rxr" bash "$REPO/training/jobs/aberdeen_eval.sh"
    # gesture removed: the same input for every method (raw masked frames, original instruction),
    # so the base model answers it once
    ARGS="--variants base-nogesture --out $base/nogesture" bash "$REPO/training/jobs/aberdeen_eval.sh"
    for m in $METHODS; do
        ARGS="--variants base --deictic-set ${SRC}_$m --out $base/$(tag "$m")" \
            bash "$REPO/training/jobs/aberdeen_eval.sh"
        for s in $SEEDS; do
            run="$PREFIX-$(tag "$m")-s$s"
            if ! done_run "$ROOT/runs/$run-lora"; then
                echo "[injection] $run: not trained, skipped"
                continue
            fi
            # every variant each time: report.json scores only the variants named (answers on disk are reused)
            RUN="$run" ARGS="--variants adapter,adapter-ablate,adapter-rxr,adapter-nogesture,adapter-blind --deictic-set ${SRC}_$m" \
                bash "$REPO/training/jobs/aberdeen_eval.sh"
        done
    done ;;
report)
    python "$REPO/training/injection_report.py" --runs "$ROOT/runs" --prefix "$PREFIX" --mix "$MIX" \
        --annotations "$REPO/data/annotations" ;;
*)
    sed -n '2,20p' "$0"; exit 1 ;;
esac
