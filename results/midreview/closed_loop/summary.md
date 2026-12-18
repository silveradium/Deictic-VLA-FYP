# Mid-review closed-loop results: summary (Fri 18 Dec 2026, 15:34)

The robot is a simulated Unitree Go2 in Isaac Sim. A person points and says, for example, "Go to that chair and stop". The robot drives itself with the model being tested, and succeeds if it says STOP within 1 m of the object the person meant, without falling. Every method got the same episodes from the same start poses. The full details are in reports/ (report_0945_final.md covers methods 1-5; the latest report_*_method6.md adds method 6).

## What finished

| method | episodes scored | skipped (simulator froze twice) |
|---|---|---|
| Everything (our StreamVLN fine-tune) | 179/180 | 1 |
| BiD-VLN r1, asking (model only) | 178/180 | 2 |
| BiD-VLN r1, "?" blocked | 178/180 | 2 |
| Ray + planner (no model) | 180/180 | 0 |
| Original StreamVLN (not fine-tuned) | 179/180 | 1 |
| Everything + YOLO-World ask rule (model only) | 178/180 | 2 |
| SYN-v4 confirm test: r1 asking / r1 "?" blocked / Everything + YOLO ask | 40/40 / 40/40 / 40/40 | - |

Episodes finished by every method: 175 of 180.

## Success: STOP within 1 m

