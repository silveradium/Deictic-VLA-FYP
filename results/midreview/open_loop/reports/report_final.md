# Mid-review open-loop evaluation: FINAL REPORT (Fri 18 Dec 2026)

Project: deictic (pointing) navigation for a Unitree Go2 robot dog ("Roxy"). A person points and says, for example,
"Go to that chair and stop"; the robot must walk to the object the person means and stop there. The robot has four
moves: forward 25 cm, turn left 15°, turn right 15°, and STOP. BiD-VLN adds a fifth answer, "?" (ask).

This report is the **open-loop** test for the mid-review (Fri 18 Dec, 4 pm). It is self-contained: every number,
definition and caveat needed to read the results is in this file. The closed-loop (simulator) test is in
`../closed_loop/reports/report_0945_final.md`.

Contents: 1 status · 2 findings in plain English · 3 what open loop means · 4 methods · 5 eval set · 6 how a model is
run · 7 metric rules · 8 results, Step 0 to Step 4 · 9 full tables, every split · 10 videos · 11 training settings ·
12 how this fits with the closed-loop test · 13 run timeline · 14 caveats · 15 files and how to rerun

## 1. Run status

| run | what | episodes | status |
|---|---|---|---|
| A_raw | A, normal frames, first window | 334 (74 real + 260 Syn1) | finished 23:32 (17 Dec) |
| C_raw | C, normal frames, first window | 334 | finished 23:39 |
| B_raw | B, normal frames, every window | 516 (334 + 22 two-object + 100 Syn2 + 60 Syn3), 690 windows | finished 23:57 |
| A_amb, C_amb | A and C on the two-object and Syn2 multistep sets | 102 each | finished 00:03 (18 Dec) |
| A_mask, B_mask | A and B with the person hidden under a grey box | 326 windows each | finished 00:17 |
| D (rule) | eye-to-fingertip rule, no learning | 405 pointing episodes | 303 reused from the earlier baseline run, 102 new; finished 23:26 (17 Dec) |
| A and C, whole route | taken from the 16 Dec study (checked identical, Step 0) | 494 each | reused |

All model runs used GPU 1 only (Quadro RTX 6000, 24 GB, checked by the code before loading). Nothing failed or was
skipped. Every run logged the vision tower check: the loaded tower equals StreamVLN's own (largest difference
3e-8).

## 2. Findings in plain English

**What was compared:**
- **A:** StreamVLN fine-tuned on all our data.
- **B:** BiD-VLN r1, the same model type, which can also answer "?" (ask).
- **C:** the original StreamVLN, not trained on our data.
- **D:** a simple rule with no learning: draw a line from the person's eye through their fingertip and turn that way.

1. **Fine-tuning works.** On the real robot recordings, C gets the first move right in 20 of 73 pointing episodes
   (27%). A and B get it right in 69/73 (95%) and 68/73 (93%). C turns the wrong way in about half of the real
   episodes.
2. **B (BiD-VLN r1) is the best at the whole turn.** It turns by the right amount (within 15°) in 63/73 (86%) real
   and 280/332 (84%) synthetic episodes. A gets 45/73 (62%) and 171/332 (52%).
   - A usually starts the right way but keeps turning too long.
   - When the recording goes forward and A is still turning, we cannot see where A would have stopped. Those
     episodes count as "off by at least 15°": 24 real and 151 synthetic for A.
3. **The models really use the pointing.** When the person is hidden under a grey box, the first move drops from
   about 94% to about 62% on real episodes (A 45/73, B 46/73). This is only a little better than always turning
   right (36/73, 49%).
4. **The simple rule (D) is a strong baseline for the first turn.**
   - It beats A on the whole turn (real 52/73 = 71% vs 62%).
   - It ties B when the target is in view (both 32/34 = 94%).
   - It never beats B on the whole turn overall, and when the target is out of view B is much better: 30/36 (83%)
     vs 19/36 (53%).
   - D only gives a direction: it cannot follow a route or stop.
5. **Over the whole route, both models agree with the recorded driver at about 4 of every 5 steps.**
   - Real: A 723/899 (80%), B 761/899 (85%), C 509/899 (57%).
6. **Stopping is the weakest part.**
   - Stops on time, real: A 28/54 (52%), B 36/54 (67%), C 3/54 (6%).
   - A and B say STOP too early at least once in 20% of real and about 40% of synthetic episodes.
7. **Asking ("?"): r1 almost never asks when it should not.**
   - It never asked on a real episode: 0/74.
   - It tells clear from unclear scenes well on the v4 pairs (AUROC 0.87 to 0.94), but it asks in only 24/67
     (36%) of the unclear same-facing Syn2 pairs, and 36/150 (24%) of all of them.

**One sentence for the slide:** *Fine-tuning takes StreamVLN from 27% to 93–95% on the first move on real robot
data, it learns to use the pointing gesture, and its main remaining errors are how far to turn and when to stop.*

![first turn chart](../chart_first_turn.png)

## 3. What open loop means

We play back recorded test episodes frame by frame. At every step, each model sees the same frames and the same
instruction, plus the actions the recorded driver really took before that step. We ask the model for its next action
and compare it with what the recorded driver did. Nothing moves: no robot, no simulator.

- **This is called "teacher-forced".** The model is always put back on the recorded path, even after a wrong answer,
  so one mistake does not spoil the later steps.
- **What it tells us:** how often the model agrees with a good driver, step by step.
- **What it does not tell us:** whether the robot would reach the target on its own. A model that drifts a little
  never gets the chance to recover or to get lost here. The closed-loop test answers that (section 12).
- **Why do it:** it is fast (about one hour on one GPU for everything here), it uses real robot recordings that the
  simulator cannot reproduce, and every method sees exactly the same input.

## 4. Methods

| | name | what it is | trained on our data? | can ask? |
|---|---|---|---|---|
| A | StreamVLN, all data (`runs/streamvln-all-lora`) | StreamVLN + LoRA adapter, trained on all real and synthetic data | yes | no |
| B | BiD-VLN r1 (`runs/bidvln-r1-lora`) | starts from A's trained adapter and trains further, with a fifth action "?" and paired clear/unclear training scenes | yes | yes |
| C | original StreamVLN (`StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world`) | the public checkpoint with no adapter | no | no |
| D | eye-to-fingertip rule | finds the person's eye and fingertip in the first frame, follows that line to the floor, and turns towards that spot; rounds to 15° steps | no learning | no |

