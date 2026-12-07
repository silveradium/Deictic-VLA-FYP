# Fine-tuning NaVILA on our pointing episodes

Plan and current state, so work can continue on any machine or in a new session (a new Claude session
should start by reading this file). Branch: `data/deictic-finetune`. The question: does LoRA
fine-tuning on our real Go2 episodes teach NaVILA to go where a person points, and by how much
compared with the base model?

## Two deictic exports: which is which (2026-12-06)

| Folder (under `data/navila_mix/`) | What it is | Stops | Records (train / eval) | Used by |
|---|---|---|---|---|
| **`deictic/`** (current; scripts read this) | **Stops from the video.** Re-export of 2026-12-06 with the stop taken from the camera when the odometry ends before it | train 74 of 95 episodes (148 records with mirrors), eval 18 of 23 | 762 / 92 | every run and evaluation from now on |
| **`deictic_odom_stops/`** (backup, don't change) | **Stops from the odometry only.** The original export of 2026-11-03 | train 13 of 95 (26 + repeated 2x = 52 records), eval 3 of 23 | 666 / 77 | all runs so far: NaVILA `deictic-s1r1-lora`, `deictic-s1r1-dpqa-lora`, StreamVLN and NaVIDA `*-s1r1-dpqa-lora`, and the 3-model comparison (`runs/comparison`) |

- Same 118 episodes, same train / eval split, same frames: the new export only adds one stop frame to
  the episodes that got a video stop (137 new files; every old frame is byte-identical). Every
  non-stop record is the same in both.
- Per episode, `export_report.json` says which kind of stop it has: `"stop seen": true` (odometry) or
  `"stop from video": true` (camera).
- **The video stop:** the recording was always ended after Roxy stopped, but the odometry (~2.6 s
  late) ends while it is still moving. If the frames after the last measured unit end with 0.5 s of
  still camera (median image shift < 6 px/s, `sync.still_from`), a stop record is added whose current
  frame is the first still one. The move before it was never measured: it has no record, and its unit
  frames are not in the stop's history (the history jumps from the last measured frame to the stop).
- **Train stop share is now 19%** (148 of 762), above the 7.8% target (RxR's share): the stop repeat
  can't go below 1. Watch for early stops after retraining.
- **To reproduce the old export:** `--no-video-stop` gives files byte-identical to
  `deictic_odom_stops/`.
- **Library versions matter:** export with opencv 4.8 + numpy 1.26. With opencv 5.1 / numpy 2.5 the
  lag measurement shifts slightly, ep_017 and ep_126 drop out and the split reshuffles.
- **Not redone yet:** `deictic/frames_noperson/` is the old one copied over, so the 15 new eval stop
  frames have no masked copy: rerun `training/mask_person.py` (GPU) before the `noperson` variants.
  `eval_navila.py` / `eval_vla.py` now read the new `eval.json` (92 records), so new scores are not
  directly comparable with the old reports (77 records); compare first decisions, or point `--mix` at
  a folder whose `deictic/` is the backup.

## Status (2026-11-20)

| Step | State | Where |
|---|---|---|
| RxR replay set | done (`make rxr-replay`) | workstation |
| Export of Session 1 to NaVILA format | done (`make export SESSION=S1-R1`), checked by eye | workstation |
| Data to the laptop | done: `navila_mix.tar` (732 MB) + `SHA256SUMS` on the pendrive | pendrive |
| Training scripts | written and run | repo |
| Setup on aberdeen | done (`make train-setup`, 2026-11-03), ~30 GB under `~/deictic/` | aberdeen |
| Data check | done (`make train CHECK=1`): 666 / 2016 / 29, no missing frames | aberdeen |
| Smoke run (20 steps) | done after two 4-bit fixes (below) | aberdeen |
| Full training run | **done** 2026-11-04: 209 steps = 1 epoch, 1 h 29 m, loss 0.151 -> 0.094 | aberdeen |
| Adapter | `~/deictic/runs/deictic-s1r1-lora/`, copied to `data/runs/deictic-s1r1-lora/` (168 MB) | aberdeen + laptop |
| Evaluation script | written: `training/eval_navila.py` | repo |
| Evaluation results | running | aberdeen |
| Adapter on Roxy | to do (needs LoRA loading in the NaVILA server, and the odometry lag fixed) | workstation |

aberdeen has gone down for days at a time, and the adapter is the only thing the run cannot
reproduce cheaply: keep the copy under `data/runs/`.

## Next steps

### 1. Laptop: get the code and the data (done)

```bash
git pull                                   # branch data/deictic-finetune, after it was pushed
cd "/media/<user>/UBUNTU 24_0/deictic" && sha256sum -c SHA256SUMS
tar -xf navila_mix.tar -C <repo>/data/     # -> data/navila_mix/{deictic/,rxr/,rxr_replay.json,...}
```

The pendrive's `deictic-finetune.bundle` is an old state of the branch: use GitHub instead.

### 2. aberdeen: setup and check (done)

Folder layout (`ROOT` = the folder holding the repo clone):

```
~/deictic/Diectic-VLA-FYP/                 this repo, branch data/deictic-finetune
~/deictic/Diectic-VLA-FYP/data/navila_mix/ from the tar
~/deictic/miniforge3/, NaVILA/, models/    made by make train-setup
~/deictic/runs/<RUN>-lora/                 adapter, checkpoints, train.log
```

```bash
mkdir -p ~/deictic && cd ~/deictic
git clone https://github.com/silveradium/Diectic-VLA-FYP.git && cd Diectic-VLA-FYP
git checkout data/deictic-finetune
# from the laptop: rsync -a <repo>/data/navila_mix/ agra@<aberdeen>:~/deictic/Diectic-VLA-FYP/data/navila_mix/
make train-setup        # once, 20-40 min, ~30 GB; safe to re-run
make train CHECK=1      # ~1 min, no model
```

Without `make`: `bash training/envs/aberdeen_setup.sh`, `CHECK=1 bash training/jobs/aberdeen_lora.sh`.
`CHECK=1` should print: 2 GPUs (compute capability 7.5), attention `sdpa`, records
`{'deictic': 666, 'rxr_replay': 2016, 'rxr trajectories': 29}`, `missing frames: 0`, and one sample
of each dataset with images `(8, 3, 384, 384)`.

### 3. aberdeen: smoke run (done)

```bash
tmux new -s train       # training must survive the ssh session closing
make train SMOKE=1      # 20 optimizer steps, output in ~/deictic/runs/smoke-<date>-lora/
```

What it showed, after the two 4-bit fixes below: **25.5 s a step**, 19-21 GB a card (more than the
12-16 GB guessed here: `lm_head` is no longer quantized), attention `sdpa`, loss falling and no `nan`.
An epoch is 209 steps (1,332 deictic + 2,016 RxR samples / 16 per step), so a full epoch is ~1 h 29 m.

It was the first time NaVILA's training code ran on Turing cards and in this environment. The two
failures that actually happened are at the top of the table; both are 4-bit bugs in NaVILA's training
path that upstream never reaches, because upstream trains in bf16. `training/navila_lora.py` patches
both from outside (`patch_4bit_loading`), so the fork stays unedited.

| Symptom | Try |
|---|---|
| `set_module_quantized_tensor_to_device() got an unexpected keyword argument 'fp16_statistics'` | **happened.** The fork's `transformers_replace/modeling_utils.py` is older than the installed transformers 4.37.2, which renamed the argument to `quantized_stats`. Patched |
| `RuntimeError: Only Tensors of floating point and complex dtype can require gradients` in `_get_resized_lm_head` | **happened.** `train.py` sets `llm_int8_skip_modules=["mm_projector"]`, replacing the default list, so `lm_head` is quantized; its packed `Params4bit` shape is read as the vocabulary size, the no-op embedding resize then builds a uint8 `nn.Linear`. Patched by keeping `lm_head` in fp16 (~1 GB a card) |
| setup: `conda install ... cuda-toolkit` fails or is very slow | install only `cuda-nvcc cuda-cudart-dev` from the same channel (nvcc for deepspeed's install, libcudart for bitsandbytes) |
| `bitsandbytes` "CUDA Setup failed" / no 4-bit | `export LD_LIBRARY_PATH=$CONDA_PREFIX/lib:$LD_LIBRARY_PATH`; or `BNB_CUDA_VERSION=121` |
| "FlashAttention only supports Ampere GPUs or newer" | something other than the Llama attention calls flash: see the traceback; extend the swap in `training/navila_lora.py` |
| DDP error ("mark a variable ready only once", unused parameters) | first confirm the rest works on one GPU: `GPUS=0 GRAD_ACC=16 make train SMOKE=1`; then fix DDP (reentrant gradient checkpointing with DDP is the usual cause) |
| loss `nan` (fp16 overflow) | `LR=5e-5`; check which module overflows |
| out of memory | shouldn't happen at 1 sample per GPU; report the numbers |

### 4. aberdeen: full run (done)

```bash
make train              # -> ~/deictic/runs/deictic-s1r1-lora/ (RUN=, EPOCHS=, LR=, GPUS= to change)
```

Checkpoints every 50 steps; starting it again with the same `RUN` resumes. A folder that holds a
finished run makes NaVILA skip training: use a new `RUN` name for a new run. The adapter
(`adapter_model.*`, `adapter_config.json`, `non_lora_trainables.bin`, `config.json`) is small; copy the
run folder back through the laptop.

**The run of 2026-11-04** (`~/deictic/runs/deictic-s1r1-lora/`, copied to `data/runs/`):

| | |
|---|---|
| Steps | 209 = 1.00 epoch, 5,332 s (1 h 29 m), 25.5 s a step |
| Loss | first 20 steps 0.151 -> last 20 steps 0.094 (final `train_loss` 0.114), no `nan` |
| Memory | 19-21 GB of each 24 GB card, both at 98-99% |
| Adapter | 448 tensors, 41.9 M parameters fp32 (168 MB); r16 / alpha 32 / dropout 0.05 over 224 modules = 32 layers x {q,k,v,o,gate,up,down}, every one under `llm.`, so the vision tower and projector stayed frozen |
| Checked | none of the 224 `lora_B` matrices is all-zero (they start at zero, so this is what says gradients reached every module); no `nan`/`inf` in any tensor |

The loss is over the mixture, which is ~60% RxR the base model already knows, and the starting loss is
already low because the base model speaks NaVILA's action format: the fall from 0.151 to 0.094 says
training worked, not that the model learned to follow pointing. Only step 5 answers that.

### 5. Evaluation (`training/eval_navila.py`, run on aberdeen)

Base model vs fine-tuned adapter, same inputs, same prompt, greedy decoding.

```bash
tmux new -s eval
make train-eval                        # -> ~/deictic/runs/deictic-s1r1-lora/eval/ (RUN=, GPU=)
make train-eval ARGS="--limit 2"       # the first two episodes, to see it work
#   --variants base,adapter,adapter-ablate,base-rxr,adapter-rxr   (the default)
#   --precision 4bit if fp16 does not fit; --force to answer again instead of reusing the files
```

Without `make`: `training/jobs/aberdeen_eval.sh`, or `python training/eval_navila.py --adapter <run>`.

One model is in memory at a time (fp16 8B on one 24 GB card, `CUDA_VISIBLE_DEVICES=0`): the base model
answers its variants, is dropped, then the adapter run is loaded. Each variant's answers are written
to `eval/predictions_<variant>.json` as they are produced, so re-scoring is free and an interrupted
run continues where it stopped. Takes about an hour for the 831 answers of the five default variants.

- **Loading.** `llava.model.builder.load_pretrained_model(path, name, model_base=...)` for both: the
  run folder's name must contain `lora`, or the builder quietly loads it as a whole model. Not
  `quick_infer.load_model(..., "fp16")`, whose 11 GiB cap is for the workstation's 16 GB card and would
  force CPU offloading here. `navila_lora.use_sdpa_if_needed("auto")` runs first (Turing).
- **Is the adapter really there?** NaVILA's LoRA path is unexercised, so the report ends with two
  checks: the summed norm of three layers' `q_proj` (a merged LoRA delta is small and nearly
  orthogonal, so one layer alone only moves the fifth decimal), and how many records the two variants
  answered differently. The second is the one that matters.
- **Inputs.** Each record of `deictic/eval.json` (77 records, 23 episodes): frames from
  `deictic/frames/`, sampled to 8 with `llava.mm_utils.vlnce_frame_sampling` as in training; prompt =
  `quick_infer.predict`'s (identical to the training prompt in `LazyVLNCEDataset`). Parse with
  `navila_go2.common.mid_level.parse_navila_output`.
- **Metrics.** Headline: the first decision of each episode (record `-0`): turn direction correct
  (left / right / forward) and angle error. Then per record: action type accuracy, exact answer, angle
  error for turns, distance error for forward, stop recall (only 3 eval episodes have a stop: report,
  don't over-read). Break down by the episode fields in `deictic/export_report.json` (`per episode`):
  `turn group`, `named`, `verb`.
- **Gesture ablation** (`adapter-ablate`). The same records with each episode's pointing frames (the
  first `pointing frames` of its history, 2-4 in the eval episodes) dropped from the front. Dropping
  rather than replacing them with the frame at go, because that frame can still show the arm; a
  history shorter than 8 frames is padded at the front by `vlnce_frame_sampling`, as in training.
- **Forgetting.** A few hundred records of `rxr_eval.json` (whole trajectories, frames in `rxr/`; the
  base model trained on these): action type accuracy and exact answer, base vs fine-tuned.
- **Output.** `runs/<RUN>-lora/eval/`: `predictions_<variant>.json` (every answer), `report.json`
  (every metric and per-record row) and `report.md` (the tables), also printed at the end.

### 6. The adapter on Roxy

- The NaVILA server (`navila_go2/server/navila_server.py`, via `quick_infer.load_model`) has no
  `model_base` argument, so it can't load a LoRA adapter yet. Either add one, or merge the adapter
  into the base weights once (`merge_and_unload`) and serve the merged model.
- **Before moving Roxy:** `navila_node` closes its turns on odometry, and the odometry arrived ~2.6 s
  late in Session 1 (below). Measure the lag on the live setup first, or turns will overshoot.

### Later

- Recorder: keep recording after the second Enter until the odometry shows Roxy stopped (or 3 s
  longer), so drives keep their endings and stops; log `t_go`. Keep a collection log (episode -> target,
  condition) so results can be broken down by T0-T6 and blocks.
- Instruction typos: `ep_012` "CoGo there and stop" (eval), `ep_065` "\Go there and stop" (train). Fix
  in `episode.json`, re-export, re-tar (raw data and the export env are on the workstation).
- More sessions / rooms / people; the ambiguous-target episodes; DeePoint augmentation.

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Labels | NaVILA's exact training wording, made from odometry at export time: `The next action is turn left 45 degree.`, `... move forward 75 cm.`, `I think I should stop because I have finished the instruction.` | 130 episodes is too few to also teach a new output format; keeps the base model comparable |
| Model input | Same rules as inference (`roxy.yaml` navila_node: `image_mode: crop`, `gesture_frames: 4`, `gesture_window_s: 3.0`). Pointing frames go first in the history; NaVILA's frame sampling always keeps frame 0 | What the model is trained on must match what Roxy gives it |
| Test split | Random 20% of episodes (seed 0), drawn within each first-turn group (left / right x under / over 45 degrees, straight) | Recording order did not always follow the protocol, so spots can't be recovered; the groups keep left/right and small/large turns balanced in the test set |
| Missing endings | Keep only actions the odometry saw completed. Stop: from the odometry when it saw it, else (since 2026-12-06) from the camera when the video ends still; the unmeasured last move still has no record | The odometry lag cut off the end of most drives (below); invented move sizes would be worse than fewer labels, but the stop itself is visible in the video (recordings were ended after Roxy stopped) |
| Mirroring | Every train episode is added a second time mirrored: frames flipped left-right, turn left / right swapped (`--no-flip` to leave out). Eval episodes are never mirrored | A mirrored episode is a valid one (person points the other way, robot turns the other way; frames are cropped about the heading). Doubles the train set and balances left / right, but adds no new rooms, people or targets |
| Replay | RxR only: per epoch our 666 train records x2 plus ~2,000 RxR records (29 whole trajectories of `rxr_replay.json`), so ours are ~40% | Against forgetting general navigation, without repeating our small set 10x+; R2R would be a 20 GB download |
| Training | LoRA r16 / alpha 32 / dropout 0.05 on the language model only, 4-bit NF4 base, vision tower and projector frozen; lr 1e-4 cosine, warmup 3%; 16 samples per step; 1 epoch | Small dataset; fits a 24 GB card; a first run to compare against the base model |
| Hardware | aberdeen (ENTC): 2x Quadro RTX 6000 24 GB, one process per GPU (`torchrun`), fp16 + PyTorch attention (Turing) | The workstation is needed for other work; only the laptop reaches aberdeen |

## The dataset (Session 1)

One room (HQ living room), one person, 130 episodes, fixed wording ("go there", "go to that chair").
Protocol: T0 empty floor (10 episodes, P1-P10). T1 dustbin, T2 chair, T3 shoes, T4 fan, T5 brooms with
distractors, T6 doors (20 each). Blocks of 5: A in view + gesture, B in view + gesture + name (spots
P1'-P5'), C out of view + gesture, D out of view + gesture + name (P6'-P10'). Doors vary the start pose
(SP1-SP10, SP1'-SP10').

Raw episodes: `data/S1-R1/` on the workstation (`ep_001`-`ep_130`, 1.3 GB; `test/` is not an episode),
written by the recorder of commit c3e6d3a: `episode.json` has `t_start` / `t_end` only (the instruction
was typed after the drive), so the export takes "driving starts" from the odometry. The recording order
did not always follow the protocol, so conditions, blocks and spots are not known per episode; results
are broken down by what the data itself shows: first-turn direction and size, object named or not,
"come" or "go".

### What the data showed

- **Odometry is late.** It reaches the recorder later than the camera frames: about 2.6 s in most
  episodes (2.35-2.85 s), 0-1.5 s in a few (ep_001, 017, 018, 034, 036, 050, 125). Measured per
  episode by matching the image's sideways shift with the odometry's turn rate
  (`data_pipeline/real/sync.py`) and corrected before labelling. Checked by eye on several episodes.
- **The end of most drives is missing.** The recording stopped while the odometry was still seconds
  behind, so in most episodes the odometry ends with Roxy still moving. The pointing, the first turn and
  the first steps survive; the last steps and the stop mostly do not. Only 16 of the 118 used episodes
  have their stop in the odometry. `/imu` and `/go2_states` don't help: both come over the same link and
  are exactly as late (measured 2026-12-06, all 130 episodes). The camera does see the stop: 92 of the
  118 now get it from the video (see "Two deictic exports" above).
- **Left out (12):** no odometry (ep_030), robot never moves in the odometry (ep_031), lag not
  measurable (camera gaps, ep_020, 032, 033, 121, 122), odometry gap (ep_016), driving starts before
  2 pointing frames (ep_019, 035), nothing completed before the odometry ends (ep_060, 077).

### Export result (`make export SESSION=S1-R1`, seed 0)

Original export, odometry stops only (2026-11-03, now `data/navila_mix/deictic_odom_stops/`):

| | Episodes | With stop | Records | First-turn groups |
|---|---|---|---|---|
| train | 95 + 95 mirrored | 13 + 13 | 666 | left 37 small / 52 large, right 37 / 52, straight 12 |
| eval | 23 | 3 | 77 | left 4 / 5, right 5 / 8, straight 1 |

Train answers: turn left 36%, turn right 36%, forward 20%, stop 7.8% (stop records repeated 2x to
match RxR's stop share). Without mirroring: 333 records, right 43% / left 29%. Per-episode details
(split, turn group, lag, labels, problems): `export_report.json` in that folder.

Current export, stops from the video too (2026-12-06, `data/navila_mix/deictic/`; same episodes,
split and turn groups):

| | Episodes | With stop (odometry + video) | Records |
|---|---|---|---|
| train | 95 + 95 mirrored | (13 + 61) x 2 = 148 | 762, stop 19% (not repeated) |
| eval | 23 | 3 + 15 = 18 | 92 |

## Where the data lives and moves

```
workstation:  data/S1-R1/                         raw episodes (bags + episode.json), 1.3 GB
                 -> make export      -> data/navila_mix/deictic/   frames, train.json, eval.json, report
              NaVila/NaVILA/NaVILA-Dataset/RxR/   full RxR (annotations + 23 GB frames)
                 -> make rxr-replay  -> data/navila_mix/rxr_replay.json, rxr_eval.json, rxr/
              data/navila_mix/ -> pendrive navila_mix.tar (732 MB, SHA256SUMS)
laptop:       the only machine that reaches aberdeen: tar -> data/navila_mix/ -> rsync to aberdeen
aberdeen:     NaVILA fork + base model from Hugging Face (make train-setup) -> runs/<RUN>-lora/
                 -> adapter (small) back through the laptop to the workstation for Roxy
```

Both export targets run on the host in the conda env `deictic_export`
(`data_pipeline/export/requirements.txt`; see the Makefile). Re-exporting needs the workstation.

### RxR replay set

`make rxr-replay` (`data_pipeline/export/rxr_replay.py`) picked whole RxR trajectories with seed 0 and
copied only their frames from the local RxR, instead of the notebook's 24 GB download:

| File in `data/navila_mix/` | Content |
|---|---|
| `rxr_replay.json` | 100 trajectories, 6,392 records; training uses ~2,000 of them (whole trajectories, seed 0) |
| `rxr_eval.json` | 50 other trajectories, 3,432 records: what fine-tuning forgets (the base model saw them) |
| `rxr/` | 19,551 frames (558 MB), the image folder of both sets |
| `rxr_report.json` | seed, trajectory ids, counts |

Checked: no overlap, no missing frames, records identical to the source, stop share 7.8% (RxR 8.0%).

## Training code

- `training/envs/aberdeen_setup.sh` (`make train-setup`): Miniforge in user space (aberdeen has no
  root, pip, conda or Docker, and Python 3.12 only), env `navila-train`: Python 3.10, CUDA 12.1 toolkit,
  torch 2.3.0, NaVILA's packages at the versions of the workstation's working env
  (`docker/navila/constraints.txt`), NaVILA's patched transformers / deepspeed files, the flash-attn
  wheel (imported by NaVILA's code, never run on Turing); the fork `silveradium/NaVILA` at 6a8aef1 (its
  `llava/` = upstream 76b98f2); the base model `a8cheng/navila-llama3-8b-8f`. Not yet run anywhere:
  running the Miniforge installer on the workstation was blocked.
- `training/jobs/aberdeen_lora.sh` (`make train`): the torchrun command and all settings, overridable
  from the environment; `CHECK=1` and `SMOKE=1` modes.
- `training/navila_lora.py`: runs NaVILA's own trainer (`llava/train/train.py`, as `train_mem.py` does)
  and adds four things without editing the fork:
  - It registers the `deictic` and `rxr_replay` datasets for `--data_mixture`, and writes the RxR subset
    to the run folder.
  - It swaps the attention kernel on GPUs older than Ampere. NaVILA's patched Llama always calls
    FlashAttention 2, so only that call is replaced by PyTorch's `scaled_dot_product_attention`, with the
    same masking. It was checked against NaVILA's real flash path on the workstation: same output to
    fp16 precision, with padding, packed sequences and generation. The adapter is the same either way.
  - `patch_4bit_loading` fixes the two 4-bit bugs of step 3: the renamed `fp16_statistics` argument,
    and `lm_head` being quantized along with the rest.
  - It applies `train_mem.py`'s patches.

  Checked on the workstation: data check passes, all job arguments parse with NaVILA's parser. The
  workstation's `navila` conda env is incomplete (no PIL, pandas, sympy), so local tests there need
  those packages from a separate `--target` folder.
- `training/eval_navila.py`: step 5. Imports `use_sdpa_if_needed` and `patch_4bit_loading` from
  `navila_lora`, and the prompt (`quick_infer.predict`, `normalize_instruction`), frame sampling and
  answer parser from the fork, so a record is built at evaluation exactly as `LazyVLNCEDataset` built
  it during training.

## Open questions

- Whether one epoch is the right length: with the evaluation in place, a second run (`EPOCHS=2`, a new
  `RUN`) is now a cheap comparison at 1 h 29 m an epoch. Nothing held out during training says so.
- Serving the adapter: `model_base` in the NaVILA server or a merged model (step 6).
- Where the per-episode collection log is (episode ID, target spot, instructor position, result).

Answered: speed and memory on the RTX 6000s (25.5 s a step, 19-21 GB a card, step 3); the gesture
ablation drops the pointing frames rather than replacing them (step 5).
