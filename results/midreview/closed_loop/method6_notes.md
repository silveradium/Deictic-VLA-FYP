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
