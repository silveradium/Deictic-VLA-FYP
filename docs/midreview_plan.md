# Mid review plan (review: Fri 18 Dec 2026, 4 p.m.)

Inventory taken on Thu 17 Dec 2026 on this machine (aberdeen, `/home/agra/deictic`). Nothing has been run yet.

## Rules for all mid-review work

1. Never overwrite or delete existing data, checkpoints or results. New outputs go in `results/midreview/`
   (in this repo: `/home/agra/deictic/Diectic-VLA-FYP/results/midreview/`).
2. Do not stop any process we did not start.
3. Every method we compare uses the same episodes, start poses, seeds and success rule.
4. Always show counts with percentages, e.g. 29/32 (91%).
5. Never guess or fill in a missing number. If something failed, say so.
6. Test every script on 2 episodes before a full run.
7. Make long jobs resumable and log them to a file.
8. Explain results in simple English.

## Main finding: there are no closed-loop results on this machine

The slides say about 75% closed-loop success in Isaac Sim (STOP within 1 m). **Nothing on this machine
backs that number.**

- No `data/streamvln/closed_loop/` folder exists in any worktree (`Diectic-VLA-FYP`, `Diectic-VLA-FYP-inj`,
  `wt-bidvln`, `wt-streamvln-train`, `pi-streamvln`). There is no `closed_loop.log`, no `OVERNIGHT_STATUS.md`
  and no closed-loop `results.jsonl` anywhere on disk.
- `review/RESULTS_LOG.md` and `review/FINAL_REPORT.pdf`'s charts (`review/charts/`) hold only open-loop
  results.
- Isaac Sim and IsaacLab are **not installed** here (`~/IsaacLab`, `~/miniconda3` do not exist).
  `closed_loop.sh` expects both. The closed loop was designed to run on "the workstation" (see
  `training/streamvln/OVERNIGHT.md`, `ABERDEEN.md`). If it ran, its results are on the workstation.
- The adapters the closed-loop queue was written for (`data/streamvln/runs/run1-syn-v1`, `run2-syn-v1`)
  are not on this machine either.

**Before 75% goes on a slide, find the source:** on the workstation, look for
`<repo>/data/streamvln/closed_loop/comparison.md` and `closed_loop/<run>/summary.md` and `results.jsonl`.

## 1. Closed-loop evaluation set

- **Scripts:** `wt-streamvln-train/training/streamvln/closed_loop.sh` (the same file is in `wt-bidvln`,
  `Diectic-VLA-FYP-inj` and `pi-streamvln`), `overnight_closed_loop.sh`, `closed_loop_summary.py`,
  `policy_server.py` / `policy_server_fp16.py`, and the sim side `data_pipeline/synthetic/closed_loop.py`.
- **Episode plan files:** `data/synthetic/SYN-v1-specs/plan/test-*.jsonl` (21 chunks, one per person,
  unseen house mp3d-17DRP5sb8fy). **These are not on this machine**, so the exact closed-loop episode list
  cannot be counted here.
- **Planned:** 60 episodes. `overnight_closed_loop.sh` runs `LIMIT=10` episodes per chunk on the 6 chunks
  with the most `core` episodes, so 6 x 10 = 60 (also stated in `OVERNIGHT.md`, "60 pointing episodes (6 people
  x 10, unseen house)"). Before that there is a 3-episode smoke test (`replay-smoke`).
- **Full set (planned, never run):** `LIMIT=0` runs every core test episode in all 21 chunks. In the exported
  open-loop copy of that house (`data/streamvln/SYN-v1/test/core/annotations.json`) that is 180 episodes:
  94 target in view, 86 out of view; blocks A 42, B 52, C 55, D 31. Episodes per person:
  15, 14, 13, 13, 13, 11, 11, 10, 9, 8, 8, 7, 7, 6, 6, 6, 6, 6, 5, 5, 1. The 6 biggest all have 10 or more,
  which is consistent with 60. (The plan files may differ slightly from this export; check them.)
- **Completed:** unknown. No results exist on this machine.
- **60 vs 80:** no closed-loop script or doc mentions 80. The only 80 found is the open-loop test set
  `SYN-v2/test/multistep` (80 episodes), which may be the source of the mix-up.
- **32 in view / 28 out of view:** cannot be checked here. It needs the plan chunks or the results.

## 2. Saved outputs of the last closed-loop run

