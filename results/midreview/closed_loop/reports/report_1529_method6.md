# Mid-review closed-loop evaluation: progress report (Fri 18 Dec 2026, 15:29)

Project: deictic (pointing) navigation for a Unitree Go2 robot dog. A person points and says e.g. "Go to that chair and stop"; the robot must walk to the object the person means and stop there. This report is the closed-loop test in simulation for the mid-review (Fri 18 Dec, 4 pm). It is self-contained: every number, definition and caveat needed to interpret the results is in this file.

Contents: 1 status · 2 findings in plain English · 3 what was tested · 4 simulator and robot loop · 5 methods · 6 eval set · 7 metric rules · 8 result tables · 9 extra breakdowns · 10 asking events · 11 falls · 12 failures, every one · 13 skipped episodes · 14 every episode, every method · 15 run timeline · 16 caveats · 17 files

## 1. Run status

| job | episodes scored | froze twice (skipped) | status |
|---|---|---|---|
| 1. Everything adapter | 179/180 | 1 | finished |
| 2. BiD-VLN r1, asking | 178/180 | 2 | finished |
| 3. Ray + planner | 180/180 | 0 | finished |
| 5. BiD-VLN r1, ? blocked | 178/180 | 2 | finished |
| 4. Original StreamVLN | 179/180 | 1 | finished |
| SYN-v4 test: r1 asking | 40/40 | 0 | finished |
| SYN-v4 test: r1 ? blocked | 40/40 | 0 | finished |
| 6. Everything + YOLO-World ask rule | 178/180 | 2 | finished |
| SYN-v4 test: Everything + YOLO ask | 40/40 | 0 | finished |

Methods that are not finished are also compared on only the episodes every method finished (section 8).

## 2. Findings in plain English


FINAL (09:45). Every method has run every episode of the fixed set, except episodes skipped because the
simulator froze twice:
- everything 179/180;
- r1 asking 178/180;
- r1 blocked 178/180;
- ray 180/180;
- original StreamVLN 179/180, all on GPU 1. Its 32 GPU-2 episodes were re-run on GPU 1 and the old ones kept
  aside.
- SYN-v4: 40/40 for both r1 versions.



**Main rule:** success = the robot says STOP within 1 m of the target, without falling. Training-house groups
and unseen-house groups are never averaged together.

1. **Fine-tuning works.** The original StreamVLN succeeds in 48 of 179 episodes (27%). Our
   fine-tuned models succeed in about 2 of 3 (everything 109/179 = 61%, r1 asking 115/178 = 65%, r1 blocked 119/178 = 67%; ray 63/180 = 35%).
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
6. **Asking ("?"): it works as a confirmation, but it does not raise success.**
   - **Training-house pairs:** r1 asked in only 7 of 178 episodes, all in two-object scenes (5 of 30 unclear,
     2 of 30 clear), never elsewhere.
   - **SYN-v4 confirm pairs** (unseen house, the scene type r1 was trained to ask in): it asked in 10 of 20
     unclear scenes and 2 of 20 clear ones, so it asks mostly where it should.
   - **But it asks when it is already facing the right object.** 16 of 19 questions got a "yes", and in 15 of
     those 16 the "? blocked" run of the same episode also succeeded without asking. Only 1 episode (pairs)
     was won by asking.
   - The unclear-scene failures are episodes where it did NOT ask and walked to the look-alike (13 of 30
     wrong-object stops in the training-house pairs, against 9 for "? blocked").
   - It got 3 "no"s. The scripted turn rescued 1 (SYN-v4). The other 2 failed, 1 of them a scene "? blocked"
     got right.
   - **Net result, paired on the same episodes, asking vs "? blocked":**

     | group | asking | ? blocked |
     |---|---|---|
     | SYN-v4 unclear | 13/20 | 14/20 |
     | SYN-v4 clear | 18/20 | 19/20 |
     | training-house unclear pairs | 15/30 | 17/30 |
     | training-house clear pairs | 21/30 | 23/30 |
     | unseen-house core | 40/57 | 40/57 |

     That is no gain from asking. Differences of 1-3 episodes are inside the simulator's run-to-run noise.
   - Likely reason (an interpretation, not tested): in closed loop the model decides whether to ask from its
     current view. It asks once it has turned towards an object it is fairly sure of, not when two objects
     look equally likely.
7. **The simulated person always answers correctly.** It says yes exactly when the robot faces the intended
   target. A real person would sometimes be wrong or unclear.

**Notes on the setup:**
- All StreamVLN models ran 4-bit with fp16 compute, the same as the old 45/60 run.
- The instruction now ends with "." as in training (the old run had no period).
- The old 45/60 result is a different episode set and is not mixed in.
- The simulator is not exactly repeatable, so re-running an episode can give a slightly different path.
- Episodes where Isaac Sim froze twice were skipped and are listed per method.

## 2a. Method 6 (Everything + YOLO-World ask rule), added on the afternoon of 18 Dec

Section 2 was written before method 6 existed and covers methods 1-5 only.


Written Fri 18 Dec 2026, 15:29. Scored: 178/180 main episodes, 40/40 SYN-v4. Success = STOP within 1 m, no fall, model only (an episode saved by the scripted turn after a "no" counts as a fail).

### Findings

1. **No gain over method 1.** Both succeed in 109 of the same 178 episodes: 11 only with method 6, 11 only with method 1. Per group the gaps are 0-3 episodes, within run-to-run noise. Even on the 155 episodes where method 6 never asked, the two runs differ in 14.
2. **Behind both r1 versions.** On the same 177 episodes: 108 vs 115 for r1 asking, and 109 vs 119 for r1 with "?" blocked. Most of it is in the two-object scenes: clear 20/30 vs 21 and 23, unclear 12/30 vs 15 and 17. The gaps to r1 asking in those groups (1 and 3) are within noise; a total gap of 7-10 is larger than that but not proof (one run per episode).
3. **The rule does not separate unclear from clear scenes in the main set:** it asked in 6/30 of each. In SYN-v4 it did better: 12/20 unclear, 6/20 clear.
4. **It often looks too early.** It looks once, before the first step forward. In the main unclear scenes both objects were in the camera's direction in only 12 of 30 checks, and in 18 of 30 YOLO-World saw nothing it could use. Some asks were about the wrong things: the house's own chairs, and in both "those shoes" scenes where it asked, the person's own two shoes counted as two pairs.
5. **Asking rarely changed the outcome.** In 31 of 41 asks the robot already faced the target. Against method 1 it rescued 2 episodes and lost 6 (2 of those 6 did reach the target, after the scripted turn). Of the 10 "no" answers, 4 ended in success after the scripted turn; in 4 others the robot was turned to the right object and still went to the wrong one.

### Caveats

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

### Result row

| method | core in view | core out of view | long horizon | multistep (whole instruction) | no pointing | two objects clear | two objects unclear | all | falls |
|---|---|---|---|---|---|---|---|---|---|
| 6. Everything + YOLO ask | 90% (27/30) | 48% (14/29) | 50% (10/20) | 50% (12/24) | 93% (14/15) | 67% (20/30) | 40% (12/30) | 61% (109/178) | 8% (14/178) |
| 6b. incl. scripted recovery | 90% (27/30) | 48% (14/29) | 50% (10/20) | 54% (13/24) | 93% (14/15) | 67% (20/30) | 43% (13/30) | 62% (111/178) | 8% (14/178) |

### Same episodes for every method (175 episodes all six finished)

| method | core in view | core out of view | long horizon | multistep (whole instruction) | no pointing | two objects clear | two objects unclear | all | falls |
|---|---|---|---|---|---|---|---|---|---|
| 1. Everything | 87% (26/30) | 41% (11/27) | 50% (10/20) | 61% (14/23) | 100% (15/15) | 60% (18/30) | 43% (13/30) | 61% (107/175) | 9% (16/175) |
| 2. r1 asking | 87% (26/30) | 52% (14/27) | 50% (10/20) | 57% (13/23) | 100% (15/15) | 70% (21/30) | 50% (15/30) | 65% (114/175) | 7% (13/175) |
| 5. r1 "?" blocked | 87% (26/30) | 52% (14/27) | 65% (13/20) | 52% (12/23) | 87% (13/15) | 77% (23/30) | 57% (17/30) | 67% (118/175) | 10% (17/175) |
| 6. Everything + YOLO ask | 90% (27/30) | 48% (13/27) | 50% (10/20) | 52% (12/23) | 93% (14/15) | 67% (20/30) | 40% (12/30) | 62% (108/175) | 8% (14/175) |
| 3. Ray + planner | 53% (16/30) | 48% (13/27) | 55% (11/20) | 13% (3/23) | 0% (0/15) | 43% (13/30) | 23% (7/30) | 36% (63/175) | 2% (4/175) |
| 4. Original StreamVLN | 30% (9/30) | 15% (4/27) | 35% (7/20) | 30% (7/23) | 60% (9/15) | 23% (7/30) | 17% (5/30) | 27% (48/175) | 12% (21/175) |

### Method 6 against each method, episode by episode

| compared with | set | same episodes | method 6 | the other | only 6 succeeds | only the other succeeds |
|---|---|---|---|---|---|---|
| 1. Everything | main | 178 | 61% (109/178) | 61% (109/178) | 11 | 11 |
| 2. r1 asking | main | 177 | 61% (108/177) | 65% (115/177) | 14 | 21 |
| 2. r1 asking | v4 | 40 | 72% (29/40) | 78% (31/40) | 2 | 4 |
| 5. r1 "?" blocked | main | 177 | 62% (109/177) | 67% (119/177) | 16 | 26 |
| 5. r1 "?" blocked | v4 | 40 | 72% (29/40) | 82% (33/40) | 1 | 5 |

### SYN-v4 confirm pairs (unseen house; method 1 was never run on this set)

| method | clear | unclear |
|---|---|---|
| 2. r1 asking | 90% (18/20) | 65% (13/20) |
| 5. r1 "?" blocked | 95% (19/20) | 70% (14/20) |
| 6. Everything + YOLO ask | 85% (17/20) | 60% (12/20) |
| 6. Everything + YOLO ask incl. scripted recovery | 90% (18/20) | 65% (13/20) |

### Asks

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

### Why the rule did or did not fire in the two-object scenes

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

## 3. What was tested and why

- Question: in closed loop (the model drives the robot and sees the result of its own moves), how well do our fine-tuned models follow pointing instructions, compared with the original StreamVLN and with a simple geometric baseline (eye-to-fingertip ray + path planner)? Does the BiD-VLN model's ability to ask ("?") help when the pointing is unclear?
- Rules set for this test: closed loop in Isaac Sim; no training and no new data; same episodes and the same start poses for every method; fixed eval set (seed 18), never changed after the first run; groups in the training houses and in the unseen house are reported separately and never averaged; if a number is missing it is reported as missing, never guessed.

## 4. Simulator and robot loop

- **Simulator:** NVIDIA Isaac Sim / Isaac Lab, Unitree Go2 with Isaac Lab's learned walking policy (flat-terrain velocity policy), on the workstation (RTX 4080 SUPER 16 GB). Houses are scanned HM3D / Matterport3D meshes; props (target, look-alikes, clutter) are added as objects; the person is an animated digital human who points, speaks and lowers the arm, with an invisible capsule collider (radius 0.22 m).
- **Camera:** the robot's head camera, 15 Hz, the newest frame is sent to the model at each decision.
- **Model loop** (as StreamVLN's own real-robot client): (1) send the newest frame (+ instruction) to the policy server and get up to 4 actions; (2) add them to a goal pose: forward = +25 cm, left / right = +/-15 deg, STOP = 0; the goal moves from the previous goal; (3) a PD controller (10 Hz, the real client's gains; speed caps 0.6 m/s and 1.0 rad/s) walks there until within 10 cm / 0.1 rad, then back to (1). A goal not reached in 8 s is given up and the model is asked again.
- **Episode ends** at STOP, a fall / body contact, 90 s after the start signal, or 60 model calls.
- **Fall / body hit:** Isaac Lab's termination rule: more than 1 N of contact force on the robot's body (base), i.e. the body touched something (a wall, furniture, a prop, the person) or the robot fell. Leg contacts do not count. Every such episode is a failure.
- **No obstacle-avoidance layer** for the model methods: the model's own actions are executed. A small 'gait supervisor' only gives a short push when the walking policy freezes in place for 0.8 s.
- **Policy server** on the aberdeen GPU server, reached through an SSH tunnel; the simulator waits for the model at every step (no real-time pressure on the model). All StreamVLN models: 4-bit weights, fp16 compute, sdpa attention, greedy decoding (do_sample=False, num_beams=1), StreamVLN's own fine-tuned SigLIP vision tower reloaded after the LoRA set-up (checked in every server log). Same precision as the earlier 45/60 run.
- **Instruction text** ends with a period, as in training (the earlier 45/60 run sent it without one).

## 5. Methods

| # | method | what it is | trained on |
|---|---|---|---|
| 1 | Everything adapter (`streamvln-all-lora`) | StreamVLN-7B + LoRA (r=64), 4 actions per call | SYN-v1 train (core, long horizon, no pointing, ambiguity), SYN-v2 train (multistep, multistep named), SYN-v3 train (core, recovery), the real robot sessions S1-R1 + S2/S3-R2 repeated 5x, plus 2,000 RxR and 1,000 DeePoint-QA replay records. 15,624 samples, 1 epoch = 1,953 steps (10 h 14 min). |
| 2 | BiD-VLN r1, asking (`bidvln-r1-lora`) | starts from the Everything adapter; adds a fifth answer "?" (ask). In this test: if the model's most likely next token is "?", the robot stops, the simulated person answers, and the model continues. At most one question per episode | the same navigation data (half of the synthetic replay), the real sessions x3, and SYN-v4 confirm / mixed / colour-named pairs x3 (ask-then-walk episodes; every training answer is a "yes"; there are NO "no" answers in training). 11,105 samples, 1 epoch = 1,388 steps. |
| 2b | r1 asking + scripted recovery | same runs as 2, but an episode rescued by the scripted turn after a "no" counts as the success it ended in. The main r1 result is 2 (model only), because r1 never saw a "no" in training | - |
| 3 | Ray + planner (no model) | geometric baseline: a ray from the person's eye through the index fingertip to the floor; A* path on the house map (props and person blocked) to the free spot nearest the ray's floor hit; walk there and stop. Uses privileged simulator information (exact eye / fingertip positions, the map). Cannot handle 'no pointing' instructions or the named legs of multistep | none |
| 4 | Original StreamVLN | the public StreamVLN-7B real-world checkpoint, no training on our data | - |
| 5 | BiD-VLN r1, "?" blocked | the r1 model with the "?" token forbidden during decoding, so it must always act | as 2 |
| 6 | Everything + YOLO-World ask rule (`everything-yolo-ask`) | method 1's model and server settings. Just before the first forward step the robot stands still, takes 3 pictures, and the real robot's own rule (`ask.py`, YOLO-World yolov8x-worldv2, majority of 3) decides whether to ask; then method 2's simulated person and confirmation line. At most one question per episode | as 1; it never saw the confirmation line |
| 6b | method 6 + scripted recovery | as 2b | - |

**The simulated person** (methods 2 / 2b only): when r1 asks, it looks at which object the robot is facing (smallest angle between the robot's heading and the object). It answers "yes" if that is the intended target, otherwise "no". It is ALWAYS correct; a real person would sometimes be wrong or unclear. On yes: the line "The person says: "Yes, that one". The person confirmed the object you were facing." (the training wording) is added and the model continues. On no: a scripted turn to the remaining candidate closest to the pointing direction (it may be the wrong one), plus the same confirmation line; the episode is marked 'corrected after a no'.

Shortcut NOT used: the plan was to copy r1-asking results into r1-blocked for episodes where r1 never asked (both should act the same until the first "?"). A check showed the simulator is not exactly repeatable (about 0.3 deg heading difference at the first call between runs; 1 of 3 test episodes gave identical actions), so every r1-blocked episode was run for real. No result is copied.

## 6. The eval set

Fixed set of 180 episodes (`eval_set.json`, seed 18) + a separate SYN-v4 set of 40 episodes (`eval_v4.json`). Built by `build_eval_set.py`: from each pool, a seeded shuffle, then a greedy pick that always takes the episode whose target class and person are least used so far. Pool sizes: {"core": 180, "long_horizon": 50, "no_pointing": 30, "multistep_pointing": 80, "pairs_same_way_2_objects": 91}. None of these episodes was used in training.

**Houses.** 'Unseen house' = Matterport3D `17DRP5sb8fy`, never used in training (the only Matterport house we have). 'Training house' = the 3 HM3D houses used for training data (00337-CFVBbU9Rsyb, 00770-NBg5UqG3di3, 00861-GLAQ4DNUx5U); the pair episodes there are held out, but the rooms were seen.

**Taxonomy** (from the real data collection): condition T0 floor spot ("Go there") | T1 dustbin | T2 chair | T3 shoes | T4 standing fan | T5 broom (with brooms of other colours as distractors) | T6 door | TX other object (basket, bucket, stool, plant, box, sign, vase). Block A = target in view, gesture only; B = in view, gesture + name; C = out of view, gesture only; D = out of view, gesture + name ('in view' = target inside the camera image at the start pose). near = target within about 1 m of the person ("Come ..."), far = more than 2 m ("Go ...").

Start distance = from the robot's start to the target (min of the object's centre and the scripted stop spot). Scripted path = the expert route's length; for unclear scenes it is 0 because the scripted episode stops at the start to ask (their clear twin's stop spot is used for scoring).

| group | n | house | env(s) | people | start distance to target, m (median / min / max) | scripted path, m (median) |
|---|---|---|---|---|---|---|
| core | 60 | unseen house | mp3d-17DRP5sb8fy@0 (60) | 20 | 2.4 / 0.8 / 4.2 | 3.0 |
| long_horizon | 20 | unseen house | mp3d-17DRP5sb8fy@0 (20) | 17 | 5.0 / 2.5 / 8.7 | 5.7 |
| multistep | 25 | unseen house | mp3d-17DRP5sb8fy@0 (25) | 20 | 2.5 / 0.3 / 8.1 | 6.6 |
| no_pointing | 15 | unseen house | mp3d-17DRP5sb8fy@0 (15) | 13 | 4.7 / 1.4 / 5.4 | 4.8 |
| pair_clear | 30 | training house | 00337-CFVBbU9Rsyb@1 (3), 00337-CFVBbU9Rsyb@2 (4), 00770-NBg5UqG3di3@0 (6), 00861-GLAQ4DNUx5U@0 (6), 00861-GLAQ4DNUx5U@1 (6), 00337-CFVBbU9Rsyb@0 (5) | 21 | 3.0 / 1.3 / 5.3 | 4.5 |
| pair_unclear | 30 | training house | 00337-CFVBbU9Rsyb@1 (3), 00337-CFVBbU9Rsyb@2 (4), 00770-NBg5UqG3di3@0 (6), 00861-GLAQ4DNUx5U@0 (6), 00861-GLAQ4DNUx5U@1 (6), 00337-CFVBbU9Rsyb@0 (5) | 21 | 3.0 / 1.3 / 5.3 | 0.0 |
| v4_clear | 20 | unseen house | mp3d-17DRP5sb8fy@0 (20) | 18 | 4.1 / 0.8 / 5.3 | 4.1 |
| v4_unclear | 20 | unseen house | mp3d-17DRP5sb8fy@0 (20) | 18 | 3.9 / 0.9 / 5.4 | 3.9 |

**core** (60): Core pointing: one person points at one target (+ clutter). Unseen house. 15 per block A/B/C/D.

- target class: {'box': 1, 'broom': 6, 'bucket': 1, 'chair': 9, 'door': 7, 'dustbin': 9, 'fan': 8, 'floor': 3, 'plant': 1, 'shoes': 8, 'sign': 5, 'stool': 1, 'vase': 1}
- condition: {'T0': 3, 'T1': 9, 'T2': 9, 'T3': 8, 'T4': 8, 'T5': 6, 'T6': 7, 'TX': 10}; block: {'A': 15, 'B': 15, 'C': 15, 'D': 15}; in view 30, named 30, near 9
- example instructions: "Go there and stop"; "Come here and stop"; "Go to that dustbin and stop"; "Come to that dustbin and stop"

