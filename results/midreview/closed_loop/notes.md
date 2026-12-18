## What the numbers say so far (plain English)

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
