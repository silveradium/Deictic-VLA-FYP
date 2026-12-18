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