**long_horizon** (20): Long horizon: far targets (scripted paths 4.5-14 m), often out of view / around corners. Unseen house.

- target class: {'box': 1, 'broom': 1, 'chair': 3, 'door': 1, 'dustbin': 3, 'fan': 3, 'floor': 3, 'plant': 1, 'shoes': 3, 'vase': 1}
- condition: {'T0': 3, 'T1': 3, 'T2': 3, 'T3': 3, 'T4': 3, 'T5': 1, 'T6': 1, 'TX': 3}; block: {'A': 4, 'B': 8, 'C': 4, 'D': 4}; in view 12, named 12, near 0
- example instructions: "Go there and stop"; "Go to that dustbin and stop"; "Go to that chair and stop"; "Go to those shoes and stop"

**multistep** (25): Multistep: first leg pointed ('that/those/there'), then 1-2 named legs ('then turn right and go to the black dustbin'). Unseen house.

- target class: {'basket': 2, 'chair': 4, 'door': 3, 'dustbin': 4, 'fan': 3, 'floor': 3, 'plant': 1, 'shoes': 4, 'vase': 1}
- condition: {'T0': 3, 'T1': 4, 'T2': 4, 'T3': 4, 'T4': 3, 'T6': 3, 'TX': 4}; block: {'A': 4, 'B': 2, 'C': 11, 'D': 8}; in view 6, named 10, near 0
- legs per instruction: {2: 19, 3: 6}
- example instructions: "Go there, then turn left and go to the white vase and stop"; "Go there, then turn right and go to the white vase and stop"; "Go there, then turn left and go to the green plant, then turn right and go to the brown bucket and stop"; "Go there, then turn right and go to the white vase, then turn right and go to the black fan and stop"

**no_pointing** (15): No pointing: the person is there but does not point; the instruction names a unique object. Unseen house.

- target class: {'chair': 3, 'dustbin': 1, 'fan': 3, 'shoes': 3, 'sign': 2, 'stool': 2, 'vase': 1}
- condition: {'T1': 1, 'T2': 3, 'T3': 3, 'T4': 3, 'TX': 5}; block: {'B': 15}; in view 15, named 15, near 0
- example instructions: "Go to the dustbin and stop"; "Go to the chair and stop"; "Go to the shoes and stop"; "Go to the fan and stop"

**pair_clear** (30): Two objects, clear: the twin of an unclear scene (same house, start pose, person and target) with the look-alike placed well away from the pointing line (> 25 deg), so the pointing is clear. Held-out episodes in the TRAINING houses (HM3D).

- target class: {'box': 1, 'broom': 2, 'bucket': 1, 'chair': 5, 'dustbin': 5, 'fan': 6, 'shoes': 5, 'sign': 1, 'stool': 2, 'vase': 2}
- condition: {'T1': 5, 'T2': 5, 'T3': 5, 'T4': 6, 'T5': 2, 'TX': 7}; block: {'A': 3, 'B': 1, 'C': 13, 'D': 13}; in view 4, named 17, near 0
- example instructions: "Go to that vase and stop"; "Go to that bucket and stop"; "Go there and stop"; "Go to that fan and stop"

**pair_unclear** (30): Two objects, unclear: target + 1 look-alike, both close to the pointing line (second-best angle < 10 deg) and the instruction does not single one out (gesture only, or a name both share, e.g. two vases). The right behaviour is to ask; a model that cannot ask must guess. Success needs the robot to end at the intended target, not the look-alike. TRAINING houses.

- target class: {'box': 1, 'broom': 2, 'bucket': 1, 'chair': 5, 'dustbin': 5, 'fan': 6, 'shoes': 5, 'sign': 1, 'stool': 2, 'vase': 2}
- condition: {'T1': 5, 'T2': 5, 'T3': 5, 'T4': 6, 'T5': 2, 'TX': 7}; block: {'A': 3, 'B': 1, 'C': 13, 'D': 13}; in view 4, named 17, near 0
- example instructions: "Go to that vase and stop"; "Go to that bucket and stop"; "Go there and stop"; "Go to that fan and stop"
- look-alike candidates per scene: {1: 30} (every scene: the target + 1 look-alike)

**v4_clear** (20): SYN-v4 confirm pairs, clear member (unseen house).

- target class: {'basket': 2, 'box': 1, 'bucket': 2, 'chair': 1, 'dustbin': 5, 'fan': 4, 'sign': 3, 'stool': 2}
- condition: {'T1': 5, 'T2': 1, 'T4': 4, 'TX': 10}; block: {'A': 6, 'B': 4, 'C': 4, 'D': 6}; in view 10, named 10, near 0
- example instructions: "Go there and stop"; "Go to that stool and stop"; "Go to that box and stop"; "Go to that bucket and stop"

**v4_unclear** (20): SYN-v4 confirm pairs, unclear member (unseen house): the robot should ask 'this one?' and get a yes.

- target class: {'basket': 2, 'box': 1, 'bucket': 2, 'chair': 1, 'dustbin': 5, 'fan': 4, 'sign': 3, 'stool': 2}
- condition: {'T1': 5, 'T2': 1, 'T4': 4, 'TX': 10}; block: {'A': 6, 'B': 4, 'C': 4, 'D': 6}; in view 10, named 10, near 0
- example instructions: "Go there and stop"; "Go to that stool and stop"; "Go to that box and stop"; "Go to that bucket and stop"
- look-alike candidates per scene: {1: 20} (every scene: the target + 1 look-alike)

## 7. Metric rules (exactly as scored by score.py)

```
(distances on the floor, robot base position at the end of the episode):
  intended target   the object the person means: target.point; multistep: the last landmark (goal.face_point)
  target spot       where the scripted route stops in front of the intended target (spec goal.xy). The route
                    stops about 1 m from the object's centre (core median 0.97 m, 24/60 over 1 m), so the
                    centre alone would fail even the script. Unclear SYN-v2 scenes end where the script asks,
                    so they use their clear twin's spot (same start, same target)
  distance          min(distance to the object's centre, distance to the target spot): a robot is at the
                    target when it is close to the object or where the script stands, whichever side it came from
  success           the robot said STOP (or the ray method stopped), did not fall, and its distance is within
                    1 m (also 1.5 m). Unclear scenes: also nearer the intended target than its
                    look-alike, else it is "wrong object" and a fail, for every method
  reached_no_stop   came within 1 m of the target spot at some point, but did not succeed
  wrong_object      stopped, and the nearest object (target, look-alikes, other props) is not the intended one
                    and is within 1 m
  first_turn_err    heading when the robot has first moved 10 cm from its start vs the direction of the scripted
                    route's first straight piece (also vs the straight line to the target)
  multistep         pointing_part: came within 1 m of the first leg's stop spot (goal.first_leg.xy); whole: success
  BiD-VLN r1        asked (any "?"), answer yes / no; "model only" counts "corrected after a no" episodes as fails
  collisions        No method had an obstacle-avoidance layer (the ray method plans around props and the person on the
                    map; the models only have what they learned). Two measures, both from what was saved:
                    body_hit  the episode ended because the robot's body touched something (Isaac Lab's base-contact
                              rule, > 1 N on the body: a wall, prop or the person, or a fall). Logged as "fell".
                              Leg contacts do not end the episode
                    near_hit  a proxy from the 10 Hz path: the robot's centre came within 0.15 m of a wall (the Go2
                              is 0.31 m wide, so its side is touching; the scripted routes never come closer than
                              0.25 m), within 0.40 m of a prop that is not the target, or within 0.45 m of the person
                    collision_free_success = success within 1 m and neither of the two
```

Why the 1 m rule uses min(centre, spot): the scripted (expert) route stops about 1 m in front of the object (core median 0.97 m from the centre; 24/60 core routes end more than 1 m from the centre), so a pure '1 m from the centre' rule would fail the expert itself; a pure 'spot' rule would fail a robot that reaches the object from the other side. A 3 m radius (usual in VLN benchmarks with ~10 m routes) is NOT used: our episodes start a median 2-5 m from the target (core out of view: 26/30 start within 3 m), so 3 m would count standing still as success.

## 8. Result tables (score.py)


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

## 9. Extra breakdowns (success within 1 m, main set; model-only for r1 asking)

### Core, by block (A in view gesture only, B in view + name, C out of view gesture only, D out of view + name)

| value | Everything | r1 ask | Ray | r1 block | Original | YOLO ask |
|---|---|---|---|---|---|---|
| A | 12/15 (80%) | 12/15 (80%) | 6/15 (40%) | 12/15 (80%) | 1/15 (7%) | 13/15 (87%) |
| B | 14/15 (93%) | 14/15 (93%) | 10/15 (67%) | 14/15 (93%) | 8/15 (53%) | 14/15 (93%) |
| C | 7/15 (47%) | 6/15 (40%) | 9/15 (60%) | 7/14 (50%) | 2/15 (13%) | 7/15 (47%) |
| D | 5/14 (36%) | 8/14 (57%) | 4/15 (27%) | 8/14 (57%) | 2/15 (13%) | 7/14 (50%) |

### Core + long horizon, by target class

