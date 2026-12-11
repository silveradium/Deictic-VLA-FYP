# Gesture injection study

Which way of showing a pointing gesture lets NaVILA go where the person points? Every method gets
the same data, the same LoRA settings and the same number of steps. Only the way the gesture reaches
the model changes. Branch `exp/injection-study`, built on `data/deictic-finetune`
(read `docs/finetune_plan.md` first: export, training and evaluation are reused from there).

Status (2026-12-07): data side (`data_pipeline/injection/`), training and evaluation over the methods
(`training/jobs/injection.sh`, `training/injection_report.py`) and the annotation sheets are written.
Run on aberdeen with S1-R1, seed 0, 2026-12-10: see Results. The 23-episode eval set does not
separate the methods. RGB-D waits for depth: the recorder and the export do not write it yet (see RGB-D).

What the sample showed (MediaPipe "full" models; the workstation runs "heavy"):

- Estimated bearing vs oracle: median error 1.5 degrees with the real intrinsics, 8 of 9 within 30.
  The miss is ep_047 (target behind Roxy, arm raised towards the camera): the ray never comes down to the floor and MediaPipe
  underestimates how far back it points (-109 vs -165).
- The camera is ~0.7 m above the floor (0.65-0.79 from the feet, whatever the focal length), so that
  is the fallback height. The focal length matters more: +-80 px moves bearings
  by 5-9 degrees. Now read from `/orbbec/color/camera_info` (fx 461.35, cx 323.9): the assumption was
  within 0.1%.
- Hand Landmarker is unreliable at 2-3 m: the index finger is 3-20 px, half the raw detections are
  false hands away from the wrist. The GIVE-style ray uses the hand only when it agrees with the
  pose (wrist close, finger at least 6 px, within 45 degrees of the forearm), else the forearm ray:
  11 of 26 frames used the hand. Report this rate with the result.
- For targets behind Roxy the 2D overlays carry little: the hand is at the top edge of the crop and
  the ray leaves the frame at once. Expect the text and RGB-D arms to beat them there.

## Methods

Each method is a transform of the exported `deictic/` set into `deictic_<method>/` (same records,
same split, same mirrored copies). Visual methods change only the pointing frames (the 2-4 frames at
the front of each history); the frame at go and the drive frames stay as recorded. Text methods
change only the instruction. RxR records are never touched, so RxR stays the "no gesture" case.

| # | Method (`<method>`) | What the model gets |
|---|---|---|
| 1 | Raw RGB (`raw`) | the export as it is (the current pipeline) |
| 2 | MediaPipe ray overlay (`give_ray`) | GIVE-style: hand skeleton (21 Hand Landmarker points) and the index-finger ray, base -> tip direction, drawn from the fingertip to the frame edge |
| 3 | Eye-fingertip, 2D (`eye_tip_2d`) | a line from the eye midpoint through the index fingertip (Pose Landmarker), drawn to the frame edge |
| 4 | Eye-fingertip + depth (`eye_tip_rgbd`) | the same ray lifted to 3D with depth, intersected with the floor, projected back: ray drawn to the hit point and the hit point marked; an arrow at the frame edge when the hit point is out of view. Depth sessions only |
| 5 | Highlighted hand (`highlight`) | everything outside a padded box around the pointing hand and forearm darkened to 50% |
| 6 | Text, estimated bearing (`text_est`) | instruction + "The person is pointing about 40 degrees to your left." Bearing from MediaPipe, below |
| 7 | Text, true bearing (`text_oracle`) | the same sentence, bearing from the odometry (upper bound) |
| 8 | Text, true bearing, odometry-updated (`text_oracle_odom`) | per record: "The target is now about 10 degrees to your left.", the bearing minus what Roxy has turned so far |

Text rules, shared by 6-8 so only the number's source differs: rounded to the nearest 5 degrees;
under 5 degrees -> "straight ahead"; 175 degrees or more -> "behind you". Nothing is added when the
episode has no gesture (language-only and person-not-pointing episodes of the new sessions), or when
MediaPipe finds no pointing arm (method 6).

