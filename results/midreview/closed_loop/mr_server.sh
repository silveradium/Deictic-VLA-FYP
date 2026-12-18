#!/usr/bin/env bash
# on aberdeen: mr_server.sh <method> <gpu> <port>  -> tmux session mr-policy-<port> (ours only)
M=$1; GPU=$2; PORT=$3; SRV=policy_server_midreview.py
R=$HOME/deictic/runs
case $M in
  all)     A="--adapter $R/streamvln-all-lora";;
  r1ask)   A="--adapter $R/bidvln-r1-lora --bidvln $HOME/deictic/wt-bidvln/training/bidvln";;
  r1block) A="--adapter $R/bidvln-r1-lora --bidvln $HOME/deictic/wt-bidvln/training/bidvln --block_ask";;
  base)    A="";;
  r1ask-low) A="--adapter $R/bidvln-r1-lora --bidvln $HOME/deictic/wt-bidvln/training/bidvln --ask_threshold 0.15"; SRV=policy_server_threshold.py;;
  everything-yolo-ask) A="--adapter $R/streamvln-all-lora --bidvln $HOME/deictic/wt-bidvln/training/bidvln --ask_code $R/yolo_ask_robot_code --detector http://127.0.0.1:5812 --sessions 2"; SRV=policy_server_yoloask.py;;
  *) echo "unknown method $M"; exit 1;;
esac
mkdir -p $R/midreview_cl
LOG=$R/midreview_cl/$M-$PORT.server.log
tmux kill-session -t mr-policy-$PORT 2>/dev/null
AD=$(sed -n 's/.*--adapter \([^ ]*\).*/\1/p' <<< "$A")
{ echo "[start] $(date) method $M GPU $GPU port $PORT: 4-bit, fp16, sdpa, greedy (do_sample=False, num_beams=1)"
  for f in ${AD:+$AD/adapter_model.safetensors $AD/non_lora_trainables.bin} \
           $HOME/deictic/wt-streamvln-train/training/streamvln/policy_server_midreview.py \
           $HOME/deictic/wt-bidvln/training/bidvln/protocol.py; do echo "[hash] $(sha256sum $f)"; done
  [[ $SRV == policy_server_midreview.py ]] || echo "[hash] $(sha256sum $HOME/deictic/wt-streamvln-train/training/streamvln/$SRV)"
  if [[ $SRV == policy_server_yoloask.py ]]; then   # YOLO-World beside the policy, same GPU (tmux mr-yolo-5812)
    for f in $HOME/deictic/wt-streamvln-train/training/streamvln/$SRV $R/yolo_ask_robot_code/*.py $HOME/deictic/models/yolo-world/yolov8x-worldv2.pt; do echo "[yolo] $(sha256sum $f)"; done
    curl -sf http://127.0.0.1:5812/health > /dev/null || { tmux kill-session -t mr-yolo-5812 2>/dev/null
      tmux new-session -d -s mr-yolo-5812 "cd $R && CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$GPU PYTHONNOUSERSITE=1 DETECT_HOST=127.0.0.1 $HOME/deictic/yoloworld-venv/bin/python -u yolo_ask_robot_code/yoloworld_server.py --weights $HOME/deictic/models/yolo-world/yolov8x-worldv2.pt --port 5812 2>&1 | tee $R/midreview_cl/yolo-5812.log"
      for i in $(seq 60); do curl -sf http://127.0.0.1:5812/health > /dev/null && break; sleep 2; done; }
  fi; } > $LOG
tmux new-session -d -s mr-policy-$PORT "cd $HOME/deictic/wt-streamvln-train && CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$GPU PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false STREAMVLN_DIR=$HOME/deictic/StreamVLN SIGLIP_DIR=$HOME/deictic/models/siglip-so400m-patch14-384 $HOME/deictic/miniforge3/envs/streamvln-train/bin/python -u training/streamvln/$SRV --port $PORT --model $HOME/deictic/models/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world $A --bits 4 --precision fp16 --attn sdpa 2>&1 | tee -a $LOG"
echo "started $M on GPU $GPU port $PORT, log $LOG"