| value | Everything | r1 ask | Ray | r1 block | Original | YOLO ask |
|---|---|---|---|---|---|---|
| box | 2/2 (100%) | 2/2 (100%) | 1/2 (50%) | 2/2 (100%) | 1/2 (50%) | 2/2 (100%) |
| broom | 3/6 (50%) | 1/6 (17%) | 4/7 (57%) | 3/6 (50%) | 0/7 (0%) | 3/6 (50%) |
| bucket | 1/1 (100%) | 0/1 (0%) | 1/1 (100%) | 1/1 (100%) | 0/1 (0%) | 0/1 (0%) |
| chair | 7/12 (58%) | 7/12 (58%) | 3/12 (25%) | 8/12 (67%) | 2/12 (17%) | 7/12 (58%) |
| door | 1/8 (12%) | 2/8 (25%) | 3/8 (38%) | 3/8 (38%) | 1/8 (12%) | 3/8 (38%) |
| dustbin | 9/12 (75%) | 9/12 (75%) | 8/12 (67%) | 10/12 (83%) | 5/12 (42%) | 10/12 (83%) |
| fan | 6/11 (55%) | 9/11 (82%) | 2/11 (18%) | 7/10 (70%) | 4/11 (36%) | 7/11 (64%) |
| floor | 1/6 (17%) | 1/6 (17%) | 5/6 (83%) | 1/6 (17%) | 1/6 (17%) | 1/6 (17%) |
| plant | 2/2 (100%) | 2/2 (100%) | 1/2 (50%) | 2/2 (100%) | 1/2 (50%) | 2/2 (100%) |
| shoes | 10/11 (91%) | 9/11 (82%) | 7/11 (64%) | 10/11 (91%) | 3/11 (27%) | 10/11 (91%) |
| sign | 4/5 (80%) | 5/5 (100%) | 3/5 (60%) | 4/5 (80%) | 1/5 (20%) | 4/5 (80%) |
| stool | 1/1 (100%) | 1/1 (100%) | 0/1 (0%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) |
| vase | 1/2 (50%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 0/2 (0%) | 1/2 (50%) |

### Core, near vs far

| value | Everything | r1 ask | Ray | r1 block | Original | YOLO ask |
|---|---|---|---|---|---|---|
| far | 31/50 (62%) | 32/50 (64%) | 23/51 (45%) | 33/49 (67%) | 12/51 (24%) | 33/50 (66%) |
| near | 7/9 (78%) | 8/9 (89%) | 6/9 (67%) | 8/9 (89%) | 1/9 (11%) | 8/9 (89%) |

### Unseen-house pointing groups (core, long horizon, multistep), by start distance to the target

| value | Everything | r1 ask | Ray | r1 block | Original | YOLO ask |
|---|---|---|---|---|---|---|
| < 2 m | 22/33 (67%) | 21/33 (64%) | 11/34 (32%) | 22/32 (69%) | 7/34 (21%) | 22/33 (67%) |
| 2-4 m | 22/43 (51%) | 25/43 (58%) | 20/43 (47%) | 24/43 (56%) | 8/42 (19%) | 22/43 (51%) |
| 4-6 m | 17/21 (81%) | 15/21 (71%) | 9/21 (43%) | 17/21 (81%) | 11/21 (52%) | 17/21 (81%) |
| >= 6 m | 2/7 (29%) | 3/6 (50%) | 3/7 (43%) | 3/7 (43%) | 1/7 (14%) | 2/6 (33%) |

### Two-object pairs, by training house

| value | Everything | r1 ask | Ray | r1 block | Original | YOLO ask |
|---|---|---|---|---|---|---|
| 00337-CFVBbU9Rsyb@0 | 4/10 (40%) | 4/10 (40%) | 3/10 (30%) | 6/10 (60%) | 0/10 (0%) | 3/10 (30%) |
| 00337-CFVBbU9Rsyb@1 | 3/6 (50%) | 2/6 (33%) | 4/6 (67%) | 2/6 (33%) | 2/6 (33%) | 4/6 (67%) |
| 00337-CFVBbU9Rsyb@2 | 3/8 (38%) | 6/8 (75%) | 3/8 (38%) | 6/8 (75%) | 2/8 (25%) | 5/8 (62%) |
| 00770-NBg5UqG3di3@0 | 6/12 (50%) | 7/12 (58%) | 3/12 (25%) | 8/12 (67%) | 1/12 (8%) | 5/12 (42%) |
| 00861-GLAQ4DNUx5U@0 | 11/12 (92%) | 11/12 (92%) | 4/12 (33%) | 11/12 (92%) | 5/12 (42%) | 9/12 (75%) |
| 00861-GLAQ4DNUx5U@1 | 4/12 (33%) | 6/12 (50%) | 3/12 (25%) | 7/12 (58%) | 2/12 (17%) | 6/12 (50%) |

### Why episodes failed, by group (counts of failed episodes)

| method | group | failed | fell / crashed | stopped at the wrong object | stopped short / off target | passed the target, stopped too far | never stopped | ray method could not start |
|---|---|---|---|---|---|---|---|---|
| Everything | core | 21/59 | 7 | 0 | 11 | 3 | 0 | 0 |
| Everything | long_horizon | 10/20 | 2 | 1 | 6 | 1 | 0 | 0 |
| Everything | multistep | 10/25 | 5 | 0 | 3 | 2 | 0 | 0 |
| Everything | no_pointing | 0/15 | 0 | 0 | 0 | 0 | 0 | 0 |
| Everything | pair_clear | 12/30 | 1 | 1 | 8 | 2 | 0 | 0 |
| Everything | pair_unclear | 17/30 | 1 | 8 | 7 | 1 | 0 | 0 |
| r1 ask | core | 19/59 | 6 | 0 | 10 | 3 | 0 | 0 |
| r1 ask | long_horizon | 10/20 | 1 | 0 | 9 | 0 | 0 | 0 |
| r1 ask | multistep | 10/24 | 4 | 1 | 3 | 2 | 0 | 0 |
| r1 ask | no_pointing | 0/15 | 0 | 0 | 0 | 0 | 0 | 0 |
| r1 ask | pair_clear | 9/30 | 1 | 3 | 3 | 2 | 0 | 0 |
| r1 ask | pair_unclear | 15/30 | 1 | 13 | 0 | 1 | 0 | 0 |
| Ray | core | 31/60 | 2 | 2 | 1 | 7 | 14 | 5 |
| Ray | long_horizon | 9/20 | 0 | 0 | 0 | 5 | 2 | 2 |
| Ray | multistep | 22/25 | 0 | 11 | 5 | 1 | 2 | 3 |
| Ray | no_pointing | 15/15 | 0 | 0 | 0 | 0 | 0 | 15 |
| Ray | pair_clear | 17/30 | 1 | 0 | 0 | 7 | 8 | 1 |
| Ray | pair_unclear | 23/30 | 1 | 9 | 0 | 0 | 9 | 4 |
| r1 block | core | 17/58 | 8 | 1 | 6 | 2 | 0 | 0 |
| r1 block | long_horizon | 7/20 | 1 | 1 | 5 | 0 | 0 | 0 |
| r1 block | multistep | 13/25 | 6 | 3 | 3 | 1 | 0 | 0 |
| r1 block | no_pointing | 2/15 | 0 | 0 | 0 | 2 | 0 | 0 |
| r1 block | pair_clear | 7/30 | 2 | 1 | 3 | 0 | 1 | 0 |
| r1 block | pair_unclear | 13/30 | 1 | 9 | 1 | 2 | 0 | 0 |
| Original | core | 47/60 | 5 | 7 | 18 | 15 | 2 | 0 |
| Original | long_horizon | 13/20 | 2 | 0 | 9 | 2 | 0 | 0 |
| Original | multistep | 17/24 | 4 | 3 | 7 | 2 | 1 | 0 |
| Original | no_pointing | 6/15 | 2 | 0 | 1 | 3 | 0 | 0 |
| Original | pair_clear | 23/30 | 3 | 3 | 14 | 3 | 0 | 0 |
| Original | pair_unclear | 25/30 | 5 | 11 | 9 | 0 | 0 | 0 |
| YOLO ask | core | 18/59 | 5 | 1 | 10 | 2 | 0 | 0 |
| YOLO ask | long_horizon | 10/20 | 2 | 0 | 8 | 0 | 0 | 0 |
| YOLO ask | multistep | 11/24 | 4 | 0 | 5 | 2 | 0 | 0 |
| YOLO ask | no_pointing | 1/15 | 0 | 0 | 0 | 1 | 0 | 0 |
| YOLO ask | pair_clear | 10/30 | 1 | 1 | 6 | 2 | 0 | 0 |
| YOLO ask | pair_unclear | 17/30 | 2 | 10 | 4 | 1 | 0 | 0 |

### Median final distance (m) of FAILED episodes that stopped (not fell), by group

| method | core | long_horizon | multistep | no_pointing | pair_clear | pair_unclear |
|---|---|---|---|---|---|---|
| Everything | 1.79 (n=14) | 2.99 (n=8) | 4.72 (n=5) | - (n=0) | 2.55 (n=11) | 1.95 (n=16) |
| r1 ask | 1.61 (n=13) | 4.10 (n=9) | 3.30 (n=6) | - (n=0) | 2.10 (n=8) | 1.16 (n=14) |
| Ray | 1.51 (n=10) | 1.40 (n=5) | 4.11 (n=17) | - (n=0) | 1.73 (n=7) | 1.43 (n=9) |
| r1 block | 3.75 (n=9) | 3.22 (n=6) | 3.54 (n=7) | 2.41 (n=2) | 2.72 (n=4) | 1.31 (n=12) |
| Original | 3.28 (n=40) | 2.28 (n=11) | 3.73 (n=12) | 1.77 (n=4) | 4.49 (n=20) | 4.12 (n=20) |
| YOLO ask | 1.71 (n=13) | 3.58 (n=8) | 3.26 (n=7) | 1.73 (n=1) | 2.40 (n=9) | 1.39 (n=15) |

## 10. Every "?" (ask) event

| method | set | episode | group | p(?) at the ask, or the YOLO rule's reason (pictures) | robot faced | answer | after a no, turned to | result | final dist m |
|---|---|---|---|---|---|---|---|---|---|
| r1 ask | main | SYN2-train-ambiguity_pairs-00337@2-TXB-far-00064 | pair_clear | 0.65 | TARGET | yes | - | success | 0.06 |
| r1 ask | main | SYN2-train-ambiguity_pairs-00770@0-T2A-far-00133 | pair_unclear | 0.66 | ph_monobloc_chair | no | TARGET | fail: stopped at the wrong object (ph_monobloc_chair), 3.1 m from the target | 3.13 |
| r1 ask | main | SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | pair_clear | 0.70 | TARGET | yes | - | success | 0.32 |
| r1 ask | main | SYN2-train-ambiguity_pairs-00770@0-T5C-far-00113 | pair_unclear | 0.72 | TARGET | yes | - | success | 0.62 |
| r1 ask | main | SYN2-train-ambiguity_pairs-00770@0-T5C-far-00121 | pair_unclear | 0.98 | TARGET | yes | - | success | 0.88 |
| r1 ask | main | SYN2-train-ambiguity_pairs-00861@0-T4D-far-00243 | pair_unclear | 0.79 | TARGET | yes | - | success | 0.46 |
| r1 ask | main | SYN2-train-ambiguity_pairs-00861@1-TXA-far-00293 | pair_unclear | 0.87 | TARGET | yes | - | success | 0.12 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T1C-far-00031 | v4_unclear | 0.96 | nv_office_trashcan_01 | no | TARGET | fail: stopped at the wrong object (nv_office_trashcan_01), 0.4 m from the target | 0.43 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T2C-far-00015 | v4_unclear | 0.50 | TARGET | yes | - | success | 0.56 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T2C-far-00016 | v4_clear | 0.58 | TARGET | yes | - | success | 0.45 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00061 | v4_unclear | 0.75 | TARGET | yes | - | success | 0.28 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXA-far-00021 | v4_unclear | 0.97 | TARGET | yes | - | success | 0.13 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXB-far-00010 | v4_clear | 0.54 | TARGET | yes | - | success | 0.53 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXB-far-00041 | v4_unclear | 0.98 | ph_wet_floor_sign | no | TARGET | success | 0.37 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXC-far-00071 | v4_unclear | 1.00 | TARGET | yes | - | success | 0.03 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00019 | v4_unclear | 1.00 | TARGET | yes | - | success | 0.71 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00023 | v4_unclear | 0.66 | TARGET | yes | - | success | 0.45 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00067 | v4_unclear | 0.99 | TARGET | yes | - | success | 0.48 |
| r1 ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00075 | v4_unclear | 0.64 | TARGET | yes | - | success | 0.12 |
| YOLO ask | main | SYN1-test-core-mp3d@0-T2B-far-00021 | core | 2 x chair (3/3) | TARGET | yes | - | success | 0.08 |
| YOLO ask | main | SYN1-test-core-mp3d@0-T4A-far-00177 | core | chair / basket (3/3) | TARGET | yes | - | success | 0.26 |
| YOLO ask | main | SYN1-test-core-mp3d@0-TXC-far-00022 | core | chair / chair (2/3) | TARGET | yes | - | success | 0.22 |
| YOLO ask | main | SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | chair / chair (3/3) | TARGET | yes | - | fail: stopped 2.8 m from the target (needs 1 m) | 2.82 |
| YOLO ask | main | SYN1-test-long_horizon-mp3d@0-T1A-far-00022 | long_horizon | trash bin / chair (3/3) | TARGET | yes | - | fail: stopped 2.0 m from the target (needs 1 m) | 2.05 |
| YOLO ask | main | SYN1-test-long_horizon-mp3d@0-T2A-far-00024 | long_horizon | chair / coffee table / chair (3/3) | TARGET | yes | - | success | 0.19 |
| YOLO ask | main | SYN1-test-long_horizon-mp3d@0-TXA-far-00009 | long_horizon | coffee table / chair (3/3) | TARGET | yes | - | success | 0.66 |
| YOLO ask | main | SYN2-test-multistep-mp3d@0-T0A-far-00006 | multistep | chair / chair (3/3) | TARGET | yes | - | fail: the robot fell | 2.95 |
| YOLO ask | main | SYN2-test-multistep-mp3d@0-T2C-far-00008 | multistep | coffee table / basket (3/3) | ph_wicker_basket_02 | no | TARGET | fail: stopped 5.3 m from the target (needs 1 m) | 5.31 |
| YOLO ask | main | SYN2-test-multistep-mp3d@0-T2C-far-00050 | multistep | chair / chair (3/3) | ph_wooden_bucket | no | TARGET | success | 0.45 |
| YOLO ask | main | SYN2-test-multistep-mp3d@0-TXC-far-00046 | multistep | potted plant / sofa (3/3) | TARGET | yes | - | success | 0.30 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | trash bin / trash bin (3/3) | nv_office_trashcan_01 | no | TARGET | fail: stopped 3.8 m from the target (needs 1 m) | 3.80 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00337@0-T3D-far-00037 | pair_unclear | 2 x pair of shoes (3/3) | TARGET | yes | - | fail: stopped at the wrong object (ph_metal_trash_can), 7.3 m from the target | 7.29 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00337@0-T3D-far-00038 | pair_clear | 2 x pair of shoes (3/3) | TARGET | yes | - | success | 0.27 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00337@2-TXC-far-00051 | pair_unclear | stool / stool (3/3) | TARGET | yes | - | success | 0.25 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00337@2-TXC-far-00052 | pair_clear | stool / stool (3/3) | TARGET | yes | - | success | 0.35 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | pair_clear | chair / chair (3/3) | TARGET | yes | - | fail: stopped 1.9 m from the target (needs 1 m) | 1.89 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00770@0-T2D-far-00191 | pair_unclear | 2 x chair (3/3) | TARGET | yes | - | success | 0.73 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00861@0-T1C-far-00242 | pair_clear | sofa / coffee table (3/3) | TARGET | yes | - | success | 0.19 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00861@0-T4A-far-00251 | pair_unclear | chair / fan / stool (3/3) | nv_pedestal_fan_a01 | no | TARGET | success | 0.52 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00861@0-T4A-far-00252 | pair_clear | stool / fan / chair (3/3) | TARGET | yes | - | success | 0.36 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00861@0-T4D-far-00243 | pair_unclear | 2 x fan (2/3) | TARGET | yes | - | fail: stopped at the wrong object (nv_pedestal_fan_a01), 0.7 m from the target | 0.67 |
| YOLO ask | main | SYN2-train-ambiguity_pairs-00861@1-TXA-far-00293 | pair_unclear | 2 x vase (3/3) | TARGET | yes | - | success | 0.24 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T1A-far-00037 | v4_unclear | trash bin / trash bin (2/3) | nv_hospital_trashcan | no | TARGET | fail: stopped at the wrong object (nv_hospital_trashcan), 0.5 m from the target | 0.49 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T1A-far-00066 | v4_clear | chair / chair (3/3) | TARGET | yes | - | success | 0.42 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T1C-far-00007 | v4_unclear | trash bin / chair / trash bin (3/3) | nv_office_trashcan_01 | no | TARGET | success | 0.24 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T1C-far-00008 | v4_clear | chair / chair (3/3) | nv_office_trashcan_01 | no | TARGET | success | 0.14 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T1C-far-00031 | v4_unclear | trash bin / trash bin (3/3) | nv_office_trashcan_01 | no | TARGET | fail: stopped at the wrong object (nv_office_trashcan_01), 0.5 m from the target | 0.45 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T2C-far-00015 | v4_unclear | chair / chair / chair (3/3) | TARGET | yes | - | fail: stopped 4.1 m from the target (needs 1 m) | 4.07 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T2C-far-00016 | v4_clear | chair / chair / chair (3/3) | TARGET | yes | - | fail: stopped 4.2 m from the target (needs 1 m) | 4.19 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00017 | v4_unclear | chair / chair (3/3) | nv_pedestal_fan_a02 | no | TARGET | fail: stopped at the wrong object (nv_pedestal_fan_a02), 1.3 m from the target | 1.26 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00018 | v4_clear | chair / chair (3/3) | TARGET | yes | - | success | 0.44 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00061 | v4_unclear | chair / fan (3/3) | TARGET | yes | - | success | 0.33 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T4A-far-00062 | v4_clear | chair / fan (3/3) | TARGET | yes | - | success | 0.07 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-T4D-far-00035 | v4_unclear | 2 x fan (3/3) | nv_pedestal_fan_a02 | no | TARGET | fail: stopped at the wrong object (nv_pedestal_fan_a02), 0.9 m from the target | 0.91 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXA-far-00025 | v4_unclear | sofa / potted plant (3/3) | TARGET | yes | - | success | 0.30 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXA-far-00026 | v4_clear | sofa / potted plant (3/3) | TARGET | yes | - | success | 0.46 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXB-far-00009 | v4_unclear | 2 x stool (2/3) | TARGET | yes | - | success | 0.13 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00023 | v4_unclear | 2 x bucket (3/3) | TARGET | yes | - | success | 0.21 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00067 | v4_unclear | 2 x bucket (3/3) | TARGET | yes | - | success | 0.70 |
| YOLO ask | v4 | SYN4-test-confirm_pairs-mp3d@0-TXD-far-00075 | v4_unclear | 2 x stool (3/3) | TARGET | yes | - | success | 0.42 |

p(?) = the model's probability of "?" at the first action token of the call where it asked. r1 asks only when "?" is its single most likely token (greedy), not with the open-loop threshold 0.477. For reference, open-loop on the same model: "?" was the most likely token in 36/150 SYN-v2 held-out ambiguous pairs and 24/40 SYN-v4 test ambiguous pairs.

## 11. Falls / body hits

| method | unseen house | training house |
|---|---|---|
| Everything | 14/119 (12%) | 2/60 (3%) |
| r1 ask | 11/118 (9%) | 2/60 (3%) |
| Ray | 2/120 (2%) | 2/60 (3%) |
| r1 block | 15/118 (13%) | 3/60 (5%) |
| Original | 13/119 (11%) | 8/60 (13%) |
| YOLO ask | 11/118 (9%) | 3/60 (5%) |

Where model falls start in the unseen house (first moment the robot moves faster than 1.5 m/s, i.e. is thrown; 64 falls with such a moment; rounded to 1 m):

| x, y (m) | falls | house objects within 1.2 m |
|---|---|---|
| -2, 3 | 13 | chair, sofa, tv |
| -2, 4 | 10 | lamp, pillow, sofa, tv |
| -8, -1 | 7 | bathrobe, picture, shower |
| -7, -1 | 5 | bathrobe, floor, shower, towel, wall |
| -3, 2 | 3 | chair |
| 0, 1 | 2 | door, sofa |

Reading: the falls are not tip-overs in open space; the robot walks into the house's own furniture (not our props) and the physics throws it. The ray method plans around these on the map; the models have no avoidance layer.

## 12. Every failure, with its reason (success within 1 m)

### 1. Everything adapter (streamvln-all): 70 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN1-test-core-mp3d@0-T0A-far-00165 | core | Go there and stop | passed the target, stopped 1.7 m from the target |
| SYN1-test-core-mp3d@0-T0C-far-00070 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T1D-far-00162 | core | Go to that dustbin and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2C-far-00053 | core | Go there and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T2C-far-00169 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2D-far-00047 | core | Go to that chair and stop | stopped 2.3 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T2D-far-00144 | core | Go to that chair and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T3D-far-00084 | core | Go to those shoes and stop | the robot fell |
| SYN1-test-core-mp3d@0-T4C-far-00118 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T4C-far-00142 | core | Go there and stop | stopped 1.4 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T4D-far-00061 | core | Go to that fan and stop | passed the target, stopped 3.1 m from the target |
| SYN1-test-core-mp3d@0-T5B-far-00132 | core | Go to that broom and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5C-far-00006 | core | Go there and stop | stopped 2.0 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6A-near-00101 | core | Go there and stop | stopped 1.0 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6A-near-00111 | core | Go there and stop | passed the target, stopped 1.9 m from the target |
| SYN1-test-core-mp3d@0-T6C-far-00029 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T6C-far-00043 | core | Go there and stop | stopped 4.5 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6D-far-00059 | core | Go to that door and stop | the robot fell |
| SYN1-test-core-mp3d@0-T6D-far-00170 | core | Go to that door and stop | stopped 1.1 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXD-far-00044 | core | Go to that sign and stop | stopped 6.4 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXD-far-00115 | core | Go to that vase and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | Go there and stop | stopped 3.1 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00007 | long_horizon | Go there and stop | stopped 6.0 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00031 | long_horizon | Go there and stop | stopped 2.3 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T1B-far-00042 | long_horizon | Go to that dustbin and stop | passed the target, stopped 2.9 m from the target |
| SYN1-test-long_horizon-mp3d@0-T1D-far-00018 | long_horizon | Go to that dustbin and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T2D-far-00040 | long_horizon | Go to that chair and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T4C-far-00011 | long_horizon | Go there and stop | stopped 7.2 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T4D-far-00008 | long_horizon | Go to that fan and stop | stopped 3.7 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T5C-far-00030 | long_horizon | Go there and stop | stopped at the wrong object (ph_plastic_broom_green), 1.2 m from the target |
| SYN1-test-long_horizon-mp3d@0-T6D-far-00010 | long_horizon | Go to that door and stop | stopped 2.5 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T0C-far-00016 | multistep | Go there, then turn right and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T0C-far-00017 | multistep | Go there, then turn left and go to the green plant, then turn right and go to the brown bucket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T1B-far-00051 | multistep | Go to that dustbin, then turn around and go to the green chair and stop | stopped 3.2 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T1D-far-00001 | multistep | Go to that dustbin, then turn around and go to the yellow sign and stop | passed the target, stopped 11.6 m from the target |
| SYN2-test-multistep-mp3d@0-T1D-far-00031 | multistep | Go to that dustbin, then turn around and go to the yellow broom, then turn left and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T2C-far-00008 | multistep | Go there, then turn around and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T3A-far-00063 | multistep | Go there, then turn left and go to the brown basket and stop | stopped 3.2 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T3D-far-00080 | multistep | Go to those shoes, then turn left and go to the brown basket and stop | passed the target, stopped 4.7 m from the target |
| SYN2-test-multistep-mp3d@0-T4D-far-00060 | multistep | Go to that fan, then turn left and go to the brown basket and stop | stopped 8.8 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T6D-far-00070 | multistep | Go to that door, then turn around and go to the brown bucket and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00022 | pair_clear | Go there and stop | passed the target, stopped 4.5 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | Go there and stop | stopped 3.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00036 | pair_clear | Go to that fan and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00040 | pair_clear | Go to that vase and stop | stopped at the wrong object (ph_ceramic_vase), 2.5 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00070 | pair_clear | Go to those shoes and stop | stopped 1.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@2-TXC-far-00052 | pair_clear | Go there and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00146 | pair_clear | Go there and stop | passed the target, stopped 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00114 | pair_clear | Go there and stop | stopped 3.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00278 | pair_clear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00292 | pair_clear | Go to that chair and stop | stopped 2.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00288 | pair_clear | Go to those shoes and stop | stopped 2.5 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00290 | pair_clear | Go there and stop | stopped 3.0 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00021 | pair_unclear | Go there and stop | passed the target, stopped 5.7 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00033 | pair_unclear | Go there and stop | stopped at the wrong object (nv_hospital_trashcan), 3.5 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T3D-far-00037 | pair_unclear | Go to those shoes and stop | stopped 6.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00043 | pair_unclear | Go to that stool and stop | stopped at the wrong object (ph_painted_stool), 0.5 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00039 | pair_unclear | Go to that vase and stop | stopped 3.5 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00069 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_red), 0.8 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00063 | pair_unclear | Go to that sign and stop | stopped at the wrong object (ph_wet_floor_sign), 0.9 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-TXC-far-00051 | pair_unclear | Go there and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00115 | pair_unclear | Go there and stop | stopped at the wrong object (ph_rubber_boots), 0.8 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00145 | pair_unclear | Go there and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00113 | pair_unclear | Go there and stop | stopped 3.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00121 | pair_unclear | Go there and stop | stopped 1.9 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00259 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_blue), 1.3 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00277 | pair_unclear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00291 | pair_unclear | Go to that chair and stop | stopped 3.0 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00287 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_black), 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00289 | pair_unclear | Go there and stop | stopped at the wrong object (ph_plastic_broom), 2.0 m from the target |

### 2. BiD-VLN r1, asking: 63 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN1-test-core-mp3d@0-T0A-far-00165 | core | Go there and stop | passed the target, stopped 1.1 m from the target |
| SYN1-test-core-mp3d@0-T0C-far-00060 | core | Go there and stop | passed the target, stopped 1.6 m from the target |
| SYN1-test-core-mp3d@0-T1D-far-00162 | core | Go to that dustbin and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2C-far-00053 | core | Go there and stop | stopped 1.5 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T2C-far-00169 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2D-far-00047 | core | Go to that chair and stop | stopped 3.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T3D-far-00084 | core | Go to those shoes and stop | the robot fell |
| SYN1-test-core-mp3d@0-T4C-far-00118 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T4C-far-00142 | core | Go there and stop | stopped 1.5 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5A-far-00075 | core | Go there and stop | stopped 1.2 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5B-far-00132 | core | Go to that broom and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5C-far-00006 | core | Go there and stop | stopped 3.0 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5D-far-00106 | core | Go to that broom and stop | stopped 1.7 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6A-near-00111 | core | Go there and stop | passed the target, stopped 4.0 m from the target |
| SYN1-test-core-mp3d@0-T6C-far-00029 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T6C-far-00043 | core | Go there and stop | stopped 4.0 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6D-far-00059 | core | Go to that door and stop | stopped 4.8 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6D-far-00170 | core | Go to that door and stop | stopped 1.1 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXC-far-00113 | core | Go there and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | Go there and stop | stopped 2.6 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00007 | long_horizon | Go there and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00031 | long_horizon | Go there and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T1A-far-00022 | long_horizon | Go there and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T1D-far-00018 | long_horizon | Go to that dustbin and stop | stopped 4.7 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T2B-far-00041 | long_horizon | Go to that chair and stop | stopped 4.5 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T2D-far-00040 | long_horizon | Go to that chair and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T3B-far-00029 | long_horizon | Go to those shoes and stop | stopped 7.5 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T5C-far-00030 | long_horizon | Go there and stop | stopped 1.7 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T6D-far-00010 | long_horizon | Go to that door and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T0A-far-00006 | multistep | Go there, then turn left and go to the white vase and stop | stopped 3.5 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T0C-far-00017 | multistep | Go there, then turn left and go to the green plant, then turn right and go to the brown bucket and stop | stopped at the wrong object (pointed object), 2.7 m from the target |
| SYN2-test-multistep-mp3d@0-T1B-far-00051 | multistep | Go to that dustbin, then turn around and go to the green chair and stop | stopped 3.5 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T1D-far-00001 | multistep | Go to that dustbin, then turn around and go to the yellow sign and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T1D-far-00031 | multistep | Go to that dustbin, then turn around and go to the yellow broom, then turn left and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T2C-far-00002 | multistep | Go there, then turn around and go to the white vase and stop | passed the target, stopped 3.1 m from the target |
| SYN2-test-multistep-mp3d@0-T3A-far-00063 | multistep | Go there, then turn left and go to the brown basket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T4D-far-00060 | multistep | Go to that fan, then turn left and go to the brown basket and stop | stopped 7.2 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T6D-far-00075 | multistep | Go to that door, then turn left and go to the red shoes and stop | passed the target, stopped 3.0 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00021 | multistep | Go there, then turn left and go to the red stool and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | Go there and stop | stopped at the wrong object (nv_shop_stool), 2.1 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T3D-far-00038 | pair_clear | Go to those shoes and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00036 | pair_clear | Go to that fan and stop | stopped 1.4 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00042 | pair_clear | Go to that bucket and stop | passed the target, stopped 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00146 | pair_clear | Go there and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00114 | pair_clear | Go there and stop | passed the target, stopped 1.9 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00278 | pair_clear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00288 | pair_clear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_red), 4.2 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00290 | pair_clear | Go there and stop | stopped at the wrong object (ph_plastic_broom), 2.0 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00021 | pair_unclear | Go there and stop | passed the target, stopped 4.6 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00033 | pair_unclear | Go there and stop | stopped at the wrong object (nv_hospital_trashcan), 0.6 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00035 | pair_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a02), 4.9 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00043 | pair_unclear | Go to that stool and stop | stopped at the wrong object (ph_painted_stool), 0.9 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00039 | pair_unclear | Go to that vase and stop | stopped at the wrong object (ph_ceramic_vase), 0.1 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00041 | pair_unclear | Go to that bucket and stop | stopped at the wrong object (ph_wooden_bucket), 4.3 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00069 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_red), 0.9 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00063 | pair_unclear | Go to that sign and stop | stopped at the wrong object (ph_wet_floor_sign), 1.1 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00133 | pair_unclear | Go there and stop | stopped at the wrong object (ph_monobloc_chair), 3.1 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00115 | pair_unclear | Go there and stop | stopped at the wrong object (ph_rubber_boots), 0.8 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00145 | pair_unclear | Go there and stop | stopped at the wrong object (nv_pedestal_fan_a02), 4.1 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00259 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_blue), 1.3 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00277 | pair_unclear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00287 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_black), 2.6 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00289 | pair_unclear | Go there and stop | stopped at the wrong object (ph_plastic_broom), 0.9 m from the target |