- **Same base model for A, B and C:** loaded in 4-bit, fp16 maths, sdpa attention, StreamVLN's own SigLIP vision tower.
- **Rule D details:**
  - D turns by its bearing rounded to the nearest 15°. A bearing under 7.5° means "go forward".
  - If D finds no person or no pointing arm, it gives no answer, and the episode counts as wrong for D (9 synthetic
    episodes, 0 real).
- **"Always turn right once"** is a dumb baseline used only in Step 3. It shows what you get with no information at all.

## 5. Eval set

Every model saw the same episodes, the same frames and the same instruction wording. These are held-out test
episodes: none of their episode ids appear in the matching training sets (checked).

| group | where from | episodes | used in |
|---|---|---|---|
| Real S1 | `inj/raw/test/S1-R1` (session 1) | 23 | Steps 0, 2, 3, 4 |
| Real S2 and S3 | `S2S3-R2/test` (sessions 2 and 3) | 51 (50 pointing + 1 no-pointing) | Steps 0, 2, 3, 4 |
| Syn1 core | `SYN-v1/test/core` | 180 | Steps 0, 2, 3, 4 |
| Syn1 long horizon | `SYN-v1/test/long_horizon` | 50 | Steps 0, 2, 3, 4 |
| Syn1 no pointing | `SYN-v1/test/no_pointing` | 30 | Steps 0, 4 |
| Syn1 two objects | `inj/raw/test/ambiguity` | 22 | Steps 2, 3 |
| Syn2 multistep | `SYN-v2/test/multistep` (+ `multistep_named`, 20) | 80 + 20 | Steps 2 (80), 4 (100) |
| Syn3 recovery | `SYN-v3/test/recovery` | 60 | Step 4 |
| Ask pairs | Syn2 pairs, SYN-v4 confirm/mixed/colour sets | 150 pairs + 75 | Step 1 |

**Real pointing episodes (73):**
- **By category:** 63 core, 7 two-similar-objects, 3 multistep.
- **By target:** 34 target in view, 36 out of view, 3 unknown.
- **By instruction:** 40 name the object ("go to the chair"); 33 do not ("go there").

**Synthetic pointing episodes (332):** Syn1 core + long horizon + two-object + Syn2 multistep. 155 in view, 177 out of
view.

**Person hidden (Step 3):** the same episodes with the person painted over by a grey box in the **first frame
only** (`inj2/nogesture/test/*`). Later frames are the normal ones and can still show the arm, so only the first move is
a fair reading. Real 73, Syn1 252 (core + long horizon + two-object).

## 6. How a model is run

- **Input:** the instruction, the recorded camera frames up to now, and the true earlier actions. StreamVLN works in
  windows of 32 steps with 8 memory frames from before. This is the same set-up as in training and in the 16 Dec
  study.
- **Output:** at every step we keep the model's probability for each action. The model's answer is its top
  choice, with no threshold and no tuning on test data.
- **First window vs whole route:**
  - Steps 2 and 3 only need the first window (the opening turn).
  - Step 4 needs every window. For B we ran every window here. For A and C we reused the 16 Dec study's whole-route
    output, after Step 0 showed this run reproduces it step for step.
- **Resumable:** every finished window was written to `runs/<name>/samples.jsonl` straight away. All scoring is done
  afterwards on CPU by `code/score.py`, so the scoring can be rerun without the GPU.

## 7. Metric rules (exactly as scored by `code/score.py`)

**Recorded opening turn.** All left/right steps at the start of the recording, before its first forward or stop. Its
size is the net number of turns × 15° (left positive, right negative). Example: ← ← ← then ↑ is a 45° left turn.

**First move correct.** The model's first action equals the recording's first action.

**Whole first turn.** We follow the recording step by step and stop at the model's first disagreement:

| outcome | what happened | error used |
|---|---|---|
| exact | agrees with the whole opening turn, then goes forward or stops where the recording does | 0 |
| too small | goes forward or stops before the turn is finished | the rest of the turn (exact) |
| too big | still turning where the recording goes forward | at least 15° (we have no frames to see further) |
| wrong way | the very first step turns the opposite way | none (counted on its own) |
| turned back | reverses part-way through the turn | at least (rest of turn + 15°) |
| asked | B says "?" before the turn is done | none (counted on its own) |

- **Within 15°:** "exact", or an exact error of 15° or less.
  - "At least" cases are NOT counted as within 15°. They may or may not be; their number is shown next to the result
    as "+N at least 15".
  - So the true score lies between "within 15°" and "within 15° + N".
- **Rule D:** its turn is its bearing rounded to 15° steps, compared with the recorded opening turn. D always gives an
  exact error, because it gives a full turn in one go.

**Whole route (Step 4).** Every step is teacher-forced and compared with the recording.
- **All actions:** correct steps / all steps.
- **Per-action columns:** for example, "left" = correct steps among the recording's left steps.
- **Stops on time:** among episodes whose recording ends with STOP, the model also says STOP at that last step.
- **Wrong early stop:** the model says STOP at a step where the recording does not.
- **Wrong asks:** episodes where B says "?" at any step. All test episodes here are clear, so any ask is wrong.

**Counting.**
- Every number is shown as count/total (percent).
- Groups under 10 episodes are marked ⚠ "too small to trust".
- Nothing is averaged across real and synthetic.

## 8. Results

### Step 0: is the test the same as last time? Yes.

We reran A and C with the same code, frames and prompts as the 16 Dec study.

| model | real, first move | Syn1, first move | 16 Dec study | match |
|---|---|---|---|---|
| A | 69/74 (93%) | 213/260 (82%) | 69/74, 213/260 | yes |
| C | 20/74 (27%) | 158/260 (61%) | 20/74, 158/260 | yes |

All 6,195 steps matched the earlier study exactly, for both A and C. This is why A's and C's whole-route results can
be reused in Step 4. (Here the totals are 74 and 260 because Step 0 includes the no-pointing episodes; from Step 2 on
we use pointing episodes only.)

### Step 1: does B (r1) know when to ask?

Source: r1's own evaluation (`runs/bidvln-r1-eval/per_episode.jsonl`, 17 Dec). "Asks" means the model's top choice at
the decision point (the first action after the opening turn) is "?". AUROC uses the probability of "?" and needs no
threshold. 0.5 is a coin flip, and 1.0 is perfect. The 95% range comes from resampling pairs.

