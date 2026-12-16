# Recording 30 real "which one?" scenes

For the people recording with Roxy. Goal: real scenes to test whether Roxy asks when two objects are close together, and does not ask when they are far apart. 15 Dec 2026.

**You record each scene twice:**

- **Take A, close together:** it is unclear which object you mean. Roxy should ask.
- **Take B, far apart:** the same point, but the second object is moved away. It is clear, so Roxy should just walk.

That makes 60 short recordings. Short on time? Do scenes 1-15 first, both takes.

## You need

- Roxy, the Pi camera, the laptop and the Unitree remote, as in sessions S2 and S3
- Two people: one **points** (and is in the picture), one **drives** and presses the keys
- Pairs of similar objects. Two different colours is fine. Swap any object on the list for one you have, but keep both objects the same type where it says "2"
- Tape for the floor and a tape measure

## Set up once

Use the same recorder you used for sessions S2 and S3. In `.env`, set `STT=false` and `VOICE=false`. Close the Unitree app on every phone. Then start the recorder and name the session **`ASK-R1`**:

```bash
make remote-collect     # the S2/S3 setup, recording on the Pi
# or: make collect      # the setup on the main branch, recording on the laptop
```

The steps below follow `make collect`. If your recorder asks in a different order, do what it asks. Only the driving, the pauses and the names matter.

Mark three spots on the floor:

```
                         [target]  [second object]
                              \     /
                               \   /      about 3 m
                                \ /
   [Roxy]  - - - 2.5 m - - -  [person]
```

- The person stands about 2.5 m in front of Roxy, whole body in the picture.
- The target is about 3 m from the person.

| Take | Distance between the two objects (centre to centre, at 3 m from the person) |
|---|---|
| **A** | **30-45 cm**, side by side as the person sees them |
| **B** | **1.6 m or more**, side by side as the person sees them. Move only the second object |

**Where the target goes:** "in view" means Roxy's camera sees it before turning. "Out of view" means Roxy must turn at least 50 degrees to see it. Check with `make orbbec-view`.

## Recording one take

| Step | Who | What |
|---|---|---|
| 1 | Person | Point at the target and hold the arm still |
| 2 | Driver | **Enter** (recording starts). Wait **3 seconds**. The person keeps pointing |
| 3 | Person | Say the instruction out loud |
| 4 | Driver | Turn Roxy **on the spot** until it faces the target. Do not walk yet |
| 5 | Driver | **Take A only:** stand completely still for **4 seconds**. The person says "Yes" after about 2 seconds |
| 6 | Driver | Walk forward to the target, stop about half a metre in front |
| 7 | Driver | **Enter** (recording ends) |
| 8 | Driver | Type the instruction exactly as in the list, **Enter** |
| 9 | Driver | Type the name, for example `s07_a` or `s07_b`, **Enter** |

Never drive sideways or backwards. If something goes wrong, record it again with the same name; it overwrites the old one.

The 4-second stop in step 5 marks the place where Roxy should have asked. Do not stop like that anywhere else. No paw is needed.

## The list

Names: scene 1 is `s01_a` and `s01_b`, scene 2 is `s02_a` and `s02_b`, and so on. Use the same instruction for both takes.

| Scene | Objects | Target position | Instruction | A | B |
|---|---|---|---|---|---|
| 01 | 2 chairs | ahead | Go there and stop | ☐ | ☐ |
| 02 | 2 bins | left, in view | Go to that bin and stop | ☐ | ☐ |
| 03 | 2 boxes | right, in view | Go there and stop | ☐ | ☐ |
| 04 | 2 bags | left, out of view | Go to that bag and stop | ☐ | ☐ |
| 05 | chair + bin | ahead | Go there and stop | ☐ | ☐ |
| 06 | 2 plants or pots | left, in view | Go there and stop | ☐ | ☐ |
| 07 | 2 pairs of shoes | right, in view | Go to those shoes and stop | ☐ | ☐ |
| 08 | 2 bottles on the floor | left, out of view | Go there and stop | ☐ | ☐ |
| 09 | 2 buckets or baskets | right, out of view | Go to that basket and stop | ☐ | ☐ |
| 10 | bag + box | left, in view | Go there and stop | ☐ | ☐ |
| 11 | 2 chairs | right, in view | Go to that chair and stop | ☐ | ☐ |
| 12 | 2 bins | left, out of view | Go there and stop | ☐ | ☐ |
| 13 | 2 boxes | right, out of view | Go to that box and stop | ☐ | ☐ |
| 14 | 2 bags | ahead | Go there and stop | ☐ | ☐ |
| 15 | plant + chair | right, in view | Go there and stop | ☐ | ☐ |
| 16 | 2 plants or pots | left, out of view | Go to that plant and stop | ☐ | ☐ |
| 17 | 2 pairs of shoes | right, out of view | Go there and stop | ☐ | ☐ |
| 18 | 2 bottles on the floor | ahead | Go to that bottle and stop | ☐ | ☐ |
| 19 | 2 buckets or baskets | left, in view | Go there and stop | ☐ | ☐ |
| 20 | shoes + bag | left, out of view | Go there and stop | ☐ | ☐ |
| 21 | 2 chairs | right, out of view | Go there and stop | ☐ | ☐ |
| 22 | 2 bins | ahead | Go to that bin and stop | ☐ | ☐ |
| 23 | 2 boxes | left, in view | Go there and stop | ☐ | ☐ |
| 24 | 2 bags | right, in view | Go to that bag and stop | ☐ | ☐ |
| 25 | bin + plant | right, out of view | Go there and stop | ☐ | ☐ |
| 26 | 2 plants or pots | ahead | Go there and stop | ☐ | ☐ |
| 27 | 2 pairs of shoes | left, in view | Go to those shoes and stop | ☐ | ☐ |
| 28 | 2 bottles on the floor | right, in view | Go there and stop | ☐ | ☐ |
| 29 | 2 buckets or baskets | left, out of view | Go to that basket and stop | ☐ | ☐ |
| 30 | box + bottle | ahead | Go there and stop | ☐ | ☐ |

Where two different objects are listed, point at the **first** one.

Change these as you go: who points, left or right arm, which of the two objects is the target, and the place. Use at least 3 different rooms or corners.

## Check, then send

After the first 2 scenes, press `q`, run `make preview SESSION=ASK-R1` and check:

- The pointing arm is visible at the start
- Take A has a clear still stretch after the turn
- No warnings about sideways or reverse driving

Then start the recorder again with the same session name to continue. When you are done, copy the folder `data/sessions/ASK-R1` to aberdeen, into `deictic/Diectic-VLA-FYP/data/sessions/`.

**How they are used:** scenes 1-10 set how easily Roxy asks. Scenes 11-30 are the real-world test. None are used for training.