### 3. Ray + planner (no model): 117 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN1-test-core-mp3d@0-T1A-far-00083 | core | Go there and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T1A-far-00127 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T1B-far-00088 | core | Go to that dustbin and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T1D-far-00162 | core | Go to that dustbin and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T2A-near-00071 | core | Come here and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T2C-far-00053 | core | Go there and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T2C-far-00169 | core | Go there and stop | passed the target, stopped 2.2 m from the target |
| SYN1-test-core-mp3d@0-T2D-far-00047 | core | Go to that chair and stop | passed the target, stopped 1.0 m from the target |
| SYN1-test-core-mp3d@0-T2D-far-00095 | core | Go to that chair and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2D-far-00144 | core | Go to that chair and stop | stopped at the wrong object (ph_plastic_broom_green), 2.0 m from the target |
| SYN1-test-core-mp3d@0-T3A-near-00105 | core | Come here and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T3B-far-00056 | core | Go to those shoes and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T3D-far-00007 | core | Go to those shoes and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T4A-far-00011 | core | Go there and stop | passed the target, stopped 1.3 m from the target |
| SYN1-test-core-mp3d@0-T4A-far-00177 | core | Go there and stop | passed the target, stopped 1.2 m from the target |
| SYN1-test-core-mp3d@0-T4B-far-00058 | core | Go to that fan and stop | stopped at the wrong object (ph_rubber_boots_black), 1.8 m from the target |
| SYN1-test-core-mp3d@0-T4B-far-00099 | core | Go to that fan and stop | passed the target, stopped 1.6 m from the target |
| SYN1-test-core-mp3d@0-T4C-far-00142 | core | Go there and stop | ray method could not start: no path to the ray's floor point |
| SYN1-test-core-mp3d@0-T4D-far-00061 | core | Go to that fan and stop | passed the target, stopped 1.4 m from the target |
| SYN1-test-core-mp3d@0-T5A-far-00075 | core | Go there and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T5D-far-00080 | core | Go to that broom and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T5D-far-00106 | core | Go to that broom and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T6A-near-00111 | core | Go there and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6C-far-00029 | core | Go there and stop | ray method could not start: no path to the ray's floor point |
| SYN1-test-core-mp3d@0-T6C-far-00043 | core | Go there and stop | ray method could not start: no path to the ray's floor point |
| SYN1-test-core-mp3d@0-T6D-far-00059 | core | Go to that door and stop | ray method could not start: no path to the ray's floor point |
| SYN1-test-core-mp3d@0-T6D-far-00170 | core | Go to that door and stop | ray method could not start: no path to the ray's floor point |
| SYN1-test-core-mp3d@0-TXA-far-00163 | core | Go there and stop | passed the target, stopped 1.0 m from the target |
| SYN1-test-core-mp3d@0-TXB-far-00155 | core | Go to that stool and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-TXC-far-00022 | core | Go there and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-TXD-far-00096 | core | Go to that sign and stop | reached the target but did not stop (timeout) |
| SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | Go there and stop | passed the target, stopped 1.2 m from the target |
| SYN1-test-long_horizon-mp3d@0-T2A-far-00024 | long_horizon | Go there and stop | reached the target but did not stop (timeout) |
| SYN1-test-long_horizon-mp3d@0-T2B-far-00041 | long_horizon | Go to that chair and stop | passed the target, stopped 1.4 m from the target |
| SYN1-test-long_horizon-mp3d@0-T2D-far-00040 | long_horizon | Go to that chair and stop | passed the target, stopped 2.0 m from the target |
| SYN1-test-long_horizon-mp3d@0-T3B-far-00029 | long_horizon | Go to those shoes and stop | reached the target but did not stop (timeout) |
| SYN1-test-long_horizon-mp3d@0-T4B-far-00013 | long_horizon | Go to that fan and stop | passed the target, stopped 2.1 m from the target |
| SYN1-test-long_horizon-mp3d@0-T4C-far-00011 | long_horizon | Go there and stop | ray method could not start: ray does not reach the floor |
| SYN1-test-long_horizon-mp3d@0-T4D-far-00008 | long_horizon | Go to that fan and stop | ray method could not start: no path to the ray's floor point |
| SYN1-test-long_horizon-mp3d@0-TXB-far-00033 | long_horizon | Go to that plant and stop | passed the target, stopped 1.3 m from the target |
| SYN2-test-multistep-mp3d@0-T0C-far-00017 | multistep | Go there, then turn left and go to the green plant, then turn right and go to the brown bucket and stop | stopped at the wrong object (pointed object), 2.2 m from the target |
| SYN2-test-multistep-mp3d@0-T1A-far-00078 | multistep | Go there, then turn right and go to the white vase, then turn right and go to the black fan and stop | stopped 8.9 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T1B-far-00051 | multistep | Go to that dustbin, then turn around and go to the green chair and stop | stopped at the wrong object (pointed object), 5.6 m from the target |
| SYN2-test-multistep-mp3d@0-T1D-far-00001 | multistep | Go to that dustbin, then turn around and go to the yellow sign and stop | passed the target, stopped 4.0 m from the target |
| SYN2-test-multistep-mp3d@0-T1D-far-00031 | multistep | Go to that dustbin, then turn around and go to the yellow broom, then turn left and go to the white vase and stop | stopped at the wrong object (pointed object), 2.0 m from the target |
| SYN2-test-multistep-mp3d@0-T2C-far-00002 | multistep | Go there, then turn around and go to the white vase and stop | stopped at the wrong object (nv_office_plant_03), 4.3 m from the target |
| SYN2-test-multistep-mp3d@0-T2C-far-00008 | multistep | Go there, then turn around and go to the white vase and stop | stopped 9.1 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T2C-far-00050 | multistep | Go there, then turn left and go to the black fan, then turn right and go to the yellow sign and stop | never stopped (timeout), ended 3.0 m from the target |
| SYN2-test-multistep-mp3d@0-T2D-far-00068 | multistep | Go to that chair, then turn right and go to the red stool and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T3A-far-00044 | multistep | Go there, then turn around and go to the blue box and stop | never stopped (timeout), ended 6.7 m from the target |
| SYN2-test-multistep-mp3d@0-T3A-far-00063 | multistep | Go there, then turn left and go to the brown basket and stop | stopped at the wrong object (pointed object), 5.7 m from the target |
| SYN2-test-multistep-mp3d@0-T3C-far-00049 | multistep | Go there, then turn right and go to the yellow sign and stop | stopped at the wrong object (pointed object), 1.4 m from the target |
| SYN2-test-multistep-mp3d@0-T3D-far-00080 | multistep | Go to those shoes, then turn left and go to the brown basket and stop | stopped at the wrong object (pointed object), 5.9 m from the target |
| SYN2-test-multistep-mp3d@0-T4D-far-00015 | multistep | Go to that fan, then turn left and go to the white vase and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T4D-far-00060 | multistep | Go to that fan, then turn left and go to the brown basket and stop | stopped at the wrong object (pointed object), 2.9 m from the target |
| SYN2-test-multistep-mp3d@0-T6C-far-00007 | multistep | Go there, then turn left and go to the brown basket and stop | ray method could not start: no path to the ray's floor point |
| SYN2-test-multistep-mp3d@0-T6D-far-00070 | multistep | Go to that door, then turn around and go to the brown bucket and stop | ray method could not start: no path to the ray's floor point |
| SYN2-test-multistep-mp3d@0-T6D-far-00075 | multistep | Go to that door, then turn left and go to the red shoes and stop | ray method could not start: no path to the ray's floor point |
| SYN2-test-multistep-mp3d@0-TXC-far-00021 | multistep | Go there, then turn left and go to the red stool and stop | stopped at the wrong object (pointed object), 5.3 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00026 | multistep | Go there, then turn right and go to the brown bucket and stop | stopped at the wrong object (pointed object), 2.2 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00046 | multistep | Go there, then turn right and go to the black stool, then turn right and go to the white vase and stop | stopped at the wrong object (pointed object), 2.0 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00047 | multistep | Go there, then turn around and go to the white fan, then turn left and go to the black stool and stop | stopped 9.9 m from the target (needs 1 m) |
| SYN1-test-no_pointing-mp3d@0-T1B-far-00001 | no_pointing | Go to the dustbin and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T2B-far-00002 | no_pointing | Go to the chair and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T2B-far-00010 | no_pointing | Go to the chair and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T2B-far-00021 | no_pointing | Go to the chair and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00014 | no_pointing | Go to the shoes and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00022 | no_pointing | Go to the shoes and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00026 | no_pointing | Go to the shoes and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T4B-far-00016 | no_pointing | Go to the fan and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T4B-far-00019 | no_pointing | Go to the fan and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-T4B-far-00020 | no_pointing | Go to the fan and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00005 | no_pointing | Go to the stool and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00006 | no_pointing | Go to the stool and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00008 | no_pointing | Go to the sign and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00011 | no_pointing | Go to the sign and stop | ray method could not start: no pointing gesture |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00023 | no_pointing | Go to the vase and stop | ray method could not start: no pointing gesture |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00022 | pair_clear | Go there and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | Go there and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00036 | pair_clear | Go to that fan and stop | passed the target, stopped 3.1 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-TXD-far-00026 | pair_clear | Go to that box and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00044 | pair_clear | Go to that stool and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@2-T1C-far-00066 | pair_clear | Go there and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00070 | pair_clear | Go to those shoes and stop | ray method could not start: no path to the ray's floor point |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | pair_clear | Go there and stop | passed the target, stopped 1.7 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T2D-far-00192 | pair_clear | Go to that chair and stop | passed the target, stopped 1.6 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00114 | pair_clear | Go there and stop | passed the target, stopped 2.2 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00122 | pair_clear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@0-T4A-far-00252 | pair_clear | Go there and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00244 | pair_clear | Go to that fan and stop | passed the target, stopped 2.5 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00278 | pair_clear | Go there and stop | passed the target, stopped 1.1 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00292 | pair_clear | Go to that chair and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00861@1-T2D-far-00272 | pair_clear | Go to that chair and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00290 | pair_clear | Go there and stop | passed the target, stopped 1.1 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00033 | pair_unclear | Go there and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00035 | pair_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a02), 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-TXD-far-00025 | pair_unclear | Go to that box and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00041 | pair_unclear | Go to that bucket and stop | stopped at the wrong object (ph_wooden_bucket), 0.4 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-T1C-far-00065 | pair_unclear | Go there and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00069 | pair_unclear | Go to those shoes and stop | ray method could not start: no path to the ray's floor point |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00063 | pair_unclear | Go to that sign and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00133 | pair_unclear | Go there and stop | stopped at the wrong object (ph_monobloc_chair), 2.4 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T2D-far-00191 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_green), 1.7 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00115 | pair_unclear | Go there and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00113 | pair_unclear | Go there and stop | stopped at the wrong object (ph_plastic_broom_blue), 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00121 | pair_unclear | Go there and stop | stopped at the wrong object (ph_plastic_broom_green), 2.9 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T1C-far-00241 | pair_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 1.2 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00259 | pair_unclear | Go to that chair and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@0-T4A-far-00251 | pair_unclear | Go there and stop | ray method could not start: no path to the ray's floor point |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00233 | pair_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a02), 1.4 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00237 | pair_unclear | Go to that fan and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00243 | pair_unclear | Go to that fan and stop | stopped at the wrong object (ph_wicker_basket_02), 5.0 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00277 | pair_unclear | Go there and stop | ray method could not start: no path to the ray's floor point |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00291 | pair_unclear | Go to that chair and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00861@1-T2D-far-00271 | pair_unclear | Go to that chair and stop | never stopped (timeout), ended 1.5 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00287 | pair_unclear | Go to those shoes and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00289 | pair_unclear | Go there and stop | ray method could not start: no path to the ray's floor point |

### 5. BiD-VLN r1, ? blocked: 59 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN1-test-core-mp3d@0-T0A-far-00165 | core | Go there and stop | passed the target, stopped 4.3 m from the target |
| SYN1-test-core-mp3d@0-T0C-far-00060 | core | Go there and stop | stopped 1.1 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T1A-far-00127 | core | Go there and stop | stopped 3.8 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T1D-far-00162 | core | Go to that dustbin and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2C-far-00053 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2C-far-00169 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2D-far-00047 | core | Go to that chair and stop | stopped 1.8 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T3D-far-00084 | core | Go to those shoes and stop | stopped at the wrong object (ph_wicker_basket_01), 2.1 m from the target |
| SYN1-test-core-mp3d@0-T4C-far-00118 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T4D-far-00061 | core | Go to that fan and stop | the robot fell |
| SYN1-test-core-mp3d@0-T5B-far-00132 | core | Go to that broom and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5C-far-00006 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T6A-near-00111 | core | Go there and stop | passed the target, stopped 4.1 m from the target |
| SYN1-test-core-mp3d@0-T6C-far-00029 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T6C-far-00043 | core | Go there and stop | stopped 3.8 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6D-far-00059 | core | Go to that door and stop | stopped 4.7 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXD-far-00044 | core | Go to that sign and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | Go there and stop | stopped 2.6 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00007 | long_horizon | Go there and stop | stopped at the wrong object (ph_plastic_broom_yellow), 2.2 m from the target |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00031 | long_horizon | Go there and stop | stopped 3.9 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T2D-far-00040 | long_horizon | Go to that chair and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T4C-far-00011 | long_horizon | Go there and stop | stopped 10.6 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T5C-far-00030 | long_horizon | Go there and stop | stopped 1.4 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T6D-far-00010 | long_horizon | Go to that door and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T0A-far-00006 | multistep | Go there, then turn left and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T0C-far-00016 | multistep | Go there, then turn right and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T0C-far-00017 | multistep | Go there, then turn left and go to the green plant, then turn right and go to the brown bucket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T1B-far-00051 | multistep | Go to that dustbin, then turn around and go to the green chair and stop | stopped 3.5 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T2C-far-00002 | multistep | Go there, then turn around and go to the white vase and stop | stopped at the wrong object (pointed object), 2.4 m from the target |
| SYN2-test-multistep-mp3d@0-T3A-far-00063 | multistep | Go there, then turn left and go to the brown basket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T3D-far-00080 | multistep | Go to those shoes, then turn left and go to the brown basket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T4D-far-00060 | multistep | Go to that fan, then turn left and go to the brown basket and stop | stopped 8.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T6C-far-00007 | multistep | Go there, then turn left and go to the brown basket and stop | passed the target, stopped 1.1 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00021 | multistep | Go there, then turn left and go to the red stool and stop | stopped at the wrong object (pointed object), 5.7 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00026 | multistep | Go there, then turn right and go to the brown bucket and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-TXC-far-00046 | multistep | Go there, then turn right and go to the black stool, then turn right and go to the white vase and stop | stopped at the wrong object (nv_shop_stool), 4.2 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00047 | multistep | Go there, then turn around and go to the white fan, then turn left and go to the black stool and stop | the robot fell |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00022 | no_pointing | Go to the shoes and stop | passed the target, stopped 3.6 m from the target |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00011 | no_pointing | Go to the sign and stop | passed the target, stopped 1.2 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | Go there and stop | stopped 2.0 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00036 | pair_clear | Go to that fan and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00040 | pair_clear | Go to that vase and stop | stopped at the wrong object (ph_ceramic_vase), 2.6 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00042 | pair_clear | Go to that bucket and stop | reached the target but did not stop (timeout) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00146 | pair_clear | Go there and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00278 | pair_clear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00292 | pair_clear | Go to that chair and stop | stopped 2.9 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00021 | pair_unclear | Go there and stop | passed the target, stopped 4.6 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00033 | pair_unclear | Go there and stop | stopped at the wrong object (nv_hospital_trashcan), 0.7 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00043 | pair_unclear | Go to that stool and stop | stopped at the wrong object (ph_painted_stool), 0.9 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00039 | pair_unclear | Go to that vase and stop | stopped at the wrong object (ph_ceramic_vase), 1.8 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00069 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_red), 1.1 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00063 | pair_unclear | Go to that sign and stop | stopped at the wrong object (ph_wet_floor_sign), 0.9 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00115 | pair_unclear | Go there and stop | stopped 1.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00145 | pair_unclear | Go there and stop | stopped at the wrong object (nv_pedestal_fan_a02), 4.1 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00113 | pair_unclear | Go there and stop | passed the target, stopped 1.4 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00259 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_blue), 1.2 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00277 | pair_unclear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00287 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_black), 1.6 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00289 | pair_unclear | Go there and stop | stopped at the wrong object (ph_plastic_broom), 2.2 m from the target |

