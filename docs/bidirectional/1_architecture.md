# BiD-VLN: Roxy checks before it walks

Architecture for sign-off, 15 Dec 2026. Replaces `architecture.html` / `architecture.pdf` (14 Dec), which planned a larger system. Nothing here is built or trained yet.

## What Roxy does

```
you point + "Go there and stop"
        |
  turn toward the target
        |
  take a fresh picture: is it clear which object?
        |                          |
       yes                         no
        |              face the most likely object
        |              raise a paw, say "This one?"
        |              listen for 10 seconds
        |                  |               |
        |                "yes"       "no" or silence
        |                  |               |
   walk to it and stop  <--+      turn back to you and
                                  wait for a new point
```

- Roxy asks only before its first forward step. Up to then it has only turned on the spot, so "go back to you" is a turn, not a walk.
- Answers are spoken. While asking, Roxy faces the object, so its camera cannot see a hand sign from you.
- "Stop" ends everything at once, as today. The joystick still overrides.

## Decisions made

| Topic | Decision |
|---|---|
| After "no" | Turn back, wait for you to point again |
| Answer | Spoken yes / no |
| Phrase | "This one?" with the paw |
| When it may ask | Only before the first forward step |
| Timeout | 10 s, counted from the end of the paw and the phrase |
| 796 synthetic ask episodes | Used for training (explained under Data) |
| Existing models | Not changed. BiD-VLN is a separate model, server and ROS node |

## What is new and what stays untouched

| | Stays as it is | New, separate |
|---|---|---|
| Weights | StreamVLN-7B, and every adapter in `runs/` | `runs/bidvln-r1-lora/`: starts as a copy of `streamvln-real-syn-lora`, then trains further |
| StreamVLN code | `~/deictic/StreamVLN` (never edited) | `training/bidvln/`: actions, dataset, trainer, evaluation, server |
| Server | `robot_server.py` on port 8001 | `training/bidvln/server.py` on port 5802 |
| Robot node | `navila_node` | `ros_ws/src/bidvln_node`. Bringup starts one of the two, never both |

Why start from `streamvln-real-syn-lora`: its first move is right in 85.9% of test episodes, against 53.3% for the base model, and it has already seen the real sessions.

## The model

The network does not change: same image encoder, projector, memory and Qwen2-7B decoder. It gets one more action.

| Action | Written as | Meaning |
|---|---|---|
| STOP | `STOP` | arrived |
| Forward | `↑` | 25 cm |
| Left / right | `←` `→` | 15 degrees |
| **Ask** | **`?`** | **not sure: check with the person** |

`?` is already one ordinary token in the tokenizer (id 30) with normal trained weights, like the arrows. No new tokens or embedding changes are needed. The prompt gets one extra sentence: `Before moving forward, ask the person (?) if it is unclear which object they mean.` The old plan's nine new tokens would have needed extra trained rows, because the empty rows in this checkpoint are zero.

**One episode, as the model sees it**

| Call | Input | Output |
|---|---|---|
| 1 | instruction + picture of you pointing | `→→→` |
| 2 | picture after the turn | `?` |
| | *Robot code: paw, "This one?", hears "yes"* | |
| 3 | `The person says: "yes".` + new picture | `↑↑↑↑` |
| ... | picture | `↑↑STOP` |

**Two rules that differ from StreamVLN**

1. **Fresh look.** StreamVLN picks four actions from one picture. BiD-VLN ends its answer when the opening turn is finished and takes a new picture before it may walk, ask or stop. In 148 of our 214 ambiguous test cases the target starts outside the picture, so it cannot judge from the first one. The rule applies to every training episode, so the layout gives no hint about the right answer. Cost: one extra model call at the start of most episodes.
2. **The yes is remembered.** StreamVLN clears its conversation every 32 steps. After a yes, the line `The person confirmed the object you were facing.` is added to the instruction each time the conversation is rebuilt.

**How "not sure" is measured.** At the first action that is not a turn, the server reads

```
p(ask) = p(?) / ( p(?) + p(↑) + p(STOP) )
```

and asks when it is above a threshold. The threshold is set after training, on pairs held out for that. It can be changed on the robot without retraining: lower asks more often, higher asks less. After a yes, `?` is blocked for the rest of the episode.

We have to train this. Today's best model has no usable doubt: on 214 clear / ambiguous pairs its uncertainty separates the two with AUROC 0.50, the same as a coin flip.

