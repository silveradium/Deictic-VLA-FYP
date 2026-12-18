# Open-loop results for the mid-review (18 Dec 2026)

**What this is.** We played back recorded test episodes frame by frame and, at every step, asked each model what
it would do next. We then compared its answer with what the robot did in the recording. Nothing moved: no robot, no
simulator. This is called "open loop". It tells us how often the model agrees with a good driver, not whether the
robot would reach the target on its own (that is the closed-loop test).

**The four things we compared**

- **A**: StreamVLN fine-tuned on all our data (`runs/streamvln-all-lora`).
- **B**: BiD-VLN r1, the same idea plus a fifth answer, "?" (ask) (`runs/bidvln-r1-lora`).
- **C**: the original StreamVLN, with no training on our data.
- **D**: a simple rule with no learning. It draws a line from the person's eye through their fingertip and turns towards
  where it hits the floor.

**Test data.**
- **Real:** 74 recorded robot episodes from sessions S1–S3. 73 of them have someone pointing.
- **Synthetic:** 260 Syn1 episodes, plus Syn2 (100) and Syn3 (60) for the later steps.
- **Same input for every model:** every model saw the same episodes, frames and wording.

## Step 0: is the test the same as last time? Yes.

We reran A and C with the same code and frames as the 16 Dec study. Both models gave the same first move as before:

| model | real | Syn1 | earlier result |
|---|---|---|---|
| A | 69/74 (93%) | 213/260 (82%) | matches |
| C | 20/74 (27%) | 158/260 (61%) | matches |

All 6,195 steps matched the earlier study exactly, for both A and C. We also checked that StreamVLN's own vision
part was loaded correctly after adding our training.

## Step 1: does r1 know when to ask?

We used the model's own top answer, with no tuning on test data.

| test | how well it tells clear from unclear (AUROC, 0.5 = coin flip) | asks when unclear | asks when clear (wrong) |
|---|---|---|---|
| Syn2 pairs, both scenes facing the same way (67) | 0.78 | 24/67 (36%) | 4/67 (6%) |
| Syn2 pairs, all (150) | 0.63 | 36/150 (24%) | 6/150 (4%) |
| v4 confirm pairs (40) | 0.87 | 24/40 (60%) | 1/40 (2%) |
| v4 mixed pairs (15) | 0.94 | 5/15 (33%) | 0/15 (0%) |
| v4 colour named (20), should never ask | – | – | 2/20 (10%) |
| Real episodes (74), should never ask | – | – | 0/74 (0%), checked at every step |

**In short:**
- **r1 rarely asks when it shouldn't.** It never asked on a real episode.
- **r1 asks in only about a third of the unclear cases,** so it is careful but shy.
- **The first version's 47% came from a tuned cut-off,** not from its own top answer, so the two are not directly
  comparable.

## Step 2: the first turn (pointing episodes)

| | A | B | C | D (rule) |
|---|---|---|---|---|
| Real: first move correct | 69/73 (95%) | 68/73 (93%) | 20/73 (27%) | 66/73 (90%) |
| Real: whole first turn within 15° | 45/73 (62%) | **63/73 (86%)** | 11/73 (15%) | 52/73 (71%) |
| Synthetic: first move correct | 282/332 (85%) | **287/332 (86%)** | 210/332 (63%) | 253/332 (76%) |
| Synthetic: whole first turn within 15° | 171/332 (52%) | **280/332 (84%)** | 121/332 (36%) | 218/332 (66%) |

**In short:**
- **Our models are much better than the original StreamVLN.** C turns the wrong way in about half of the real episodes.
- **B (r1) is the best at the whole turn.**
- **A starts the turn right but often keeps turning too long.**
  - When a model is still turning where the recording went forward, we cannot see where it would have stopped, so it
    counts as "off by at least 15°".
  - This happens to A in 24 real and 151 synthetic episodes.
  - So A's real score lies between 62% and 95%. We do not know where in that range.
- **Naming the object or not ("go to the chair" vs "go there") makes little difference.**