| test | pairs | AUROC (95% range) | asks when unclear | asks when clear (wrong) |
|---|---|---|---|---|
| Syn2 pairs, both scenes face the same way | 67 | 0.78 (0.71–0.84) | 24/67 (36%) | 4/67 (6%) |
| Syn2 pairs, all | 150 | 0.63 (0.58–0.68) | 36/150 (24%) | 6/150 (4%) |
| v4 test: confirm pairs | 40 | 0.87 (0.79–0.93) | 24/40 (60%) | 1/40 (2%) |
| v4 test: mixed pairs | 15 | 0.94 (0.86–1.00) | 5/15 (33%) | 0/15 (0%) |
| v4 test: colour named (should never ask) | 20 | – | – | 2/20 (10%) |
| Real test episodes (should never ask) | 74 | – | – | 0/74 (0%), at any step |

**In short:**
- **r1 rarely asks when it should not.** It never asked on a real episode.
- **r1 often stays silent when it should ask:** it asks in 24-36% of unclear Syn2 scenes and 60% of v4 confirm scenes.
- **The first version (r0) is not directly comparable.** Its 47% "asks when unclear" came from a tuned cut-off
  (0.84), not from its own top choice.

### Step 2: the first turn (pointing episodes)

| | A | B | C | D (rule) |
|---|---|---|---|---|
| Real (73): first move correct | **69/73 (95%)** | 68/73 (93%) | 20/73 (27%) | 66/73 (90%) |
| Real: whole turn within 15° | 45/73 (62%) +24 at least | **63/73 (86%)** +3 at least | 11/73 (15%) +2 at least | 52/73 (71%) |
| Real: wrong way at the first step | 2/73 (3%) | 3/73 (4%) | 37/73 (51%) | 2/73 (3%) |
| Synthetic (332): first move correct | 282/332 (85%) | **287/332 (86%)** | 210/332 (63%) | 253/332 (76%) |
| Synthetic: whole turn within 15° | 171/332 (52%) +151 at least | **280/332 (84%)** +39 at least | 121/332 (36%) +112 at least | 218/332 (66%) |

**By target in view or out of view (real):**

| | A | B | C | D |
|---|---|---|---|---|
| In view (34): first move | 31/34 (91%) | **32/34 (94%)** | 6/34 (18%) | 29/34 (85%) |
| In view: within 15° | 25/34 (74%) | **32/34 (94%)** | 11/34 (32%) | **32/34 (94%)** |
| Out of view (36): first move | **36/36 (100%)** | 34/36 (94%) | 13/36 (36%) | 35/36 (97%) |
| Out of view: within 15° | 19/36 (53%) | **30/36 (83%)** | 0/36 (0%) | 19/36 (53%) |

**Naming the object or not (real):**

| | A | B |
|---|---|---|
| Named ("go to the chair", 40): within 15° | 24/40 (60%) | 33/40 (82%) |
| Not named ("go there", 33): within 15° | 21/33 (64%) | 30/33 (91%) |

**In short:**
- **Our models are far better than the original StreamVLN.**
- **B gets the size of the turn right much more often than A.** A tends to over-turn: that is the "+24 at least"
  episodes.
- **Out of view is where learning beats the rule.** The rule can point at the right side, but cannot judge a large
  turn to a target it cannot see.
- **Naming the object makes little difference.** The gesture carries the direction.

**Where the simple rule (D) beats our models:**
- **Real, target in view, within 15°:** D 32/34 (94%) beats A 25/34 (74%) and ties B.
- **Within 15°, all pointing episodes:** D beats A (real 71% vs 62%; synthetic 66% vs 52%). Part of A's gap is the
  "at least 15°" cases.
- **Real, out of view, first move:** D 35/36 (97%) beats B 34/36 (94%). A gets 36/36 (100%).
- **D never beats B on the whole turn overall.**

### Step 3: hiding the person under a grey box

Do the models really use the gesture? We painted over the person in the first frame and
looked at the first move only, because later frames can still show the arm.

| | A, normal | A, person hidden | B, normal | B, person hidden | always turn right once |
|---|---|---|---|---|---|
| Real (73): first move correct | 69/73 (95%) | 45/73 (62%) | 68/73 (93%) | 46/73 (63%) | 36/73 (49%) |
| Real: wrong way | 2/73 (3%) | 25/73 (34%) | 3/73 (4%) | 24/73 (33%) | 33/73 (45%) |
| Syn1 (252): first move correct | 207/252 (82%) | 131/252 (52%) | 216/252 (86%) | 130/252 (52%) | 113/252 (45%) |

**In short:**
- **Both models use the pointing.** Without the person, they lose about 30 points on the first move, and wrong-way
  turns go from 3–4% to about a third.
- **Without the person, they are only a little better than always turning right:** 62-63% vs 49% on real, 52% vs 45% on
  Syn1.
- **We did not test what explains the part that remains.** Cues from the room or the instruction are possible.

### Step 4: the rest of the route (every step, teacher-forced)

| | A | B | C |
|---|---|---|---|
| Real (74): every action right | 723/899 (80%) | **761/899 (85%)** | 509/899 (57%) |
| Real: forward / left / right | 82% / 79% / 85% | 85% / 84% / 88% | 57% / 59% / 64% |
| Real: stops on time | 28/54 (52%) | **36/54 (67%)** | 3/54 (6%) |
| Real: episodes with a wrong early STOP | 15/74 (20%) | 15/74 (20%) | 0/74 (0%) |
| Syn1 (260): every action right | 4527/5514 (82%) | **4624/5514 (84%)** | 3383/5514 (61%) |
| Syn1: stops on time | **187/260 (72%)** | 173/260 (67%) | 27/260 (10%) |
| Syn1: wrong early STOP | 104/260 (40%) | 98/260 (38%) | 42/260 (16%) |
| Syn2 multistep (100): every action right | 3840/4841 (79%) | **3864/4841 (80%)** | 2944/4841 (61%) |
| Syn2: stops on time | **77/100 (77%)** | 69/100 (69%) | 10/100 (10%) |
| Syn3 recovery (60): every action right | 1809/2309 (78%) | **1884/2309 (82%)** | 1395/2309 (60%) |
| Syn3: stops on time | 40/60 (67%) | 40/60 (67%) | 5/60 (8%) |
| B: wrong asks, any step | – | real 0/74, Syn1 1/260, Syn2 0/100, Syn3 0/60 | – |