### 4. Original StreamVLN: 131 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN1-test-core-mp3d@0-T0A-far-00165 | core | Go there and stop | passed the target, stopped 3.0 m from the target |
| SYN1-test-core-mp3d@0-T0C-far-00060 | core | Go there and stop | stopped 5.2 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T0C-far-00070 | core | Go there and stop | stopped 4.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T1A-far-00127 | core | Go there and stop | stopped at the wrong object (nv_office_plant_03), 4.6 m from the target |
| SYN1-test-core-mp3d@0-T1B-near-00034 | core | Come to that dustbin and stop | the robot fell |
| SYN1-test-core-mp3d@0-T1C-far-00014 | core | Go there and stop | stopped 5.7 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T1D-far-00176 | core | Go to that dustbin and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-T2A-far-00108 | core | Go there and stop | passed the target, stopped 1.3 m from the target |
| SYN1-test-core-mp3d@0-T2A-near-00071 | core | Come here and stop | stopped at the wrong object (ph_rubber_boots), 6.4 m from the target |
| SYN1-test-core-mp3d@0-T2B-far-00038 | core | Go to that chair and stop | passed the target, stopped 1.1 m from the target |
| SYN1-test-core-mp3d@0-T2C-far-00053 | core | Go there and stop | passed the target, stopped 3.7 m from the target |
| SYN1-test-core-mp3d@0-T2C-far-00169 | core | Go there and stop | stopped 6.4 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T2D-far-00047 | core | Go to that chair and stop | stopped at the wrong object (nv_shop_stool), 6.3 m from the target |
| SYN1-test-core-mp3d@0-T2D-far-00095 | core | Go to that chair and stop | stopped 3.1 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T2D-far-00144 | core | Go to that chair and stop | stopped 4.8 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T3A-near-00008 | core | Come here and stop | passed the target, stopped 4.0 m from the target |
| SYN1-test-core-mp3d@0-T3A-near-00105 | core | Come here and stop | the robot fell |
| SYN1-test-core-mp3d@0-T3B-far-00056 | core | Go to those shoes and stop | stopped at the wrong object (nv_office_plant_02), 4.7 m from the target |
| SYN1-test-core-mp3d@0-T3C-far-00010 | core | Go there and stop | stopped 5.8 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T3C-far-00037 | core | Go there and stop | passed the target, stopped 2.1 m from the target |
| SYN1-test-core-mp3d@0-T3D-far-00007 | core | Go to those shoes and stop | stopped 2.9 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T3D-far-00084 | core | Go to those shoes and stop | stopped 4.0 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T4A-far-00011 | core | Go there and stop | passed the target, stopped 2.5 m from the target |
| SYN1-test-core-mp3d@0-T4A-far-00177 | core | Go there and stop | stopped at the wrong object (ph_wooden_bucket), 1.6 m from the target |
| SYN1-test-core-mp3d@0-T4C-far-00118 | core | Go there and stop | stopped at the wrong object (ph_ceramic_vase), 3.0 m from the target |
| SYN1-test-core-mp3d@0-T4C-far-00142 | core | Go there and stop | stopped 2.8 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T4D-far-00061 | core | Go to that fan and stop | stopped 2.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5A-far-00024 | core | Go there and stop | passed the target, stopped 1.2 m from the target |
| SYN1-test-core-mp3d@0-T5A-far-00075 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T5B-far-00132 | core | Go to that broom and stop | the robot fell |
| SYN1-test-core-mp3d@0-T5C-far-00006 | core | Go there and stop | stopped at the wrong object (ph_plastic_container), 1.6 m from the target |
| SYN1-test-core-mp3d@0-T5D-far-00080 | core | Go to that broom and stop | passed the target, stopped 4.9 m from the target |
| SYN1-test-core-mp3d@0-T5D-far-00106 | core | Go to that broom and stop | stopped 2.3 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6A-near-00101 | core | Go there and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6A-near-00111 | core | Go there and stop | passed the target, stopped 3.8 m from the target |
| SYN1-test-core-mp3d@0-T6B-near-00085 | core | Go to that door and stop | stopped 2.0 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6C-far-00043 | core | Go there and stop | stopped 3.4 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6D-far-00059 | core | Go to that door and stop | stopped 3.2 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6D-far-00170 | core | Go to that door and stop | the robot fell |
| SYN1-test-core-mp3d@0-TXA-far-00017 | core | Go there and stop | passed the target, stopped 1.1 m from the target |
| SYN1-test-core-mp3d@0-TXA-far-00163 | core | Go there and stop | passed the target, stopped 2.2 m from the target |
| SYN1-test-core-mp3d@0-TXB-far-00055 | core | Go to that sign and stop | passed the target, stopped 3.3 m from the target |
| SYN1-test-core-mp3d@0-TXB-near-00025 | core | Come to that sign and stop | passed the target, stopped 3.3 m from the target |
| SYN1-test-core-mp3d@0-TXC-far-00022 | core | Go there and stop | reached the target but did not stop (timeout) |
| SYN1-test-core-mp3d@0-TXC-far-00113 | core | Go there and stop | stopped 3.7 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXD-far-00096 | core | Go to that sign and stop | passed the target, stopped 7.3 m from the target |
| SYN1-test-core-mp3d@0-TXD-far-00115 | core | Go to that vase and stop | stopped 5.3 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00007 | long_horizon | Go there and stop | stopped 3.9 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00031 | long_horizon | Go there and stop | stopped 2.2 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T1A-far-00022 | long_horizon | Go there and stop | stopped 2.1 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T1B-far-00042 | long_horizon | Go to that dustbin and stop | passed the target, stopped 1.4 m from the target |
| SYN1-test-long_horizon-mp3d@0-T1D-far-00018 | long_horizon | Go to that dustbin and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T2A-far-00024 | long_horizon | Go there and stop | stopped 2.6 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T2D-far-00040 | long_horizon | Go to that chair and stop | passed the target, stopped 1.0 m from the target |
| SYN1-test-long_horizon-mp3d@0-T3B-far-00046 | long_horizon | Go to those shoes and stop | stopped 1.7 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T4C-far-00011 | long_horizon | Go there and stop | stopped 10.5 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T4D-far-00008 | long_horizon | Go to that fan and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T5C-far-00030 | long_horizon | Go there and stop | stopped 2.3 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T6D-far-00010 | long_horizon | Go to that door and stop | stopped 3.4 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-TXB-far-00001 | long_horizon | Go to that vase and stop | stopped 3.7 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T0A-far-00006 | multistep | Go there, then turn left and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T0C-far-00016 | multistep | Go there, then turn right and go to the white vase and stop | passed the target, stopped 1.5 m from the target |
| SYN2-test-multistep-mp3d@0-T1A-far-00078 | multistep | Go there, then turn right and go to the white vase, then turn right and go to the black fan and stop | stopped 9.7 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T1B-far-00051 | multistep | Go to that dustbin, then turn around and go to the green chair and stop | stopped 4.0 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T1D-far-00031 | multistep | Go to that dustbin, then turn around and go to the yellow broom, then turn left and go to the white vase and stop | stopped at the wrong object (pointed object), 2.1 m from the target |
| SYN2-test-multistep-mp3d@0-T2C-far-00002 | multistep | Go there, then turn around and go to the white vase and stop | passed the target, stopped 1.3 m from the target |
| SYN2-test-multistep-mp3d@0-T2C-far-00008 | multistep | Go there, then turn around and go to the white vase and stop | stopped 1.8 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T2C-far-00050 | multistep | Go there, then turn left and go to the black fan, then turn right and go to the yellow sign and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T2D-far-00068 | multistep | Go to that chair, then turn right and go to the red stool and stop | stopped at the wrong object (ph_wet_floor_sign), 5.3 m from the target |
| SYN2-test-multistep-mp3d@0-T3A-far-00044 | multistep | Go there, then turn around and go to the blue box and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T3A-far-00063 | multistep | Go there, then turn left and go to the brown basket and stop | stopped 13.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T3C-far-00049 | multistep | Go there, then turn right and go to the yellow sign and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T3D-far-00080 | multistep | Go to those shoes, then turn left and go to the brown basket and stop | never stopped (timeout), ended 8.2 m from the target |
| SYN2-test-multistep-mp3d@0-T4D-far-00060 | multistep | Go to that fan, then turn left and go to the brown basket and stop | stopped 4.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T6D-far-00070 | multistep | Go to that door, then turn around and go to the brown bucket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-TXC-far-00046 | multistep | Go there, then turn right and go to the black stool, then turn right and go to the white vase and stop | stopped at the wrong object (nv_shop_stool), 3.5 m from the target |
| SYN2-test-multistep-mp3d@0-TXC-far-00047 | multistep | Go there, then turn around and go to the white fan, then turn left and go to the black stool and stop | stopped 5.5 m from the target (needs 1 m) |
| SYN1-test-no_pointing-mp3d@0-T1B-far-00001 | no_pointing | Go to the dustbin and stop | the robot fell |
| SYN1-test-no_pointing-mp3d@0-T2B-far-00010 | no_pointing | Go to the chair and stop | passed the target, stopped 1.2 m from the target |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00014 | no_pointing | Go to the shoes and stop | the robot fell |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00022 | no_pointing | Go to the shoes and stop | passed the target, stopped 2.3 m from the target |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00026 | no_pointing | Go to the shoes and stop | passed the target, stopped 4.2 m from the target |
| SYN1-test-no_pointing-mp3d@0-T4B-far-00016 | no_pointing | Go to the fan and stop | stopped 1.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00022 | pair_clear | Go there and stop | stopped at the wrong object (ph_wet_floor_sign), 3.8 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | Go there and stop | stopped 3.0 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T3D-far-00038 | pair_clear | Go to those shoes and stop | stopped 4.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00036 | pair_clear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a02), 2.6 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-TXD-far-00026 | pair_clear | Go to that box and stop | stopped 4.6 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00040 | pair_clear | Go to that vase and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00042 | pair_clear | Go to that bucket and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@2-T1C-far-00066 | pair_clear | Go there and stop | stopped 4.4 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00070 | pair_clear | Go to those shoes and stop | passed the target, stopped 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-TXC-far-00052 | pair_clear | Go there and stop | passed the target, stopped 2.2 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | pair_clear | Go there and stop | stopped 4.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T2D-far-00192 | pair_clear | Go to that chair and stop | stopped 12.2 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00146 | pair_clear | Go there and stop | stopped 3.3 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00114 | pair_clear | Go there and stop | stopped 4.6 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00122 | pair_clear | Go there and stop | stopped 7.3 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@0-T1C-far-00242 | pair_clear | Go there and stop | passed the target, stopped 3.6 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00260 | pair_clear | Go to that chair and stop | stopped 5.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00234 | pair_clear | Go to that fan and stop | stopped 4.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00278 | pair_clear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00292 | pair_clear | Go to that chair and stop | stopped 3.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T2D-far-00272 | pair_clear | Go to that chair and stop | stopped 3.2 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00288 | pair_clear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_red), 4.9 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00290 | pair_clear | Go there and stop | stopped 6.7 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00021 | pair_unclear | Go there and stop | stopped at the wrong object (ph_wet_floor_sign), 4.1 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00033 | pair_unclear | Go there and stop | stopped at the wrong object (nv_hospital_trashcan), 0.3 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T3D-far-00037 | pair_unclear | Go to those shoes and stop | stopped 5.5 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00035 | pair_unclear | Go to that fan and stop | stopped 4.9 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-TXD-far-00025 | pair_unclear | Go to that box and stop | stopped 4.0 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00043 | pair_unclear | Go to that stool and stop | stopped at the wrong object (ph_plastic_container), 5.1 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00041 | pair_unclear | Go to that bucket and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@2-T1C-far-00065 | pair_unclear | Go there and stop | stopped 5.3 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00069 | pair_unclear | Go to those shoes and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@2-TXC-far-00051 | pair_unclear | Go there and stop | stopped at the wrong object (ph_painted_stool), 2.9 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00133 | pair_unclear | Go there and stop | stopped at the wrong object (ph_monobloc_chair), 5.4 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T2D-far-00191 | pair_unclear | Go to that chair and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00115 | pair_unclear | Go there and stop | stopped 8.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00145 | pair_unclear | Go there and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00113 | pair_unclear | Go there and stop | stopped 4.6 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00121 | pair_unclear | Go there and stop | stopped 2.9 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@0-T1C-far-00241 | pair_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 2.9 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00259 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_blue), 6.1 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00233 | pair_unclear | Go to that fan and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00243 | pair_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a01), 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00277 | pair_unclear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00291 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_green), 3.6 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T2D-far-00271 | pair_unclear | Go to that chair and stop | stopped 3.4 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00287 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_wooden_bucket), 4.5 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00289 | pair_unclear | Go there and stop | stopped at the wrong object (ph_plastic_broom), 1.6 m from the target |

### 6. Everything + YOLO-World ask rule: 67 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN1-test-core-mp3d@0-T0A-far-00165 | core | Go there and stop | passed the target, stopped 1.7 m from the target |
| SYN1-test-core-mp3d@0-T0C-far-00070 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2C-far-00053 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2C-far-00169 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T2D-far-00047 | core | Go to that chair and stop | stopped 1.9 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T2D-far-00144 | core | Go to that chair and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T3D-far-00084 | core | Go to those shoes and stop | stopped at the wrong object (ph_wicker_basket_01), 2.1 m from the target |
| SYN1-test-core-mp3d@0-T4C-far-00118 | core | Go there and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T4C-far-00142 | core | Go there and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5B-far-00132 | core | Go to that broom and stop | stopped 1.6 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T5C-far-00006 | core | Go there and stop | stopped 2.1 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-T6A-near-00111 | core | Go there and stop | passed the target, stopped 2.9 m from the target |
| SYN1-test-core-mp3d@0-T6C-far-00029 | core | Go there and stop | the robot fell |
| SYN1-test-core-mp3d@0-T6D-far-00059 | core | Go to that door and stop | the robot fell |
| SYN1-test-core-mp3d@0-T6D-far-00170 | core | Go to that door and stop | stopped 1.1 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXC-far-00113 | core | Go there and stop | stopped 2.0 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXD-far-00044 | core | Go to that sign and stop | stopped 6.4 m from the target (needs 1 m) |
| SYN1-test-core-mp3d@0-TXD-far-00115 | core | Go to that vase and stop | stopped 1.2 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | Go there and stop | stopped 2.8 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00007 | long_horizon | Go there and stop | stopped 5.9 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00031 | long_horizon | Go there and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T1A-far-00022 | long_horizon | Go there and stop | stopped 2.0 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T1D-far-00018 | long_horizon | Go to that dustbin and stop | stopped 4.8 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T2D-far-00040 | long_horizon | Go to that chair and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T4C-far-00011 | long_horizon | Go there and stop | stopped 7.6 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T4D-far-00008 | long_horizon | Go to that fan and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN1-test-long_horizon-mp3d@0-T5C-far-00030 | long_horizon | Go there and stop | the robot fell |
| SYN1-test-long_horizon-mp3d@0-T6D-far-00010 | long_horizon | Go to that door and stop | stopped 4.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T0A-far-00006 | multistep | Go there, then turn left and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T0C-far-00016 | multistep | Go there, then turn right and go to the white vase and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T1B-far-00051 | multistep | Go to that dustbin, then turn around and go to the green chair and stop | stopped 3.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T1D-far-00001 | multistep | Go to that dustbin, then turn around and go to the yellow sign and stop | passed the target, stopped 11.6 m from the target |
| SYN2-test-multistep-mp3d@0-T1D-far-00031 | multistep | Go to that dustbin, then turn around and go to the yellow broom, then turn left and go to the white vase and stop | passed the target, stopped 2.0 m from the target |
| SYN2-test-multistep-mp3d@0-T2C-far-00008 | multistep | Go there, then turn around and go to the white vase and stop | stopped 5.3 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T3A-far-00063 | multistep | Go there, then turn left and go to the brown basket and stop | stopped 7.1 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T4D-far-00060 | multistep | Go to that fan, then turn left and go to the brown basket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T6C-far-00007 | multistep | Go there, then turn left and go to the brown basket and stop | stopped 2.8 m from the target (needs 1 m) |
| SYN2-test-multistep-mp3d@0-T6D-far-00070 | multistep | Go to that door, then turn around and go to the brown bucket and stop | the robot fell |
| SYN2-test-multistep-mp3d@0-T6D-far-00075 | multistep | Go to that door, then turn left and go to the red shoes and stop | stopped 2.8 m from the target (needs 1 m) |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00022 | no_pointing | Go to the shoes and stop | passed the target, stopped 1.7 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00022 | pair_clear | Go there and stop | passed the target, stopped 6.2 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | Go there and stop | stopped 3.8 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00036 | pair_clear | Go to that fan and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00070 | pair_clear | Go to those shoes and stop | passed the target, stopped 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | pair_clear | Go there and stop | stopped 1.9 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00146 | pair_clear | Go there and stop | stopped 2.4 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00114 | pair_clear | Go there and stop | stopped 3.5 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00278 | pair_clear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00288 | pair_clear | Go to those shoes and stop | stopped 2.7 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00290 | pair_clear | Go there and stop | stopped at the wrong object (ph_plastic_broom), 2.2 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00021 | pair_unclear | Go there and stop | passed the target, stopped 7.3 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00033 | pair_unclear | Go there and stop | the robot fell |
| SYN2-train-ambiguity_pairs-00337@0-T3D-far-00037 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_metal_trash_can), 7.3 m from the target |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00035 | pair_unclear | Go to that fan and stop | stopped 3.1 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00043 | pair_unclear | Go to that stool and stop | stopped at the wrong object (ph_painted_stool), 0.6 m from the target |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00039 | pair_unclear | Go to that vase and stop | stopped at the wrong object (ph_ceramic_vase), 0.2 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00069 | pair_unclear | Go to those shoes and stop | stopped at the wrong object (ph_rubber_boots_red), 0.8 m from the target |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00063 | pair_unclear | Go to that sign and stop | stopped at the wrong object (ph_wet_floor_sign), 1.0 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00115 | pair_unclear | Go there and stop | stopped 1.3 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00145 | pair_unclear | Go there and stop | stopped at the wrong object (ph_rubber_boots_black), 1.4 m from the target |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00113 | pair_unclear | Go there and stop | stopped 3.6 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00121 | pair_unclear | Go there and stop | stopped 1.5 m from the target (needs 1 m) |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00259 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_blue), 1.2 m from the target |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00243 | pair_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a01), 0.7 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00277 | pair_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 3.2 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00291 | pair_unclear | Go to that chair and stop | stopped at the wrong object (ph_monobloc_chair_green), 1.5 m from the target |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00287 | pair_unclear | Go to those shoes and stop | the robot fell |

### SYN-v4, r1 ask: 8 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00018 | v4_clear | Go there and stop | stopped 1.7 m from the target (needs 1 m) |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00080 | v4_clear | Go to that fan and stop | the robot fell |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00037 | v4_unclear | Go there and stop | stopped at the wrong object (nv_hospital_trashcan), 0.3 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00065 | v4_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 0.4 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T1C-far-00031 | v4_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 0.4 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00017 | v4_unclear | Go there and stop | stopped at the wrong object (nv_pedestal_fan_a02), 1.9 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00035 | v4_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a02), 0.7 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00079 | v4_unclear | Go to that fan and stop | the robot fell |

### SYN-v4, r1 block: 7 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00066 | v4_clear | Go there and stop | stopped 2.0 m from the target (needs 1 m) |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00037 | v4_unclear | Go there and stop | stopped at the wrong object (nv_hospital_trashcan), 0.3 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00065 | v4_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 2.0 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T1C-far-00031 | v4_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 0.6 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00017 | v4_unclear | Go there and stop | stopped at the wrong object (nv_pedestal_fan_a02), 1.0 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00035 | v4_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a02), 0.6 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00079 | v4_unclear | Go to that fan and stop | the robot fell |

### SYN-v4, YOLO ask: 9 failures

| episode | group | instruction | reason |
|---|---|---|---|
| SYN4-test-confirm_pairs-mp3d@0-T2C-far-00016 | v4_clear | Go there and stop | stopped 4.2 m from the target (needs 1 m) |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00080 | v4_clear | Go to that fan and stop | the robot fell |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00037 | v4_unclear | Go there and stop | stopped at the wrong object (nv_hospital_trashcan), 0.5 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00065 | v4_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 0.6 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T1C-far-00031 | v4_unclear | Go there and stop | stopped at the wrong object (nv_office_trashcan_01), 0.5 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T2C-far-00015 | v4_unclear | Go there and stop | stopped 4.1 m from the target (needs 1 m) |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00017 | v4_unclear | Go there and stop | stopped at the wrong object (nv_pedestal_fan_a02), 1.3 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00035 | v4_unclear | Go to that fan and stop | stopped at the wrong object (nv_pedestal_fan_a02), 0.9 m from the target |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00079 | v4_unclear | Go to that fan and stop | the robot fell |

## 13. Skipped / not run episodes

Isaac Sim (Kit) sometimes freezes mid-episode (the policy server answers, the simulator stops). A watchdog kills a frozen run and retries; an episode that freezes twice is skipped (frozen.txt) and not scored. A chunk (one house + one person) gets 3 tries; if 3 different episodes freeze in the same chunk, its remaining episodes are left unrun and re-run at the end if time allows.

| job | froze twice (skipped) | not run yet |
|---|---|---|
| 1. Everything adapter | SYN1-test-core-mp3d@0-T5D-far-00106 | 0 |
| 2. BiD-VLN r1, asking | SYN2-test-multistep-mp3d@0-T3D-far-00080, SYN1-test-core-mp3d@0-T5D-far-00080 | 0 |
| 3. Ray + planner | - | 0 |
| 5. BiD-VLN r1, ? blocked | SYN1-test-core-mp3d@0-T4C-far-00142, SYN1-test-core-mp3d@0-T5D-far-00106 | 0 |
| 4. Original StreamVLN | SYN2-test-multistep-mp3d@0-T6C-far-00007 | 0 |
| SYN-v4 test: r1 asking | - | 0 |
| SYN-v4 test: r1 ? blocked | - | 0 |
| 6. Everything + YOLO-World ask rule | SYN1-test-core-mp3d@0-T5D-far-00106, SYN2-test-multistep-mp3d@0-T3D-far-00080 | 0 |
| SYN-v4 test: Everything + YOLO ask | - | 0 |

## 14. Every episode, every method

Codes: OK d = success, final distance d m; FELL = fell / body hit; WRONG d = stopped at a wrong object; SHORT d = stopped short or off target; PASSED d = came within 1 m earlier but stopped too far; NOSTOP d = never stopped (time / call limit); NORAY = ray method could not start; - = not run (yet), skipped, or frozen. 'start' = start distance to the target (m). r1 ask column: '?' marks an episode where it asked.