None on this machine. Once found, `closed_loop.sh` writes this per run to `data/streamvln/closed_loop/<NAME>/`:
`results.jsonl`, `summary.md`, `episodes/*.json` (every decision and the model's moves), `frames/`,
`isaac.log` and `server.log`. It also writes `closed_loop/<NAME>.log` and `closed_loop/comparison.md`. It does not
record videos.

## 3. Open-loop test set (74 real + 260 synthetic = 334)

All in `/home/agra/deictic/Diectic-VLA-FYP/data/streamvln/` (identical copies in `wt-streamvln-train/data/streamvln/`):

| subset | episodes | file |
|---|---|---|
| real, S2S3-R2 test | 51 | `S2S3-R2/test/annotations.json` |
| real, S1-R1 test | 23 | `inj/raw/test/S1-R1/annotations.json` |
| synthetic, core | 180 | `SYN-v1/test/core/annotations.json` (+ `images/`) |
| synthetic, long horizon | 50 | `SYN-v1/test/long_horizon/annotations.json` |
| synthetic, no pointing | 30 | `SYN-v1/test/no_pointing/annotations.json` |

The last evaluation also used `SYN-v2/test/multistep` (80), `SYN-v2/test/multistep_named` (20) and
`SYN-v3/test/recovery` (60), for 494 in total. Results: `/home/agra/deictic/runs/streamvln-all-eval/`
(`streamvln-all/`, `streamvln-real-syn/`, `base/`; each has `summary.md`).

Note: `docs/finetune_plan.md` (in `wt-bidvln`) also says "train 74 of 95 episodes" for the real `deictic/`
export. That 74 is a training count, unrelated to the 74 real test episodes above.

## 4. Checkpoints

- **Base StreamVLN:** `/home/agra/deictic/models/StreamVLN-7B-realworld` (15 GB). The training scripts use
  the link `models/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world`, which points to it.
- **Fine-tuned, latest:** `/home/agra/deictic/runs/streamvln-all-lora` (LoRA adapter, final step 1953;
  also `checkpoint-1600`, `-1800`, `-1953`).
- **Fine-tuned, previous:** `/home/agra/deictic/runs/streamvln-real-syn-lora` (step 916; also `checkpoint-600`,
  `-800`, `-916`).
- **Which model gave 75%: unknown.** No closed-loop result links a checkpoint to that number. The closed-loop
  queue was written for `run2-syn-v1`, which is not on this machine.

## 5. Training script, config and time

- **Job:** `wt-streamvln-train/training/jobs/streamvln_mix.sh` (`GPU=<n> ... train`). It calls
  `training/streamvln/run_lora.sh` with `TRAINER=train_mix.py`.
- **Settings** (from the job and `runs/streamvln-all.console.log`): 1 GPU, 4-bit LoRA r=64, fp16, sdpa,
  batch 1 x accum 8, lr 1e-4, 32 frames, 1 epoch.
- **Data:** SYN-v1 train (core, long_horizon, no_pointing, ambiguity), SYN-v2 train (multistep,
  multistep_named), SYN-v3 train (core, recovery), and the real data `inj/raw/train/S1-R1` +
  `S2S3-R2/train` repeated 5 times. The job's header also mentions RxR replay and DeePoint QA (`RXR_N=2000`,
  `DPQA_N=1000`), added by `train_mix.py`.
- **Last training (`streamvln-all`):** 1953 steps in 36,872 s = **10 h 14 min**. It started Wed 16 Dec
  05:18 and finished 15:33 (status: `runs/streamvln-all.status`, rc 0). Log:
  `runs/streamvln-all-lora/train.log`.
- The previous run (`streamvln-real-syn`) took 916 steps in 14,045 s = 3 h 54 min.

## 6. GPUs (checked Thu 17 Dec, about 18:45)

**None is free.**

| GPU | card | memory used | load | what is on it |
|---|---|---|---|---|
| 0 | Quadro RTX 6000 24 GB | 23.6 GB | 100% | our `train_study.py` (Diectic-VLA-FYP-inj, since 05:28) + 2 processes of user nuwan |
| 1 | Quadro RTX 6000 24 GB | 20.0 GB | 100% | our `bidvln/train.py` (wt-bidvln, since 13:53) + our `robot_server.py` (port 8001, since 13 Dec) + 1 small process of user pasindu |
| 2 | Quadro RTX 5000 16 GB | 13.8 GB | 0% | our `streamvln_server.py` policy server (port 5801) + `yoloworld_server.py` (port 5802), both since 16 Dec |

Under rule 2, none of these is stopped without your say-so. GPU 2 is idle but has only ~2.5 GB free.
Disk: `/` is 99% full (32 GB free), so be careful with frames and videos.

### Update Thu 17 Dec, about 18:55: demo servers stopped (at your request)

You weren't using them, so these were stopped (SIGTERM) to free GPUs. GPU 2 is now fully free (16 GB). GPU 1
holds only the `bidvln-r1` training, which kept running. To start them again:

```bash
# StreamVLN policy server, port 5801, GPU 2 (adapter: runs/streamvln-all-lora, from .env)
tmux new -s roxy-streamvln -c /home/agra/deictic/Diectic-VLA-FYP 'make demo-gpu POLICY=streamvln STREAMVLN_GPU=2; bash'
# YOLO-World detector, port 5802, GPU 2
tmux new -s roxy-detect -c /home/agra/deictic/Diectic-VLA-FYP 'make detect-gpu DETECT_GPU=2; bash'
# old StreamVLN robot server, port 8001, GPU 1
tmux new -s pi-streamvln -c /home/agra/deictic/pi-streamvln \
  'CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/agra/deictic/miniforge3/envs/streamvln/bin/python -u training/streamvln/robot_server.py --bits 4 --port 8001; bash'
```

## Open questions for you

1. Where did 75% come from: which machine, which run folder, which checkpoint?
2. Can we use the workstation (with Isaac) for any closed-loop rerun, or should we copy its results here?
3. Which of our own GPU jobs may be paused or stopped to free a GPU?