**In short:**
- **B gets the most single actions right in every group.**
- **Stopping is mixed.** B is better on real episodes (67% vs 52%); A is better on Syn1 and Syn2.
- **The original StreamVLN almost never stops on time.** It has 0 early stops on real episodes only because it hardly
  ever says STOP.
- **Early STOPs are common.** At least one early STOP happens in 20% of real and about 40% of synthetic episodes.
  This is the clearest thing to fix next.
- **Recovery (Syn3) is about as good as normal driving,** so the models can carry on from a slightly wrong position.

## 9. Full tables, every split (copied from `tables.md`, made by `code/score.py`)

⚠ = under 10 episodes, too small to trust. "+N at least 15" = episodes counted as NOT within 15° because the model
was still turning where the recording went forward. Mean error = the average error in degrees over episodes with an
exact error. The column "≥" also includes the "at least" cases at their lower bound, so it is a lower bound itself.

### Step 2, first turn, by split

| domain | model | split | n | first_move | within_15 | mean_error_deg | mean_error_incl_at_least | wrong_way | too_small | too_big | asked | no_answer |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| real | A | all | 73 | 69/73 (95%) | 45/73 (62%) (+24 at least 15) | 2.7 (n=45) | ≥9.1 (n=71) | 2/73 (3%) | 7 | 27 | 0 | 0 |
| real | A | in view | 34 | 31/34 (91%) | 25/34 (74%) (+8 at least 15) | 3.6 (n=25) | ≥6.4 (n=33) | 1/34 (3%) | 6 | 8 | 0 | 0 |
| real | A | out of view | 36 | 36/36 (100%) | 19/36 (53%) (+15 at least 15) | 1.6 (n=19) | ≥11.7 (n=36) | 0/36 (0%) | 1 | 18 | 0 | 0 |
| real | A | in view unknown | 3 | 2/3 (67%) ⚠ | 1/3 (33%) ⚠ (+1 at least 15) | 0.0 (n=1) | ≥7.5 (n=2) | 1/3 (33%) ⚠ | 0 | 1 | 0 | 0 |
| real | A | named | 40 | 37/40 (92%) | 24/40 (60%) (+13 at least 15) | 3.1 (n=24) | ≥10.7 (n=38) | 2/40 (5%) | 5 | 14 | 0 | 0 |
| real | A | not named | 33 | 32/33 (97%) | 21/33 (64%) (+11 at least 15) | 2.1 (n=21) | ≥7.3 (n=33) | 0/33 (0%) | 2 | 13 | 0 | 0 |
| real | A | cat: core | 63 | 60/63 (95%) | 42/63 (67%) (+19 at least 15) | 2.9 (n=42) | ≥7.0 (n=62) | 1/63 (2%) | 7 | 21 | 0 | 0 |
| real | A | cat: ambiguity | 7 | 7/7 (100%) ⚠ | 2/7 (29%) ⚠ (+4 at least 15) | 0.0 (n=2) | ≥27.9 (n=7) | 0/7 (0%) ⚠ | 0 | 5 | 0 | 0 |
| real | A | cat: multistep | 3 | 2/3 (67%) ⚠ | 1/3 (33%) ⚠ (+1 at least 15) | 0.0 (n=1) | ≥7.5 (n=2) | 1/3 (33%) ⚠ | 0 | 1 | 0 | 0 |
| real | B | all | 73 | 68/73 (93%) | 63/73 (86%) (+3 at least 15) | 1.0 (n=63) | ≥3.2 (n=70) | 3/73 (4%) | 3 | 8 | 0 | 0 |
| real | B | in view | 34 | 32/34 (94%) | 32/34 (94%) (+2 at least 15) | 0.9 (n=32) | ≥1.8 (n=34) | 0/34 (0%) | 2 | 2 | 0 | 0 |
| real | B | out of view | 36 | 34/36 (94%) | 30/36 (83%) (+1 at least 15) | 1.0 (n=30) | ≥4.0 (n=34) | 2/36 (6%) | 1 | 5 | 0 | 0 |
| real | B | in view unknown | 3 | 2/3 (67%) ⚠ | 1/3 (33%) ⚠ | 0.0 (n=1) | ≥15.0 (n=2) | 1/3 (33%) ⚠ | 0 | 1 | 0 | 0 |
| real | B | named | 40 | 36/40 (90%) | 33/40 (82%) (+2 at least 15) | 1.4 (n=33) | ≥3.6 (n=37) | 3/40 (8%) | 2 | 5 | 0 | 0 |
| real | B | not named | 33 | 32/33 (97%) | 30/33 (91%) (+1 at least 15) | 0.5 (n=30) | ≥2.7 (n=33) | 0/33 (0%) | 1 | 3 | 0 | 0 |
| real | B | cat: core | 63 | 61/63 (97%) | 57/63 (90%) (+3 at least 15) | 1.1 (n=57) | ≥3.1 (n=63) | 0/63 (0%) | 3 | 7 | 0 | 0 |
| real | B | cat: ambiguity | 7 | 5/7 (71%) ⚠ | 5/7 (71%) ⚠ | 0.0 (n=5) | ≥0.0 (n=5) | 2/7 (29%) ⚠ | 0 | 0 | 0 | 0 |
| real | B | cat: multistep | 3 | 2/3 (67%) ⚠ | 1/3 (33%) ⚠ | 0.0 (n=1) | ≥15.0 (n=2) | 1/3 (33%) ⚠ | 0 | 1 | 0 | 0 |
| real | C | all | 73 | 20/73 (27%) | 11/73 (15%) (+2 at least 15) | 70.0 (n=33) | ≥69.6 (n=36) | 37/73 (51%) | 28 | 4 | 0 | 0 |
| real | C | in view | 34 | 6/34 (18%) | 11/34 (32%) (+2 at least 15) | 13.9 (n=14) | ≥14.1 (n=16) | 18/34 (53%) | 9 | 3 | 0 | 0 |
| real | C | out of view | 36 | 13/36 (36%) | 0/36 (0%) | 111.3 (n=19) | ≥111.3 (n=19) | 17/36 (47%) | 19 | 0 | 0 | 0 |
| real | C | in view unknown | 3 | 1/3 (33%) ⚠ | 0/3 (0%) ⚠ | – | ≥165.0 (n=1) | 2/3 (67%) ⚠ | 0 | 1 | 0 | 0 |
| real | C | named | 40 | 10/40 (25%) | 5/40 (12%) (+2 at least 15) | 76.0 (n=15) | ≥74.2 (n=18) | 22/40 (55%) | 13 | 4 | 0 | 0 |
| real | C | not named | 33 | 10/33 (30%) | 6/33 (18%) | 65.0 (n=18) | ≥65.0 (n=18) | 15/33 (45%) | 15 | 0 | 0 | 0 |
| real | C | cat: core | 63 | 16/63 (25%) | 10/63 (16%) (+2 at least 15) | 66.2 (n=29) | ≥62.9 (n=31) | 32/63 (51%) | 24 | 3 | 0 | 0 |
| real | C | cat: ambiguity | 7 | 3/7 (43%) ⚠ | 1/7 (14%) ⚠ | 97.5 (n=4) | ≥97.5 (n=4) | 3/7 (43%) ⚠ | 4 | 0 | 0 | 0 |
| real | C | cat: multistep | 3 | 1/3 (33%) ⚠ | 0/3 (0%) ⚠ | – | ≥165.0 (n=1) | 2/3 (67%) ⚠ | 0 | 1 | 0 | 0 |
| real | D | all | 73 | 66/73 (90%) | 52/73 (71%) | 19.2 (n=71) | ≥19.2 (n=71) | 2/73 (3%) | 24 | 22 | 0 | 0 |
| real | D | in view | 34 | 29/34 (85%) | 32/34 (94%) | 7.7 (n=33) | ≥7.7 (n=33) | 1/34 (3%) | 7 | 9 | 0 | 0 |
| real | D | out of view | 36 | 35/36 (97%) | 19/36 (53%) | 27.4 (n=35) | ≥27.4 (n=35) | 1/36 (3%) | 15 | 12 | 0 | 0 |
| real | D | in view unknown | 3 | 2/3 (67%) ⚠ | 1/3 (33%) ⚠ | 50.0 (n=3) | ≥50.0 (n=3) | 0/3 (0%) ⚠ | 2 | 1 | 0 | 0 |
| real | D | named | 40 | 35/40 (88%) | 27/40 (68%) | 18.9 (n=38) | ≥18.9 (n=38) | 2/40 (5%) | 15 | 10 | 0 | 0 |
| real | D | not named | 33 | 31/33 (94%) | 25/33 (76%) | 19.5 (n=33) | ≥19.5 (n=33) | 0/33 (0%) | 9 | 12 | 0 | 0 |
| real | D | cat: core | 63 | 58/63 (92%) | 48/63 (76%) | 17.2 (n=62) | ≥17.2 (n=62) | 1/63 (2%) | 20 | 19 | 0 | 0 |
| real | D | cat: ambiguity | 7 | 6/7 (86%) ⚠ | 3/7 (43%) ⚠ | 25.0 (n=6) | ≥25.0 (n=6) | 1/7 (14%) ⚠ | 2 | 2 | 0 | 0 |
| real | D | cat: multistep | 3 | 2/3 (67%) ⚠ | 1/3 (33%) ⚠ | 50.0 (n=3) | ≥50.0 (n=3) | 0/3 (0%) ⚠ | 2 | 1 | 0 | 0 |
| syn | A | all | 332 | 282/332 (85%) | 171/332 (52%) (+151 at least 15) | 2.2 (n=172) | ≥8.2 (n=323) | 9/332 (3%) | 23 | 151 | 0 | 0 |
| syn | A | in view | 155 | 124/155 (80%) | 109/155 (70%) (+41 at least 15) | 1.4 (n=109) | ≥5.1 (n=150) | 5/155 (3%) | 10 | 41 | 0 | 0 |
| syn | A | out of view | 177 | 158/177 (89%) | 62/177 (35%) (+110 at least 15) | 3.6 (n=63) | ≥10.8 (n=173) | 4/177 (2%) | 13 | 110 | 0 | 0 |
| syn | A | named | 148 | 131/148 (89%) | 93/148 (63%) (+52 at least 15) | 1.6 (n=93) | ≥6.4 (n=145) | 3/148 (2%) | 10 | 52 | 0 | 0 |
| syn | A | not named | 184 | 151/184 (82%) | 78/184 (42%) (+99 at least 15) | 2.8 (n=79) | ≥9.6 (n=178) | 6/184 (3%) | 13 | 99 | 0 | 0 |
| syn | A | cat: core | 180 | 148/180 (82%) | 94/180 (52%) (+80 at least 15) | 2.7 (n=95) | ≥8.3 (n=175) | 5/180 (3%) | 15 | 80 | 0 | 0 |
| syn | A | cat: long_horizon | 50 | 37/50 (74%) | 30/50 (60%) (+17 at least 15) | 1.5 (n=30) | ≥6.4 (n=47) | 3/50 (6%) | 3 | 17 | 0 | 0 |
| syn | A | cat: ambiguity | 22 | 22/22 (100%) | 13/22 (59%) (+9 at least 15) | 3.5 (n=13) | ≥8.2 (n=22) | 0/22 (0%) | 3 | 9 | 0 | 0 |
| syn | A | cat: multistep | 80 | 75/80 (94%) | 34/80 (42%) (+45 at least 15) | 0.9 (n=34) | ≥8.9 (n=79) | 1/80 (1%) | 2 | 45 | 0 | 0 |
| syn | B | all | 332 | 287/332 (86%) | 280/332 (84%) (+39 at least 15) | 1.5 (n=284) | ≥3.2 (n=323) | 8/332 (2%) | 17 | 39 | 1 | 0 |
| syn | B | in view | 155 | 130/155 (84%) | 138/155 (89%) (+12 at least 15) | 1.0 (n=138) | ≥2.1 (n=150) | 4/155 (3%) | 9 | 12 | 1 | 0 |
| syn | B | out of view | 177 | 157/177 (89%) | 142/177 (80%) (+27 at least 15) | 2.1 (n=146) | ≥4.1 (n=173) | 4/177 (2%) | 8 | 27 | 0 | 0 |
| syn | B | named | 148 | 130/148 (88%) | 124/148 (84%) (+19 at least 15) | 1.4 (n=126) | ≥3.2 (n=145) | 3/148 (2%) | 7 | 19 | 0 | 0 |
| syn | B | not named | 184 | 157/184 (85%) | 156/184 (85%) (+20 at least 15) | 1.6 (n=158) | ≥3.1 (n=178) | 5/184 (3%) | 10 | 20 | 1 | 0 |
| syn | B | cat: core | 180 | 155/180 (86%) | 153/180 (85%) (+20 at least 15) | 1.3 (n=155) | ≥2.8 (n=175) | 5/180 (3%) | 8 | 20 | 0 | 0 |
| syn | B | cat: long_horizon | 50 | 40/50 (80%) | 43/50 (86%) (+4 at least 15) | 1.4 (n=43) | ≥2.6 (n=47) | 2/50 (4%) | 4 | 4 | 1 | 0 |
| syn | B | cat: ambiguity | 22 | 21/22 (95%) | 21/22 (95%) (+1 at least 15) | 0.7 (n=21) | ≥1.4 (n=22) | 0/22 (0%) | 1 | 1 | 0 | 0 |
| syn | B | cat: multistep | 80 | 71/80 (89%) | 63/80 (79%) (+14 at least 15) | 2.5 (n=65) | ≥4.7 (n=79) | 1/80 (1%) | 4 | 14 | 0 | 0 |
| syn | C | all | 332 | 210/332 (63%) | 121/332 (36%) (+112 at least 15) | 19.2 (n=174) | ≥17.6 (n=286) | 46/332 (14%) | 94 | 112 | 0 | 0 |
| syn | C | in view | 155 | 102/155 (66%) | 80/155 (52%) (+62 at least 15) | 3.8 (n=80) | ≥8.7 (n=142) | 13/155 (8%) | 20 | 62 | 0 | 0 |
| syn | C | out of view | 177 | 108/177 (61%) | 41/177 (23%) (+50 at least 15) | 32.4 (n=94) | ≥26.4 (n=144) | 33/177 (19%) | 74 | 50 | 0 | 0 |
| syn | C | named | 148 | 95/148 (64%) | 61/148 (41%) (+46 at least 15) | 18.6 (n=84) | ≥17.3 (n=130) | 18/148 (12%) | 42 | 46 | 0 | 0 |
| syn | C | not named | 184 | 115/184 (62%) | 60/184 (33%) (+66 at least 15) | 19.8 (n=90) | ≥17.8 (n=156) | 28/184 (15%) | 52 | 66 | 0 | 0 |
| syn | C | cat: core | 180 | 100/180 (56%) | 74/180 (41%) (+43 at least 15) | 21.9 (n=113) | ≥20.0 (n=156) | 24/180 (13%) | 69 | 43 | 0 | 0 |
| syn | C | cat: long_horizon | 50 | 34/50 (68%) | 27/50 (54%) (+11 at least 15) | 10.8 (n=32) | ≥11.9 (n=43) | 7/50 (14%) | 10 | 11 | 0 | 0 |
| syn | C | cat: ambiguity | 22 | 15/22 (68%) | 9/22 (41%) (+4 at least 15) | 16.2 (n=13) | ≥15.9 (n=17) | 5/22 (23%) | 7 | 4 | 0 | 0 |
| syn | C | cat: multistep | 80 | 61/80 (76%) | 11/80 (14%) (+54 at least 15) | 19.7 (n=16) | ≥16.1 (n=70) | 10/80 (12%) | 8 | 54 | 0 | 0 |
| syn | D | all | 332 | 253/332 (76%) | 218/332 (66%) | 19.0 (n=308) | ≥19.0 (n=308) | 15/332 (5%) | 81 | 119 | 0 | 9 |
| syn | D | in view | 155 | 105/155 (68%) | 135/155 (87%) | 8.3 (n=143) | ≥8.3 (n=143) | 7/155 (5%) | 29 | 34 | 0 | 5 |
| syn | D | out of view | 177 | 148/177 (84%) | 83/177 (47%) | 28.3 (n=165) | ≥28.3 (n=165) | 8/177 (5%) | 52 | 85 | 0 | 4 |
| syn | D | named | 148 | 108/148 (73%) | 101/148 (68%) | 17.3 (n=133) | ≥17.3 (n=133) | 10/148 (7%) | 35 | 44 | 0 | 5 |
| syn | D | not named | 184 | 145/184 (79%) | 117/184 (64%) | 20.3 (n=175) | ≥20.3 (n=175) | 5/184 (3%) | 46 | 75 | 0 | 4 |
| syn | D | cat: core | 180 | 131/180 (73%) | 124/180 (69%) | 18.8 (n=168) | ≥18.8 (n=168) | 9/180 (5%) | 49 | 62 | 0 | 3 |
| syn | D | cat: long_horizon | 50 | 33/50 (66%) | 35/50 (70%) | 16.0 (n=45) | ≥16.0 (n=45) | 3/50 (6%) | 12 | 14 | 0 | 2 |
| syn | D | cat: ambiguity | 22 | 20/22 (91%) | 13/22 (59%) | 19.5 (n=20) | ≥19.5 (n=20) | 0/22 (0%) | 2 | 11 | 0 | 2 |
| syn | D | cat: multistep | 80 | 69/80 (86%) | 46/80 (58%) | 21.0 (n=75) | ≥21.0 (n=75) | 3/80 (4%) | 18 | 32 | 0 | 2 |

