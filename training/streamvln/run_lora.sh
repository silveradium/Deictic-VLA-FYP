#!/usr/bin/env bash
# LoRA fine-tune StreamVLN on converted synthetic trajectories (data_pipeline/synthetic/to_streamvln.py).
#
#   training/streamvln/run_lora.sh                                   # full run, settings below
#   MAX_STEPS=20 OUT=data/streamvln/runs/smoke training/streamvln/run_lora.sh    # smoke test
#
# Defaults are the aberdeen settings (Turing: fp16 + sdpa, no bf16 / FlashAttention 2) so a smoke test on
# the workstation checks exactly what will run there. On an Ampere+ card PRECISION=bf16 ATTN=flash_attention_2
# is faster. Every setting is an environment variable:
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

PY="${PY:-$HOME/miniconda3/envs/streamvln/bin/python}"
GPUS="${GPUS:-1}"
DATA="${DATA:-$REPO/data/streamvln/SYN-v1}"
FOLDERS="${FOLDERS:-train/core,train/long_horizon,train/no_pointing,train/ambiguity}"   # never heldout_ask/ or test/
MODEL="${MODEL:-checkpoints/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world}"  # relative to the clone
OUT="${OUT:-$REPO/data/streamvln/runs/lora-$(date +%Y%m%d-%H%M)}"
PRECISION="${PRECISION:-fp16}"          # fp16 | bf16
ATTN="${ATTN:-sdpa}"                    # sdpa | flash_attention_2
BITS="${BITS:-4}"                       # 4 | 8 | 16
EPOCHS="${EPOCHS:-1}"
MAX_STEPS="${MAX_STEPS:--1}"            # > 0 overrides EPOCHS
BS="${BS:-1}"                           # per GPU
ACCUM="${ACCUM:-8}"                     # effective batch = BS * ACCUM * GPUS
LR="${LR:-1e-4}"
LORA_R="${LORA_R:-64}"
LORA_ALPHA="${LORA_ALPHA:-128}"
NUM_FRAMES="${NUM_FRAMES:-32}"          # steps per training sample (StreamVLN default); lower it if memory runs out
MAX_LEN="${MAX_LEN:-8192}"
WORKERS="${WORKERS:-4}"
SAVE_STEPS="${SAVE_STEPS:-200}"
SAVE_LIMIT="${SAVE_LIMIT:-6}"            # checkpoints kept (each ~2 GB): evaluate them for a learning curve
TRAINER="${TRAINER:-train_lora.py}"       # train_study.py: the injection study's dataset
RETRIES="${RETRIES:-3}"                 # after a crash (e.g. out of memory) resume from the last checkpoint

DATA="$(realpath -m "$DATA")"; OUT="$(realpath -m "$OUT")"   # train_lora.py runs inside the StreamVLN clone
VIDEO_FOLDER=""
IFS=',' read -ra parts <<< "$FOLDERS"
for f in "${parts[@]}"; do
  [[ -f "$DATA/$f/annotations.json" ]] || { echo "missing $DATA/$f/annotations.json" >&2; exit 1; }
  VIDEO_FOLDER="${VIDEO_FOLDER:+$VIDEO_FOLDER,}$DATA/$f"
done

if [[ "$PRECISION" == fp16 ]]; then PREC=(--fp16 True --bf16 False --tf32 False); else PREC=(--bf16 True --fp16 False --tf32 True); fi
# several GPUs: DDP via torchrun; non-reentrant gradient checkpointing (the reentrant default and DDP clash)
if [[ "$GPUS" -gt 1 ]]; then
  LAUNCH=("$PY" -m torch.distributed.run --nproc_per_node "$GPUS")
  MULTI=(--gradient_checkpointing_kwargs '{"use_reentrant": false}')
else
  LAUNCH=("$PY"); MULTI=()
fi

mkdir -p "$OUT"
echo "data:   $VIDEO_FOLDER"
echo "model:  $MODEL   out: $OUT"
echo "setup:  ${GPUS} GPU  ${BITS}-bit LoRA r=$LORA_R  $PRECISION  $ATTN  batch ${BS}x${ACCUM}x${GPUS}  lr $LR  frames $NUM_FRAMES"

export PYTHONNOUSERSITE=1 TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
set +e   # a crash must reach the retry below, not end the script
for attempt in $(seq 1 $((RETRIES + 1))); do
"${LAUNCH[@]}" "$REPO/training/streamvln/$TRAINER" \
  --model_name_or_path "$MODEL" \
  --version qwen_1_5 \
  --video_folder "$VIDEO_FOLDER" \
  --group_by_task False \
  --num_history 8 --num_future_steps 4 --num_frames "$NUM_FRAMES" \
  --data_augmentation True \
  --mm_tunable_parts mm_lora_layer \
  --lora_enable True --lora_r "$LORA_R" --lora_alpha "$LORA_ALPHA" --lora_dropout 0.05 \
  --bits "$BITS" \
  --vision_tower google/siglip-so400m-patch14-384 \
  --mm_projector_type mlp2x_gelu --mm_vision_select_layer -2 \
  --mm_use_im_start_end False --mm_use_im_patch_token False \
  --image_aspect_ratio anyres_max_9 --image_grid_pinpoints "(1x1),...,(6x6)" \
  "${PREC[@]}" \
  --attn_implementation "$ATTN" \
  --output_dir "$OUT" \
  --num_train_epochs "$EPOCHS" --max_steps "$MAX_STEPS" \
  --per_device_train_batch_size "$BS" --gradient_accumulation_steps "$ACCUM" \
  --learning_rate "$LR" --weight_decay 0. --warmup_ratio 0.03 --lr_scheduler_type cosine \
  --save_strategy steps --save_steps "$SAVE_STEPS" --save_total_limit "$SAVE_LIMIT" \
  --logging_steps 1 \
  --model_max_length "$MAX_LEN" \
  --gradient_checkpointing True "${MULTI[@]}" \
  --dataloader_num_workers "$WORKERS" \
  --lazy_preprocess True \
  --dataloader_drop_last True \
  --ddp_find_unused_parameters False \
  --report_to none --seed "${SEED:-42}" \
  2>&1 | tee -a "$OUT/train.log"
rc=${PIPESTATUS[0]}
[[ $rc -eq 0 ]] && exit 0
echo "[run_lora] attempt $attempt exited $rc; resuming from the last checkpoint in $OUT" | tee -a "$OUT/train.log"
sleep 20
done
exit $rc