What fails is kept, not filtered: a frame where MediaPipe finds no pointing arm stays raw in methods
2-5. Detection rates per method are part of the result, since a method that often fails to fire is
worse at being legible.

### Pointing arm

Pose Landmarker (heavy) on each pointing frame. The pointing arm is the one with the straighter elbow
and the wrist furthest from its shoulder; it counts as pointing when the elbow angle is over 120
degrees and the wrist is at least 0.6 forearm lengths away from the hip (thresholds tuned on the
sample, listed in the config). Hand Landmarker runs on an upscaled crop around that wrist, because a
hand 3 m away is only ~20 px in a 512 px frame and the full-frame palm detector misses it. Without a
hand, method 2 falls back to Pose's wrist -> index direction and says so in its report.

### Estimated bearing (method 6), RGB only

The frames are 512 x 512 centre crops, so the camera intrinsics from `/orbbec/color/camera_info` are
moved to the crop first (offset by the cropped margin, scaled by 512 / side, mirrored for `_flip`
episodes).

1. Pose world landmarks give the body in metres, hip-centred, camera-aligned (x right, y down, z away).
2. The body's position in the camera frame, `t`, is the least-squares solution of the pinhole equations
   over the visible landmarks: for each landmark `(u - cx)(Z + tz) = fx (X + tx)` and the same for `v`,
   linear in `t`. No camera height or person height is assumed.
3. Ray: from the eye midpoint `E` through the index fingertip `F`, both `+ t`.
4. Floor: the plane at the person's lowest visible heel/foot (y down), so the floor comes from the
   person standing on it. If the feet are out of view, the camera height in the config is used.
5. Hit point `T` = where the ray meets the floor. If the ray points level or up, `T` is 5 m along its
   horizontal direction.
6. Bearing = `atan2(-T_x, T_z)` (left positive), median over the pointing frames that fired.

The robot's centre is ~0.25 m behind the camera; the config has that offset (default 0).

### True bearing (methods 7, 8)

No target positions were recorded, so the oracle is the leading turn from the odometry: the signed
turn before the first forward step (`first turn deg` in `export_report.json`, negated for `_flip`).
It is what the driver did, so it partly copies the first label. That is acceptable for an upper bound;
it is not acceptable anywhere else, and the report says so.

Method 8: for record k, `bearing_k = bearing - (sum of signed turns in records 0..k-1)`. Once Roxy
faces the target, the bearing stays ~0 while walking, because the oracle target is straight down the
new heading. This is the paper's ego-motion point in miniature: the same gesture, re-expressed in the
current frame. Live, navila_node would take the yaw from /odom instead of the summed labels.

### RGB-D (method 4)

Same steps as the estimated bearing, with `E`, `F` and the feet taken from the aligned depth image
(median of a 5 x 5 window, invalid depth skipped) instead of the pinhole fit. Then the ray and `T` are
projected back into the frame and drawn. Needs the new sessions recorded with depth. The recorder does
not record depth yet: `recorder.topics` in `configs/robots/roxy.yaml` needs the aligned depth and its
camera_info, and the Pi needs `PI_DEPTH=true` on a 5 A supply (`robot/pi/README.md`).

Method 4 is trained and compared on the depth sessions only, against method 3 on the same episodes.
It is reported separately and never mixed into the main table: different data, different arm.

## Fairness

| Kept equal | Value |
|---|---|
| Data | the same exported episodes and split (seed 0), the same mirrored copies |
| Mix | `deictic*2 + rxr_replay`, 2,000 English-only RxR records (whole trajectories, seed 0) |
| Steps | 1 epoch = 209 optimizer steps on S1-R1 (scales with the data, equal across methods) |
| LoRA | r16 / alpha 32 / dropout 0.05 on the LLM, 4-bit NF4 base, vision tower and projector frozen, lr 1e-4 cosine |
| History | 8 frames, `vlnce_frame_sampling`. It always samples frame 0, and the pointing frames come first, so every method keeps the first pointing frame |
| Seed | 0 for every method; seed 1 as well for the top two (by first-decision direction accuracy) |