### Step 3, person hidden

Use only the first_move and wrong_way columns here. The person is hidden in the first frame only, so within_15 and
mean_error_deg for "person_hidden" are not a clean test.

| domain | model | input | n | first_move | within_15 | mean_error_deg | wrong_way |
|---|---|---|---|---|---|---|---|
| real | A | normal | 73 | 69/73 (95%) | 45/73 (62%) (+24 at least 15) | 2.7 (n=45) | 2/73 (3%) |
| real | A | person_hidden | 73 | 45/73 (62%) | 25/73 (34%) (+16 at least 15) | 19.0 (n=30) | 25/73 (34%) |
| real | B | normal | 73 | 68/73 (93%) | 63/73 (86%) (+3 at least 15) | 1.0 (n=63) | 3/73 (4%) |
| real | B | person_hidden | 73 | 46/73 (63%) | 34/73 (47%) (+9 at least 15) | 0.0 (n=34) | 24/73 (33%) |
| real | always right | person_hidden | 73 | 36/73 (49%) | 18/73 (25%) | 69.4 (n=40) | 33/73 (45%) |
| syn | A | normal | 252 | 207/252 (82%) | 137/252 (54%) (+106 at least 15) | 2.5 (n=138) | 8/252 (3%) |
| syn | A | person_hidden | 252 | 131/252 (52%) | 53/252 (21%) (+126 at least 15) | 8.9 (n=59) | 67/252 (27%) |
| syn | B | normal | 252 | 216/252 (86%) | 217/252 (86%) (+25 at least 15) | 1.2 (n=219) | 7/252 (3%) |
| syn | B | person_hidden | 252 | 130/252 (52%) | 123/252 (49%) (+61 at least 15) | 0.5 (n=123) | 67/252 (27%) |
| syn | always right | person_hidden | 252 | 113/252 (45%) | 127/252 (50%) | 20.1 (n=169) | 83/252 (33%) |