## The robot side (ordinary code, not learned)

| State | What happens | Next |
|---|---|---|
| ACT | Frame to the server, run the moves | `?` -> CONFIRM, `STOP` -> done |
| CONFIRM | Stand still, paw (sport command Hello, 1016), say "This one?" | LISTEN |
| LISTEN | 10 s, no wake phrase needed. Yes: yes, yeah, yep, correct. No: no, nope, wrong | yes -> ACT, no / silence -> RETURN |
| RETURN | Turn back to the heading Roxy had when you first pointed (odometry) | WAIT |
| WAIT | Say "Okay, show me again." Your next sentence starts a new attempt with a new picture | ACT |

Details that matter:

- An unclear answer does not count as yes. Roxy keeps listening until the 10 s are over.
- In WAIT, a full instruction replaces the old one. A short reply ("that one") reuses the old instruction with the new point.
- The paw goes straight to the robot. The existing `trick_node` cannot be used: it stops the navigation episode before every trick.
- The node listens to `stt/transcript` directly, because `wake_router` ignores a bare "yes" or "no".
- The microphone is muted while Roxy says "This one?", so it does not hear itself.
- Every picture is taken after the robot is standing level again.

## Data

| Set | Episodes | Teaches |
|---|---|---|
| SYN-v1 train + real sessions, as in the last run | 5,001 + 604 real (repeated 3x) | Normal navigation, so it does not get worse |
| SYN-v1 `heldout_ask` | 796 | **When** to ask |
| **SYN-v4, to be generated** (`2_synv4_data_spec.md`) | 1,500 | Facing one object, asking, and walking after "yes"; also when *not* to ask |

**What the 796 are.** Simulated scenes with two or three look-alike objects close together, where the right response is to ask. They were marked "not for training" because the earlier models had no way to ask. Using them is safe: final results come from a different house that is never trained on. One limit: there the robot turns to the *middle* of the objects, not to one of them. So we train only the "ask" label from them, not the turns.

SYN-v2 and SYN-v3 stay out of the first run. If navigation changes, we then know the new ask data caused it. They can be added in run 2.

## Training

Same recipe as `streamvln-real-syn`: 4-bit LoRA r 64 on the language model, image encoder frozen with StreamVLN's own weights, lr 1e-4, batch 8 by accumulation, 1 epoch. The decision (first walk, ask or stop) counts 4 times in the loss, for asking and for not asking. About 5 hours on an RTX 6000 or 7 to 8 hours on the free RTX 5000 (1,028 steps for r0).

Two runs:

- **r0**, now: without SYN-v4. Shows early whether the model can learn *when* to ask.
- **r1**, the real one: with SYN-v4.

## How we judge it

| Question | Test data | Pass |
|---|---|---|
| Does it ask at the right time? | 64 pairs, unseen house | AUROC of p(ask) at least 0.80 |
| Is it really looking at the objects? | Only pairs where both scenes have the same heading (16 in the unseen house, 67 in SYN-v2) | Reported next to the score above. Counting turns alone already gives 0.66 on the 64 pairs |
| Does it ask too often? | The 64 clear scenes of those pairs | At most 10% false asks |
| Is navigation still as good? | The last run's test sets (334 episodes) | First move within 2 points of 85.9% |
| Does it face the right object when asking? | SYN-v4 test | Reported |
| Does it arrive after "yes"? | SYN-v4 test, Isaac closed loop | Reported |
| Does it work in reality? | 30 real scenes (`3_real_ask_recording.md`) | Reported |

The threshold is set on the 150 SYN-v2 pairs, then adjusted with real scenes 1 to 10. No test scene is used for it.

## Order of work

1. You sign off this document.
2. Training code and evaluation, then r0.
3. In parallel: generator change, 20 trial episodes for you to look at, then all of SYN-v4. You record the real scenes.
4. r1, threshold, evaluation.
5. Server and robot node. Dry run first, then moving.

## Risks

- **Sim to real.** All ask examples are simulated. The real scenes measure the gap. They are too few to train on.
- **Right object.** Look-alikes are less than 10 degrees apart from where you stand, so the first guess will sometimes be wrong. That is what the question is for.
- **Stopping.** The current model stops in the right place in 49% of the S2/S3 real test episodes. BiD-VLN inherits this, and asking does not fix it.