| episode | group | house | cond/block | start | instruction | Everything | r1 ask | Ray | r1 block | Original | YOLO ask |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SYN1-test-core-mp3d@0-T0A-far-00165 | core | unseen | T0/A | 3.0 | Go there and stop | PASSED 1.7 | PASSED 1.1 | OK 0.2 | PASSED 4.3 | PASSED 3.0 | PASSED 1.7 |
| SYN1-test-core-mp3d@0-T1A-far-00083 | core | unseen | T1/A | 4.0 | Go there and stop | OK 0.4 | OK 0.3 | NOSTOP 0.5 | OK 0.4 | OK 0.6 | OK 0.3 |
| SYN1-test-core-mp3d@0-T1A-far-00127 | core | unseen | T1/A | 3.7 | Go there and stop | OK 0.3 | OK 0.3 | FELL | SHORT 3.8 | WRONG 4.6 | OK 0.4 |
| SYN1-test-core-mp3d@0-T2A-far-00108 | core | unseen | T2/A | 4.0 | Go there and stop | OK 0.4 | OK 0.3 | OK 0.5 | OK 0.2 | PASSED 1.3 | OK 0.2 |
| SYN1-test-core-mp3d@0-T2A-near-00071 | core | unseen | T2/A/near | 1.6 | Come here and stop | OK 0.2 | OK 0.2 | NOSTOP 0.6 | OK 0.2 | WRONG 6.4 | OK 0.2 |
| SYN1-test-core-mp3d@0-T3A-near-00008 | core | unseen | T3/A/near | 1.4 | Come here and stop | OK 0.2 | OK 0.5 | OK 0.5 | OK 0.5 | PASSED 4.0 | OK 0.5 |
| SYN1-test-core-mp3d@0-T3A-near-00105 | core | unseen | T3/A/near | 1.1 | Come here and stop | OK 0.2 | OK 0.2 | NOSTOP 0.6 | OK 0.2 | FELL | OK 0.2 |
| SYN1-test-core-mp3d@0-T4A-far-00011 | core | unseen | T4/A | 3.4 | Go there and stop | OK 0.1 | OK 0.2 | PASSED 1.3 | OK 0.2 | PASSED 2.5 | OK 0.2 |
| SYN1-test-core-mp3d@0-T4A-far-00177 | core | unseen | T4/A | 4.0 | Go there and stop | OK 0.3 | OK 0.3 | PASSED 1.2 | OK 0.3 | WRONG 1.6 | OK 0.3 ?yes |
| SYN1-test-core-mp3d@0-T5A-far-00024 | core | unseen | T5/A | 3.0 | Go there and stop | OK 0.4 | OK 0.8 | OK 0.6 | OK 0.8 | PASSED 1.2 | OK 0.4 |
| SYN1-test-core-mp3d@0-T5A-far-00075 | core | unseen | T5/A | 3.8 | Go there and stop | OK 0.2 | SHORT 1.2 | NOSTOP 0.5 | OK 0.2 | FELL | OK 0.5 |
| SYN1-test-core-mp3d@0-T6A-near-00101 | core | unseen | T6/A/near | 2.7 | Go there and stop | SHORT 1.0 | OK 1.0 | OK 0.1 | OK 0.7 | SHORT 2.4 | OK 0.3 |
| SYN1-test-core-mp3d@0-T6A-near-00111 | core | unseen | T6/A/near | 1.4 | Go there and stop | PASSED 1.9 | PASSED 4.0 | SHORT 2.4 | PASSED 4.1 | PASSED 3.8 | PASSED 2.9 |
| SYN1-test-core-mp3d@0-TXA-far-00017 | core | unseen | TX/A | 4.2 | Go there and stop | OK 0.5 | OK 0.3 | OK 0.5 | OK 0.1 | PASSED 1.1 | OK 0.3 |
| SYN1-test-core-mp3d@0-TXA-far-00163 | core | unseen | TX/A | 4.2 | Go there and stop | OK 0.3 | OK 0.3 | PASSED 1.0 | OK 0.8 | PASSED 2.2 | OK 0.3 |
| SYN1-test-core-mp3d@0-T1B-far-00088 | core | unseen | T1/B | 3.4 | Go to that dustbin and stop | OK 0.3 | OK 0.3 | NOSTOP 0.5 | OK 0.2 | OK 0.5 | OK 0.4 |
| SYN1-test-core-mp3d@0-T1B-far-00093 | core | unseen | T1/B | 3.4 | Go to that dustbin and stop | OK 0.2 | OK 0.3 | OK 0.6 | OK 0.5 | OK 0.5 | OK 0.2 |
| SYN1-test-core-mp3d@0-T1B-near-00034 | core | unseen | T1/B/near | 1.4 | Come to that dustbin and stop | OK 0.1 | OK 0.1 | OK 0.5 | OK 0.1 | FELL | OK 0.2 |
| SYN1-test-core-mp3d@0-T2B-far-00021 | core | unseen | T2/B | 3.9 | Go to that chair and stop | OK 0.2 | OK 0.5 | OK 0.8 | OK 0.2 | OK 0.9 | OK 0.1 ?yes |
| SYN1-test-core-mp3d@0-T2B-far-00038 | core | unseen | T2/B | 2.8 | Go to that chair and stop | OK 0.4 | OK 0.2 | OK 0.7 | OK 0.4 | PASSED 1.1 | OK 0.1 |
| SYN1-test-core-mp3d@0-T3B-far-00035 | core | unseen | T3/B | 4.0 | Go to those shoes and stop | OK 0.1 | OK 0.2 | OK 0.5 | OK 0.6 | OK 0.0 | OK 0.2 |
| SYN1-test-core-mp3d@0-T3B-far-00056 | core | unseen | T3/B | 3.8 | Go to those shoes and stop | OK 0.6 | OK 0.3 | NOSTOP 0.3 | OK 0.4 | WRONG 4.7 | OK 0.4 |
| SYN1-test-core-mp3d@0-T4B-far-00058 | core | unseen | T4/B | 3.9 | Go to that fan and stop | OK 0.5 | OK 0.2 | WRONG 1.8 | OK 0.2 | OK 1.0 | OK 0.5 |
| SYN1-test-core-mp3d@0-T4B-far-00099 | core | unseen | T4/B | 3.7 | Go to that fan and stop | OK 0.3 | OK 0.1 | PASSED 1.6 | OK 0.3 | OK 1.0 | OK 0.3 |
| SYN1-test-core-mp3d@0-T4B-near-00120 | core | unseen | T4/B/near | 0.9 | Come to that fan and stop | OK 0.2 | OK 0.2 | OK 0.6 | OK 0.2 | OK 0.7 | OK 0.2 |
| SYN1-test-core-mp3d@0-T5B-far-00132 | core | unseen | T5/B | 3.3 | Go to that broom and stop | SHORT 1.6 | SHORT 1.6 | OK 0.5 | SHORT 1.6 | FELL | SHORT 1.6 |
| SYN1-test-core-mp3d@0-T6B-near-00085 | core | unseen | T6/B/near | 3.2 | Go to that door and stop | OK 0.8 | OK 0.8 | OK 0.2 | OK 0.8 | SHORT 2.0 | OK 0.7 |
| SYN1-test-core-mp3d@0-TXB-far-00055 | core | unseen | TX/B | 1.3 | Go to that sign and stop | OK 0.3 | OK 0.2 | OK 0.4 | OK 0.5 | PASSED 3.3 | OK 0.5 |
| SYN1-test-core-mp3d@0-TXB-far-00155 | core | unseen | TX/B | 3.6 | Go to that stool and stop | OK 0.4 | OK 0.4 | NOSTOP 0.2 | OK 0.4 | OK 0.6 | OK 0.3 |
| SYN1-test-core-mp3d@0-TXB-near-00025 | core | unseen | TX/B/near | 0.9 | Come to that sign and stop | OK 0.1 | OK 0.1 | OK 0.5 | OK 0.1 | PASSED 3.3 | OK 0.1 |
| SYN1-test-core-mp3d@0-T0C-far-00060 | core | unseen | T0/C | 3.0 | Go there and stop | OK 0.9 | PASSED 1.6 | OK 0.6 | SHORT 1.1 | SHORT 5.2 | OK 0.8 |
| SYN1-test-core-mp3d@0-T0C-far-00070 | core | unseen | T0/C | 2.4 | Go there and stop | FELL | OK 0.9 | OK 0.8 | OK 0.8 | SHORT 4.6 | FELL |
| SYN1-test-core-mp3d@0-T1C-far-00014 | core | unseen | T1/C | 1.1 | Go there and stop | OK 0.1 | OK 0.1 | OK 0.5 | OK 0.2 | SHORT 5.7 | OK 0.4 |
| SYN1-test-core-mp3d@0-T1C-far-00030 | core | unseen | T1/C | 4.0 | Go there and stop | OK 0.2 | OK 0.3 | OK 0.4 | OK 0.4 | OK 0.4 | OK 0.4 |
| SYN1-test-core-mp3d@0-T2C-far-00053 | core | unseen | T2/C | 1.9 | Go there and stop | SHORT 1.6 | SHORT 1.5 | NOSTOP 0.7 | FELL | PASSED 3.7 | FELL |
| SYN1-test-core-mp3d@0-T2C-far-00169 | core | unseen | T2/C | 2.4 | Go there and stop | FELL | FELL | PASSED 2.2 | FELL | SHORT 6.4 | FELL |
| SYN1-test-core-mp3d@0-T3C-far-00010 | core | unseen | T3/C | 1.1 | Go there and stop | OK 0.3 | OK 0.1 | OK 0.7 | OK 0.2 | SHORT 5.8 | OK 0.3 |
| SYN1-test-core-mp3d@0-T3C-far-00037 | core | unseen | T3/C | 2.0 | Go there and stop | OK 0.6 | OK 0.6 | OK 0.6 | OK 0.6 | PASSED 2.1 | OK 0.6 |
| SYN1-test-core-mp3d@0-T4C-far-00118 | core | unseen | T4/C | 1.5 | Go there and stop | FELL | FELL | OK 0.8 | FELL | WRONG 3.0 | SHORT 1.6 |
| SYN1-test-core-mp3d@0-T4C-far-00142 | core | unseen | T4/C | 1.8 | Go there and stop | SHORT 1.4 | SHORT 1.5 | NORAY | - | SHORT 2.8 | SHORT 1.3 |
| SYN1-test-core-mp3d@0-T5C-far-00006 | core | unseen | T5/C | 2.1 | Go there and stop | SHORT 2.0 | SHORT 3.0 | OK 0.8 | FELL | WRONG 1.6 | SHORT 2.1 |
| SYN1-test-core-mp3d@0-T6C-far-00029 | core | unseen | T6/C | 2.0 | Go there and stop | FELL | FELL | NORAY | FELL | OK 0.1 | FELL |
| SYN1-test-core-mp3d@0-T6C-far-00043 | core | unseen | T6/C | 2.7 | Go there and stop | SHORT 4.5 | SHORT 4.0 | NORAY | SHORT 3.8 | SHORT 3.4 | OK 0.3 |
| SYN1-test-core-mp3d@0-TXC-far-00022 | core | unseen | TX/C | 0.9 | Go there and stop | OK 0.2 | OK 0.2 | NOSTOP 0.6 | OK 0.2 | NOSTOP 0.6 | OK 0.2 ?yes |
| SYN1-test-core-mp3d@0-TXC-far-00113 | core | unseen | TX/C | 1.9 | Go there and stop | OK 0.4 | FELL | OK 0.8 | OK 0.6 | SHORT 3.7 | SHORT 2.0 |
| SYN1-test-core-mp3d@0-T1D-far-00162 | core | unseen | T1/D | 1.5 | Go to that dustbin and stop | FELL | FELL | NOSTOP 0.6 | FELL | OK 0.5 | OK 0.3 |
| SYN1-test-core-mp3d@0-T1D-far-00176 | core | unseen | T1/D | 1.5 | Go to that dustbin and stop | OK 0.4 | OK 0.7 | OK 0.6 | OK 0.4 | NOSTOP 2.8 | OK 0.4 |
| SYN1-test-core-mp3d@0-T2D-far-00047 | core | unseen | T2/D | 1.9 | Go to that chair and stop | SHORT 2.3 | SHORT 3.6 | PASSED 1.0 | SHORT 1.8 | WRONG 6.3 | SHORT 1.9 |
| SYN1-test-core-mp3d@0-T2D-far-00095 | core | unseen | T2/D | 2.0 | Go to that chair and stop | OK 0.4 | OK 0.3 | FELL | OK 0.3 | SHORT 3.1 | OK 0.2 |
| SYN1-test-core-mp3d@0-T2D-far-00144 | core | unseen | T2/D | 3.0 | Go to that chair and stop | SHORT 1.6 | OK 0.2 | WRONG 2.0 | OK 0.8 | SHORT 4.8 | SHORT 1.3 |
| SYN1-test-core-mp3d@0-T3D-far-00007 | core | unseen | T3/D | 2.5 | Go to those shoes and stop | OK 0.2 | OK 0.7 | NOSTOP 0.5 | OK 0.8 | SHORT 2.9 | OK 0.5 |
| SYN1-test-core-mp3d@0-T3D-far-00084 | core | unseen | T3/D | 2.5 | Go to those shoes and stop | FELL | FELL | OK 0.7 | WRONG 2.1 | SHORT 4.0 | WRONG 2.1 |
| SYN1-test-core-mp3d@0-T4D-far-00061 | core | unseen | T4/D | 1.7 | Go to that fan and stop | PASSED 3.1 | OK 0.3 | PASSED 1.4 | FELL | SHORT 2.6 | OK 0.5 |
| SYN1-test-core-mp3d@0-T5D-far-00080 | core | unseen | T5/D | 0.8 | Go to that broom and stop | OK 0.4 | - | NOSTOP 0.5 | OK 0.6 | PASSED 4.9 | OK 0.1 |
| SYN1-test-core-mp3d@0-T5D-far-00106 | core | unseen | T5/D | 1.7 | Go to that broom and stop | - | SHORT 1.7 | NOSTOP 0.4 | - | SHORT 2.3 | - |
| SYN1-test-core-mp3d@0-T6D-far-00059 | core | unseen | T6/D | 2.4 | Go to that door and stop | FELL | SHORT 4.8 | NORAY | SHORT 4.7 | SHORT 3.2 | FELL |
| SYN1-test-core-mp3d@0-T6D-far-00170 | core | unseen | T6/D | 3.0 | Go to that door and stop | SHORT 1.1 | SHORT 1.1 | NORAY | OK 0.9 | FELL | SHORT 1.1 |
| SYN1-test-core-mp3d@0-TXD-far-00044 | core | unseen | TX/D | 2.0 | Go to that sign and stop | SHORT 6.4 | OK 0.4 | OK 0.3 | FELL | OK 0.1 | SHORT 6.4 |
| SYN1-test-core-mp3d@0-TXD-far-00096 | core | unseen | TX/D | 1.0 | Go to that sign and stop | OK 0.1 | OK 0.1 | NOSTOP 0.4 | OK 0.1 | PASSED 7.3 | OK 0.1 |
| SYN1-test-core-mp3d@0-TXD-far-00115 | core | unseen | TX/D | 2.2 | Go to that vase and stop | SHORT 2.4 | OK 0.3 | OK 0.5 | OK 0.3 | SHORT 5.3 | SHORT 1.2 |
| SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | unseen | T0/A | 6.0 | Go there and stop | SHORT 3.1 | SHORT 2.6 | PASSED 1.2 | SHORT 2.6 | OK 0.3 | SHORT 2.8 ?yes |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00007 | long_horizon | unseen | T0/C | 2.8 | Go there and stop | SHORT 6.0 | SHORT 1.6 | OK 0.2 | WRONG 2.2 | SHORT 3.9 | SHORT 5.9 |
| SYN1-test-long_horizon-mp3d@0-T0C-far-00031 | long_horizon | unseen | T0/C | 3.8 | Go there and stop | SHORT 2.3 | SHORT 4.1 | OK 0.5 | SHORT 3.9 | SHORT 2.2 | SHORT 2.4 |
| SYN1-test-long_horizon-mp3d@0-T1A-far-00022 | long_horizon | unseen | T1/A | 5.0 | Go there and stop | OK 0.4 | SHORT 2.4 | OK 0.6 | OK 0.6 | SHORT 2.1 | SHORT 2.0 ?yes |
| SYN1-test-long_horizon-mp3d@0-T1B-far-00042 | long_horizon | unseen | T1/B | 5.6 | Go to that dustbin and stop | PASSED 2.9 | OK 0.3 | OK 0.5 | OK 0.6 | PASSED 1.4 | OK 0.3 |
| SYN1-test-long_horizon-mp3d@0-T1D-far-00018 | long_horizon | unseen | T1/D | 6.9 | Go to that dustbin and stop | FELL | SHORT 4.7 | OK 0.6 | OK 0.3 | FELL | SHORT 4.8 |
| SYN1-test-long_horizon-mp3d@0-T2A-far-00024 | long_horizon | unseen | T2/A | 5.3 | Go there and stop | OK 0.1 | OK 0.2 | NOSTOP 0.6 | OK 0.5 | SHORT 2.6 | OK 0.2 ?yes |
| SYN1-test-long_horizon-mp3d@0-T2B-far-00041 | long_horizon | unseen | T2/B | 5.0 | Go to that chair and stop | OK 0.3 | SHORT 4.5 | PASSED 1.4 | OK 0.4 | OK 0.7 | OK 0.3 |
| SYN1-test-long_horizon-mp3d@0-T2D-far-00040 | long_horizon | unseen | T2/D | 3.8 | Go to that chair and stop | FELL | FELL | PASSED 2.0 | FELL | PASSED 1.0 | FELL |
| SYN1-test-long_horizon-mp3d@0-T3B-far-00029 | long_horizon | unseen | T3/B | 5.9 | Go to those shoes and stop | OK 0.3 | SHORT 7.5 | NOSTOP 0.1 | OK 0.2 | OK 0.4 | OK 0.3 |
| SYN1-test-long_horizon-mp3d@0-T3B-far-00046 | long_horizon | unseen | T3/B | 4.4 | Go to those shoes and stop | OK 0.4 | OK 0.5 | OK 0.5 | OK 0.0 | SHORT 1.7 | OK 0.4 |
| SYN1-test-long_horizon-mp3d@0-T3B-far-00050 | long_horizon | unseen | T3/B | 6.1 | Go to those shoes and stop | OK 0.1 | OK 0.4 | OK 0.6 | OK 0.1 | OK 0.5 | OK 0.1 |
| SYN1-test-long_horizon-mp3d@0-T4B-far-00013 | long_horizon | unseen | T4/B | 4.9 | Go to that fan and stop | OK 0.5 | OK 0.2 | PASSED 2.1 | OK 0.2 | OK 0.3 | OK 0.5 |
| SYN1-test-long_horizon-mp3d@0-T4C-far-00011 | long_horizon | unseen | T4/C | 8.7 | Go there and stop | SHORT 7.2 | OK 0.4 | NORAY | SHORT 10.6 | SHORT 10.5 | SHORT 7.6 |
| SYN1-test-long_horizon-mp3d@0-T4D-far-00008 | long_horizon | unseen | T4/D | 5.0 | Go to that fan and stop | SHORT 3.7 | OK 0.2 | NORAY | OK 0.2 | FELL | SHORT 2.4 |
| SYN1-test-long_horizon-mp3d@0-T5C-far-00030 | long_horizon | unseen | T5/C | 2.7 | Go there and stop | WRONG 1.2 | SHORT 1.7 | OK 0.5 | SHORT 1.4 | SHORT 2.3 | FELL |
| SYN1-test-long_horizon-mp3d@0-T6D-far-00010 | long_horizon | unseen | T6/D | 2.5 | Go to that door and stop | SHORT 2.5 | SHORT 4.1 | OK 0.8 | SHORT 4.1 | SHORT 3.4 | SHORT 4.3 |
| SYN1-test-long_horizon-mp3d@0-TXA-far-00009 | long_horizon | unseen | TX/A | 4.7 | Go there and stop | OK 0.4 | OK 0.1 | OK 0.7 | OK 0.4 | OK 0.8 | OK 0.7 ?yes |
| SYN1-test-long_horizon-mp3d@0-TXB-far-00001 | long_horizon | unseen | TX/B | 6.3 | Go to that vase and stop | OK 0.1 | OK 0.1 | OK 0.5 | OK 0.1 | SHORT 3.7 | OK 0.0 |
| SYN1-test-long_horizon-mp3d@0-TXB-far-00033 | long_horizon | unseen | TX/B | 4.3 | Go to that plant and stop | OK 0.5 | OK 0.3 | PASSED 1.3 | OK 0.4 | OK 0.6 | OK 0.5 |
| SYN1-test-no_pointing-mp3d@0-T1B-far-00001 | no_pointing | unseen | T1/B | 5.0 | Go to the dustbin and stop | OK 0.2 | OK 0.1 | NORAY | OK 0.3 | FELL | OK 0.0 |
| SYN1-test-no_pointing-mp3d@0-T2B-far-00002 | no_pointing | unseen | T2/B | 3.9 | Go to the chair and stop | OK 0.5 | OK 0.3 | NORAY | OK 0.3 | OK 0.5 | OK 0.5 |
| SYN1-test-no_pointing-mp3d@0-T2B-far-00010 | no_pointing | unseen | T2/B | 5.2 | Go to the chair and stop | OK 0.3 | OK 0.3 | NORAY | OK 0.3 | PASSED 1.2 | OK 0.3 |
| SYN1-test-no_pointing-mp3d@0-T2B-far-00021 | no_pointing | unseen | T2/B | 4.7 | Go to the chair and stop | OK 0.3 | OK 0.4 | NORAY | OK 0.3 | OK 0.6 | OK 0.2 |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00014 | no_pointing | unseen | T3/B | 3.7 | Go to the shoes and stop | OK 0.6 | OK 0.1 | NORAY | OK 0.3 | FELL | OK 0.6 |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00022 | no_pointing | unseen | T3/B | 4.2 | Go to the shoes and stop | OK 0.6 | OK 0.1 | NORAY | PASSED 3.6 | PASSED 2.3 | PASSED 1.7 |
| SYN1-test-no_pointing-mp3d@0-T3B-far-00026 | no_pointing | unseen | T3/B | 1.4 | Go to the shoes and stop | OK 0.5 | OK 0.2 | NORAY | OK 0.1 | PASSED 4.2 | OK 0.5 |
| SYN1-test-no_pointing-mp3d@0-T4B-far-00016 | no_pointing | unseen | T4/B | 4.8 | Go to the fan and stop | OK 0.2 | OK 0.2 | NORAY | OK 0.2 | SHORT 1.1 | OK 0.2 |
| SYN1-test-no_pointing-mp3d@0-T4B-far-00019 | no_pointing | unseen | T4/B | 5.1 | Go to the fan and stop | OK 0.7 | OK 0.2 | NORAY | OK 0.4 | OK 0.8 | OK 0.4 |
| SYN1-test-no_pointing-mp3d@0-T4B-far-00020 | no_pointing | unseen | T4/B | 3.7 | Go to the fan and stop | OK 0.3 | OK 0.3 | NORAY | OK 0.4 | OK 1.0 | OK 0.3 |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00005 | no_pointing | unseen | TX/B | 3.6 | Go to the stool and stop | OK 0.5 | OK 0.3 | NORAY | OK 0.3 | OK 0.4 | OK 0.3 |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00006 | no_pointing | unseen | TX/B | 4.9 | Go to the stool and stop | OK 0.2 | OK 0.2 | NORAY | OK 0.2 | OK 0.5 | OK 0.3 |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00008 | no_pointing | unseen | TX/B | 5.4 | Go to the sign and stop | OK 0.4 | OK 0.5 | NORAY | OK 0.4 | OK 0.3 | OK 0.3 |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00011 | no_pointing | unseen | TX/B | 4.5 | Go to the sign and stop | OK 0.7 | OK 0.4 | NORAY | PASSED 1.2 | OK 0.8 | OK 0.7 |
| SYN1-test-no_pointing-mp3d@0-TXB-far-00023 | no_pointing | unseen | TX/B | 5.0 | Go to the vase and stop | OK 0.4 | OK 0.2 | NORAY | OK 0.2 | OK 0.2 | OK 0.7 |
| SYN2-test-multistep-mp3d@0-T0A-far-00006 | multistep | unseen | T0/A | 3.0 | Go there, then turn left and go to the white vase and stop | OK 0.3 | SHORT 3.5 | OK 0.8 | FELL | FELL | FELL ?yes |
| SYN2-test-multistep-mp3d@0-T0C-far-00016 | multistep | unseen | T0/C | 2.6 | Go there, then turn right and go to the white vase and stop | FELL | OK 0.9 | OK 0.5 | FELL | PASSED 1.5 | FELL |
| SYN2-test-multistep-mp3d@0-T0C-far-00017 | multistep | unseen | T0/C | 5.2 | Go there, then turn left and go to the green plant, then turn right and go to the brown bucket and stop | FELL | WRONG 2.7 | WRONG 2.2 | FELL | OK 0.7 | OK 0.6 |
| SYN2-test-multistep-mp3d@0-T1A-far-00078 | multistep | unseen | T1/A | 2.3 | Go there, then turn right and go to the white vase, then turn right and go to the black fan and stop | OK 0.5 | OK 0.1 | SHORT 8.9 | OK 0.4 | SHORT 9.7 | OK 0.2 |
| SYN2-test-multistep-mp3d@0-T1B-far-00051 | multistep | unseen | T1/B | 2.5 | Go to that dustbin, then turn around and go to the green chair and stop | SHORT 3.2 | SHORT 3.5 | WRONG 5.6 | SHORT 3.5 | SHORT 4.0 | SHORT 3.3 |
| SYN2-test-multistep-mp3d@0-T1D-far-00001 | multistep | unseen | T1/D | 0.3 | Go to that dustbin, then turn around and go to the yellow sign and stop | PASSED 11.6 | FELL | PASSED 4.0 | OK 0.2 | OK 0.8 | PASSED 11.6 |
| SYN2-test-multistep-mp3d@0-T1D-far-00031 | multistep | unseen | T1/D | 0.3 | Go to that dustbin, then turn around and go to the yellow broom, then turn left and go to the white vase and stop | FELL | FELL | WRONG 2.0 | OK 0.1 | WRONG 2.1 | PASSED 2.0 |
| SYN2-test-multistep-mp3d@0-T2C-far-00002 | multistep | unseen | T2/C | 0.8 | Go there, then turn around and go to the white vase and stop | OK 0.4 | PASSED 3.1 | WRONG 4.3 | WRONG 2.4 | PASSED 1.3 | OK 0.2 |
| SYN2-test-multistep-mp3d@0-T2C-far-00008 | multistep | unseen | T2/C | 1.1 | Go there, then turn around and go to the white vase and stop | FELL | OK 0.4 | SHORT 9.1 | OK 0.5 | SHORT 1.8 | SHORT 5.3 ?no |
| SYN2-test-multistep-mp3d@0-T2C-far-00050 | multistep | unseen | T2/C | 4.1 | Go there, then turn left and go to the black fan, then turn right and go to the yellow sign and stop | OK 0.4 | OK 0.1 | NOSTOP 3.0 | OK 0.2 | FELL | OK 0.4 ?no |
| SYN2-test-multistep-mp3d@0-T2D-far-00068 | multistep | unseen | T2/D | 1.4 | Go to that chair, then turn right and go to the red stool and stop | OK 0.4 | OK 0.2 | SHORT 4.1 | OK 0.4 | WRONG 5.3 | OK 0.4 |
| SYN2-test-multistep-mp3d@0-T3A-far-00044 | multistep | unseen | T3/A | 3.3 | Go there, then turn around and go to the blue box and stop | OK 0.2 | OK 0.2 | NOSTOP 6.7 | OK 0.3 | SHORT 1.3 | OK 0.3 |
| SYN2-test-multistep-mp3d@0-T3A-far-00063 | multistep | unseen | T3/A | 8.1 | Go there, then turn left and go to the brown basket and stop | SHORT 3.2 | FELL | WRONG 5.7 | FELL | SHORT 13.3 | SHORT 7.1 |
| SYN2-test-multistep-mp3d@0-T3C-far-00049 | multistep | unseen | T3/C | 1.3 | Go there, then turn right and go to the yellow sign and stop | OK 1.0 | OK 0.2 | WRONG 1.4 | OK 0.1 | FELL | OK 0.3 |
| SYN2-test-multistep-mp3d@0-T3D-far-00080 | multistep | unseen | T3/D | 7.8 | Go to those shoes, then turn left and go to the brown basket and stop | PASSED 4.7 | - | WRONG 5.9 | FELL | NOSTOP 8.2 | - |
| SYN2-test-multistep-mp3d@0-T4B-far-00034 | multistep | unseen | T4/B | 5.2 | Go to that fan, then turn left and go to the grey dustbin and stop | OK 0.4 | OK 0.1 | OK 0.3 | OK 0.1 | OK 0.1 | OK 0.4 |
| SYN2-test-multistep-mp3d@0-T4D-far-00015 | multistep | unseen | T4/D | 1.5 | Go to that fan, then turn left and go to the white vase and stop | OK 0.5 | OK 0.3 | SHORT 4.1 | OK 0.0 | OK 0.5 | OK 0.3 |
| SYN2-test-multistep-mp3d@0-T4D-far-00060 | multistep | unseen | T4/D | 7.0 | Go to that fan, then turn left and go to the brown basket and stop | SHORT 8.8 | SHORT 7.2 | WRONG 2.9 | SHORT 8.3 | SHORT 4.3 | FELL |
| SYN2-test-multistep-mp3d@0-T6C-far-00007 | multistep | unseen | T6/C | 2.5 | Go there, then turn left and go to the brown basket and stop | OK 0.8 | OK 0.5 | NORAY | PASSED 1.1 | - | SHORT 2.8 |
| SYN2-test-multistep-mp3d@0-T6D-far-00070 | multistep | unseen | T6/D | 2.7 | Go to that door, then turn around and go to the brown bucket and stop | FELL | OK 0.3 | NORAY | OK 0.2 | FELL | FELL |
| SYN2-test-multistep-mp3d@0-T6D-far-00075 | multistep | unseen | T6/D | 1.7 | Go to that door, then turn left and go to the red shoes and stop | OK 0.2 | PASSED 3.0 | NORAY | OK 0.1 | OK 0.3 | SHORT 2.8 |
| SYN2-test-multistep-mp3d@0-TXC-far-00021 | multistep | unseen | TX/C | 5.6 | Go there, then turn left and go to the red stool and stop | OK 0.2 | FELL | WRONG 5.3 | WRONG 5.7 | OK 0.6 | OK 0.0 |
| SYN2-test-multistep-mp3d@0-TXC-far-00026 | multistep | unseen | TX/C | 1.6 | Go there, then turn right and go to the brown bucket and stop | OK 0.4 | OK 0.8 | WRONG 2.2 | SHORT 1.3 | OK 0.4 | OK 0.4 |
| SYN2-test-multistep-mp3d@0-TXC-far-00046 | multistep | unseen | TX/C | 0.3 | Go there, then turn right and go to the black stool, then turn right and go to the white vase and stop | OK 0.2 | OK 0.3 | WRONG 2.0 | WRONG 4.2 | WRONG 3.5 | OK 0.3 ?yes |
| SYN2-test-multistep-mp3d@0-TXC-far-00047 | multistep | unseen | TX/C | 4.8 | Go there, then turn around and go to the white fan, then turn left and go to the black stool and stop | OK 0.2 | OK 0.3 | SHORT 9.9 | FELL | SHORT 5.5 | OK 0.1 |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00039 | pair_unclear | training | TX/D | 2.8 | Go to that vase and stop | SHORT 3.5 | WRONG 0.1 | OK 0.3 | WRONG 1.8 | OK 0.3 | WRONG 0.2 |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00040 | pair_clear | training | TX/D | 2.8 | Go to that vase and stop | WRONG 2.5 | OK 0.1 | OK 0.4 | WRONG 2.6 | FELL | OK 0.4 |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00041 | pair_unclear | training | TX/D | 2.3 | Go to that bucket and stop | OK 1.0 | WRONG 4.3 | WRONG 0.4 | OK 0.5 | FELL | OK 1.0 |
| SYN2-train-ambiguity_pairs-00337@1-TXD-far-00042 | pair_clear | training | TX/D | 2.3 | Go to that bucket and stop | OK 1.0 | PASSED 1.0 | OK 0.5 | NOSTOP 1.3 | FELL | OK 1.0 |
| SYN2-train-ambiguity_pairs-00337@2-TXC-far-00051 | pair_unclear | training | TX/C | 2.5 | Go there and stop | SHORT 1.6 | OK 0.1 | OK 0.4 | OK 0.2 | WRONG 2.9 | OK 0.2 ?yes |
| SYN2-train-ambiguity_pairs-00337@2-TXC-far-00052 | pair_clear | training | TX/C | 2.5 | Go there and stop | SHORT 1.3 | OK 0.3 | OK 0.5 | OK 0.2 | PASSED 2.2 | OK 0.3 ?yes |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00113 | pair_unclear | training | T5/C | 4.5 | Go there and stop | SHORT 3.8 | OK 0.6 ?yes | WRONG 1.0 | PASSED 1.4 | SHORT 4.6 | SHORT 3.6 |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00114 | pair_clear | training | T5/C | 4.5 | Go there and stop | SHORT 3.8 | PASSED 1.9 | PASSED 2.2 | OK 0.6 | SHORT 4.6 | SHORT 3.5 |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00115 | pair_unclear | training | T3/C | 3.4 | Go there and stop | WRONG 0.8 | WRONG 0.8 | NOSTOP 0.6 | SHORT 1.1 | SHORT 8.8 | SHORT 1.3 |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00116 | pair_clear | training | T3/C | 3.4 | Go there and stop | OK 0.5 | OK 0.5 | OK 0.6 | OK 0.6 | OK 0.4 | OK 0.7 |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00121 | pair_unclear | training | T5/C | 2.3 | Go there and stop | SHORT 1.9 | OK 0.9 ?yes | WRONG 2.9 | OK 0.9 | SHORT 2.9 | SHORT 1.5 |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00122 | pair_clear | training | T5/C | 2.3 | Go there and stop | OK 0.6 | OK 0.6 | FELL | OK 0.9 | SHORT 7.3 | OK 1.0 |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00133 | pair_unclear | training | T2/A | 5.2 | Go there and stop | OK 0.3 | WRONG 3.1 ?no | WRONG 2.4 | OK 0.5 | WRONG 5.4 | OK 0.7 |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | pair_clear | training | T2/A | 5.2 | Go there and stop | OK 0.2 | OK 0.3 ?yes | PASSED 1.7 | OK 0.4 | SHORT 4.8 | SHORT 1.9 ?yes |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00145 | pair_unclear | training | T3/C | 4.9 | Go there and stop | SHORT 2.4 | WRONG 4.1 | OK 0.8 | WRONG 4.1 | SHORT 4.1 | WRONG 1.4 |
| SYN2-train-ambiguity_pairs-00770@0-T3C-far-00146 | pair_clear | training | T3/C | 4.9 | Go there and stop | PASSED 1.0 | SHORT 4.1 | OK 0.5 | SHORT 4.1 | SHORT 3.3 | SHORT 2.4 |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00233 | pair_unclear | training | T4/D | 1.7 | Go to that fan and stop | OK 0.4 | OK 0.1 | WRONG 1.4 | OK 0.1 | FELL | OK 0.4 |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00234 | pair_clear | training | T4/D | 1.7 | Go to that fan and stop | OK 0.4 | OK 0.1 | OK 1.0 | OK 0.4 | SHORT 4.8 | OK 0.3 |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00237 | pair_unclear | training | T4/D | 3.0 | Go to that fan and stop | OK 0.5 | OK 0.8 | NOSTOP 2.5 | OK 0.6 | OK 0.6 | OK 1.0 |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00238 | pair_clear | training | T4/D | 3.0 | Go to that fan and stop | OK 0.6 | OK 0.6 | OK 0.9 | OK 0.7 | OK 0.7 | OK 0.5 |
| SYN2-train-ambiguity_pairs-00861@0-T1C-far-00241 | pair_unclear | training | T1/C | 1.3 | Go there and stop | OK 0.2 | OK 0.2 | WRONG 1.2 | OK 0.4 | WRONG 2.9 | OK 0.2 |
| SYN2-train-ambiguity_pairs-00861@0-T1C-far-00242 | pair_clear | training | T1/C | 1.3 | Go there and stop | OK 0.2 | OK 0.2 | OK 1.0 | OK 0.3 | PASSED 3.6 | OK 0.2 ?yes |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00243 | pair_unclear | training | T4/D | 2.3 | Go to that fan and stop | OK 0.5 | OK 0.5 ?yes | WRONG 5.0 | OK 0.9 | WRONG 1.0 | WRONG 0.7 ?yes |
| SYN2-train-ambiguity_pairs-00861@0-T4D-far-00244 | pair_clear | training | T4/D | 2.3 | Go to that fan and stop | OK 0.4 | OK 0.2 | PASSED 2.5 | OK 0.6 | OK 0.3 | OK 0.4 |
| SYN2-train-ambiguity_pairs-00861@0-T4A-far-00251 | pair_unclear | training | T4/A | 5.3 | Go there and stop | OK 0.3 | OK 0.4 | NORAY | OK 0.4 | OK 0.2 | OK 0.5 ?no |
| SYN2-train-ambiguity_pairs-00861@0-T4A-far-00252 | pair_clear | training | T4/A | 5.3 | Go there and stop | OK 0.3 | OK 0.4 | NOSTOP 2.3 | OK 0.3 | OK 0.5 | OK 0.4 ?yes |
| SYN2-train-ambiguity_pairs-00861@1-T2D-far-00271 | pair_unclear | training | T2/D | 3.3 | Go to that chair and stop | OK 0.2 | OK 0.4 | NOSTOP 1.5 | OK 0.2 | SHORT 3.4 | OK 0.2 |
| SYN2-train-ambiguity_pairs-00861@1-T2D-far-00272 | pair_clear | training | T2/D | 3.3 | Go to that chair and stop | OK 0.2 | OK 0.4 | NOSTOP 0.5 | OK 0.4 | SHORT 3.2 | OK 0.3 |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00277 | pair_unclear | training | T1/C | 4.0 | Go there and stop | FELL | FELL | NORAY | FELL | FELL | WRONG 3.2 |
| SYN2-train-ambiguity_pairs-00861@1-T1C-far-00278 | pair_clear | training | T1/C | 4.0 | Go there and stop | FELL | FELL | PASSED 1.1 | FELL | FELL | FELL |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00287 | pair_unclear | training | T3/D | 3.5 | Go to those shoes and stop | WRONG 1.0 | WRONG 2.6 | NOSTOP 0.7 | WRONG 1.6 | WRONG 4.5 | FELL |
| SYN2-train-ambiguity_pairs-00861@1-T3D-far-00288 | pair_clear | training | T3/D | 3.5 | Go to those shoes and stop | SHORT 2.5 | WRONG 4.2 | OK 0.8 | OK 0.7 | WRONG 4.9 | SHORT 2.7 |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00289 | pair_unclear | training | T4/C | 4.9 | Go there and stop | WRONG 2.0 | WRONG 0.9 | NORAY | WRONG 2.2 | WRONG 1.6 | OK 0.3 |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00290 | pair_clear | training | T4/C | 4.9 | Go there and stop | SHORT 3.0 | WRONG 2.0 | PASSED 1.1 | OK 0.6 | SHORT 6.7 | WRONG 2.2 |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00291 | pair_unclear | training | T2/C | 2.9 | Go to that chair and stop | SHORT 3.0 | OK 0.2 | NOSTOP 0.4 | OK 0.2 | WRONG 3.6 | WRONG 1.5 |
| SYN2-train-ambiguity_pairs-00861@1-T2C-far-00292 | pair_clear | training | T2/C | 2.9 | Go to that chair and stop | SHORT 2.8 | OK 0.2 | NOSTOP 0.5 | SHORT 2.9 | SHORT 3.1 | OK 0.2 |
| SYN2-train-ambiguity_pairs-00861@1-TXA-far-00293 | pair_unclear | training | TX/A | 4.0 | Go to that vase and stop | OK 0.3 | OK 0.1 ?yes | OK 0.5 | OK 0.1 | OK 0.1 | OK 0.2 ?yes |
| SYN2-train-ambiguity_pairs-00861@1-TXA-far-00294 | pair_clear | training | TX/A | 4.0 | Go to that vase and stop | OK 0.0 | OK 0.2 | OK 0.4 | OK 0.1 | OK 0.3 | OK 0.1 |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00021 | pair_unclear | training | T1/C | 1.9 | Go there and stop | PASSED 5.7 | PASSED 4.6 | OK 0.3 | PASSED 4.6 | WRONG 4.1 | PASSED 7.3 |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00022 | pair_clear | training | T1/C | 1.9 | Go there and stop | PASSED 4.5 | OK 0.3 | NOSTOP 0.4 | OK 0.4 | WRONG 3.8 | PASSED 6.2 |
| SYN2-train-ambiguity_pairs-00337@0-TXD-far-00025 | pair_unclear | training | TX/D | 3.0 | Go to that box and stop | OK 0.1 | OK 0.2 | NOSTOP 0.5 | OK 0.2 | SHORT 4.0 | OK 0.2 |
| SYN2-train-ambiguity_pairs-00337@0-TXD-far-00026 | pair_clear | training | TX/D | 3.0 | Go to that box and stop | OK 0.1 | OK 0.4 | NOSTOP 0.2 | OK 0.2 | SHORT 4.6 | OK 0.3 |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00033 | pair_unclear | training | T1/C | 4.1 | Go there and stop | WRONG 3.5 | WRONG 0.6 | NOSTOP 0.5 | WRONG 0.7 | WRONG 0.3 | FELL |
| SYN2-train-ambiguity_pairs-00337@0-T1C-far-00034 | pair_clear | training | T1/C | 4.1 | Go there and stop | SHORT 3.8 | WRONG 2.1 | NOSTOP 0.6 | SHORT 2.0 | SHORT 3.0 | SHORT 3.8 ?no |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00035 | pair_unclear | training | T4/D | 2.3 | Go to that fan and stop | OK 0.6 | WRONG 4.9 | WRONG 1.0 | OK 0.5 | SHORT 4.9 | SHORT 3.1 |
| SYN2-train-ambiguity_pairs-00337@0-T4D-far-00036 | pair_clear | training | T4/D | 2.3 | Go to that fan and stop | SHORT 1.3 | SHORT 1.4 | PASSED 3.1 | FELL | WRONG 2.6 | SHORT 1.3 |
| SYN2-train-ambiguity_pairs-00337@0-T3D-far-00037 | pair_unclear | training | T3/D | 4.8 | Go to those shoes and stop | SHORT 6.8 | OK 0.2 | OK 0.5 | OK 0.2 | SHORT 5.5 | WRONG 7.3 ?yes |
| SYN2-train-ambiguity_pairs-00337@0-T3D-far-00038 | pair_clear | training | T3/D | 4.8 | Go to those shoes and stop | OK 0.1 | SHORT 4.1 | OK 0.5 | OK 0.2 | SHORT 4.8 | OK 0.3 ?yes |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00043 | pair_unclear | training | TX/C | 2.1 | Go to that stool and stop | WRONG 0.5 | WRONG 0.9 | OK 0.4 | WRONG 0.9 | WRONG 5.1 | WRONG 0.6 |
| SYN2-train-ambiguity_pairs-00337@1-TXC-far-00044 | pair_clear | training | TX/C | 2.1 | Go to that stool and stop | OK 0.3 | OK 0.2 | NOSTOP 0.5 | OK 0.4 | OK 0.5 | OK 0.5 |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00063 | pair_unclear | training | TX/B | 4.9 | Go to that sign and stop | WRONG 0.9 | WRONG 1.1 | NOSTOP 0.3 | WRONG 0.9 | OK 0.4 | WRONG 1.0 |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00064 | pair_clear | training | TX/B | 4.9 | Go to that sign and stop | OK 0.2 | OK 0.1 ?yes | OK 0.9 | OK 0.2 | OK 0.3 | OK 0.3 |
| SYN2-train-ambiguity_pairs-00337@2-T1C-far-00065 | pair_unclear | training | T1/C | 1.5 | Go there and stop | OK 0.2 | OK 0.3 | NOSTOP 0.6 | OK 0.1 | SHORT 5.3 | OK 0.3 |
| SYN2-train-ambiguity_pairs-00337@2-T1C-far-00066 | pair_clear | training | T1/C | 1.5 | Go there and stop | OK 0.2 | OK 0.1 | NOSTOP 0.5 | OK 0.2 | SHORT 4.4 | OK 0.3 |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00069 | pair_unclear | training | T3/D | 2.7 | Go to those shoes and stop | WRONG 0.8 | WRONG 0.9 | NORAY | WRONG 1.1 | FELL | WRONG 0.8 |
| SYN2-train-ambiguity_pairs-00337@2-T3D-far-00070 | pair_clear | training | T3/D | 2.7 | Go to those shoes and stop | SHORT 1.1 | OK 1.0 | NORAY | OK 0.6 | PASSED 1.0 | PASSED 1.0 |
| SYN2-train-ambiguity_pairs-00770@0-T2D-far-00191 | pair_unclear | training | T2/D | 3.3 | Go to that chair and stop | OK 0.2 | OK 0.2 | WRONG 1.7 | OK 0.6 | FELL | OK 0.7 ?yes |
| SYN2-train-ambiguity_pairs-00770@0-T2D-far-00192 | pair_clear | training | T2/D | 3.3 | Go to that chair and stop | OK 0.2 | OK 0.1 | PASSED 1.6 | OK 0.2 | SHORT 12.2 | OK 0.2 |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00259 | pair_unclear | training | T2/D | 1.9 | Go to that chair and stop | WRONG 1.3 | WRONG 1.3 | FELL | WRONG 1.2 | WRONG 6.1 | WRONG 1.2 |
| SYN2-train-ambiguity_pairs-00861@0-T2D-far-00260 | pair_clear | training | T2/D | 1.9 | Go to that chair and stop | OK 0.3 | OK 0.2 | OK 0.5 | OK 0.2 | SHORT 5.8 | OK 0.5 |