RxR English only: `rxr_replay.py` gets a language filter and the replay set is rebuilt. The run of
2026-11-04 (`deictic-s1r1-lora`) used the unfiltered set, so Raw RGB is trained again with the rest.

## Evaluation

| Model | Input | What it answers |
|---|---|---|
| base | each method's eval set | zero-shot: which representation a pretrained VLA can read untrained |
| adapter of method m | method m's eval set | the main result |
| adapter of method m | method m's eval set, pointing frames dropped | how much the answer depends on the gesture frames (text methods keep their text) |
| base, every adapter | RxR English eval (300 records) | plain language, no pointing: nothing regressed |

Metrics are the existing ones (`training/eval_navila.py`): first decision (direction correct,
angle error), then every record (action type, exact answer, angle and distance error, stop
recall/precision). Each comes with a 95% bootstrap interval over episodes, and methods are compared
pairwise on the same episodes (McNemar on first-decision direction). With 23 eval episodes one episode
is 4.3 points; the intervals will be wide, and the report must not rank methods whose intervals
overlap heavily.

Breakdowns of the first decision:

| Field | S1-R1 | New sessions |
|---|---|---|
| target in frame / out of frame | annotation sheet | Shot List: target direction vs the crop's field of view |
| distance band (near / mid / far) | annotation sheet | Shot List `Distance` |
| candidates close together | annotation sheet | Shot List category C4 |
| target | annotation sheet | Shot List `Target object` |
| turn group, named, verb | `export_report.json` | same |
| gesture / no gesture / not pointing | all gesture | Shot List category C6 / C7 |

The annotation sheet is `data/annotations/<session>.csv` (one row per episode uid), filled by hand
from a contact sheet (pointing frame + last frame per episode). New sessions join the Shot List on
session folder + episode number.

## Running it

Everything starts from a list of sessions, so adding sessions means running the same commands again.

```
workstation   make injection-models                    once: MediaPipe heavy pose + hand models
              make injection-data SESSIONS="S1-R1 S2-R1 S3-R1" DEPTH_SESSIONS="S2-R1 S3-R1"
                 export -> English RxR replay (rebuilt only if needed) -> every method -> injection_sheet.jpg
                 -> deictic_depth + its eye_tip_2d / eye_tip_rgbd sets -> annotation sheets
                 -> $DATA_DIR/injection_mix.tar
              look at navila_mix/injection_sheet.jpg; fill data/annotations/<session>.csv from
              navila_mix/annotate_<session>.html and commit it
laptop        injection_mix.tar -> aberdeen, untar into data/navila_mix; git pull there
aberdeen      make injection-check                     sets comparable, RxR English (no GPU)
              make injection-train                     7 methods, seed 0
              make injection-eval                      base zero-shot per method, each adapter on its own input
              make injection-report                    ../runs/inj-report/report.md + top2.txt
              SEEDS=1 METHODS="$(cat ../runs/inj-report/top2.txt)" make injection-train
              SEEDS="0 1" make injection-eval && make injection-report
              SRC=deictic_depth METHODS="eye_tip_2d eye_tip_rgbd" make injection-train injection-eval
              make injection-report                    RGB-D table appears
```

New sessions: a fresh export changes the records, so start a new set of runs with `PREFIX=inj2` (all
the commands above take it) rather than mixing runs trained on different data. Finished runs and
saved answers are skipped, so an interrupted step is simply started again.

Top two for the second seed: best adapter first-decision direction (then angle error), oracles left
out, since the seeds are there to separate the methods that compete with each other.

Rough cost on aberdeen with S1-R1: 7 trainings x 1.5 h + 2 seed-1 trainings, about 14 h; evaluation
(7 base runs of 92 records, 9 adapters x 92 x 2 + 300 RxR) about 5-6 h.

