# Handoff: overnight StreamVLN runs on the workstation (2026-12-11)

For whoever picks this up next (a person or a Claude Code session on this machine). Read
`training/streamvln/README.md` first for what the scripts do.

## The question

Does StreamVLN learn to follow pointing ("Go to that chair and stop" + a person pointing) from the synthetic
Isaac Sim episodes, judged on a house it never saw in training? This must be answered before the real
robot data is mixed in.

**What counts (the repo owner's words): the robot turns, drives and STOPS AT THE RIGHT TARGET, within some
radius.** The exact action sequence may differ, as it will in a real demo. That is the closed-loop test below.
The open-loop numbers only check, step by step, that the model reads the gesture.

## What is running

`training/streamvln/overnight.sh` was started detached at 00:15 on Fri 11 Dec. In order:

| step | what | time |
|---|---|---|
| 1 | wait for run 1 (`data/streamvln/runs/run1-syn-v1`, 1 epoch, 685 steps) to finish | until ~00:35 |
| 2 | evaluate run 1, the base model, and the base model with plain SigLIP | ~20-30 min |
| 3 | train run 2: same recipe with StreamVLN's own vision tower (`data/streamvln/runs/run2-syn-v1`) | ~2 h 15 min |
| 4 | evaluate run 2, then checkpoints 200/400/600 of both runs (learning curves) | ~45 min |
| 5 | retry any evaluation that failed | |

A second queue, `training/streamvln/overnight_closed_loop.sh` (started 00:55), takes over after step 3's run 2
open-loop evaluation. It pauses `overnight.sh`, runs the **closed-loop test** (below), then resumes
`overnight.sh` for the learning curves:

| step | what | time |
|---|---|---|
| a | smoke test: scripted actions on 3 episodes (checks the Isaac loop; stops the queue if it yields nothing) | ~5 min |
| b | closed loop, 60 pointing episodes (6 people x 10, unseen house): run 2, base, scripted actions, run 1 | ~45 min each |
| c | `data/streamvln/closed_loop/comparison.md`, then `overnight.sh` resumes | |

Expected finish: around 07:00-08:00. Its log: `data/streamvln/closed_loop.log`; per run
`data/streamvln/closed_loop/<name>.log`, `<name>/isaac.log`, `<name>/server.log`.

```bash
cat data/streamvln/OVERNIGHT_STATUS.md               # one line per step, FAILED lines point to their log
tail -f data/streamvln/overnight.log                 # everything
nvidia-smi                                           # training ~12.5 GB, evaluation ~6-8 GB
touch data/streamvln/OVERNIGHT_STOP                  # stop after the current step
pkill -f "overnight[.]sh"; pkill -f "train_lora[.]py"; pkill -f "eval_openloop[.]py"   # stop now
```

The queue can be restarted: `setsid nohup training/streamvln/overnight.sh >> data/streamvln/overnight.log 2>&1 &`.
Finished evaluations and a finished run 2 are skipped, and an interrupted run 2 resumes from its last checkpoint.

## Then: SYN-v2 generation (multi-step + ambiguity pairs)

`data_pipeline/synthetic/after_evals_generate.sh` (started ~01:45) waits until both queues above are finished
and nothing else uses the GPU. Then it generates `data/synthetic/SYN-v2` (planned with
`generate.py plan --set v2`, 2 workers, ~6-7 h, ~30 GB) and converts it to `data/streamvln/SYN-v2`. Progress
lines also go to `OVERNIGHT_STATUS.md` (tagged `[SYN-v2]`); details in `data/synthetic/SYN-v2/run.log`,
`logs/`, `summary.json`.

| category | train | test (unseen house) | what |
|---|---|---|---|
| multistep | 800 | 80 | pointed first leg + 1-2 spoken legs: "Go to that chair, then turn left and go to the red stool and stop" |
| multistep_named | 200 | 20 | the same with a named first leg, person not pointing (plain-instruction baseline) |
| ambiguity_pairs | 150 pairs | - | clear vs ambiguous twins for the ask-trigger evaluation; training houses, so they go to `heldout_pairs/`, never `train/` |

- **Pause any time** (e.g. to reboot to Windows): `make synth-pause SYNTH_OUT=data/synthetic/SYN-v2`. Workers
  finish their episode and exit. Resume: `make synth-run SYNTH_OUT=data/synthetic/SYN-v2`; finished episodes
  are skipped. After a resume, convert with `~/miniconda3/envs/env_isaaclab/bin/python
  data_pipeline/synthetic/to_streamvln.py data/synthetic/SYN-v2 data/streamvln/SYN-v2`.
- **How it's built:** `taxonomy.py` `Sampler.sample_multistep` (docstring). Landmarks are props of a category
  not otherwise in the scene, so "the red stool" is unique. The turn phrase comes from the route at each
  junction. The robot drives through the earlier stops and stops at the last landmark.
- **Untested in Isaac:** the multi-step specs were only sampled and checked on the CPU, since the GPU was busy
  all night. The spec format is SYN-v1's plus extra fields, so the simulator runs them unchanged. Check the
  first episodes' success in `summary.json` / `logs/`.

## Why there is a run 2 (vision tower)

Run 1 was trained with the wrong image encoder. StreamVLN fine-tuned its SigLIP vision tower, and the
checkpoint stores those weights. A LoRA-only run (`mm_tunable_parts=mm_lora_layer`) makes StreamVLN's
trainer drop them (the warning "Some weights of the model checkpoint ... were not used" in
`run1-syn-v1/train.log`) and load the plain hub SigLIP instead. On our frames the two encoders' features
have a cosine similarity of only ~0.5. So run 1's adapter also had to adapt to a different encoder.

`vision_tower.py` fixes this, and `train_lora.py` and `eval_openloop.py` now use StreamVLN's own tower by
default. Run 1 is evaluated with the encoder it was trained with (`--vision siglip`). The base model is
evaluated both ways:

| result | model | vision tower | meaning |
|---|---|---|---|
| `base` | StreamVLN as published | its own | the true baseline |
| `base-siglip` | StreamVLN | plain SigLIP | run 1's starting point |
| `run1-final` | + run 1 adapter | plain SigLIP | gain from run 1, read against `base-siglip` |
| `run2-final` | + run 2 adapter | its own | **the clean result**, read against `base` |

## Closed-loop test (the main result)

`data/streamvln/closed_loop/comparison.md`. The model drives the simulated Go2 (physics, walking policy) in the
test house, in the loop StreamVLN uses on its own real Go2:
- it sends a frame to the model and gets up to 4 moves;
- it adds them to a goal pose and drives there with a PD controller;
- it repeats, until STOP or 60 s.

The model is served by `training/streamvln/policy_server.py` (StreamVLN's own `VLNEvaluator` with streaming
memory); the sim side is `data_pipeline/synthetic/closed_loop.py`.

- **success**: said STOP within 1.0 m of where the scripted route stops (also 0.5 and 1.5 m).
- **stopped at the pointed object**: the target is the nearest object to the stop point.
- **reached within 1 m**: got there at some point, stopped or not ("found it but didn't stop" = this minus success).
- **replay**: the episode's own scripted moves driven through the same controller. This is the ceiling, the
  best any model can score given how the 25 cm / 15° moves and the controller lose accuracy.

Run one by hand: `NAME=run2 ADAPTER=data/streamvln/runs/run2-syn-v1 LIMIT=10 training/streamvln/closed_loop.sh`
(details at its top). The GPU must be free (policy ~7 GB + Isaac ~4 GB).

## Reading the open-loop results

All results are in `data/streamvln/eval/`. Start with `headline.md` (base, base-siglip, run1-final and
run2-final side by side). `run1_vs_base.md` exists as soon as step 2 is done. `curve_run1.md` and
`curve_run2.md` show the learning curves. Each run's folder has `summary.md` with every metric, and
`per_episode.jsonl` with every episode (instruction, true and predicted actions, first-step probabilities).

- **first_action_acc**: the main pointing number. The first move is decided from frame 0, where the person
  is still holding the point, so for "go to that chair" the turn direction must come from the gesture.
  Chance is roughly 0.33 (forward/left/right).
- **first_wrong_way**: turned left when it should go right, or the reverse. This should drop toward 0.
- **action_acc**: every step, given the true earlier steps. Inflated by long straight runs, so compare runs
  against each other, not against 1.0.
- **stop_recall**: STOP at the right place.
- **Subsets.** `test/core` holds the pointing tasks. `test/long_horizon` has a long route after the point.
  `test/no_pointing` uses named targets only and checks that ordinary instructions still work.
  `test/ambiguity*` holds two-candidate scenes.
- **Per-taxonomy tables.** They split results by condition T0-T6, block A-D, near/far, the target in view
  or not, and the pointing hand visible in frame 0 or not.

This is open-loop: the true frames are fed in, so it measures decisions, not whether the dog arrives.
Closed-loop success needs Isaac and comes later.

## If something failed

- **An evaluation FAILED.** Read `data/streamvln/eval/<name>/eval.log`. The model-loading path in
  `eval_openloop.py` changed on 11 Dec (vision tower), and step 2 is its first GPU run. Fix the script, then
  rerun the queue or just that evaluation. The exact commands are in `overnight.sh` (`evaluate` lines).
- **Run 2 FAILED.** Read `data/streamvln/runs/run2-syn-v1/train.log`. The log should contain
  `[vision_tower] loaded StreamVLN's fine-tuned tower (421 tensors)` near the top. An out-of-memory error
  resumes by itself (3 retries).
- **Rules.** Don't edit `third_party/StreamVLN`; patches go in `training/streamvln/train_lora.py`. The
  repo owner commits and pushes. Ask before deleting runs: they are the only copies.

## After this (agreed plan, in order)

1. Look at `closed_loop/comparison.md` first, then `eval/headline.md`. If run 2's closed-loop success is well
   above base and reasonably close to replay, the synthetic data teaches pointing and the plan continues.
   If not, check the per-taxonomy tables, and look at `closed_loop/<run>/frames/` and `episodes/*.json`
   (every decision, with the model's moves) before anything else. Then run the full closed-loop test set
   (`LIMIT=0`; all 21 people, ~3 h per model; add `CATEGORIES=core,ambiguity_pairs` for the pairs).
2. Convert the ~130 real robot episodes (S1-R1) to the same StreamVLN format. The rounding to 25 cm / 15°
   is the same as in `data_pipeline/synthetic/to_streamvln.py`, and the real export is on branch
   `data/deictic-finetune`.
3. Build a small multi-step pointing generator (2-4 steps, e.g. "go to that door, then turn left at the
   lamp") from the existing houses.
4. Final mix on aberdeen (`training/streamvln/ABERDEEN.md`): synthetic + real + R2R/RxR replay. The replay
   keeps StreamVLN's long-instruction skill. The HF trajectory data `cywan/StreamVLN-Trajectory-Data` is
   gated; request access, or use aberdeen's copy if it is in StreamVLN's format.