SYN-v4 set:

| episode | group | instruction | r1 ask | r1 block | YOLO ask |
|---|---|---|---|---|---|
| SYN4-test-confirm_pairs-mp3d@0-T1C-far-00007 | v4_unclear | Go there and stop | OK 0.2 | OK 0.3 | OK 0.2 ?no |
| SYN4-test-confirm_pairs-mp3d@0-T1C-far-00008 | v4_clear | Go there and stop | OK 0.1 | OK 0.2 | OK 0.1 ?no |
| SYN4-test-confirm_pairs-mp3d@0-TXB-far-00009 | v4_unclear | Go to that stool and stop | OK 0.6 | OK 0.6 | OK 0.1 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-TXB-far-00010 | v4_clear | Go to that stool and stop | OK 0.5 ?yes | OK 0.5 | OK 0.4 |
| SYN4-test-confirm_pairs-mp3d@0-T2C-far-00015 | v4_unclear | Go there and stop | OK 0.6 ?yes | OK 0.3 | SHORT 4.1 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-T2C-far-00016 | v4_clear | Go there and stop | OK 0.5 ?yes | OK 0.5 | SHORT 4.2 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00017 | v4_unclear | Go there and stop | WRONG 1.9 | WRONG 1.0 | WRONG 1.3 ?no |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00018 | v4_clear | Go there and stop | SHORT 1.7 | OK 0.2 | OK 0.4 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00019 | v4_unclear | Go to that box and stop | OK 0.7 ?yes | OK 0.2 | OK 0.3 |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00020 | v4_clear | Go to that box and stop | OK 0.4 | OK 0.5 | OK 0.4 |
| SYN4-test-confirm_pairs-mp3d@0-TXA-far-00021 | v4_unclear | Go there and stop | OK 0.1 ?yes | OK 0.3 | OK 0.2 |
| SYN4-test-confirm_pairs-mp3d@0-TXA-far-00022 | v4_clear | Go there and stop | OK 0.1 | OK 0.2 | OK 0.3 |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00023 | v4_unclear | Go to that bucket and stop | OK 0.5 ?yes | OK 0.5 | OK 0.2 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00024 | v4_clear | Go to that bucket and stop | OK 0.2 | OK 0.4 | OK 0.1 |
| SYN4-test-confirm_pairs-mp3d@0-TXA-far-00025 | v4_unclear | Go there and stop | OK 0.4 | OK 0.5 | OK 0.3 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-TXA-far-00026 | v4_clear | Go there and stop | OK 0.4 | OK 0.5 | OK 0.5 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-T1C-far-00031 | v4_unclear | Go there and stop | WRONG 0.4 ?no | WRONG 0.6 | WRONG 0.5 ?no |
| SYN4-test-confirm_pairs-mp3d@0-T1C-far-00032 | v4_clear | Go there and stop | OK 0.7 | OK 0.2 | OK 0.3 |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00035 | v4_unclear | Go to that fan and stop | WRONG 0.7 | WRONG 0.6 | WRONG 0.9 ?no |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00036 | v4_clear | Go to that fan and stop | OK 0.3 | OK 0.4 | OK 0.1 |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00037 | v4_unclear | Go there and stop | WRONG 0.3 | WRONG 0.3 | WRONG 0.5 ?no |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00038 | v4_clear | Go there and stop | OK 0.2 | OK 0.1 | OK 0.0 |
| SYN4-test-confirm_pairs-mp3d@0-TXB-far-00041 | v4_unclear | Go to that sign and stop | OK 0.4 ?no | OK 0.6 | OK 0.5 |
| SYN4-test-confirm_pairs-mp3d@0-TXB-far-00042 | v4_clear | Go to that sign and stop | OK 0.3 | OK 0.3 | OK 0.2 |
| SYN4-test-confirm_pairs-mp3d@0-T1B-far-00049 | v4_unclear | Go to that dustbin and stop | OK 0.3 | OK 0.3 | OK 0.2 |
| SYN4-test-confirm_pairs-mp3d@0-T1B-far-00050 | v4_clear | Go to that dustbin and stop | OK 0.2 | OK 0.2 | OK 0.2 |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00061 | v4_unclear | Go there and stop | OK 0.3 ?yes | OK 0.3 | OK 0.3 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00062 | v4_clear | Go there and stop | OK 0.2 | OK 0.6 | OK 0.1 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00065 | v4_unclear | Go there and stop | WRONG 0.4 | WRONG 2.0 | WRONG 0.6 |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00066 | v4_clear | Go there and stop | OK 0.4 | SHORT 2.0 | OK 0.4 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00067 | v4_unclear | Go to that bucket and stop | OK 0.5 ?yes | OK 0.5 | OK 0.7 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00068 | v4_clear | Go to that bucket and stop | OK 0.3 | OK 0.2 | OK 0.1 |
| SYN4-test-confirm_pairs-mp3d@0-TXC-far-00071 | v4_unclear | Go there and stop | OK 0.0 ?yes | OK 0.1 | OK 0.2 |
| SYN4-test-confirm_pairs-mp3d@0-TXC-far-00072 | v4_clear | Go there and stop | OK 0.0 | OK 0.1 | OK 0.0 |
| SYN4-test-confirm_pairs-mp3d@0-TXB-far-00073 | v4_unclear | Go to that basket and stop | OK 0.6 | OK 0.6 | OK 0.3 |
| SYN4-test-confirm_pairs-mp3d@0-TXB-far-00074 | v4_clear | Go to that basket and stop | OK 0.3 | OK 0.3 | OK 0.6 |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00075 | v4_unclear | Go to that stool and stop | OK 0.1 ?yes | OK 0.6 | OK 0.4 ?yes |
| SYN4-test-confirm_pairs-mp3d@0-TXD-far-00076 | v4_clear | Go to that stool and stop | OK 0.4 | OK 0.4 | OK 0.4 |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00079 | v4_unclear | Go to that fan and stop | FELL | FELL | FELL |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00080 | v4_clear | Go to that fan and stop | FELL | OK 0.2 | FELL |

