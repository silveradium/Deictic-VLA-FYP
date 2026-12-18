# Closed-loop mid-review results (test-)

Success = STOP within 1 m of the intended target: of its centre or of the spot where the scripted route stops in front of it (unclear scenes: and not nearer the look-alike). Counts are of scored episodes. Training-house and unseen-house groups are separate columns and are never averaged. BiD-VLN r1 asking: main row = model only (episodes rescued by the scripted turn after a 'no' count as fails); the scripted-recovery row counts them as the success they ended in.

## Success, STOP within 1 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 2. BiD-VLN r1, asking | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 2b. BiD-VLN r1, asking + scripted recovery | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 3. Ray + planner (no model) | - | - | - | 0/1 (0%) | - | - | 1/1 (100%) |
| 5. BiD-VLN r1, ? blocked | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 4. Original StreamVLN | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |

## Success, STOP within 1.5 m

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 2. BiD-VLN r1, asking | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 2b. BiD-VLN r1, asking + scripted recovery | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 3. Ray + planner (no model) | - | - | - | 0/1 (0%) | - | - | 1/1 (100%) |
| 5. BiD-VLN r1, ? blocked | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 4. Original StreamVLN | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |

## Episodes finished per method

| method | finished | of which copied from r1 asking |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 2/180 | 0 |
| 2. BiD-VLN r1, asking | 2/180 | 0 |
| 2b. BiD-VLN r1, asking + scripted recovery | 2/180 | 0 |
| 3. Ray + planner (no model) | 2/180 | 0 |
| 5. BiD-VLN r1, ? blocked | 2/180 | 0 |
| 4. Original StreamVLN | 2/180 | 0 |

## Success within 1 m, only the 2 episodes every method above finished

Not every model finished every episode, so this table compares them on the same episodes.

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 2. BiD-VLN r1, asking | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 2b. BiD-VLN r1, asking + scripted recovery | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 3. Ray + planner (no model) | - | - | - | 0/1 (0%) | - | - | 1/1 (100%) |
| 5. BiD-VLN r1, ? blocked | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 4. Original StreamVLN | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |

## Reached the target (within 1 m) but did not succeed

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 2. BiD-VLN r1, asking | - | - | - | 0/1 (0%) | - | - | 1/1 (100%) |
| 3. Ray + planner (no model) | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 5. BiD-VLN r1, ? blocked | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 4. Original StreamVLN | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |

## Stopped at the wrong object

| method | core in view (unseen house) | core out of view (unseen house) | long horizon (unseen house) | multistep (unseen house) | no pointing (unseen house) | two objects clear (training house) | two objects unclear (training house) |
|---|---|---|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 2. BiD-VLN r1, asking | - | - | - | 0/1 (0%) | - | - | 1/1 (100%) |
| 3. Ray + planner (no model) | - | - | - | 1/1 (100%) | - | - | 0/1 (0%) |
| 5. BiD-VLN r1, ? blocked | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |
| 4. Original StreamVLN | - | - | - | 0/1 (0%) | - | - | 0/1 (0%) |

## Final distance and first turn (medians)

| method | group | final distance m | first-turn error vs route deg | vs straight line deg |
|---|---|---|---|---|
| 1. Everything adapter (streamvln-all) | multistep (unseen house) | 2.28 | 3.80 | 6.80 |
| 1. Everything adapter (streamvln-all) | two objects unclear (training house) | 3.10 | - | 28.90 |
| 2. BiD-VLN r1, asking | multistep (unseen house) | 0.18 | 4.20 | 7.20 |
| 2. BiD-VLN r1, asking | two objects unclear (training house) | 0.26 | - | 70.00 |
| 3. Ray + planner (no model) | multistep (unseen house) | 7.97 | 3.10 | 6.10 |
| 3. Ray + planner (no model) | two objects unclear (training house) | 0.56 | - | 68.60 |
| 5. BiD-VLN r1, ? blocked | multistep (unseen house) | 0.44 | 1.00 | 4.00 |
| 5. BiD-VLN r1, ? blocked | two objects unclear (training house) | 3.45 | - | 42.50 |
| 4. Original StreamVLN | multistep (unseen house) | 1.72 | 142.50 | 139.40 |
| 4. Original StreamVLN | two objects unclear (training house) | 2.80 | - | 101.10 |

## Multistep

| method | pointing part done | whole instruction done |
|---|---|---|
| 1. Everything adapter (streamvln-all) | 1/1 (100%) | 0/1 (0%) |
| 2. BiD-VLN r1, asking | 1/1 (100%) | 1/1 (100%) |
| 3. Ray + planner (no model) | 1/1 (100%) | 0/1 (0%) |
| 5. BiD-VLN r1, ? blocked | 1/1 (100%) | 1/1 (100%) |
| 4. Original StreamVLN | 0/1 (0%) | 0/1 (0%) |

## BiD-VLN r1 asking (main set)

| group | asked | answer no | success, model only | success incl. scripted recovery |
|---|---|---|---|---|
| core | - | - | - | - |
| long_horizon | - | - | - | - |
| multistep | 0/1 (0%) | 0/1 (0%) | 1/1 (100%) | 1/1 (100%) |
| no_pointing | - | - | - | - |
| pair_clear | - | - | - | - |
| pair_unclear | 0/1 (0%) | 0/1 (0%) | 0/1 (0%) | 0/1 (0%) |
