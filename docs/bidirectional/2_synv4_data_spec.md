# SYN-v4: what to generate

For whoever runs the Isaac Sim generator (`data_pipeline/synthetic`, branch `systhetic-data`). Purpose: teach Roxy to face one object, ask "This one?", and walk to it after "yes". 15 Dec 2026.

## What is missing today

In the existing ask episodes the robot turns to the **middle** of the look-alike objects, asks "Do you mean the grey box or the blue box?", and the recording **ends there**. We need it to turn to **one** object, ask, get a "yes", and **walk there**.

## The episode types

| # | Category | Scene | Instruction | Right response | Train | Test |
|---|---|---|---|---|---|---|
| A | `confirm_pairs` | 2-3 objects of the **same** type, close together | "Go there and stop" or "Go to that chair and stop" | **Ask**, then walk | 500 | 40 |
| A' | `confirm_pairs` (twin) | The same scene, look-alikes moved far apart | Same as A | Walk, no question | 500 | 40 |
| B | `mixed_pairs` | 2 objects of **different** types, close together (chair next to a bin) | "Go there and stop" | **Ask**, then walk | 150 | 15 |
| B' | `mixed_pairs` (twin) | The same scene | "Go to that chair and stop" | Walk, no question | 150 | 15 |
| C | `colour_named` | 2 objects of the same type, different colours, close together | "Go to that **red** chair and stop" | Walk, no question | 200 | 20 |
| | **Total** | | | | **1,500** | **130** |

Why each one is needed:

- **A** is the behaviour we want. **A'** stops the model from asking every time.
- **B** covers "Go there" with a chair beside a bin. No existing data has this.
- **B' and C** teach that words can settle it. Without them the model would learn "two objects close together = always ask", even when you name the colour.

## Timeline of an ask episode (A and B)

| Step | Robot | Person |
|---|---|---|
| 1 | Stands still | Points and says the instruction (as today) |
| 2 | Turns on the spot until it faces **the target object** (not the middle), error under 5 degrees | Lowers the arm (as today) |
| 3 | Stands still 0.5 s, then the `ask` event: "This one?" | |
| 4 | Keeps standing still | 1.5-3 s later: the `answer` event with a yes |
| 5 | Stands still 0.5 s, then walks to the target and stops, as in a normal go episode | |

Rules:

- **No forward movement before the answer.** Turning only.
- The object it faces is always the one the person really points at.
- The answer is always a yes. Vary the words: "Yes", "Yes, that one", "Yeah", "Yep", "Correct".
- Do not generate "no" or "no answer". The robot's normal code handles those; the model never sees them.
- The paw does not need animating. The robot takes no picture while it raises its paw, so standing still is enough.

A', B' and C are normal go episodes. They only need the right scene and instruction.

## Scene settings

| Setting | Value |
|---|---|
| Angle between target and nearest other object, seen from the person | A, B, B', C: **3-9 degrees**. A': more than 25 degrees |
| Distance person to target | At least 2 m ("Go ..." only, no "Come ...") |
| Target visible at the start | Half yes, half no |
| Type A instruction | Half "Go there", half "Go to that (noun)" |
| Number of look-alikes in A | 1 extra object in 60%, 2 extra in 40% |
| Colours in C | Must differ, and exactly one object may match the words |
| Object types | All 12 (dustbin, chair, shoes, fan, broom, basket, bucket, stool, plant, box, sign, vase), about evenly |
| **First straight piece of the path** | **All types: heads within 7 degrees of the target.** See "Same view" below |
| Path to the target | 0.8-6 m, and walkable around the other objects |
| Pointing noise, people, arms, light, camera | Unchanged from SYN-v1 |
| Houses | Train: the 3 HM3D houses. Test: **only** `mp3d-17DRP5sb8fy` |

**Same view.** At the moment Roxy decides, an ask episode and its go twin must look in the same direction. In SYN-v1 they do not: ask episodes face the objects and go episodes face along their path, so 48 of the 64 test pairs have different headings. A model can then tell them apart by the direction alone, without looking at the objects. If the path of every episode starts straight toward the target, both twins turn to the same heading and only the scene differs.

The test house only had room for 64 pairs last time. If it cannot fit the test numbers, generate what fits. **Never fill up with training houses.**

## What must be saved

Everything SYN-v1 saves today, plus, for A and B:

```json
"response": "ask",
"confirm": {
  "target": "ph_metal_trash_can",      // the object it faces and walks to
  "candidates": ["..."],                // the other close objects
  "question": "This one?",
  "answer": "Yes, that one",
  "t_ask": 7.42, "t_answer": 9.61       // seconds from the start
}
```

Events in the bag: `ask` and `answer` on `/episode/event`, the question on `/voice/say`, the answer on `/stt/transcript`. Both members of a pair share one `pair_id`.

After conversion (`to_streamvln.py`) the question becomes action **4** in the action list, with one picture per action as before:

```
"actions": [-1, 3, 3, 3, 4, 1, 1, 1, 1, 2, 1]
                turn     ask  walk after the yes
```

## Code changes

| File | Change |
|---|---|
| `taxonomy.py` `finish()` | Ask episodes get the target's stop pose, path and face point, instead of the start position and `cluster_xy`. Add the `confirm` block |
| `taxonomy.py` sampler | New categories `mixed_pairs` (neighbour of another type, unnamed / named twins) and `colour_named` (colour in the instruction) |
| `driver.py` | New phase before the route: face the target, hold, wait for the answer, then drive |
| `sim_episode.py` | Write the `ask` and `answer` events; end the episode at the target, not at the question |
| `generate.py` | `SETS["v4"]` with the numbers above |
| `to_streamvln.py` | Insert action 4 at `t_ask`. Put SYN-v4 ask episodes in `train/`: today every train ask episode goes to `heldout_ask/` |

SYN-v1, v2 and v3 must come out exactly as before. Leave their settings alone.

## Checks

Before the full run, make about 20 episodes (`--scale 0.015`) and look at the previews. After the full run, check:

| Check | Must be |
|---|---|
| Forward steps before the ask | 0 in every episode |
| Heading error to the target at the ask | Under 10 degrees |
| Twins with the same opening turn (same number of 15 degree steps, same direction) | At least 90% of pairs |
| Target visible in the picture at the ask | At least 95% |
| Ask episodes that reach the target | At least 95%; leave out the rest |
| Exactly one action 4 in each A and B, none in A', B', C | 100% |
| Ask share of the training set | 650 of 1,500 (43%) |

## Run it (after the code change)

```bash
python data_pipeline/synthetic/generate.py plan --set v4 --out data/synthetic/SYN-v4
make synth-run SYNTH_OUT=data/synthetic/SYN-v4 WORKERS=2
make synth-summary SYNTH_OUT=data/synthetic/SYN-v4
python data_pipeline/synthetic/to_streamvln.py data/synthetic/SYN-v4 data/streamvln/SYN-v4
rsync -a data/streamvln/SYN-v4/ <aberdeen>:deictic/Diectic-VLA-FYP/data/streamvln/SYN-v4/
```

Use the conda env `env_isaaclab` for the Python commands. Time: plan for 8-16 hours, from SYN-v1's 30-40 s per episode. Ask episodes run a few seconds longer.
