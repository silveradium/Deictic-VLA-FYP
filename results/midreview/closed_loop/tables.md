# Closed-loop mid-review results (full)

Success = STOP within 1 m of the intended target: of its centre or of the spot where the scripted route stops in front of it (unclear scenes: and not nearer the look-alike). Counts are of scored episodes. Training-house and unseen-house groups are separate columns and are never averaged. BiD-VLN r1 asking: main row = model only (episodes rescued by the scripted turn after a 'no' count as fails); the scripted-recovery row counts them as the success they ended in.

## Success, STOP within 1 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 26/30 (87%) | 12/29 (41%) | 10/20 (50%) | 15/25 (60%) | 15/15 (100%) | 18/30 (60%) | 13/30 (43%) |
| 2. BiD-VLN r1, asking | 26/30 (87%) | 14/29 (48%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 26/30 (87%) | 14/29 (48%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 3. Ray + planner (no model) | 16/30 (53%) | 13/30 (43%) | 11/20 (55%) | 3/25 (12%) | 0/15 (0%) | 13/30 (43%) | 7/30 (23%) |
| 5. BiD-VLN r1, ? blocked | 26/30 (87%) | 15/28 (54%) | 13/20 (65%) | 12/25 (48%) | 13/15 (87%) | 23/30 (77%) | 17/30 (57%) |
| 4. Original StreamVLN | 9/30 (30%) | 4/30 (13%) | 7/20 (35%) | 7/24 (29%) | 9/15 (60%) | 7/30 (23%) | 5/30 (17%) |
| 6. Everything + YOLO-World ask rule | 27/30 (90%) | 14/29 (48%) | 10/20 (50%) | 12/24 (50%) | 14/15 (93%) | 20/30 (67%) | 12/30 (40%) |
| 6b. Everything + YOLO ask + scripted recovery | 27/30 (90%) | 14/29 (48%) | 10/20 (50%) | 13/24 (54%) | 14/15 (93%) | 20/30 (67%) | 13/30 (43%) |

## Success, STOP within 1.5 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 27/30 (90%) | 14/29 (48%) | 11/20 (55%) | 15/25 (60%) | 15/15 (100%) | 22/30 (73%) | 13/30 (43%) |
| 2. BiD-VLN r1, asking | 28/30 (93%) | 17/29 (59%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 23/30 (77%) | 15/30 (50%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 28/30 (93%) | 17/29 (59%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 23/30 (77%) | 15/30 (50%) |
| 3. Ray + planner (no model) | 19/30 (63%) | 15/30 (50%) | 14/20 (70%) | 4/25 (16%) | 0/15 (0%) | 15/30 (50%) | 7/30 (23%) |
| 5. BiD-VLN r1, ? blocked | 26/30 (87%) | 16/28 (57%) | 14/20 (70%) | 14/25 (56%) | 14/15 (93%) | 23/30 (77%) | 19/30 (63%) |
| 4. Original StreamVLN | 13/30 (43%) | 4/30 (13%) | 9/20 (45%) | 9/24 (38%) | 11/15 (73%) | 8/30 (27%) | 5/30 (17%) |
| 6. Everything + YOLO-World ask rule | 27/30 (90%) | 18/29 (62%) | 10/20 (50%) | 12/24 (50%) | 14/15 (93%) | 22/30 (73%) | 13/30 (43%) |
| 6b. Everything + YOLO ask + scripted recovery | 27/30 (90%) | 18/29 (62%) | 10/20 (50%) | 13/24 (54%) | 14/15 (93%) | 22/30 (73%) | 14/30 (47%) |

## Episodes finished per method

| method | finished | of which copied from r1 asking |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 179/180 | 0 |
| 2. BiD-VLN r1, asking | 178/180 | 0 |
| 2b. BiD-VLN r1, asking + scripted recovery | 178/180 | 0 |
| 3. Ray + planner (no model) | 180/180 | 0 |
| 5. BiD-VLN r1, ? blocked | 178/180 | 0 |
| 4. Original StreamVLN | 179/180 | 0 |
| 6. Everything + YOLO-World ask rule | 178/180 | 0 |
| 6b. Everything + YOLO ask + scripted recovery | 178/180 | 0 |

## Success within 1 m, only the 175 episodes every method above finished

Not every model finished every episode, so this table compares them on the same episodes.

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 26/30 (87%) | 11/27 (41%) | 10/20 (50%) | 14/23 (61%) | 15/15 (100%) | 18/30 (60%) | 13/30 (43%) |
| 2. BiD-VLN r1, asking | 26/30 (87%) | 14/27 (52%) | 10/20 (50%) | 13/23 (57%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 26/30 (87%) | 14/27 (52%) | 10/20 (50%) | 13/23 (57%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 3. Ray + planner (no model) | 16/30 (53%) | 13/27 (48%) | 11/20 (55%) | 3/23 (13%) | 0/15 (0%) | 13/30 (43%) | 7/30 (23%) |
| 5. BiD-VLN r1, ? blocked | 26/30 (87%) | 14/27 (52%) | 13/20 (65%) | 12/23 (52%) | 13/15 (87%) | 23/30 (77%) | 17/30 (57%) |
| 4. Original StreamVLN | 9/30 (30%) | 4/27 (15%) | 7/20 (35%) | 7/23 (30%) | 9/15 (60%) | 7/30 (23%) | 5/30 (17%) |
| 6. Everything + YOLO-World ask rule | 27/30 (90%) | 13/27 (48%) | 10/20 (50%) | 12/23 (52%) | 14/15 (93%) | 20/30 (67%) | 12/30 (40%) |
| 6b. Everything + YOLO ask + scripted recovery | 27/30 (90%) | 13/27 (48%) | 10/20 (50%) | 13/23 (57%) | 14/15 (93%) | 20/30 (67%) | 13/30 (43%) |

## Reached the target (within 1 m) but did not succeed

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 2/30 (7%) | 2/29 (7%) | 2/20 (10%) | 3/25 (12%) | 0/15 (0%) | 2/30 (7%) | 6/30 (20%) |
| 2. BiD-VLN r1, asking | 2/30 (7%) | 1/29 (3%) | 0/20 (0%) | 5/24 (21%) | 0/15 (0%) | 2/30 (7%) | 7/30 (23%) |
| 3. Ray + planner (no model) | 13/30 (43%) | 12/30 (40%) | 7/20 (35%) | 5/25 (20%) | 0/15 (0%) | 16/30 (53%) | 17/30 (57%) |
| 5. BiD-VLN r1, ? blocked | 2/30 (7%) | 2/28 (7%) | 0/20 (0%) | 4/25 (16%) | 2/15 (13%) | 1/30 (3%) | 5/30 (17%) |
| 4. Original StreamVLN | 17/30 (57%) | 7/30 (23%) | 3/20 (15%) | 5/24 (21%) | 5/15 (33%) | 4/30 (13%) | 5/30 (17%) |
| 6. Everything + YOLO-World ask rule | 2/30 (7%) | 1/29 (3%) | 0/20 (0%) | 3/24 (12%) | 1/15 (7%) | 2/30 (7%) | 6/30 (20%) |

## Stopped at the wrong object

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 1/30 (3%) | 1/29 (3%) | 1/20 (5%) | 3/25 (12%) | 0/15 (0%) | 2/30 (7%) | 8/30 (27%) |
| 2. BiD-VLN r1, asking | 1/30 (3%) | 0/29 (0%) | 0/20 (0%) | 3/24 (12%) | 0/15 (0%) | 4/30 (13%) | 13/30 (43%) |
| 3. Ray + planner (no model) | 1/30 (3%) | 1/30 (3%) | 0/20 (0%) | 13/25 (52%) | 0/15 (0%) | 1/30 (3%) | 9/30 (30%) |
| 5. BiD-VLN r1, ? blocked | 1/30 (3%) | 2/28 (7%) | 2/20 (10%) | 4/25 (16%) | 0/15 (0%) | 2/30 (7%) | 9/30 (30%) |
| 4. Original StreamVLN | 4/30 (13%) | 3/30 (10%) | 0/20 (0%) | 4/24 (17%) | 0/15 (0%) | 3/30 (10%) | 11/30 (37%) |
| 6. Everything + YOLO-World ask rule | 1/30 (3%) | 2/29 (7%) | 0/20 (0%) | 2/24 (8%) | 0/15 (0%) | 2/30 (7%) | 10/30 (33%) |

## Why episodes failed (success within 1 m), counts of failed episodes

| method | failed | fell / crashed | stopped at the wrong object | stopped short / off target | passed the target, stopped too far | never stopped | ray method could not start |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 70/179 | 16 | 10 | 35 | 9 | 0 | 0 |
| 2. BiD-VLN r1, asking | 63/178 | 13 | 17 | 25 | 8 | 0 | 0 |
| 3. Ray + planner (no model) | 117/180 | 4 | 22 | 6 | 20 | 35 | 30 |
| 5. BiD-VLN r1, ? blocked | 59/178 | 18 | 15 | 18 | 7 | 1 | 0 |
| 4. Original StreamVLN | 131/179 | 21 | 24 | 58 | 25 | 3 | 0 |
| 6. Everything + YOLO-World ask rule | 67/178 | 14 | 12 | 33 | 8 | 0 | 0 |

## Collisions

No method had an obstacle-avoidance layer. The ray method plans a path around props and the person on the map; the models avoid things only through what they learned. Body hit = the episode ended because the robot's body touched something (Isaac Lab's base-contact rule, also counted as 'fell'). Near hit = from the saved path: centre within 0.15 m of a wall (the robot's side touching), 0.4 m of a non-target prop or 0.45 m of the person. Near hit is an estimate, not a contact sensor.

| method | finished | body hit | near hit: wall | near hit: prop | near hit: person | any hit | success within 1 m | success within 1 m, no hit |
|---|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 179 | 16/179 (9%) | 52/179 (29%) | 6/179 (3%) | 4/179 (2%) | 60/179 (34%) | 109/179 (61%) | 87/179 (49%) |
| 2. BiD-VLN r1, asking | 178 | 13/178 (7%) | 48/178 (27%) | 6/178 (3%) | 5/178 (3%) | 57/178 (32%) | 115/178 (65%) | 90/178 (51%) |
| 3. Ray + planner (no model) | 180 | 4/180 (2%) | 21/180 (12%) | 5/180 (3%) | 1/180 (1%) | 29/180 (16%) | 63/180 (35%) | 56/180 (31%) |
| 5. BiD-VLN r1, ? blocked | 178 | 18/178 (10%) | 57/178 (32%) | 6/178 (3%) | 5/178 (3%) | 67/178 (38%) | 119/178 (67%) | 90/178 (51%) |
| 4. Original StreamVLN | 179 | 21/179 (12%) | 87/179 (49%) | 13/179 (7%) | 24/179 (13%) | 104/179 (58%) | 48/179 (27%) | 28/179 (16%) |
| 6. Everything + YOLO-World ask rule | 178 | 14/178 (8%) | 48/178 (27%) | 6/178 (3%) | 4/178 (2%) | 56/178 (31%) | 111/178 (62%) | 89/178 (50%) |

## Success within 1 m with no hit

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 22/30 (73%) | 11/29 (38%) | 5/20 (25%) | 10/25 (40%) | 14/15 (93%) | 15/30 (50%) | 10/30 (33%) |
| 2. BiD-VLN r1, asking | 23/30 (77%) | 9/29 (31%) | 8/20 (40%) | 8/24 (33%) | 13/15 (87%) | 16/30 (53%) | 13/30 (43%) |
| 3. Ray + planner (no model) | 16/30 (53%) | 12/30 (40%) | 11/20 (55%) | 3/25 (12%) | 0/15 (0%) | 10/30 (33%) | 4/30 (13%) |
| 5. BiD-VLN r1, ? blocked | 23/30 (77%) | 11/28 (39%) | 8/20 (40%) | 7/25 (28%) | 12/15 (80%) | 17/30 (57%) | 12/30 (40%) |
| 4. Original StreamVLN | 7/30 (23%) | 1/30 (3%) | 4/20 (20%) | 3/24 (12%) | 6/15 (40%) | 5/30 (17%) | 2/30 (7%) |
| 6. Everything + YOLO-World ask rule | 23/30 (77%) | 13/29 (45%) | 5/20 (25%) | 9/24 (38%) | 14/15 (93%) | 16/30 (53%) | 9/30 (30%) |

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
| 5. BiD-VLN r1, ? blocked | core in view (unseen house) | 0.38 | 5.60 | 5.50 |
| 5. BiD-VLN r1, ? blocked | core out of view (unseen house) | 0.88 | 15.50 | 15.30 |
| 5. BiD-VLN r1, ? blocked | long horizon (unseen house) | 0.50 | 10.40 | 18.90 |
| 5. BiD-VLN r1, ? blocked | multistep (unseen house) | 1.09 | 9.30 | 22.10 |
| 5. BiD-VLN r1, ? blocked | no pointing (unseen house) | 0.30 | 4.50 | 6.10 |
| 5. BiD-VLN r1, ? blocked | two objects clear (training house) | 0.56 | 7.90 | 16.20 |
| 5. BiD-VLN r1, ? blocked | two objects unclear (training house) | 0.66 | - | 14.80 |
| 4. Original StreamVLN | core in view (unseen house) | 1.65 | 9.60 | 7.50 |
| 4. Original StreamVLN | core out of view (unseen house) | 3.18 | 45.00 | 77.20 |
| 4. Original StreamVLN | long horizon (unseen house) | 2.10 | 8.20 | 26.80 |
| 4. Original StreamVLN | multistep (unseen house) | 2.10 | 59.50 | 58.40 |
| 4. Original StreamVLN | no pointing (unseen house) | 0.83 | 7.70 | 6.20 |
| 4. Original StreamVLN | two objects clear (training house) | 3.29 | 43.90 | 76.80 |
| 4. Original StreamVLN | two objects unclear (training house) | 3.38 | - | 75.70 |
| 6. Everything + YOLO-World ask rule | core in view (unseen house) | 0.33 | 5.60 | 5.10 |
| 6. Everything + YOLO-World ask rule | core out of view (unseen house) | 1.13 | 14.90 | 18.70 |
| 6. Everything + YOLO-World ask rule | long horizon (unseen house) | 2.05 | 8.10 | 11.00 |
| 6. Everything + YOLO-World ask rule | multistep (unseen house) | 0.56 | 12.50 | 24.30 |
| 6. Everything + YOLO-World ask rule | no pointing (unseen house) | 0.30 | 7.10 | 4.70 |
| 6. Everything + YOLO-World ask rule | two objects clear (training house) | 0.54 | 8.70 | 19.10 |
| 6. Everything + YOLO-World ask rule | two objects unclear (training house) | 0.97 | - | 28.30 |

## Multistep

| method | pointing part done | whole instruction done |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 19/25 (76%) | 15/25 (60%) |
| 2. BiD-VLN r1, asking | 16/24 (67%) | 14/24 (58%) |
| 3. Ray + planner (no model) | 21/25 (84%) | 3/25 (12%) |
| 5. BiD-VLN r1, ? blocked | 19/25 (76%) | 12/25 (48%) |
| 4. Original StreamVLN | 11/24 (46%) | 7/24 (29%) |
| 6. Everything + YOLO-World ask rule | 19/24 (79%) | 13/24 (54%) |

## BiD-VLN r1 asking (main set)

| group | asked | answer no | success, model only | success incl. scripted recovery |
|---|---|---|---|---|
| core | 0/59 (0%) | 0/59 (0%) | 40/59 (68%) | 40/59 (68%) |
| long_horizon | 0/20 (0%) | 0/20 (0%) | 10/20 (50%) | 10/20 (50%) |
| multistep | 0/24 (0%) | 0/24 (0%) | 14/24 (58%) | 14/24 (58%) |
| no_pointing | 0/15 (0%) | 0/15 (0%) | 15/15 (100%) | 15/15 (100%) |
| pair_clear | 2/30 (7%) | 0/30 (0%) | 21/30 (70%) | 21/30 (70%) |
| pair_unclear | 5/30 (17%) | 1/30 (3%) | 15/30 (50%) | 15/30 (50%) |

## BiD-VLN r1 asking (v4 set)

| group | asked | answer no | success, model only | success incl. scripted recovery |
|---|---|---|---|---|
| v4_clear | 2/20 (10%) | 0/20 (0%) | 18/20 (90%) | 18/20 (90%) |
| v4_unclear | 10/20 (50%) | 2/20 (10%) | 13/20 (65%) | 14/20 (70%) |

## 6. Everything + YOLO-World ask rule, asking (main set)

| group | asked | answer no | success, model only | success incl. scripted recovery |
|---|---|---|---|---|
| core | 3/59 (5%) | 0/59 (0%) | 41/59 (69%) | 41/59 (69%) |
| long_horizon | 4/20 (20%) | 0/20 (0%) | 10/20 (50%) | 10/20 (50%) |
| multistep | 4/24 (17%) | 2/24 (8%) | 12/24 (50%) | 13/24 (54%) |
| no_pointing | 0/15 (0%) | 0/15 (0%) | 14/15 (93%) | 14/15 (93%) |
| pair_clear | 6/30 (20%) | 1/30 (3%) | 20/30 (67%) | 20/30 (67%) |
| pair_unclear | 6/30 (20%) | 1/30 (3%) | 12/30 (40%) | 13/30 (43%) |

## 6. Everything + YOLO-World ask rule, asking (v4 set)

| group | asked | answer no | success, model only | success incl. scripted recovery |
|---|---|---|---|---|
| v4_clear | 6/20 (30%) | 1/20 (5%) | 17/20 (85%) | 18/20 (90%) |
| v4_unclear | 12/20 (60%) | 5/20 (25%) | 12/20 (60%) | 13/20 (65%) |

## Ask rate and what the robot faced when it asked

Faced the target = the answer was "yes" (the simulated person says yes exactly when the object nearest the robot's heading is the intended one).

| method | set | asked in unclear scenes | asked in clear scenes | asked in all other groups | asks | faced the target at the ask | of those asks: success, model only | success incl. scripted recovery |
|---|---|---|---|---|---|---|---|---|
| 2. BiD-VLN r1, asking | main | 5/30 (17%) | 2/30 (7%) | 0/118 (0%) | 7 | 6/7 (86%) | 6/7 (86%) | 6/7 (86%) |
| 2. BiD-VLN r1, asking | v4 | 10/20 (50%) | 2/20 (10%) | - | 12 | 10/12 (83%) | 10/12 (83%) | 11/12 (92%) |
| 6. Everything + YOLO-World ask rule | main | 6/30 (20%) | 6/30 (20%) | 11/118 (9%) | 23 | 19/23 (83%) | 13/23 (57%) | 15/23 (65%) |
| 6. Everything + YOLO-World ask rule | v4 | 12/20 (60%) | 6/20 (30%) | - | 18 | 12/18 (67%) | 10/18 (56%) | 12/18 (67%) |

## SYN-v4 confirm pairs (unseen house, separate test)

| method | SYN-v4 clear (unseen house) | SYN-v4 unclear (unseen house) |
|---|---|---|
| BiD-VLN r1, asking (model only) | 18/20 (90%) | 13/20 (65%) |
| BiD-VLN r1, asking + scripted recovery | 18/20 (90%) | 14/20 (70%) |
| BiD-VLN r1, ? blocked | 19/20 (95%) | 14/20 (70%) |
| Everything + YOLO ask (model only) | 17/20 (85%) | 12/20 (60%) |
| Everything + YOLO ask + scripted recovery | 18/20 (90%) | 13/20 (65%) |
