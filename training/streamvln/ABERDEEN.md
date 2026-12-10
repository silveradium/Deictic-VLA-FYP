# Handoff: StreamVLN LoRA training on aberdeen

For the Claude Code session running on aberdeen. Written 2026-12-10 on the workstation, where everything
below was built and tested. The user commits and pushes; you work from a `git pull` of branch
`systhetic-data` (sic).

## Goal

Fine-tune StreamVLN (7B, Qwen2 + SigLIP) with LoRA so it follows pointing gestures ("Go to that chair
and stop" + a person pointing), using synthetic Isaac Sim episodes already converted to StreamVLN's own
training format. On aberdeen:

1. Get the environment, model and data in place.
2. Smoke-test (20 steps), then run the full training (1 epoch).
3. Later: the final mix, which adds R2R/RxR replay (see the end).

Read `training/streamvln/README.md` first (convert, train, evaluate), then the docstrings of
`train_lora.py` and `eval_openloop.py`.

## Machine facts (from the earlier NaVILA setup; check, they may have changed)

- No root, no Docker, no SLURM; system Python 3.12 only. Internet works (Hugging Face, PyPI, GitHub).
- GPUs: 2x Quadro RTX 6000 24 GB + 1x RTX 5000 16 GB. Turing (sm_75): **no bf16, no FlashAttention 2**,
  so use fp16 + `sdpa` (the defaults of `aberdeen_lora.sh`). Train on the two 24 GB cards only.
- A user-space Miniforge may already exist at `$ROOT/miniforge3` (env `navila-train` from the NaVILA
  work). Reuse it; create a separate env `streamvln-train` (Python 3.9). Don't touch `navila-train`.

## What may already be on aberdeen (the user thinks so; not confirmed)

**StreamVLN weights.** Look for `model-00004-of-00004.safetensors` under a path containing "StreamVLN".
The base we use is `StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world`
(HF `mengwei0427/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world`).
- Same variant: pass `EXISTING_CKPT=<folder>` to the setup script (it links instead of downloading 15 GB).
- A different variant (e.g. `..._v1_3`): download the real-world one anyway. Base vs fine-tuned comparisons
  on the workstation use it.

**RxR data.** Three possible formats; only the first is usable directly:

| found | usable |
|---|---|
| `annotations.json` with entries `{id, video, instructions, actions}` + `images/<ep>/rgb/*.jpg` (StreamVLN trajectory data, HF `cywan/StreamVLN-Trajectory-Data`, which is gated) | yes, as is |
| NaVILA-format RxR (`navila_mix`, frames per 75 cm action, text answers) | no: StreamVLN needs one frame per 25 cm / 15 degree step |
| `rxr_*_guide.json.gz` only (VLN-CE episodes, no images) | no: needs the Matterport scenes to render |

Report what you find before downloading anything big.

## Steps

```bash
# 1. environment + model + data (safe to re-run; ~35 GB, 20-40 min without existing weights)
ROOT=$HOME DRIVE_URL='<Google Drive link the user gives you>' [EXISTING_CKPT=<folder>] \
  training/streamvln/aberdeen_setup.sh
#    The data is ~/SYN-v1-streamvln.tar from the workstation (4.66 GB, 113,842 frames, 10 annotations.json).
#    It extracts to data/streamvln/SYN-v1/{train,test,heldout_ask}. Never train on test/ or heldout_ask/.

# 2. smoke test: 20 steps on both 24 GB GPUs, ~5 min. Expect loss 0.1-0.4 and "Model saved to ..."
SMOKE=1 training/streamvln/aberdeen_lora.sh

# 3. full run (1 epoch, 5,486 samples, 685 optimizer steps at effective batch 8, a checkpoint every 200 steps,
#    automatic resume after a crash). Output: data/streamvln/runs/lora-<date>/
nohup training/streamvln/aberdeen_lora.sh > lora.out 2>&1 &

# 4. open-loop evaluation: base, then each checkpoint, then side by side
PY=$ROOT/miniforge3/envs/streamvln-train/bin/python
$PY training/streamvln/eval_openloop.py --name base --precision fp16 --attn sdpa
$PY training/streamvln/eval_openloop.py --name ckpt400 --adapter data/streamvln/runs/<run>/checkpoint-400 --precision fp16 --attn sdpa
$PY training/streamvln/eval_openloop.py --compare data/streamvln/eval/base data/streamvln/eval/ckpt400
#    (--vision defaults to checkpoint, which matches runs trained with patch 6)
```

The workstation's own results (runs 1 and 2, same data) are in `training/streamvln/OVERNIGHT.md`; compare
against them.

## Untested on aberdeen (tested only on the workstation's single RTX 4080)

- `aberdeen_setup.sh` as a whole. It mirrors the workstation's working env (`eval/streamvln/setup_env.sh`
  minus Habitat and flash-attn; neither is imported by training).
- Two-GPU DDP (torchrun, 4-bit per process, non-reentrant gradient checkpointing). If DDP fails and
  can't be fixed quickly, run on one 24 GB card: `CUDA_VISIBLE_DEVICES=<idx> GPUS=1 ACCUM=8 training/streamvln/aberdeen_lora.sh`.
- fp16 + sdpa itself *was* tested on the workstation: 1.75-2.2 s per sample, peak 15.8 GB on the longest
  samples (24 GB cards have room).

## Rules

- Never edit `third_party/StreamVLN` (an upstream clone at e48f6ff). Patches belong in
  `training/streamvln/train_lora.py`. It already carries six, each explained in its docstring.
- Patch 6 (added 2026-12-11, after the workstation's run 1) keeps StreamVLN's own fine-tuned vision tower;
  without it a LoRA run silently swaps in plain SigLIP (`vision_tower.py`). The training log should show
  `[vision_tower] loaded StreamVLN's fine-tuned tower (421 tensors)`. Leave `STREAMVLN_VISION` unset.
- Don't commit or push; the user does. Secrets (HF token) go in the repo's `.env`, never in tracked files.
- Keep data and outputs under `data/` (gitignored). Use absolute output paths: `train_lora.py` runs inside
  the StreamVLN clone, so relative paths land there.
- Before anything long or big (downloads over ~10 GB, multi-hour runs), say what and why to the user.

## Later: the final mix

Train on synthetic + real + replay together, so the model keeps its long-instruction skill:
`FOLDERS` in `run_lora.sh` is comma-separated and relative to `DATA`.
- Symlink each extra trajectory folder into `data/streamvln/` and list it there.
- For a subset of a big set (e.g. ~2,000 RxR episodes), write a new folder whose `annotations.json` holds
  only the chosen entries, with absolute `video` paths. StreamVLN's loader does `os.path.join(folder, video)`,
  so absolute paths work and no images need copying.
- The real-robot episodes (130, converted on the workstation) and a multi-step synthetic set will arrive
  the same way as SYN-v1 (a tar via Google Drive).
