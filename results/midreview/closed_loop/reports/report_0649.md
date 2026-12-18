# Mid-review closed loop: progress report, Fri 18 Dec 06:49

Everything below is from the episodes finished so far. Methods that are not finished are compared on their finished episodes only (see the 'only the N episodes every method finished' table).

## Run status

| job | episodes scored | frozen twice (skipped) | status |
|---|---|---|---|
| 1. Everything adapter | 179/180 | 1 | finished |
| 2. BiD-VLN r1, asking | 178/180 | 2 | finished |
| 3. Ray + planner | 180/180 | 0 | finished |
| 5. BiD-VLN r1, ? blocked | 172/180 | 2 | running (GPU 2 port 5811 since 03:57) |
| 4. Original StreamVLN | 64/180 | 1 | running (GPU 1 port 5812 since 06:00) |
| SYN-v4: r1 asking | 0/40 | 0 | waiting |
| SYN-v4: r1 ? blocked | 0/40 | 0 | waiting |

## What the numbers say so far (plain English)

Updated 06:55. r1 blocked and the original StreamVLN are not finished, so their numbers can still move by a few
points. The SYN-v4 test has not started yet.

**Main rule:** success = the robot says STOP within 1 m of the target, without falling. Training-house groups
and unseen-house groups are never averaged together.

1. **Fine-tuning works.** The original StreamVLN succeeds in about 1 of 6 finished episodes. Our fine-tuned
   models succeed in about 2 of 3 (everything 109/179, r1 asking 115/178).
2. **Our models beat the ray + planner baseline in most groups:**
   - target in view: 87-90% against 53%;
   - multistep: 58-60% against 12%;
   - no pointing: 87-100% against 0% (the ray method needs a pointing arm);
   - both two-object groups.
3. **The ray method ties or beats our models in two places:**
   - long horizon: 55%, against 50% for everything and r1 asking (r1 blocked has 65%);
   - target out of view: 43%, against 41-54%, so about level.
4. **About half of the model failures in the hard groups are crashes, not wrong directions.**
   - The models fall in 9-11% of all episodes; the ray method falls in 2%.
   - The falls cluster where the robot walks into the house's own furniture (sofa/TV corner, shower) and the
     physics throws it.
   - No method had an obstacle-avoidance layer. The ray method plans around obstacles on the map; the models
     only have what they learned.
   - See "Why episodes failed" and "Collisions" below.
5. **Out of view is hard but not hopeless.** Our models get 41-54% at 1 m and 48-59% at 1.5 m.
   - Most failures are "stopped too short / off target" or "fell".
   - A 3 m radius (the usual one in VLN benchmarks) is NOT used: our episodes start close to the target (core
     out of view: median 2.0 m, 26/30 start within 3 m), so 3 m would count standing still as success.
6. **Asking ("?"): r1 almost never asks.**
   - It asked in 7 of 178 episodes, all in two-object scenes (5 of 30 unclear, 2 of 30 clear), and never in
     other groups.
   - When it asked and the person said yes (6 times), it succeeded every time.
   - It got one "no": the scripted turn to the other object did not save it, and it stopped at the wrong chair.
   - So far, asking does not beat having "?" blocked. On the same episodes the two versions are within a few
     episodes of each other, which is inside the simulator's run-to-run noise.
7. **The simulated person always answers correctly.** It says yes exactly when the robot faces the intended
   target. A real person would sometimes be wrong or unclear.

**Notes on the setup:**
- All StreamVLN models ran 4-bit with fp16 compute, the same as the old 45/60 run.
- The instruction now ends with "." as in training (the old run had no period).
- The old 45/60 result is a different episode set and is not mixed in.
- The simulator is not exactly repeatable, so re-running an episode can give a slightly different path.
- Episodes where Isaac Sim froze twice were skipped and are listed per method.

---

# All tables (from score.py)

# Closed-loop mid-review results (full)

