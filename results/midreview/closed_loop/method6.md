# Method 6: Everything + the robot's YOLO-World ask rule

Written Fri 18 Dec 2026, 15:29. Scored: 178/180 main episodes, 40/40 SYN-v4. Success = STOP within 1 m, no fall, model only (an episode saved by the scripted turn after a "no" counts as a fail).

## Findings

1. **No gain over method 1.** Both succeed in 109 of the same 178 episodes: 11 only with method 6, 11 only with method 1. Per group the gaps are 0-3 episodes, within run-to-run noise. Even on the 155 episodes where method 6 never asked, the two runs differ in 14.
2. **Behind both r1 versions.** On the same 177 episodes: 108 vs 115 for r1 asking, and 109 vs 119 for r1 with "?" blocked. Most of it is in the two-object scenes: clear 20/30 vs 21 and 23, unclear 12/30 vs 15 and 17. The gaps to r1 asking in those groups (1 and 3) are within noise; a total gap of 7-10 is larger than that but not proof (one run per episode).
3. **The rule does not separate unclear from clear scenes in the main set:** it asked in 6/30 of each. In SYN-v4 it did better: 12/20 unclear, 6/20 clear.
4. **It often looks too early.** It looks once, before the first step forward. In the main unclear scenes both objects were in the camera's direction in only 12 of 30 checks, and in 18 of 30 YOLO-World saw nothing it could use. Some asks were about the wrong things: the house's own chairs, and in both "those shoes" scenes where it asked, the person's own two shoes counted as two pairs.
5. **Asking rarely changed the outcome.** In 31 of 41 asks the robot already faced the target. Against method 1 it rescued 2 episodes and lost 6 (2 of those 6 did reach the target, after the scripted turn). Of the 10 "no" answers, 4 ended in success after the scripted turn; in 4 others the robot was turned to the right object and still went to the wrong one.

## Caveats