### Step 4, whole route

| group | model | episodes | all actions | forward | left | right | stop | stops on time | episodes with a wrong early stop | wrong asks (any step) |
|---|---|---|---|---|---|---|---|---|---|---|
| real | A | 74 | 723/899 (80%) | 272/331 (82%) | 187/237 (79%) | 236/277 (85%) | 28/54 (52%) | 28/54 (52%) | 15/74 (20%) | – |
| real | B | 74 | 761/899 (85%) | 283/331 (85%) | 198/237 (84%) | 244/277 (88%) | 36/54 (67%) | 36/54 (67%) | 15/74 (20%) | 0/74 (0%) |
| real | C | 74 | 509/899 (57%) | 188/331 (57%) | 140/237 (59%) | 178/277 (64%) | 3/54 (6%) | 3/54 (6%) | 0/74 (0%) | – |
| syn1 | A | 260 | 4527/5514 (82%) | 3304/3709 (89%) | 514/836 (61%) | 522/709 (74%) | 187/260 (72%) | 187/260 (72%) | 104/260 (40%) | – |
| syn1 | B | 260 | 4624/5514 (84%) | 3344/3709 (90%) | 547/836 (65%) | 560/709 (79%) | 173/260 (67%) | 173/260 (67%) | 98/260 (38%) | 1/260 (0%) |
| syn1 | C | 260 | 3383/5514 (61%) | 2593/3709 (70%) | 395/836 (47%) | 368/709 (52%) | 27/260 (10%) | 27/260 (10%) | 42/260 (16%) | – |
| syn2 | A | 100 | 3840/4841 (79%) | 2237/2743 (82%) | 797/1038 (77%) | 729/960 (76%) | 77/100 (77%) | 77/100 (77%) | 42/100 (42%) | – |
| syn2 | B | 100 | 3864/4841 (80%) | 2247/2743 (82%) | 801/1038 (77%) | 747/960 (78%) | 69/100 (69%) | 69/100 (69%) | 39/100 (39%) | 0/100 (0%) |
| syn2 | C | 100 | 2944/4841 (61%) | 1649/2743 (60%) | 681/1038 (66%) | 604/960 (63%) | 10/100 (10%) | 10/100 (10%) | 41/100 (41%) | – |
| syn3 | A | 60 | 1809/2309 (78%) | 811/1014 (80%) | 439/575 (76%) | 519/660 (79%) | 40/60 (67%) | 40/60 (67%) | 26/60 (43%) | – |
| syn3 | B | 60 | 1884/2309 (82%) | 834/1014 (82%) | 470/575 (82%) | 540/660 (82%) | 40/60 (67%) | 40/60 (67%) | 25/60 (42%) | 0/60 (0%) |
| syn3 | C | 60 | 1395/2309 (60%) | 622/1014 (61%) | 341/575 (59%) | 427/660 (65%) | 5/60 (8%) | 5/60 (8%) | 24/60 (40%) | – |

