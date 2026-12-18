# Closed-loop test: BiD-VLN r1 with a lower ask threshold (0.15)

Written Sat 19 Dec 2026, 03:15. New run: 180/180 main episodes and 40/40 SYN-v4 episodes scored. Success = STOP within 1 m, no fall, the model's own work (an episode saved by the scripted turn after a "no" counts as a fail).

## Findings

1. **The lower threshold made it ask more, but it did not succeed more.** Asks went from 19 to 34 in 216 episodes. Success was 137/216 (main + SYN-v4) against 146/216 for r1 asking and 151/216 with "?" blocked. Against r1 asking, 11 episodes succeed only in the new run and 20 only in the old one (sign test p = 0.15), so this is not proof that it got worse. Where neither run asked, the split is already 9 to 14, which is simulator noise.
2. **The extra asks were mostly unnecessary.** Of the 19 asks caused by the threshold, 17 got a "yes" (the robot already faced the right object) and 2 a "no". Compared with r1 asking, those 19 episodes gained 1 success and lost 2.
3. **It asks more in clear scenes too.** Two objects + SYN-v4 clear: 4 to 10 of 50. Unclear: 15 to 21 of 50. The threshold raises both by the same amount, so it does not separate them better in closed loop.
4. **The model does not use a "no".** There were 7 "no" answers. Each time the script turned the robot to the right object, and in 5 of the 7 the model still walked to the wrong one. This fits the gap in the training data, which had no "no" episodes.

## Caveats

- One run per episode. Gaps of 1-3 episodes per group mean nothing.
- The r1 model was not retrained. It has never seen a "no" in training.
- The threshold 0.15 was picked on SYN-v4 calibration pairs, not on these episodes. Only this one value was tested.
- 17 episodes (9 main, 8 SYN-v4) were thrown away and run again, because the simulator had run out of GPU memory and drew damaged pictures. They were chosen by the error in the log, not by their result; the old files are in runs/damaged-r1ask-low.
- r1 asking ran its main set on GPU 1, the new run on GPU 2 (same model, same settings). No videos were recorded.
- 4 of the 180 main episodes are left out of the comparison because an earlier run has no result for them.

## Success, on the episodes all three runs finished

| group | r1 asking, as before ("?" must be the top choice) | r1 with "?" blocked | **r1, ask threshold 0.15 (new)** |
|---|---|---|---|
| core in view | 26/30 (87%) | 26/30 (87%) | 27/30 (90%) |
| core out of view | 14/27 (52%) | 14/27 (52%) | 14/27 (52%) |
| long horizon | 10/20 (50%) | 13/20 (65%) | 9/20 (45%) |
| multistep | 14/24 (58%) | 12/24 (50%) | 12/24 (50%) |
| no pointing | 15/15 (100%) | 13/15 (87%) | 14/15 (93%) |
| two objects, clear | 21/30 (70%) | 23/30 (77%) | 22/30 (73%) |
| two objects, unclear | 15/30 (50%) | 17/30 (57%) | 13/30 (43%) |
| **all main** | 115/176 (65%) | 118/176 (67%) | 111/176 (63%) |
| SYN-v4 clear | 18/20 (90%) | 19/20 (95%) | 16/20 (80%) |
| SYN-v4 unclear | 13/20 (65%) | 14/20 (70%) | 10/20 (50%) |
| falls (main + SYN-v4) | 15/216 (7%) | 18/216 (8%) | 17/216 (8%) |

## How often it asked

| group | r1 asking, as before ("?" must be the top choice) | **r1, ask threshold 0.15 (new)** | of those only because of the threshold |
|---|---|---|---|
| core in view | 0/30 (0%) | 2/30 (7%) | 2 |
| core out of view | 0/27 (0%) | 0/27 (0%) | 0 |
| long horizon | 0/20 (0%) | 1/20 (5%) | 1 |
| multistep | 0/24 (0%) | 0/24 (0%) | 0 |
| no pointing | 0/15 (0%) | 0/15 (0%) | 0 |
| two objects, clear | 2/30 (7%) | 5/30 (17%) | 5 |
| two objects, unclear | 5/30 (17%) | 8/30 (27%) | 3 |
| **all main** | 7/176 (4%) | 16/176 (9%) | 11 |
| SYN-v4 clear | 2/20 (10%) | 5/20 (25%) | 4 |
| SYN-v4 unclear | 10/20 (50%) | 13/20 (65%) | 4 |

