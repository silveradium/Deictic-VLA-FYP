# Closed-loop mid-review results (full)

Success = STOP within 1 m of the intended target: of its centre or of the spot where the scripted route stops in front of it (unclear scenes: and not nearer the look-alike). Counts are of scored episodes. Training-house and unseen-house groups are separate columns and are never averaged. BiD-VLN r1 asking: main row = model only (episodes rescued by the scripted turn after a 'no' count as fails); the scripted-recovery row counts them as the success they ended in.

## Success, STOP within 1 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 26/30 (87%) | 12/29 (41%) | 10/20 (50%) | 15/25 (60%) | 15/15 (100%) | 18/30 (60%) | 13/30 (43%) |
| 2. BiD-VLN r1, asking | 26/30 (87%) | 14/29 (48%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 26/30 (87%) | 14/29 (48%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 21/30 (70%) | 15/30 (50%) |
| 3. Ray + planner (no model) | 16/30 (53%) | 13/30 (43%) | 11/20 (55%) | 3/25 (12%) | 0/15 (0%) | 13/30 (43%) | 7/30 (23%) |
| 5. BiD-VLN r1, ? blocked | 26/29 (90%) | 15/28 (54%) | 13/20 (65%) | 10/23 (43%) | 13/15 (87%) | 23/30 (77%) | 17/30 (57%) |
| 4. Original StreamVLN | 7/21 (33%) | 2/21 (10%) | 5/13 (38%) | 5/16 (31%) | 4/10 (40%) | 5/21 (24%) | 3/21 (14%) |

## Success, STOP within 1.5 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 27/30 (90%) | 14/29 (48%) | 11/20 (55%) | 15/25 (60%) | 15/15 (100%) | 22/30 (73%) | 13/30 (43%) |
| 2. BiD-VLN r1, asking | 28/30 (93%) | 17/29 (59%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 23/30 (77%) | 15/30 (50%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 28/30 (93%) | 17/29 (59%) | 10/20 (50%) | 14/24 (58%) | 15/15 (100%) | 23/30 (77%) | 15/30 (50%) |
| 3. Ray + planner (no model) | 19/30 (63%) | 15/30 (50%) | 14/20 (70%) | 4/25 (16%) | 0/15 (0%) | 15/30 (50%) | 7/30 (23%) |
| 5. BiD-VLN r1, ? blocked | 26/29 (90%) | 16/28 (57%) | 14/20 (70%) | 12/23 (52%) | 14/15 (93%) | 23/30 (77%) | 19/30 (63%) |
| 4. Original StreamVLN | 10/21 (48%) | 2/21 (10%) | 8/13 (62%) | 7/16 (44%) | 5/10 (50%) | 5/21 (24%) | 3/21 (14%) |

## Episodes finished per method

| method | finished | of which copied from r1 asking |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 179/180 | 0 |
| 2. BiD-VLN r1, asking | 178/180 | 0 |
| 2b. BiD-VLN r1, asking + scripted recovery | 178/180 | 0 |
| 3. Ray + planner (no model) | 180/180 | 0 |
| 5. BiD-VLN r1, ? blocked | 175/180 | 0 |
| 4. Original StreamVLN | 123/180 | 0 |

## Success within 1 m, only the 118 episodes every method above finished

Not every model finished every episode, so this table compares them on the same episodes.

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 18/20 (90%) | 10/20 (50%) | 7/13 (54%) | 9/13 (69%) | 10/10 (100%) | 14/21 (67%) | 11/21 (52%) |
| 2. BiD-VLN r1, asking | 19/20 (95%) | 12/20 (60%) | 6/13 (46%) | 7/13 (54%) | 10/10 (100%) | 15/21 (71%) | 12/21 (57%) |
| 2b. BiD-VLN r1, asking + scripted recovery | 19/20 (95%) | 12/20 (60%) | 6/13 (46%) | 7/13 (54%) | 10/10 (100%) | 15/21 (71%) | 12/21 (57%) |
| 3. Ray + planner (no model) | 11/20 (55%) | 10/20 (50%) | 7/13 (54%) | 2/13 (15%) | 0/10 (0%) | 9/21 (43%) | 6/21 (29%) |
| 5. BiD-VLN r1, ? blocked | 18/20 (90%) | 12/20 (60%) | 9/13 (69%) | 5/13 (38%) | 8/10 (80%) | 16/21 (76%) | 14/21 (67%) |
| 4. Original StreamVLN | 7/20 (35%) | 2/20 (10%) | 5/13 (38%) | 4/13 (31%) | 4/10 (40%) | 5/21 (24%) | 3/21 (14%) |

## Reached the target (within 1 m) but did not succeed

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 2/30 (7%) | 2/29 (7%) | 2/20 (10%) | 3/25 (12%) | 0/15 (0%) | 2/30 (7%) | 6/30 (20%) |
| 2. BiD-VLN r1, asking | 2/30 (7%) | 1/29 (3%) | 0/20 (0%) | 5/24 (21%) | 0/15 (0%) | 2/30 (7%) | 7/30 (23%) |
| 3. Ray + planner (no model) | 13/30 (43%) | 12/30 (40%) | 7/20 (35%) | 5/25 (20%) | 0/15 (0%) | 16/30 (53%) | 17/30 (57%) |
| 5. BiD-VLN r1, ? blocked | 1/29 (3%) | 2/28 (7%) | 0/20 (0%) | 4/23 (17%) | 2/15 (13%) | 1/30 (3%) | 5/30 (17%) |
| 4. Original StreamVLN | 11/21 (52%) | 5/21 (24%) | 4/13 (31%) | 2/16 (12%) | 5/10 (50%) | 3/21 (14%) | 5/21 (24%) |

## Stopped at the wrong object

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 1/30 (3%) | 1/29 (3%) | 1/20 (5%) | 3/25 (12%) | 0/15 (0%) | 2/30 (7%) | 8/30 (27%) |
| 2. BiD-VLN r1, asking | 1/30 (3%) | 0/29 (0%) | 0/20 (0%) | 3/24 (12%) | 0/15 (0%) | 4/30 (13%) | 13/30 (43%) |
| 3. Ray + planner (no model) | 1/30 (3%) | 1/30 (3%) | 0/20 (0%) | 13/25 (52%) | 0/15 (0%) | 1/30 (3%) | 9/30 (30%) |
| 5. BiD-VLN r1, ? blocked | 1/29 (3%) | 2/28 (7%) | 2/20 (10%) | 4/23 (17%) | 0/15 (0%) | 2/30 (7%) | 9/30 (30%) |
| 4. Original StreamVLN | 2/21 (10%) | 2/21 (10%) | 0/13 (0%) | 2/16 (12%) | 0/10 (0%) | 2/21 (10%) | 7/21 (33%) |

## Why episodes failed (success within 1 m), counts of failed episodes

| method | failed | fell / crashed | stopped at the wrong object | stopped short / off target | passed the target, stopped too far | never stopped | ray method could not start |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 70/179 | 16 | 10 | 35 | 9 | 0 | 0 |
| 2. BiD-VLN r1, asking | 63/178 | 13 | 17 | 25 | 8 | 0 | 0 |
| 3. Ray + planner (no model) | 117/180 | 4 | 22 | 6 | 20 | 35 | 30 |
| 5. BiD-VLN r1, ? blocked | 58/175 | 18 | 15 | 18 | 6 | 1 | 0 |
| 4. Original StreamVLN | 92/123 | 12 | 14 | 42 | 21 | 3 | 0 |

## Collisions

No method had an obstacle-avoidance layer. The ray method plans a path around props and the person on the map; the models avoid things only through what they learned. Body hit = the episode ended because the robot's body touched something (Isaac Lab's base-contact rule, also counted as 'fell'). Near hit = from the saved path: centre within 0.15 m of a wall (the robot's side touching), 0.4 m of a non-target prop or 0.45 m of the person. Near hit is an estimate, not a contact sensor.

| method | finished | body hit | near hit: wall | near hit: prop | near hit: person | any hit | success within 1 m | success within 1 m, no hit |
|---|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 179 | 16/179 (9%) | 52/179 (29%) | 6/179 (3%) | 4/179 (2%) | 60/179 (34%) | 109/179 (61%) | 87/179 (49%) |
| 2. BiD-VLN r1, asking | 178 | 13/178 (7%) | 48/178 (27%) | 6/178 (3%) | 5/178 (3%) | 57/178 (32%) | 115/178 (65%) | 90/178 (51%) |
| 3. Ray + planner (no model) | 180 | 4/180 (2%) | 21/180 (12%) | 5/180 (3%) | 1/180 (1%) | 29/180 (16%) | 63/180 (35%) | 56/180 (31%) |
| 5. BiD-VLN r1, ? blocked | 175 | 18/175 (10%) | 56/175 (32%) | 6/175 (3%) | 5/175 (3%) | 66/175 (38%) | 117/175 (67%) | 89/175 (51%) |
| 4. Original StreamVLN | 123 | 12/123 (10%) | 57/123 (46%) | 7/123 (6%) | 18/123 (15%) | 70/123 (57%) | 31/123 (25%) | 19/123 (15%) |

## Success within 1 m with no hit

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | 22/30 (73%) | 11/29 (38%) | 5/20 (25%) | 10/25 (40%) | 14/15 (93%) | 15/30 (50%) | 10/30 (33%) |
| 2. BiD-VLN r1, asking | 23/30 (77%) | 9/29 (31%) | 8/20 (40%) | 8/24 (33%) | 13/15 (87%) | 16/30 (53%) | 13/30 (43%) |
| 3. Ray + planner (no model) | 16/30 (53%) | 12/30 (40%) | 11/20 (55%) | 3/25 (12%) | 0/15 (0%) | 10/30 (33%) | 4/30 (13%) |
| 5. BiD-VLN r1, ? blocked | 23/29 (79%) | 11/28 (39%) | 8/20 (40%) | 6/23 (26%) | 12/15 (80%) | 17/30 (57%) | 12/30 (40%) |
| 4. Original StreamVLN | 5/21 (24%) | 1/21 (5%) | 3/13 (23%) | 3/16 (19%) | 3/10 (30%) | 3/21 (14%) | 1/21 (5%) |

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
| 5. BiD-VLN r1, ? blocked | two objects clear (training house) | 0.56 | 7.90 | 16.20 |
| 5. BiD-VLN r1, ? blocked | two objects unclear (training house) | 0.66 | - | 14.80 |
| 4. Original StreamVLN | core in view (unseen house) | 1.25 | 9.60 | 7.50 |
| 4. Original StreamVLN | core out of view (unseen house) | 3.36 | 45.20 | 77.20 |
| 4. Original StreamVLN | long horizon (unseen house) | 1.06 | 7.30 | 18.40 |
| 4. Original StreamVLN | multistep (unseen house) | 2.95 | 77.50 | 78.10 |
| 4. Original StreamVLN | no pointing (unseen house) | 1.68 | 8.70 | 8.60 |
| 4. Original StreamVLN | two objects clear (training house) | 3.62 | 53.50 | 74.40 |
| 4. Original StreamVLN | two objects unclear (training house) | 2.94 | - | 75.50 |

## Multistep

| method | pointing part done | whole instruction done |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 19/25 (76%) | 15/25 (60%) |
| 2. BiD-VLN r1, asking | 16/24 (67%) | 14/24 (58%) |
| 3. Ray + planner (no model) | 21/25 (84%) | 3/25 (12%) |
| 5. BiD-VLN r1, ? blocked | 17/23 (74%) | 10/23 (43%) |
| 4. Original StreamVLN | 6/16 (38%) | 5/16 (31%) |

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

## SYN-v4 confirm pairs (unseen house, separate test)

| method | SYN-v4 clear (unseen house) | SYN-v4 unclear (unseen house) |
|---|---|---|
| BiD-VLN r1, asking (model only) | 18/20 (90%) | 13/20 (65%) |
| BiD-VLN r1, asking + scripted recovery | 18/20 (90%) | 14/20 (70%) |
| BiD-VLN r1, ? blocked | 15/16 (94%) | 12/17 (71%) |