## Results (S1-R1, seed 0)

Run on aberdeen 2026-12-08 to 2026-12-10: 7 methods trained (seed 0), then `make injection-eval` and
`make injection-report` (full report: `../runs/inj-report/report.md`). Evaluation ran in 4-bit
(`EVAL_EXTRA="--precision 4bit"`, adapter applied unmerged) because no card had ~20 GB free. RGB-D
(method 4) and seed 1 were not run.

| method | base, first dir | adapter, first dir | angle err | action type, all | first dir, pointing frames dropped | RxR action type |
|---|---|---|---|---|---|---|
| raw | 8.7 | 95.7 [87-100] | 2.7 | 80.4 | 82.6 | 76.7 |
| give_ray | 8.7 | 95.7 [87-100] | 2.7 | 82.6 | 65.2 | 76.3 |
| eye_tip_2d | 8.7 | 95.7 [87-100] | 3.4 | 80.4 | 52.2 | 76.0 |
| highlight | 4.3 | 95.7 [87-100] | 4.1 | 81.5 | 47.8 | 76.3 |
| text_est | 4.3 | 95.7 [87-100] | 3.4 | 78.3 | 91.3 | 75.7 |
| text_oracle (oracle) | 4.3 | 95.7 [87-100] | 2.0 | 79.3 | 95.7 | 76.0 |
| text_oracle_odom (oracle) | 4.3 | 100.0 [100-100] | 0.0 | 84.8 | 95.7 | 76.7 |

Percent of 23 eval episodes (one episode = 4.3 points); 95% bootstrap interval in brackets; angle
error in degrees. RxR action type of the base model: 72.3 (300 records).

What it shows:

- Fine-tuning works: zero-shot the base model turns the right way on 4-9% of first decisions, every
  adapter on 96-100%.
- The methods cannot be ranked on this set. Every non-oracle adapter gets the same 22 of 23 first
  decisions right; the one miss for all of them is `S1-R1_ep_001`, the only "straight" episode
  (they turn right 15 degrees; only `text_oracle_odom` goes forward). Every pairwise McNemar test
  has p = 1.00.
- The task is mostly solvable without the gesture. With the pointing frames dropped, raw still gets
  82.6%: the adapter largely reads the direction from the scene or route, not the arm. The drawn
  overlays lose the most (highlight 47.8, eye_tip_2d 52.2, give_ray 65.2), so those adapters lean
  on the pointing frames more.
- The dropped-frames column is not a gesture test for the text methods: the bearing sentence stays
  in the prompt, so their 91-96% says nothing about the frames. Use `noperson` / `blind`
  (`training/eval_navila.py`) for a like-for-like check.
- The frame at go is kept when the pointing frames are dropped, and it can still show the arm held
  out, so even for the visual methods that column overstates how little the gesture is needed.
- No forgetting: on RxR every adapter scores 75.7-76.7% action type against 72.3% for the base model.
- The set is easy in a specific way: 19 of 23 targets are out of frame, and on those all adapters are
  100%. Only 4 targets are in frame, and the 75% there is the same miss (`ep_001` is one of them):
  too few to say anything.

The report picks `give_ray` and `raw` for seed 1, but that is a tie-break among five methods tied at
95.7%, not a ranking. Before spending GPU time on seeds, the comparison needs a harder or larger eval
set (more in-frame targets, straight-ahead targets, the new sessions) and a gesture-removed variant
that applies to every method.

## Open

- Thresholds for "is pointing" were tuned on 9 episodes; check injection_sheet.jpg on the full set.
- Camera -> robot centre offset (config `robot_centre_behind_m`, 0 now): measure on Roxy.
- Depth: the recorder's topic list, then the export writing `deictic_depth/depth/<uid>/NNNN.png`
  (uint16 mm, aligned to colour, cropped and resized like the frames, mirrored for _flip). The
  augmentation already reads that layout.
- The eval split is random episodes of the same rooms. A held-out location (the plan's test room)
  needs the export to split by session; not done.