Unseen house = a Matterport house never used in training. Training house = held-out scenes in houses the models trained in. The two are never averaged together.

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (whole instruction) (unseen house) | no pointing (unseen house) | two objects, clear (training house) | two objects, unclear (training house) |
|---|---|---|---|---|---|---|---|
| Everything (our StreamVLN fine-tune) | 26/30 (87%) | 12/29 (41%) | 10/20 (50%) | 15/25 (60%) | 15/15 (100%) | 18/30 (60%) | 13/30 (43%) |
| BiD-VLN r1, asking (model only) | 26/30 (87%) | 14/29 (48%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| BiD-VLN r1, "?" blocked | 26/30 (87%) | 15/28 (54%) | 13/20 (65%) | 12/25 (48%) | 13/15 (87%) | 23/30 (77%) | 17/30 (57%) |
| Ray + planner (no model) | 16/30 (53%) | 13/30 (43%) | 11/20 (55%) | 3/25 (12%) | 0/15 (0%) | 13/30 (43%) | 7/30 (23%) |
| Original StreamVLN (not fine-tuned) | 9/30 (30%) | 4/30 (13%) | 7/20 (35%) | 7/24 (29%) | 9/15 (60%) | 7/30 (23%) | 5/30 (17%) |
| Everything + YOLO-World ask rule (model only) | 27/30 (90%) | 14/29 (48%) | 10/20 (50%) | 12/24 (50%) | 14/15 (93%) | 20/30 (67%) | 12/30 (40%) |

Totals per house (success within 1 m; and within 1.5 m):

| method | unseen house, 1 m | unseen house, 1.5 m | training house, 1 m | training house, 1.5 m |
|---|---|---|---|---|
| Everything (our StreamVLN fine-tune) | 78/119 (66%) | 82/119 (69%) | 31/60 (52%) | 35/60 (58%) |
| BiD-VLN r1, asking (model only) | 79/118 (67%) | 84/118 (71%) | 36/60 (60%) | 38/60 (63%) |
| BiD-VLN r1, "?" blocked | 79/118 (67%) | 84/118 (71%) | 40/60 (67%) | 42/60 (70%) |
| Ray + planner (no model) | 43/120 (36%) | 52/120 (43%) | 20/60 (33%) | 22/60 (37%) |
| Original StreamVLN (not fine-tuned) | 36/119 (30%) | 46/119 (39%) | 12/60 (20%) | 13/60 (22%) |
| Everything + YOLO-World ask rule (model only) | 77/118 (65%) | 81/118 (69%) | 32/60 (53%) | 35/60 (58%) |

## Does the ray method beat our models anywhere?

**Yes, at 1 m (main rule):**

- **core out of view:** ray 13/30 (43%) vs Everything 12/29 (41%), r1 asking 14/29 (48%), r1 blocked 15/28 (54%), Everything + YOLO ask 14/29 (48%). Ray ahead of: Everything; largest gap about 1 episode (small, within run-to-run noise).
- **long horizon:** ray 11/20 (55%) vs Everything 10/20 (50%), r1 asking 10/20 (50%), r1 blocked 13/20 (65%), Everything + YOLO ask 10/20 (50%). Ray ahead of: Everything, r1 asking, Everything + YOLO ask; largest gap about 1 episode (small, within run-to-run noise).

**Yes, at 1.5 m:**

- **core out of view:** ray 15/30 (50%) vs Everything 14/29 (48%), r1 asking 17/29 (59%), r1 blocked 16/28 (57%), Everything + YOLO ask 18/29 (62%). Ray ahead of: Everything; largest gap about 1 episode (small, within run-to-run noise).
- **long horizon:** ray 14/20 (70%) vs Everything 11/20 (55%), r1 asking 10/20 (50%), r1 blocked 14/20 (70%), Everything + YOLO ask 10/20 (50%). Ray ahead of: Everything, r1 asking, Everything + YOLO ask; largest gap about 4 episodes.

Everywhere else our fine-tuned models are ahead, often by a lot: target in view, multistep (the ray follows the pointing but cannot do the named legs), no pointing (the ray needs a pointing arm, 0%) and both two-object groups. Where the ray is ahead, the gaps are small and at least one of our models still matches or beats it, except where noted above. The ray method gets privileged help: the simulator's exact eye and fingertip positions, and a map-based path planner that steers around obstacles (our models fall into furniture in about 1 of 10 episodes; the ray in 1 of 50).

## Asking ("?")

**The simulated person always answers correctly.** It says "yes" exactly when the robot is facing the intended object, otherwise "no". A real person could be wrong or unclear, so real results with asking could be lower.

r1 never saw a "no" in training. So the main r1 result counts an episode that was saved only by the scripted turn after a "no" as a failure (model only); the scripted recovery is reported separately.

| set / group | r1 asked | answers "no" | r1 asking, model only | r1 asking + scripted recovery | r1 "?" blocked (same episodes) |
|---|---|---|---|---|---|
| main / pair_unclear | 5/30 (17%) | 1 | 15/30 (50%) | 15/30 (50%) | 17/30 (57%) |
| main / pair_clear | 2/30 (7%) | 0 | 21/30 (70%) | 21/30 (70%) | 23/30 (77%) |
| main / core | 0/57 (0%) | 0 | 40/57 (70%) | 40/57 (70%) | 40/57 (70%) |
| main / long_horizon | 0/20 (0%) | 0 | 10/20 (50%) | 10/20 (50%) | 13/20 (65%) |
| main / multistep | 0/24 (0%) | 0 | 14/24 (58%) | 14/24 (58%) | 12/24 (50%) |
| main / no_pointing | 0/15 (0%) | 0 | 15/15 (100%) | 15/15 (100%) | 13/15 (87%) |
| SYN-v4 (unseen house) / v4_unclear | 10/20 (50%) | 2 | 13/20 (65%) | 14/20 (70%) | 14/20 (70%) |
| SYN-v4 (unseen house) / v4_clear | 2/20 (10%) | 0 | 18/20 (90%) | 18/20 (90%) | 19/20 (95%) |

- r1 asked 19 times in total, and 16 answers were "yes". In 15 of those 16 episodes the "?"-blocked model also succeeded without asking. So r1 mostly asks when it is already facing the right object: a confirmation, not a way out of real doubt.
- Its unclear-scene failures are mostly episodes where it did not ask and stopped at the look-alike.
- Overall, asking does not raise success compared with "?" blocked (table above). Differences of 1-3 episodes are within the simulator's run-to-run noise.

## Method 6: Everything + the robot's YOLO-World ask rule

This is the Everything model, unchanged, plus the real robot's own ask rule (`ask.py`, YOLO-World). Once per episode, just before the first step forward, the robot stands still and takes 3 pictures. If the rule finds two possible objects in most of them, it asks. The simulated person and the confirmation line are the same as for r1. Everything never saw that line in training. It was added on the afternoon of 18 Dec.

| set / group | asked | answers "no" | model only | + scripted recovery | Everything without asking (same episodes) |
|---|---|---|---|---|---|
| main / pair_unclear | 6/30 (20%) | 1 | 12/30 (40%) | 13/30 (43%) | 13/30 (43%) |
| main / pair_clear | 6/30 (20%) | 1 | 20/30 (67%) | 20/30 (67%) | 18/30 (60%) |
| main / core | 3/59 (5%) | 0 | 41/59 (69%) | 41/59 (69%) | 38/59 (64%) |
| main / long_horizon | 4/20 (20%) | 0 | 10/20 (50%) | 10/20 (50%) | 10/20 (50%) |
| main / multistep | 4/24 (17%) | 2 | 12/24 (50%) | 13/24 (54%) | 15/24 (62%) |
| main / no_pointing | 0/15 (0%) | 0 | 14/15 (93%) | 14/15 (93%) | 15/15 (100%) |
| SYN-v4 (unseen house) / v4_unclear | 12/20 (60%) | 5 | 12/20 (60%) | 13/20 (65%) | not run |
| SYN-v4 (unseen house) / v4_clear | 6/20 (30%) | 1 | 17/20 (85%) | 18/20 (90%) | not run |

- **No gain over Everything alone:** 109 vs 109 successes on the same 178 episodes (11 only with the rule, 11 only without).
- **Against r1 asking:** 108 vs 115 on the same 177 episodes.
- **Against r1 blocked:** 109 vs 119 on the same 177 episodes.
- It asked 41 times (23 in the main set); in 31 the robot already faced the target. In the main-set asks it rescued 2 episodes that Everything failed and lost 6 that Everything got right (2 of those did reach the target, but only after the scripted turn).
- The rule often looks too early, before the objects are in view, and sometimes asks about the wrong things, such as the house's own chairs or the person's own shoes. Details are in method6.md.

## Falls and collisions

| method | ended by a fall / body hit | any hit (fall, or the path scraped a wall / prop / person) | success within 1 m with no hit |
|---|---|---|---|
| Everything (our StreamVLN fine-tune) | 16/179 (9%) | 60/179 (34%) | 87/179 (49%) |
| BiD-VLN r1, asking (model only) | 13/178 (7%) | 57/178 (32%) | 90/178 (51%) |
| BiD-VLN r1, "?" blocked | 18/178 (10%) | 67/178 (38%) | 90/178 (51%) |
| Ray + planner (no model) | 4/180 (2%) | 29/180 (16%) | 56/180 (31%) |
| Original StreamVLN (not fine-tuned) | 21/179 (12%) | 104/179 (58%) | 28/179 (16%) |
| Everything + YOLO-World ask rule (model only) | 14/178 (8%) | 56/178 (31%) | 88/178 (49%) |

- No method had an obstacle-avoidance layer. The ray method plans around obstacles on the map; the models only have what they learned.
- Most model falls happen at two places in the unseen house: the sofa/TV corner and the shower. The robot walks into the house's own furniture and the physics throws it.
- Falls are about a third to 60% of our models' failures in the out-of-view and multistep groups (about a third for method 6).

## Multistep (unseen house)

| method | pointing part done (reached the first, pointed target) | whole instruction done |
|---|---|---|
| Everything (our StreamVLN fine-tune) | 19/25 (76%) | 15/25 (60%) |
| BiD-VLN r1, asking (model only) | 16/24 (67%) | 14/24 (58%) |
| BiD-VLN r1, "?" blocked | 19/25 (76%) | 12/25 (48%) |
| Ray + planner (no model) | 21/25 (84%) | 3/25 (12%) |
| Original StreamVLN (not fine-tuned) | 11/24 (46%) | 7/24 (29%) |
| Everything + YOLO-World ask rule (model only) | 19/24 (79%) | 12/24 (50%) |

## Things to know when reading these numbers

- 1 m is strict. Most episodes start only 2-5 m from the target, so the usual 3 m radius of VLN benchmarks would count standing still as success and is not used. 1.5 m is shown as well.
- Success = min(distance to the object's centre, distance to where the scripted route stops) <= 1 m, because the scripted route itself stops about 1 m in front of the object.
- All StreamVLN models ran 4-bit with fp16 compute and greedy decoding, the same as the earlier 45/60 run.
- The instruction now ends with "." as in training; the earlier 45/60 run had no period.
- The earlier 45/60 (75%) result used a different set (one house, the first 60 episodes in ID order) and a different model; it is not mixed in here.
- r1 asks only when "?" is its single most likely next token (greedy), not with the open-loop threshold.
- The simulator is not exactly repeatable, so a re-run of the same episode can end differently. The planned shortcut of copying r1-asking results into r1-blocked was therefore not used; every episode was run.
- Each method ran on one aberdeen GPU. The original StreamVLN's first 32 episodes had run on the other GPU by mistake; they were re-run on its own GPU and the old ones kept aside (runs/base-gpu2-first/, not scored). r1 asking ran on GPU 1 and r1 blocked on GPU 2. Method 6 ran on GPU 2, like Everything.
- Only one unseen house exists in our data, so results may not carry over to other houses.
- Episodes where the simulator froze twice were skipped (listed in the full report).