- The Everything adapter never saw the line "The person says: "Yes, that one"." (or "The person confirmed the object you were facing.") in training, so its behaviour after an ask is untested territory.
- The simulated person is always right, and answers about the object nearest the robot's heading, even if that is far off (up to 55 deg) or is not what YOLO-World saw.
- As on the robot, the rule runs once per episode, before the first forward step, on 3 new pictures with a majority vote, and it uses the bearing from straight ahead, not the pointing arm. YOLO-World's result on every model call is only logged.
- Two differences from the robot: it does not turn to face its best candidate before asking (method 2's flow was kept), and it asks at most once.
- After an ask the held-back forward steps are dropped and the model is asked again with a new picture (as on the robot), but the model's own memory still contains those steps.
- The rule's prompts and thresholds are the real robot's and were not adjusted for simulator pictures.
- Two simulators shared one copy of the model on GPU 2. A test on recorded frames gave the same actions as one alone.
- 2 episodes froze twice and were skipped: SYN1-test-core-mp3d@0-T5D-far-00106 and SYN2-test-multistep-mp3d@0-T3D-far-00080.
- Order: the clear and unclear twins ran together, and the last four groups were mixed, to save simulator start-ups.
- Method 1 was never run on SYN-v4, so there is no direct comparison there.

## Result row

| method | core in view | core out of view | long horizon | multistep (whole instruction) | no pointing | two objects clear | two objects unclear | all | falls |
|---|---|---|---|---|---|---|---|---|---|
| 6. Everything + YOLO ask | 90% (27/30) | 48% (14/29) | 50% (10/20) | 50% (12/24) | 93% (14/15) | 67% (20/30) | 40% (12/30) | 61% (109/178) | 8% (14/178) |
| 6b. incl. scripted recovery | 90% (27/30) | 48% (14/29) | 50% (10/20) | 54% (13/24) | 93% (14/15) | 67% (20/30) | 43% (13/30) | 62% (111/178) | 8% (14/178) |

## Same episodes for every method (175 episodes all six finished)

| method | core in view | core out of view | long horizon | multistep (whole instruction) | no pointing | two objects clear | two objects unclear | all | falls |
|---|---|---|---|---|---|---|---|---|---|
| 1. Everything | 87% (26/30) | 41% (11/27) | 50% (10/20) | 61% (14/23) | 100% (15/15) | 60% (18/30) | 43% (13/30) | 61% (107/175) | 9% (16/175) |
| 2. r1 asking | 87% (26/30) | 52% (14/27) | 50% (10/20) | 57% (13/23) | 100% (15/15) | 70% (21/30) | 50% (15/30) | 65% (114/175) | 7% (13/175) |
| 5. r1 "?" blocked | 87% (26/30) | 52% (14/27) | 65% (13/20) | 52% (12/23) | 87% (13/15) | 77% (23/30) | 57% (17/30) | 67% (118/175) | 10% (17/175) |
| 6. Everything + YOLO ask | 90% (27/30) | 48% (13/27) | 50% (10/20) | 52% (12/23) | 93% (14/15) | 67% (20/30) | 40% (12/30) | 62% (108/175) | 8% (14/175) |
| 3. Ray + planner | 53% (16/30) | 48% (13/27) | 55% (11/20) | 13% (3/23) | 0% (0/15) | 43% (13/30) | 23% (7/30) | 36% (63/175) | 2% (4/175) |
| 4. Original StreamVLN | 30% (9/30) | 15% (4/27) | 35% (7/20) | 30% (7/23) | 60% (9/15) | 23% (7/30) | 17% (5/30) | 27% (48/175) | 12% (21/175) |

## Method 6 against each method, episode by episode

| compared with | set | same episodes | method 6 | the other | only 6 succeeds | only the other succeeds |
|---|---|---|---|---|---|---|
| 1. Everything | main | 178 | 61% (109/178) | 61% (109/178) | 11 | 11 |
| 2. r1 asking | main | 177 | 61% (108/177) | 65% (115/177) | 14 | 21 |
| 2. r1 asking | v4 | 40 | 72% (29/40) | 78% (31/40) | 2 | 4 |
| 5. r1 "?" blocked | main | 177 | 62% (109/177) | 67% (119/177) | 16 | 26 |
| 5. r1 "?" blocked | v4 | 40 | 72% (29/40) | 82% (33/40) | 1 | 5 |

## SYN-v4 confirm pairs (unseen house; method 1 was never run on this set)

| method | clear | unclear |
|---|---|---|
| 2. r1 asking | 90% (18/20) | 65% (13/20) |
| 5. r1 "?" blocked | 95% (19/20) | 70% (14/20) |
| 6. Everything + YOLO ask | 85% (17/20) | 60% (12/20) |
| 6. Everything + YOLO ask incl. scripted recovery | 90% (18/20) | 65% (13/20) |

## Asks

| set / group | asked | yes (faced the target) | no | success after the ask, model only | incl. scripted recovery |
|---|---|---|---|---|---|
| main / pair_unclear | 20% (6/30) | 5 | 1 | 3 | 4 |
| main / pair_clear | 20% (6/30) | 5 | 1 | 4 | 4 |
| main / core | 5% (3/59) | 3 | 0 | 3 | 3 |
| main / long_horizon | 20% (4/20) | 4 | 0 | 2 | 2 |
| main / multistep | 17% (4/24) | 2 | 2 | 1 | 2 |
| main / no_pointing | 0% (0/15) | 0 | 0 | 0 | 0 |
| v4 / v4_unclear | 60% (12/20) | 7 | 5 | 6 | 7 |
| v4 / v4_clear | 30% (6/20) | 5 | 1 | 4 | 5 |
| **all** | **41** of 218 | **31** | **10** | **23** | **27** |

- Against method 1, on the 23 main-set episodes where method 6 asked: rescued (6 succeeds, 1 failed) **2**; rescued only by the scripted turn 0; lost (6 fails, 1 succeeded) **6**.
- On the 155 episodes where it did not ask, the two should act alike. Still, only 6 succeeded in 9 and only 1 succeeded in 5: that is the simulator's run-to-run noise.

## Why the rule did or did not fire in the two-object scenes

Both in the camera's direction = the target and the look-alike are both within the camera's 69.5 deg field of view when the rule looks (walls and the person can still hide them).

| group | checked | both in the camera's direction | target in the camera's direction | asked | asked with both there | the rule's reasons |
|---|---|---|---|---|---|---|
| pair_unclear | 30 | 12 | 16 | 6 | 4 | {'nothing / not seen': 18, 'two or more': 6, 'one seen': 6} |
| pair_clear | 30 | 5 | 17 | 6 | 1 | {'nothing / not seen': 16, 'two or more': 6, 'one seen': 8} |
| v4_unclear | 20 | 18 | 19 | 12 | 12 | {'two or more': 12, 'nothing / not seen': 7, 'one seen': 1} |
| v4_clear | 20 | 11 | 19 | 6 | 3 | {'two or more': 6, 'one seen': 8, 'nothing / not seen': 6} |

YOLO-World time per picture on aberdeen GPU 2: median 52 ms, 95th percentile 199 ms (1465 model calls); at the check: median 46 ms (642 pictures).

Asks where the model's plan already held its STOP (walked out as on the robot, so the confirmation line was never sent): 1 of 41.

### Every ask

| set / group | episode | instruction | rule saw | faced | off by | answer | result |
|---|---|---|---|---|---|---|---|
| main / core | SYN1-test-core-mp3d@0-T2B-far-00021 | Go to that chair and stop | 2 x chair (3/3) | TARGET | 14 deg | yes | success (method 1: success) |
| main / core | SYN1-test-core-mp3d@0-T4A-far-00177 | Go there and stop | chair / basket (3/3) | TARGET | 6 deg | yes | success (method 1: success) |
| main / core | SYN1-test-core-mp3d@0-TXC-far-00022 | Go there and stop | chair / chair (2/3) | TARGET | 2 deg | yes | success (method 1: success) |
| main / long_horizon | SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | Go there and stop | chair / chair (3/3) | TARGET | 13 deg | yes | fail: stopped 2.8 m from the target (needs 1 m) (method 1: fail) |
| main / long_horizon | SYN1-test-long_horizon-mp3d@0-T1A-far-00022 | Go there and stop | trash bin / chair (3/3) | TARGET | 3 deg | yes | fail: stopped 2.0 m from the target (needs 1 m) (method 1: success) |
| main / long_horizon | SYN1-test-long_horizon-mp3d@0-T2A-far-00024 | Go there and stop | chair / coffee table / chair (3/3) | TARGET | 6 deg | yes | success (method 1: success) |
| main / long_horizon | SYN1-test-long_horizon-mp3d@0-TXA-far-00009 | Go there and stop | coffee table / chair (3/3) | TARGET | 5 deg | yes | success (method 1: success) |
| main / multistep | SYN2-test-multistep-mp3d@0-T0A-far-00006 | Go there, then turn left and go to the white vase and stop | chair / chair (3/3) | TARGET | 10 deg | yes | fail: the robot fell (method 1: success) |
| main / multistep | SYN2-test-multistep-mp3d@0-T2C-far-00008 | Go there, then turn around and go to the white vase and stop | coffee table / basket (3/3) | ph_wicker_basket_02 | 1 deg | no, turned to TARGET | fail: stopped 5.3 m from the target (needs 1 m) (method 1: fail) |
| main / multistep | SYN2-test-multistep-mp3d@0-T2C-far-00050 | Go there, then turn left and go to the black fan, then turn right and go to the yellow sign and stop | chair / chair (3/3) | ph_wooden_bucket | 11 deg | no, turned to TARGET | success after the scripted turn (method 1: success) |
| main / multistep | SYN2-test-multistep-mp3d@0-TXC-far-00046 | Go there, then turn right and go to the black stool, then turn right and go to the white vase and stop | potted plant / sofa (3/3) | TARGET | 8 deg | yes | success (method 1: success) |
| main / pair_clear | SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | Go there and stop | trash bin / trash bin (3/3) | nv_office_trashcan_01 | 4 deg | no, turned to TARGET | fail: stopped 3.8 m from the target (needs 1 m) (method 1: fail) |
| main / pair_clear | SYN2-train-ambiguity_pairs-00337@0-T3D-far-00038 | Go to those shoes and stop | 2 x pair of shoes (3/3) | TARGET | 40 deg | yes | success (method 1: success) |
| main / pair_clear | SYN2-train-ambiguity_pairs-00337@2-TXC-far-00052 | Go there and stop | stool / stool (3/3) | TARGET | 7 deg | yes | success (method 1: fail) |
| main / pair_clear | SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | Go there and stop | chair / chair (3/3) | TARGET | 10 deg | yes | fail: stopped 1.9 m from the target (needs 1 m) (method 1: success) |
| main / pair_clear | SYN2-train-ambiguity_pairs-00861@0-T1C-far-00242 | Go there and stop | sofa / coffee table (3/3) | TARGET | 12 deg | yes | success (method 1: success) |
| main / pair_clear | SYN2-train-ambiguity_pairs-00861@0-T4A-far-00252 | Go there and stop | stool / fan / chair (3/3) | TARGET | 9 deg | yes | success (method 1: success) |
| main / pair_unclear | SYN2-train-ambiguity_pairs-00337@0-T3D-far-00037 | Go to those shoes and stop | 2 x pair of shoes (3/3) | TARGET | 55 deg | yes | fail: stopped at the wrong object (ph_metal_trash_can), 7.3 m from the target (method 1: fail) |
| main / pair_unclear | SYN2-train-ambiguity_pairs-00337@2-TXC-far-00051 | Go there and stop | stool / stool (3/3) | TARGET | 21 deg | yes | success (method 1: fail) |
| main / pair_unclear | SYN2-train-ambiguity_pairs-00770@0-T2D-far-00191 | Go to that chair and stop | 2 x chair (3/3) | TARGET | 19 deg | yes | success (method 1: success) |
| main / pair_unclear | SYN2-train-ambiguity_pairs-00861@0-T4A-far-00251 | Go there and stop | chair / fan / stool (3/3) | nv_pedestal_fan_a01 | 0 deg | no, turned to TARGET | success after the scripted turn (method 1: success) |
| main / pair_unclear | SYN2-train-ambiguity_pairs-00861@0-T4D-far-00243 | Go to that fan and stop | 2 x fan (2/3) | TARGET | 19 deg | yes | fail: stopped at the wrong object (nv_pedestal_fan_a01), 0.7 m from the target (method 1: success) |
| main / pair_unclear | SYN2-train-ambiguity_pairs-00861@1-TXA-far-00293 | Go to that vase and stop | 2 x vase (3/3) | TARGET | 2 deg | yes | success (method 1: success) |
| v4 / v4_clear | SYN4-test-confirm_pairs-mp3d@0-T1A-far-00066 | Go there and stop | chair / chair (3/3) | TARGET | 12 deg | yes | success |
| v4 / v4_clear | SYN4-test-confirm_pairs-mp3d@0-T1C-far-00008 | Go there and stop | chair / chair (3/3) | nv_office_trashcan_01 | 16 deg | no, turned to TARGET | success after the scripted turn |
| v4 / v4_clear | SYN4-test-confirm_pairs-mp3d@0-T2C-far-00016 | Go there and stop | chair / chair / chair (3/3) | TARGET | 11 deg | yes | fail: stopped 4.2 m from the target (needs 1 m) |
| v4 / v4_clear | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00018 | Go there and stop | chair / chair (3/3) | TARGET | 11 deg | yes | success |
| v4 / v4_clear | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00062 | Go there and stop | chair / fan (3/3) | TARGET | 8 deg | yes | success |
| v4 / v4_clear | SYN4-test-confirm_pairs-mp3d@0-TXA-far-00026 | Go there and stop | sofa / potted plant (3/3) | TARGET | 0 deg | yes | success |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-T1A-far-00037 | Go there and stop | trash bin / trash bin (2/3) | nv_hospital_trashcan | 7 deg | no, turned to TARGET | fail: stopped at the wrong object (nv_hospital_trashcan), 0.5 m from the target |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-T1C-far-00007 | Go there and stop | trash bin / chair / trash bin (3/3) | nv_office_trashcan_01 | 1 deg | no, turned to TARGET | success after the scripted turn |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-T1C-far-00031 | Go there and stop | trash bin / trash bin (3/3) | nv_office_trashcan_01 | 0 deg | no, turned to TARGET | fail: stopped at the wrong object (nv_office_trashcan_01), 0.5 m from the target |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-T2C-far-00015 | Go there and stop | chair / chair / chair (3/3) | TARGET | 10 deg | yes | fail: stopped 4.1 m from the target (needs 1 m) |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00017 | Go there and stop | chair / chair (3/3) | nv_pedestal_fan_a02 | 3 deg | no, turned to TARGET | fail: stopped at the wrong object (nv_pedestal_fan_a02), 1.3 m from the target |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00061 | Go there and stop | chair / fan (3/3) | TARGET | 8 deg | yes | success |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-T4D-far-00035 | Go to that fan and stop | 2 x fan (3/3) | nv_pedestal_fan_a02 | 1 deg | no, turned to TARGET | fail: stopped at the wrong object (nv_pedestal_fan_a02), 0.9 m from the target |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-TXA-far-00025 | Go there and stop | sofa / potted plant (3/3) | TARGET | 1 deg | yes | success |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-TXB-far-00009 | Go to that stool and stop | 2 x stool (2/3) | TARGET | 13 deg | yes | success |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00023 | Go to that bucket and stop | 2 x bucket (3/3) | TARGET | 8 deg | yes | success |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00067 | Go to that bucket and stop | 2 x bucket (3/3) | TARGET | 5 deg | yes | success |
| v4 / v4_unclear | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00075 | Go to that stool and stop | 2 x stool (3/3) | TARGET | 0 deg | yes | success |

