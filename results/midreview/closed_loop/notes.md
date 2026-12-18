## What the numbers say so far (plain English)

Updated 07:57. Status:
- Finished: everything (179), r1 asking (178), ray (180), SYN-v4 r1 asking (40).
- r1 blocked has 175 episodes; 3 were left unrun after repeated simulator freezes and are re-run on GPU 2
  after SYN-v4.
- SYN-v4 r1 blocked: 26/40 done.
- The original StreamVLN: 119/180 done. Its first 32 episodes, run on the wrong GPU, are re-run on GPU 1 at
  the end (section 15).

Numbers can still move by a few points.

**Main rule:** success = the robot says STOP within 1 m of the target, without falling. Training-house groups
and unseen-house groups are never averaged together.

1. **Fine-tuning works.** The original StreamVLN succeeds in about 1 of 4 finished episodes (31 of 120). Our
   fine-tuned models succeed in about 2 of 3 (everything 109/179, r1 asking 115/178, r1 blocked 117/175).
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
   - **SYN-v4 confirm pairs (unseen house, the kind of scene r1 was trained to ask in), r1 asking finished:**
     - Unclear scenes: it asked in 10 of 20 and got 2 "no"s; success 13/20 (65%) model only, 14/20 with the
       scripted recovery.
     - Clear scenes: it asked in only 2 of 20 and succeeded in 18/20 (90%).
     - So it asks mostly where it should.
     - r1 blocked on SYN-v4 so far: unclear 10/14 (71%), clear 12/12 (100%). Partial: compare when finished.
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