## 10. Videos (`videos/`)

Ten real S2 and S3 episodes, played back at full camera speed (15 fps) from the robot's own recording (`.mcap`). The
side panel shows the instruction, the step, what the robot did, what A said and what B said (✓/✗), and the route so
far. The model steps were matched to camera frames by image comparison; every match is exact to within 0.1/255
grey level.

| video | kind | target | instruction | opening turn | A first turn | B first turn | A steps right | B steps right |
|---|---|---|---|---|---|---|---|---|
| S2-R2_ep_057 | core | in view | Go to the plant and stop. | 15° left | exact | exact | 7/7 | 6/7 |
| S2-R2_ep_095 | core | in view | Go there and stop. | 30° right | exact | exact | 8/11 | 8/11 |
| S2-R2_ep_083 | core | out of view | Go to that book and stop. | 180° left | exact | exact | 16/17 | 16/17 |
| S2-R2_ep_102 | core | out of view | Go there and stop. | 135° left | exact | exact | 16/19 | 17/19 |
| S2-R2_ep_119 | core | in view | Go to the door and stop. | 180° right | wrong way | exact | 22/27 | 21/27 |
| S3-R2_ep_094 | two objects | in view | Go to the yellow bin and stop. | 15° right | exact | exact | 8/11 | 8/11 |
| S3-R2_ep_077 | two objects | out of view | Go to the chair and stop. | 90° right | exact | exact | 8/9 | 8/9 |
| S3-R2_ep_097 | two objects | out of view | Go to the yellow bin and stop. | 165° right | too big | exact | 14/16 | 15/16 |
| S3-R2_ep_082 | two objects | out of view | Go to the chair and stop. | 165° left | turned back | wrong way | 16/18 | 15/18 |
| S3-R2_ep_109 | multistep | unknown | Go to the table, then turn left and go to the yellow bin and stop. | 135° left | too big | exact | 22/26 | 24/26 |

**Good ones to show:**
- **S2-R2_ep_083:** a 180° turn to a target behind the robot; both models get it right.
- **S2-R2_ep_102:** "go there", with no object name, out of view.
- **S3-R2_ep_109:** a two-part instruction.

**Honest failures:**
- **S2-R2_ep_119:** A turns the wrong way.
- **S3-R2_ep_082:** both models go wrong on a 165° turn in a two-object scene.

## 11. Training settings (A and B)

**B is not trained from scratch: it starts from A's finished adapter and trains for one more pass** on its own data mix.
So B has had more training than A, and B's gains over A cannot be credited to the ask action alone.

| | A (`streamvln-all`) | B (`bidvln-r1`) |
|---|---|---|
| Starts from | original StreamVLN | A's adapter |
| Data | 12,624 trajectory windows from 10,306 episodes + 2,000 RxR + 1,000 DP-QA records = 15,624 samples | SYN-v4 ask scenes ×3, real S1–S3 ×3, half of the synthetic navigation data (Syn1–3) |
| Loss | normal next-token loss | same, but the decision step (walk / ask / stop) counts 2× |
| Training time | 10.2 h | 8.0 h |