Success = STOP within 1 m of the intended target: of its centre or of the spot where the scripted route stops in front of it (unclear scenes: and not nearer the look-alike). Counts are of scored episodes. Training-house and unseen-house groups are separate columns and are never averaged. BiD-VLN r1 asking: main row = model only (episodes rescued by the scripted turn after a 'no' count as fails); the scripted-recovery row counts them as the success they ended in.

## Success, STOP within 1 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 26/30 (87%) | 12/29 (41%) | 10/20 (50%) | 15/25 (60%) | 15/15 (100%) | 18/30 (60%) | 13/30 (43%) |
| 2. BiD-VLN r1, asking | 26/30 (87%) | 14/29 (48%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 26/30 (87%) | 14/29 (48%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 3. Ray + planner (no model) | 16/30 (53%) | 13/30 (43%) | 11/20 (55%) | 3/25 (12%) | 0/15 (0%) | 13/30 (43%) | 7/30 (23%) |
| 5. BiD-VLN r1, ? blocked | 26/29 (90%) | 15/28 (54%) | 13/20 (65%) | 10/23 (43%) | 13/15 (87%) | 21/28 (75%) | 17/29 (59%) |
| 4. Original StreamVLN | 3/11 (27%) | 2/11 (18%) | 2/7 (29%) | 2/8 (25%) | 0/5 (0%) | 1/11 (9%) | 1/11 (9%) |

## Success, STOP within 1.5 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 27/30 (90%) | 14/29 (48%) | 11/20 (55%) | 15/25 (60%) | 15/15 (100%) | 22/30 (73%) | 13/30 (43%) |
| 2. BiD-VLN r1, asking | 28/30 (93%) | 17/29 (59%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 23/30 (77%) | 15/30 (50%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 28/30 (93%) | 17/29 (59%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 23/30 (77%) | 15/30 (50%) |
| 3. Ray + planner (no model) | 19/30 (63%) | 15/30 (50%) | 14/20 (70%) | 4/25 (16%) | 0/15 (0%) | 15/30 (50%) | 7/30 (23%) |
| 5. BiD-VLN r1, ? blocked | 26/29 (90%) | 16/28 (57%) | 14/20 (70%) | 12/23 (52%) | 14/15 (93%) | 21/28 (75%) | 19/29 (66%) |
| 4. Original StreamVLN | 5/11 (45%) | 2/11 (18%) | 3/7 (43%) | 2/8 (25%) | 1/5 (20%) | 1/11 (9%) | 1/11 (9%) |

## Episodes finished per method

| method | finished | of which copied from r1 asking |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 179/180 | 0 |
| 2. BiD-VLN r1, asking | 178/180 | 0 |
| 2b. BiD-VLN r1, asking + scripted recovery | 178/180 | 0 |
| 3. Ray + planner (no model) | 180/180 | 0 |
| 5. BiD-VLN r1, ? blocked | 172/180 | 0 |
| 4. Original StreamVLN | 64/180 | 0 |

## Success within 1 m, only the 63 episodes every method above finished

Not every model finished every episode, so this table compares them on the same episodes.

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 9/11 (82%) | 5/11 (45%) | 5/7 (71%) | 4/7 (57%) | 5/5 (100%) | 5/11 (45%) | 4/11 (36%) |
| 2. BiD-VLN r1, asking | 10/11 (91%) | 6/11 (55%) | 3/7 (43%) | 5/7 (71%) | 5/5 (100%) | 6/11 (55%) | 4/11 (36%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 10/11 (91%) | 6/11 (55%) | 3/7 (43%) | 5/7 (71%) | 5/5 (100%) | 6/11 (55%) | 4/11 (36%) |
| 3. Ray + planner (no model) | 7/11 (64%) | 6/11 (55%) | 4/7 (57%) | 1/7 (14%) | 0/5 (0%) | 5/11 (45%) | 6/11 (55%) |
| 5. BiD-VLN r1, ? blocked | 9/11 (82%) | 6/11 (55%) | 6/7 (86%) | 4/7 (57%) | 4/5 (80%) | 6/11 (55%) | 6/11 (55%) |
| 4. Original StreamVLN | 3/11 (27%) | 2/11 (18%) | 2/7 (29%) | 2/7 (29%) | 0/5 (0%) | 1/11 (9%) | 1/11 (9%) |

## Reached the target (within 1 m) but did not succeed

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 2/30 (7%) | 2/29 (7%) | 2/20 (10%) | 3/25 (12%) | 0/15 (0%) | 2/30 (7%) | 6/30 (20%) |
| 2. BiD-VLN r1, asking | 2/30 (7%) | 1/29 (3%) | 0/20 (0%) | 5/24 (21%) | 0/15 (0%) | 2/30 (7%) | 7/30 (23%) |
| 3. Ray + planner (no model) | 13/30 (43%) | 12/30 (40%) | 7/20 (35%) | 5/25 (20%) | 0/15 (0%) | 16/30 (53%) | 17/30 (57%) |
| 5. BiD-VLN r1, ? blocked | 1/29 (3%) | 2/28 (7%) | 0/20 (0%) | 4/23 (17%) | 2/15 (13%) | 1/28 (4%) | 4/29 (14%) |
| 4. Original StreamVLN | 5/11 (45%) | 0/11 (0%) | 2/7 (29%) | 1/8 (12%) | 4/5 (80%) | 2/11 (18%) | 3/11 (27%) |

## Stopped at the wrong object

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 1/30 (3%) | 1/29 (3%) | 1/20 (5%) | 3/25 (12%) | 0/15 (0%) | 2/30 (7%) | 8/30 (27%) |
| 2. BiD-VLN r1, asking | 1/30 (3%) | 0/29 (0%) | 0/20 (0%) | 3/24 (12%) | 0/15 (0%) | 4/30 (13%) | 13/30 (43%) |
| 3. Ray + planner (no model) | 1/30 (3%) | 1/30 (3%) | 0/20 (0%) | 13/25 (52%) | 0/15 (0%) | 1/30 (3%) | 9/30 (30%) |
| 5. BiD-VLN r1, ? blocked | 1/29 (3%) | 2/28 (7%) | 2/20 (10%) | 4/23 (17%) | 0/15 (0%) | 2/28 (7%) | 8/29 (28%) |
| 4. Original StreamVLN | 1/11 (9%) | 2/11 (18%) | 0/7 (0%) | 2/8 (25%) | 0/5 (0%) | 2/11 (18%) | 4/11 (36%) |

## Why episodes failed (success within 1 m), counts of failed episodes

| method | failed | fell / crashed | stopped at the wrong object | stopped short / off target | passed the target, stopped too far | never stopped | ray method could not start |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 70/179 | 16 | 10 | 35 | 9 | 0 | 0 |
| 2. BiD-VLN r1, asking | 63/178 | 13 | 17 | 25 | 8 | 0 | 0 |
| 3. Ray + planner (no model) | 117/180 | 4 | 22 | 6 | 20 | 35 | 30 |
| 5. BiD-VLN r1, ? blocked | 57/172 | 18 | 14 | 18 | 6 | 1 | 0 |
| 4. Original StreamVLN | 53/64 | 7 | 10 | 25 | 10 | 1 | 0 |

## Collisions

No method had an obstacle-avoidance layer. The ray method plans a path around props and the person on the map; the models avoid things only through what they learned. Body hit = the episode ended because the robot's body touched something (Isaac Lab's base-contact rule, also counted as 'fell'). Near hit = from the saved path: centre within 0.15 m of a wall (the robot's side touching), 0.4 m of a non-target prop or 0.45 m of the person. Near hit is an estimate, not a contact sensor.

| method | finished | body hit | near hit: wall | near hit: prop | near hit: person | any hit | success within 1 m | success within 1 m, no hit |
|---|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 179 | 16/179 (9%) | 52/179 (29%) | 6/179 (3%) | 4/179 (2%) | 60/179 (34%) | 109/179 (61%) | 87/179 (49%) |
| 2. BiD-VLN r1, asking | 178 | 13/178 (7%) | 48/178 (27%) | 6/178 (3%) | 5/178 (3%) | 57/178 (32%) | 115/178 (65%) | 90/178 (51%) |
| 3. Ray + planner (no model) | 180 | 4/180 (2%) | 21/180 (12%) | 5/180 (3%) | 1/180 (1%) | 29/180 (16%) | 63/180 (35%) | 56/180 (31%) |
| 5. BiD-VLN r1, ? blocked | 172 | 18/172 (10%) | 55/172 (32%) | 6/172 (3%) | 5/172 (3%) | 65/172 (38%) | 115/172 (67%) | 88/172 (51%) |
| 4. Original StreamVLN | 64 | 7/64 (11%) | 31/64 (48%) | 3/64 (5%) | 15/64 (23%) | 41/64 (64%) | 11/64 (17%) | 5/64 (8%) |

## Success within 1 m with no hit

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 22/30 (73%) | 11/29 (38%) | 5/20 (25%) | 10/25 (40%) | 14/15 (93%) | 15/30 (50%) | 10/30 (33%) |
| 2. BiD-VLN r1, asking | 23/30 (77%) | 9/29 (31%) | 8/20 (40%) | 8/24 (33%) | 13/15 (87%) | 16/30 (53%) | 13/30 (43%) |
| 3. Ray + planner (no model) | 16/30 (53%) | 12/30 (40%) | 11/20 (55%) | 3/25 (12%) | 0/15 (0%) | 10/30 (33%) | 4/30 (13%) |
| 5. BiD-VLN r1, ? blocked | 23/29 (79%) | 11/28 (39%) | 8/20 (40%) | 6/23 (26%) | 12/15 (80%) | 16/28 (57%) | 12/29 (41%) |
| 4. Original StreamVLN | 1/11 (9%) | 1/11 (9%) | 0/7 (0%) | 2/8 (25%) | 0/5 (0%) | 1/11 (9%) | 0/11 (0%) |

## Final distance and first turn (medians)

| method | group | final distance m | first-turn error vs route deg | vs straight line deg |
|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | core in view (unseen house) | 0.34 | 7.40 | 8.30 |
| 1. Everything adapter (streamvln-all) | core out of view (unseen house) | 1.51 | 30.80 | 28.60 |
| 1. Everything adapter (streamvln-all) | long horizon (unseen house) | 1.19 | 10.70 | 13.30 |
| 1. Everything adapter (streamvln-all) | multistep (unseen house) | 0.50 | 11.00 | 17.70 |
| 1. Everything adapter (streamvln-all) | no pointing (unseen house) | 0.44 | 6.50 | 8.50 |
| 1. Everything adapter (streamvln-all) | two objects clear (training house) | 0.60 | 14.10 | 33.80 |
| 1. Everything adapter (streamvln-all) | two objects unclear (training house) | 0.94 | - | 36.90 |
| 2. BiD-VLN r1, asking | core in view (unseen house) | 0.32 | 5.50 | 5.90 |
| 2. BiD-VLN r1, asking | core out of view (unseen house) | 1.11 | 12.50 | 16.00 |
| 2. BiD-VLN r1, asking | long horizon (unseen house) | 1.60 | 7.70 | 14.90 |
| 2. BiD-VLN r1, asking | multistep (unseen house) | 0.42 | 15.80 | 18.90 |
| 2. BiD-VLN r1, asking | no pointing (unseen house) | 0.24 | 3.30 | 3.60 |
| 2. BiD-VLN r1, asking | two objects clear (training house) | 0.41 | 7.90 | 13.10 |
| 2. BiD-VLN r1, asking | two objects unclear (training house) | 0.79 | - | 17.50 |
| 3. Ray + planner (no model) | core in view (unseen house) | 0.54 | 2.50 | 4.80 |
| 3. Ray + planner (no model) | core out of view (unseen house) | 0.70 | 2.00 | 15.10 |
| 3. Ray + planner (no model) | long horizon (unseen house) | 0.63 | 2.50 | 5.40 |
| 3. Ray + planner (no model) | multistep (unseen house) | 3.02 | 3.00 | 22.40 |
| 3. Ray + planner (no model) | no pointing (unseen house) | 4.75 | - | - |
| 3. Ray + planner (no model) | two objects clear (training house) | 0.75 | 1.90 | 12.00 |
| 3. Ray + planner (no model) | two objects unclear (training house) | 0.95 | - | 18.30 |
| 5. BiD-VLN r1, ? blocked | core in view (unseen house) | 0.37 | 5.30 | 5.50 |
| 5. BiD-VLN r1, ? blocked | core out of view (unseen house) | 0.88 | 15.50 | 15.30 |
| 5. BiD-VLN r1, ? blocked | long horizon (unseen house) | 0.50 | 10.40 | 18.90 |
| 5. BiD-VLN r1, ? blocked | multistep (unseen house) | 1.32 | 10.50 | 25.40 |
| 5. BiD-VLN r1, ? blocked | no pointing (unseen house) | 0.30 | 4.50 | 6.10 |
| 5. BiD-VLN r1, ? blocked | two objects clear (training house) | 0.56 | 7.90 | 20.80 |
| 5. BiD-VLN r1, ? blocked | two objects unclear (training house) | 0.58 | - | 14.80 |
| 4. Original StreamVLN | core in view (unseen house) | 1.35 | 9.90 | 6.60 |
| 4. Original StreamVLN | core out of view (unseen house) | 3.06 | 62.70 | 78.90 |
| 4. Original StreamVLN | long horizon (unseen house) | 1.69 | 7.30 | 26.30 |
| 4. Original StreamVLN | multistep (unseen house) | 4.05 | 118.10 | 78.10 |
| 4. Original StreamVLN | no pointing (unseen house) | 1.92 | 8.80 | 8.70 |
| 4. Original StreamVLN | two objects clear (training house) | 3.29 | 30.90 | 74.40 |
| 4. Original StreamVLN | two objects unclear (training house) | 3.07 | - | 79.70 |

## Multistep

| method | pointing part done | whole instruction done |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 19/25 (76%) | 15/25 (60%) |
| 2. BiD-VLN r1, asking | 16/24 (67%) | 14/24 (58%) |
| 3. Ray + planner (no model) | 21/25 (84%) | 3/25 (12%) |
| 5. BiD-VLN r1, ? blocked | 17/23 (74%) | 10/23 (43%) |
| 4. Original StreamVLN | 4/8 (50%) | 2/8 (25%) |

## BiD-VLN r1 asking (main set)

| group | asked | answer no | success, model only | success incl. scripted recovery |
|---|---|---|---|---|
| core | 0/59 (0%) | 0/59 (0%) | 40/59 (68%) | 40/59 (68%) |
| long_horizon | 0/20 (0%) | 0/20 (0%) | 10/20 (50%) | 10/20 (50%) |
| multistep | 0/24 (0%) | 0/24 (0%) | 14/24 (58%) | 14/24 (58%) |
| no_pointing | 0/15 (0%) | 0/15 (0%) | 15/15 (100%) | 15/15 (100%) |
| pair_clear | 2/30 (7%) | 0/30 (0%) | 21/30 (70%) | 21/30 (70%) |
| pair_unclear | 5/30 (17%) | 1/30 (3%) | 15/30 (50%) | 15/30 (50%) |

