# StreamVLN fine-tuning on the synthetic pointing data

LoRA fine-tuning of StreamVLN (`third_party/StreamVLN`, upstream clone, never edited) on Isaac Sim pointing
episodes, and open-loop evaluation against the base model.

## 1. Convert (workstation)

```
~/miniconda3/envs/env_isaaclab/bin/python data_pipeline/synthetic/to_streamvln.py data/synthetic/SYN-v1 data/streamvln/SYN-v1
```

30 s for SYN-v1. Output is StreamVLN's own trajectory layout (`<split>/<category>/annotations.json` +
`images/<episode>/rgb/*.jpg`), see `data/streamvln/SYN-v1/README.md`. Uses Isaac's Python because the bag
readers in `data_pipeline/synthetic/.deps` are built for 3.11.

- `train/`: core, long_horizon, no_pointing, ambiguity (go only). 5,001 episodes.
- `heldout_ask/`: train-split ask episodes, never trained on (ask-trigger evaluation).
- `test/`: the unseen house, every category.

## 2. Train

| where | command | notes |
|---|---|---|
| workstation (RTX 4080 16 GB) | `PRECISION=bf16 ATTN=flash_attention_2 training/streamvln/run_lora.sh` | ~2.5 h per epoch, peak 12 GB |
| aberdeen (2x RTX 6000 24 GB) | `training/streamvln/aberdeen_setup.sh` once, then `SMOKE=1 training/streamvln/aberdeen_lora.sh`, then `training/streamvln/aberdeen_lora.sh` | fp16 + sdpa (Turing) |

`run_lora.sh` defaults: 4-bit LoRA r=64 on every LLM linear layer, lr 1e-4 cosine, effective batch 8,
1 epoch, a checkpoint every 200 steps (all kept, for a learning curve), automatic resume after a crash.
Every setting is an environment variable (see the top of the script).

`train_lora.py` runs StreamVLN's own trainer after six patches (4-bit loading and save fixes, no DeepSpeed,
loss on the action tokens only, StreamVLN's own vision tower); the reasons are in its docstring.

**Vision tower.** A LoRA run makes StreamVLN's trainer drop the checkpoint's fine-tuned SigLIP and load the
plain hub SigLIP instead; on our frames the two give very different features (cosine ~0.5).
`vision_tower.py` puts StreamVLN's weights back (default since 2026-12-11). `run1-syn-v1` was trained
before the fix, with plain SigLIP: evaluate it with `--vision siglip`, or reproduce it with
`STREAMVLN_VISION=siglip`.

## 3. Evaluate (open loop)

```
python training/streamvln/eval_openloop.py --name base
python training/streamvln/eval_openloop.py --name run1-ckpt400 --adapter data/streamvln/runs/run1-syn-v1/checkpoint-400
python training/streamvln/eval_openloop.py --compare data/streamvln/eval/base data/streamvln/eval/run1-ckpt400
```

Run with the `streamvln` env's Python. `--vision checkpoint` (default) or `siglip` must match how the adapter
was trained (see above); `training/streamvln/overnight.sh` is a worked example that queues several evaluations. Teacher-forced: the true frames and earlier actions go in, and at every
step it reads the model's probabilities for STOP / forward / left / right. The key number is
`first_action_acc`: the first move, decided from frame 0 (the person holding the point). Results are split by
condition, block, near/far, response and whether the pointing hand is visible. The AUROC of first-action
entropy for ask vs go is the baseline for the ask-trigger work (add `--subsets heldout_ask/ambiguity`).
Closed-loop success (does the dog arrive) needs Isaac and is not measured here.