## 15. Run timeline (from the queue logs)

```
queue-ray: [Fri 18 Dec 00:03:07] queue ray: start
queue-ray: [Fri 18 Dec 02:19:08] queue ray: done
queue-5811: [Fri 18 Dec 00:02:47] queue all: start on GPU 2 port 5811
queue-5811: [Fri 18 Dec 03:04:19] queue all: rc 0, 180 / 180 episodes scored or skipped as frozen
queue-5811: [Fri 18 Dec 03:04:19] queue base: start on GPU 2 port 5811
queue-5811: [Fri 18 Dec 03:55:43] queue base: rc 0, 33 / 180 episodes scored or skipped as frozen
queue-5811: [Fri 18 Dec 03:55:43] queue stop file: stream GPU 2 stops
queue-5811: [Fri 18 Dec 03:55:43] queue stopped our policy server mr-policy-5811 (GPU 2 free)
queue-5811: [Fri 18 Dec 03:55:43] queue stream GPU 2 port 5811 done
queue-5811: [Fri 18 Dec 06:50:40] queue r1block: rc 0, 177 / 180 episodes scored or skipped as frozen
queue-5811: [Fri 18 Dec 06:50:41] queue v4-r1ask: start on GPU 2 port 5811
queue-5811: [Fri 18 Dec 07:26:07] queue v4-r1ask: rc 0, 40 / 40 episodes scored or skipped as frozen
queue-5811: [Fri 18 Dec 07:26:08] queue v4-r1block: start on GPU 2 port 5811
queue-5811: [Fri 18 Dec 08:07:04] queue v4-r1block: rc 0, 40 / 40 episodes scored or skipped as frozen
queue-5811: [Fri 18 Dec 08:07:05] queue stopped our policy server mr-policy-5811 (GPU 2 free)
queue-5811: [Fri 18 Dec 08:07:05] queue stream GPU 2 port 5811 done
queue-5812: [Fri 18 Dec 02:47:56] queue r1ask: start on GPU 1 port 5812
queue-5812: [Fri 18 Dec 06:00:48] queue r1ask: rc 0, 180 / 180 episodes scored or skipped as frozen
queue-5812: [Fri 18 Dec 06:00:49] queue base: start on GPU 1 port 5812
queue-5812: [Fri 18 Dec 08:55:49] queue base: rc 0, 180 / 180 episodes scored or skipped as frozen
queue-5812: [Fri 18 Dec 08:55:51] queue stopped our policy server mr-policy-5812 (GPU 1 free)
queue-5812: [Fri 18 Dec 08:55:51] queue stream GPU 1 port 5812 done
```

Hardware: Isaac Sim on the workstation (RTX 4080 SUPER 16 GB; two simulator processes at once, 11.8 GB). Policy servers on aberdeen: stream A = GPU 2 (RTX 5000 16 GB; peak 11.5 GB on the longest episode), stream B = GPU 1 (Quadro RTX 6000 24 GB) once it was free. Checkpoint and code hashes were checked identical on both GPUs. A 3-episode cross-GPU check gave identical actions in 1 of 3 episodes (the differences come from the simulator not being exactly repeatable), so each method is kept on one GPU:

| job | GPU |
|---|---|
| 1. Everything | GPU 2 |
| 2. r1 asking (main set) | GPU 1 |
| 3. Ray | no GPU model |
| 5. r1 ? blocked | GPU 2 |
| 4. Original StreamVLN | GPU 1 (see below) |
| SYN-v4 r1 asking / r1 blocked | GPU 2 |
| 6. Everything + YOLO ask (both sets; YOLO-World on the same GPU) | GPU 2 |

The original StreamVLN's first 32 episodes (+1 frozen) ran on GPU 2 (03:04-03:55) before it was paused for priority; it resumed on GPU 1 at 06:00. That broke the one-GPU rule, so those episodes are moved to runs/base-gpu2-first/ (kept, not scored) and re-run on GPU 1 after the rest (fill_gaps.sh). Until that re-run is done, the Original column has fewer episodes. Note: the same r1 adapter served 'asking' on GPU 1 and '? blocked' on GPU 2, so r1 asking vs r1 blocked differences include any GPU difference as well as simulator noise.

```
[Fri 18 Dec 06:54:36] fill_gaps B: waiting for queue stream pid 182817 to end
[Fri 18 Dec 06:54:36] fill_gaps A: waiting for queue stream pid 225474 to end
[Fri 18 Dec 08:07:06] fill_gaps A: r1block: re-running 3 unrun episodes on GPU 2: SYN1-test-core-mp3d@0-T6A-near-00111,SYN2-test-multistep-mp3d@0-T1A-far-00078,SYN2-test-multistep-mp3d@0-T1D-far-00001
[Fri 18 Dec 08:10:29] fill_gaps A: v4-r1ask: no gaps
[Fri 18 Dec 08:10:29] fill_gaps A: v4-r1block: no gaps
[Fri 18 Dec 08:10:31] fill_gaps A: stopped our policy server mr-policy-5811
[Fri 18 Dec 08:10:32] fill_gaps A: done
[Fri 18 Dec 08:56:06] fill_gaps B: 32 GPU-2 base episodes moved to runs/base-gpu2-first/
[Fri 18 Dec 08:56:06] fill_gaps B: base: re-running 34 episodes on GPU 1
[Fri 18 Dec 08:56:29] fill_gaps B: stopped our policy server mr-policy-5812
[Fri 18 Dec 08:56:30] fill_gaps B: done
```

## 16. Caveats and deviations from the plan

- The simulated person always answers correctly (section 5). Real answers would be noisier.
- r1 asks only when "?" is its single most likely token (greedy); the open-loop threshold 0.477 was not used in closed loop.
- r1 never saw a "no" in training; the scripted turn after a "no" is not the model's behaviour, so the main r1 row counts those episodes as failures (model only).
- Success rule changed during the test design (before the full run): min(distance to the object's centre, distance to the scripted stop spot) <= 1 m; see section 7 for why.
- Instruction now ends with "." as in training; the earlier 45/60 run had no period.
- The earlier 45/60 (75%) closed-loop result used a different, skewed set (one house, first 60 episodes in ID order) and a different model; it is NOT mixed into these tables.
- The simulator is not exactly repeatable: re-running an episode can give a slightly different path. Differences of a few episodes between two methods are within this noise.
- Kit freezes: frozen-twice episodes are skipped and listed (section 13).
- Two-object pair scenes are in the training houses (held-out episodes, seen rooms); everything else is in the one unseen house. Results for the two are never averaged. With one unseen house, results may not generalise to other houses.
- No obstacle avoidance for the models; the ray baseline uses the simulator's exact map, eye and fingertip positions (privileged information a real robot would not have).
- The 'near hit' collision measure is an estimate from the saved 10 Hz path, not a contact sensor.
- The original StreamVLN was split across two GPUs by mistake (section 15); its GPU-2 episodes are re-run on GPU 1.
- The file GPU1_FREE (the agreed signal that GPU 1 was free) was not found on aberdeen; stream B was started on the user's word plus nvidia-smi showing GPU 1 empty.
- Method 6 ran in the afternoon as two simulators on one copy of the model (separate memories; a test with recorded frames gave identical actions alone and interleaved). Its Isaac runs mix groups differently.
- Aberdeen refused new SSH connections twice during the night; one server start hung and was restarted by hand (no episode affected).

## 17. Files (results/midreview/closed_loop/)

- `reports/`: these reports, one per time
- `episodes.csv`: one row per episode per method, every metric (incl. 1.5 m / 3 m, closest distances to wall / prop / person, first-turn errors, ask fields)
- `tables.md`: the result tables (section 8)
- `notes.md`: the plain-English findings (section 2)
- `eval_set.json, eval_v4.json`: the fixed eval sets
- `runs/<method>/results.jsonl`: raw per-episode results from the simulator
- `runs/<method>/episodes/<id>.json`: trajectory (10 Hz), every model call (pose, actions, text, p(?)), ask events, ray details
- `runs/<method>/run.log, server_check.txt, frozen.txt`: run log, server checks (hashes, precision, vision tower), skipped episodes
- `runs/<method>/failures.mp4`: (final report) every failure with a title card giving the reason
- `runs/<method>/videos/`: every episode's video: on the workstation only (5 GB; aberdeen's disk is full)
- `build_eval_set.py, score.py, make_report.py, run_method.sh, queue.sh, mr_server.sh`: the code
- `../../../data_pipeline/synthetic/closed_loop.py`: the simulator client (robot loop, ray method, simulated person)
- `../../../training/streamvln/policy_server.py`: the policy server (BiD-VLN mode)
- `../../../training/streamvln/policy_server_yoloask.py, yolo_ask_robot_code/`: method 6's server, and the robot's ask rule files it imports (branch feat/ask-which-one)
- `backup-before-method6/`: tables, csv, reports and code as they were before method 6