## What the answer was, and how the episode ended

"Yes" = the robot was facing the right object when it asked. After a "no" the test turns it to the right one by script.

| run | asks | yes | no | succeeded after a yes | succeeded after a no (scripted turn) |
|---|---|---|---|---|---|
| r1 asking, as before ("?" must be the top choice) | 19 | 16 | 3 | 16/16 (100%) | 1/3 (33%) |
| **r1, ask threshold 0.15 (new)** | 34 | 27 | 7 | 20/27 (74%) | 2/7 (29%) |

## Episode by episode

| new run against | episodes | only the new run succeeds | only the earlier run succeeds |
|---|---|---|---|
| r1 asking, as before ("?" must be the top choice): all | 216 | 11 | 20 |
| r1 asking, as before ("?" must be the top choice): where the new run asked | 34 | 2 | 5 |
| r1 asking, as before ("?" must be the top choice): where neither asked (simulator noise) | 180 | 9 | 14 |
| r1 with "?" blocked: all | 216 | 11 | 25 |
| r1 with "?" blocked: where the new run asked | 34 | 1 | 6 |
| r1 with "?" blocked: where neither asked (simulator noise) | 182 | 10 | 19 |

## Unclear scenes that ended at the wrong object

| run | unclear scenes | wrong object | of those without a question |
|---|---|---|---|
| r1 asking, as before ("?" must be the top choice) | 50 | 18 | 16 |
| r1 with "?" blocked | 50 | 14 | 14 |
| **r1, ask threshold 0.15 (new)** | 50 | 16 | 9 |

## Every ask caused by the threshold

| episode | group | ask score | answer | success | earlier run (asking) |
|---|---|---|---|---|---|
| SYN1-test-core-mp3d@0-T4A-far-00177 | core | 0.2147 | yes | yes | success |
| SYN1-test-core-mp3d@0-TXA-far-00163 | core | 0.2268 | yes | yes | success |
| SYN1-test-long_horizon-mp3d@0-T0A-far-00043 | long_horizon | 0.1551 | yes | no: stopped 2.9 m from the target (needs 1 m) | fail |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00063 | pair_unclear | 0.2991 | yes | no: stopped at the wrong object (ph_wet_floor_sign), 0.9 m from the target | fail |
| SYN2-train-ambiguity_pairs-00337@2-TXB-far-00064 | pair_clear | 0.4571 | yes | yes | success |
| SYN2-train-ambiguity_pairs-00770@0-T2A-far-00134 | pair_clear | 0.4805 | yes | yes | success |
| SYN2-train-ambiguity_pairs-00770@0-T5C-far-00122 | pair_clear | 0.1624 | yes | yes | success |
| SYN2-train-ambiguity_pairs-00861@0-T4A-far-00251 | pair_unclear | 0.1571 | yes | yes | success |
| SYN2-train-ambiguity_pairs-00861@0-T4A-far-00252 | pair_clear | 0.2006 | yes | yes | success |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00289 | pair_unclear | 0.3311 | yes | no: stopped at the wrong object (ph_plastic_broom), 1.8 m from the target | fail |
| SYN2-train-ambiguity_pairs-00861@1-T4C-far-00290 | pair_clear | 0.1993 | yes | no: stopped at the wrong object (ph_plastic_broom), 2.1 m from the target | fail |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00065 | v4_unclear | 0.3057 | no | no: stopped at the wrong object (nv_office_trashcan_01), 0.3 m from the target | fail |
| SYN4-test-confirm_pairs-mp3d@0-T1A-far-00066 | v4_clear | 0.272 | yes | yes | success |
| SYN4-test-confirm_pairs-mp3d@0-T2C-far-00015 | v4_unclear | 0.3576 | yes | yes | success |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00018 | v4_clear | 0.2553 | yes | yes | fail |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00061 | v4_unclear | 0.4397 | yes | no: stopped 1.4 m from the target (needs 1 m) | success |
| SYN4-test-confirm_pairs-mp3d@0-T4A-far-00062 | v4_clear | 0.1551 | yes | no: stopped 1.1 m from the target (needs 1 m) | success |
| SYN4-test-confirm_pairs-mp3d@0-T4D-far-00035 | v4_unclear | 0.4513 | no | no: stopped at the wrong object (nv_pedestal_fan_a02), 0.6 m from the target | fail |
| SYN4-test-confirm_pairs-mp3d@0-TXB-far-00010 | v4_clear | 0.4805 | yes | yes | success |
