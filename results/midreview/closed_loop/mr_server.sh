#!/usr/bin/env bash
# on aberdeen: mr_server.sh <method> <gpu> <port>  -> tmux session mr-policy-<port> (ours only)
M=$1; GPU=$2; PORT=$3
R=$HOME/deictic/runs
case $M in
  all)     A="--adapter $R/streamvln-all-lora";;
  r1ask)   A="--adapter $R/bidvln-r1-lora --bidvln $HOME/deictic/wt-bidvln/training/bidvln";;
  r1block) A="--adapter $R/bidvln-r1-lora --bidvln $HOME/deictic/wt-bidvln/training/bidvln --block_ask";;
  base)    A="";;
  *) echo "unknown method $M"; exit 1;;
esac
mkdir -p $R/midreview_cl
LOG=$R/midreview_cl/$M-$PORT.server.log
tmux kill-session -t mr-policy-$PORT 2>/dev/null
AD=$(sed -n 's/.*--adapter \([^ ]*\).*/\1/p' <<< "$A")
{ echo "[start] $(date) method $M GPU $GPU port $PORT: 4-bit, fp16, sdpa, greedy (do_sample=False, num_beams=1)"
  for f in ${AD:+$AD/adapter_model.safetensors $AD/non_lora_trainables.bin} \
           $HOME/deictic/wt-streamvln-train/training/streamvln/policy_server_midreview.py \
           $HOME/deictic/wt-bidvln/training/bidvln/protocol.py; do echo "[hash] $(sha256sum $f)"; done; } > $LOG
tmux new-session -d -s mr-policy-$PORT "cd $HOME/deictic/wt-streamvln-train && CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$GPU PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false STREAMVLN_DIR=$HOME/deictic/StreamVLN SIGLIP_DIR=$HOME/deictic/models/siglip-so400m-patch14-384 $HOME/deictic/miniforge3/envs/streamvln-train/bin/python -u training/streamvln/policy_server_midreview.py --port $PORT --model $HOME/deictic/models/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world $A --bits 4 --precision fp16 --attn sdpa 2>&1 | tee -a $LOG"
echo "started $M on GPU $GPU port $PORT, log $LOG"
