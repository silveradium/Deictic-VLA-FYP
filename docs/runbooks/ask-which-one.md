# "This one?": Roxy asks when it isn't clear which object you mean

No training and no extra data. After the opening turn, YOLO-World (an open-vocabulary detector) looks for the
object you named. If it sees two or more, Roxy raises a paw and asks before it takes a step.

```
"Hey Roxy, go to that chair"
   StreamVLN turns Roxy towards where you point
   before the first step forward: stand still, 3 pictures to YOLO-World
      one chair (or none found)  -> walks on, no question
      two or more chairs         -> faces the likeliest one, raises a paw, "This one?"
            "yes"                -> walks to it
            "no"                 -> faces the next one and asks again
            "no" to all, or 10 s of silence -> turns back to you, "Okay, show me again."
```

- "Yes" and "no" need no "Hey Roxy". In a loud hall, type them in the dashboard's text box.
- "Stop" and the joystick work as always.
- If the detector can't be reached, Roxy walks without asking, and the log says so.

| You say | Roxy asks when |
|---|---|
| "go to that chair" | two chairs are anywhere in view |
| "go to that yellow bin" | two bins are in view, unless exactly one is yellow |
| "go there" | another object of the same kind is within 25° of the one ahead, or any other object within 10° |
| "come here", "turn left", "go to the chair on the left" | never |

## Set up, once

**Workstation:** `make detect-setup` (already done on aberdeen), then open port 5802 the way 5801 is open
(`sudo ufw allow in on tailscale0 to any port 5802 proto tcp`).

**Laptop:** get this branch, run `make build-ros` (the ROS code is inside the image), and set in `.env`:

```
POLICY=streamvln
ASK=true
DETECTOR_URL=http://<workstation Tailscale IP>:5802
CAMERA=orbbec
STT=true
VOICE=true      # without it Roxy raises the paw but says nothing
```

With an SSH tunnel instead of Tailscale, both URLs are `127.0.0.1`:
`ssh -N -L 5801:127.0.0.1:5801 -L 5802:127.0.0.1:5802 <workstation>`

## Every demo

1. Workstation, two terminals: `make demo-gpu POLICY=streamvln` and `make detect-gpu`. Together they need about 14.5 GB; they fit on GPU 1
   next to the server on port 8001, as long as nobody else is using it (`nvidia-smi`).
2. Laptop: `make navila-health` and `make detect-health`.
3. Laptop: `make demo-site` (dry run). With two chairs in front of Roxy, say "Hey Roxy, go to that chair". The
   dashboard shows the picture with both chairs boxed, and "This one?".
4. `make down`, then `make demo-site MOTION=1`, joystick in hand.

## Staging it

- **Use two chairs.** They are by far the most reliable: found in 28 of 28 recorded chair scenes. Sofas are as good,
  then potted plants and bins. Avoid books, helmets and doors.
- Put both chairs where Roxy sees them after its turn: 2 to 3 m away, 0.5 to 1.5 m apart.
- For the "it doesn't ask when it's clear" half of the demo, take the second chair out of view completely. A chair
  in the background counts.
- Prefer "go to that chair" to "go there". In a full room "go there" asks often (about 1 in 4 recorded scenes).

## Tuning

`configs/robots/roxy.yaml`, `navila_node`, `ask_*`. It applies on the next start, without a rebuild. Asks too often:
raise `ask_conf`, or for "go there" `ask_place_conf`, or lower the two gaps. Misses a second object: lower `ask_conf`.
With `CAMERA=go2`, the field of view (`ask_hfov_go2_deg`) is a guess, so Roxy may not face the object exactly.

## How it was checked

`python -m pytest tests/test_ask.py` runs the real node with a simulated robot. The detector and the decision were
run on every S2/S3 recording, and the node with both real models on nine of them. **It has not run on Roxy yet:** the
paw's timing (`ask_paw_time`), the microphone hearing a short "yes", and the turn to face an object need a try there.