Settings shared by both:

| setting | value |
|---|---|
| Base model | StreamVLN (LLaVA-Qwen2 7B, SigLIP so400m vision tower, 2-layer MLP projector) |
| What is trained | LoRA adapters only: r = 64, α = 128, dropout 0.05, on q/k/v/o and gate/up/down in all 28 language layers. 161.5 M trained parameters (about 2% of 7.6 B) |
| What is frozen | the vision tower, the projector, word embeddings, the output layer and the norms |
| Learning rate | 1e-4 peak; 3% warm-up, then cosine decay to 0; no weight decay |
| Batch | 1 sample × 8 gradient accumulation × 1 GPU = 8 |
| Sample | one window of 32 steps (32 frames + actions, 8 memory frames) |
| Epochs | 1 (A: 1,953 updates; B: 1,388 updates) |
| Precision | base weights in 4-bit, maths in fp16, sdpa attention |
| "?" (ask) in B | an existing token of Qwen's vocabulary, used as a fifth action. No new embedding was trained; B learned *when* to output it through LoRA on paired clear/unclear scenes |

## 12. How this fits with the closed-loop test

The closed-loop test (`../closed_loop/reports/report_0945_final.md`) lets each method drive a simulated Go2 by itself.
Success there means saying STOP within 1 m of the target without falling:

| | open loop: real, first move | open loop: real, every action | closed loop: success within 1 m |
|---|---|---|---|
| A, all data | 69/73 (95%) | 723/899 (80%) | 109/179 (61%) |
| B, r1 | 68/73 (93%) | 761/899 (85%) | 115/178 (65%) with asking, 119/178 (67%) with "?" blocked |
| C, original | 20/73 (27%) | 509/899 (57%) | 48/179 (27%) |
| ray rule (closed loop) / D (open loop) | 66/73 (90%) | – | 63/180 (35%) |

**What the two tests agree on:**
- **A and B are both far ahead of C,** and close to each other (they differ by 1 episode on the real first move).
- **Stopping in the right place is a weak point in both.** In closed loop, the largest group of failures for A is
  "stopped short / off target" (35 of 70). For B with asking it is 25 of 63.

**What only the closed-loop test shows:** falls (A 16 of 70 failures, B 13 of 63) and stopping at the wrong object
(A 10, B 17). Open loop cannot see these.

**Notes on the rule rows:**
- The closed-loop ray rule is not the same as D: it also plans a path around obstacles.
- D's strong open-loop first turn does not carry over to whole episodes. It has no notion of when to stop.

## 13. Run timeline (from `logs/run.log`)

| time | what |
|---|---|
| 17 Dec 23:24 | test runs on 5 episodes (A and B): passed |
| 23:25–23:39 | Step 0 stage: A_raw (7 min), C_raw (6 min); Step 0 matches exactly |
| 23:26 | rule D on the extra two-object and Syn2 sets (CPU) |
| 23:39–23:57 | B_raw, every window (18 min) |
| 23:57–00:03 | A_amb, C_amb |
| 18 Dec 00:03–00:17 | A_mask, B_mask (person hidden) |
| 00:17 | all model runs finished; GPU 1 freed |
| 02:09 | scoring, tables, chart |
| 02:47 | 10 videos |
| 11:38 | files rebuilt and rescored (see caveats); same numbers |

Total GPU time: about 52 minutes on one Quadro RTX 6000 (GPU 1).

## 14. Caveats and deviations

- **Open loop is not closed loop.**
  - A model that agrees with the recording at every step can still drift when it drives by itself.
  - The recording is one good way to drive the route, not the only one: a "wrong" step is a disagreement with the
    recorded driver, not always a real mistake.
- **"At least 15°" cases.**
  - When a model keeps turning past the end of the recorded turn, we have no frames to see where it would stop.
  - These count as NOT within 15°, so A's real "within 15°" lies somewhere between 62% and 95%.
- **Small groups.** Real two-object (7) and real multistep (3) are too small to trust; they are marked ⚠.
- **Missing results, not guessed.**
  - D only gives a direction, so it has no whole-route or person-hidden result.
  - D found no person or no pointing arm in 9 synthetic episodes; these count as wrong for D.
  - C was not run with the person hidden.
- **Reused results.** A's and C's whole-route (Step 4) predictions come from the 16 Dec study. Step 0 proves this run
  reproduces them step for step.
- **Stops on time** only counts episodes whose recording ends with STOP (54 real); 20 real recordings end before the
  stop.
- **Rebuilt files.** On 18 Dec at about 07:38, the scoring code, tables, chart, slide table and summary disappeared
  from this folder (they were not in git; the cause is unknown).
  - The raw model outputs (`runs/`) and the videos were not affected.
  - All code was rebuilt exactly from the session record and rerun at 11:38. Step 0 and every table gave the same
    numbers as before.
  - The `old/` copies of the earlier scorer outputs were lost and are not in this folder.

## 15. Files (`results/midreview/open_loop/`) and how to rerun

| file | what |
|---|---|
| `reports/report_final.md` | this report |
| `summary.md` | the short plain-English summary |
| `slide_table.md` | one table for the slide |
| `chart_first_turn.png` | the bar chart in section 2 |
| `preview_S2-R2_ep_083.png` | one real episode, step by step, with A's and B's answers |
| `videos/*.mp4` | the 10 videos in section 10 |
| `tables.md`, `tables.json` | every table with all splits |
| `results.csv` | one row per model, input and episode (2,928 rows), with episode ids to match the closed-loop results |
| `step0.json`, `step1.md` | Step 0 check, Step 1 ask table |
| `runs/*/samples.jsonl` | raw model outputs: probabilities for every action at every step |
| `runs/D_rule_extra.json` | rule D on the two-object and Syn2 sets |
| `logs/` | run logs |
| `code/ol_eval.py`, `code/run.sh` | run the models (GPU 1 only; resumable) |
| `code/score.py` | all scoring (CPU, under a second): `python3 code/score.py` |
| `code/make_outputs.py` | chart, slide table, preview (deictic_export env) |
| `code/make_videos.py` | videos (deepoint env + ffmpeg) |
| `code/rule_extra.py` | rule D on the extra sets |