## Where the simple rule (D) beats our models

- **Real, target in view, whole turn within 15°:** D 32/34 (94%) beats A 25/34 (74%), and ties B 32/34 (94%).
- **Whole turn within 15°, all pointing episodes:** D beats A (real 71% vs 62%; synthetic 66% vs 52%). Part of
  A's gap is the "at least 15°" cases above.
- **Real, target out of view, first move:** D 35/36 (97%) beats B 34/36 (94%). A gets 36/36 (100%).
- **D never beats B on the whole turn.** When the target is out of view, B is much better: 30/36 (83%) vs D's
  19/36 (53%).

## Step 3: hiding the person under a grey box

| | A, normal | A, person hidden | B, normal | B, person hidden | always turn right once |
|---|---|---|---|---|---|
| Real (73): first move correct | 69/73 (95%) | 45/73 (62%) | 68/73 (93%) | 46/73 (63%) | 36/73 (49%) |
| Syn1 (252): first move correct | 207/252 (82%) | 131/252 (52%) | 216/252 (86%) | 130/252 (52%) | 113/252 (45%) |
| Syn1 (252): whole turn within 15° | 137/252 (54%) | 53/252 (21%) | 217/252 (86%) | 123/252 (49%) | 127/252 (50%) |

**In short:**
- **Both models really use the pointing.** Without the person, they lose about 30 points.
- **Without the person, they do only a little better than always turning right.** On Syn1, B's whole turn is no better
  than always turning right (49% vs 50%).

## Step 4: the rest of the route

Every step is checked against the recording.

| | A | B | C |
|---|---|---|---|
| Real (74): every action right | 723/899 (80%) | **761/899 (85%)** | 509/899 (57%) |
| Real: stops on time | 28/54 (52%) | **36/54 (67%)** | 3/54 (6%) |
| Syn1 (260): every action right | 4527/5514 (82%) | **4624/5514 (84%)** | 3383/5514 (61%) |
| Syn1: stops on time | **187/260 (72%)** | 173/260 (67%) | 27/260 (10%) |
| Syn2 (100): every action right | 3840/4841 (79%) | **3864/4841 (80%)** | 2944/4841 (61%) |
| Syn2: stops on time | **77/100 (77%)** | 69/100 (69%) | 10/100 (10%) |
| Syn3 recovery (60): every action right | 1809/2309 (78%) | **1884/2309 (82%)** | 1395/2309 (60%) |
| Syn3: stops on time | 40/60 (67%) | 40/60 (67%) | 5/60 (8%) |

**In short:**
- **B gets the most single actions right everywhere.**
- **Stopping is mixed.** B is better on real episodes (67% vs 52%), while A is better on Syn1 and Syn2.
- **The original StreamVLN almost never stops on time.**
- **Both A and B sometimes say STOP too early:** in about 40% of synthetic episodes and 20% of real ones, at least
  once. Only 54 real episodes have a stop at the end of the recording.

## Things to keep in mind

- **Open loop is not closed loop.** A model that agrees with the recording at each step can still drift when it drives
  by itself. The closed-loop numbers (on the workstation) are the real test.
- **Small groups:** groups with fewer than 10 episodes are marked "too small to trust" in `tables.md`. These are the
  real two-similar-objects (7) and real multistep (3) groups.
- **Missing results:**
  - D only gives a direction, so it has no whole-route or person-hidden result.
  - The rule found no person or no pointing arm in 9 synthetic episodes; these count as wrong for D.

## Files

- `results.csv`: one row per model, input and episode, with episode ids to match the closed-loop results.
- `tables.md`, `tables.json`: every table, with all splits.
- `slide_table.md`: one table for the slide.
- `chart_first_turn.png`: the bar chart.
- `step1.md`: the ask table.
- `preview_S2-R2_ep_083.png`: one real episode, step by step.
- `runs/*/samples.jsonl`: raw model outputs.
- `logs/`: run logs.
- `code/`: everything used to make these results.
- `old/`: earlier scorer outputs, kept unchanged.
