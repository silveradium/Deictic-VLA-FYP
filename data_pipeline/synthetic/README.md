# Synthetic pointing episodes (Isaac Sim)

Episodes shaped like the real `make collect` ones, generated in simulation: a person stands in front of the Go2 in a
scanned house, points (at a free spot, a placed object or a door) and says the instruction; the robot then walks there
with real legged physics while everything is recorded. The real collection taxonomy is kept and extended
(more places, people, objects, ambiguity, long routes); nothing is re-collected.

| | |
|---|---|
| Places | HM3D v0.2 example scans (Matterport) + Habitat's free MP3D scan, one environment per storey (7 now); triangle-mesh colliders, baked-light textures |
| People | 21 NVIDIA digital humans (Isaac 5.1 `People/DH_Characters`, 78-joint skeleton with fingers), work gear hidden; IK pointing (eye-finger alignment, palm-down hand, index out, fingers curled), head turns to the target then the robot, jaw moves while speaking, idle sway; waving / idle for "not pointing" |
| Objects | 40 props: the real targets (dustbin incl. a green one, monobloc chairs, boots, standing fans, brooms in 4 colours) + baskets, buckets, stools, plants, boxes, signs, vases (Poly Haven CC0 + NVIDIA assets); scan doors (HM3D / MP3D annotations) |
| Robot | Isaac Go2 articulation (PhysX, CPU), legs from an RL walking policy driven by velocity commands (`go2_policy.py`, from go2-highrise-sim) |
| Camera | Orbbec Gemini 335 colour as on Roxy: 640x480, fx 461 (69.5 x 55 deg), 15 Hz, 0.68 m above the floor; rendered at 2x and downsampled |
| Driving | scripted operator like the real episodes: turn on the spot, walk forward, no strafing or reversing (`driver.py`) |

## Taxonomy (`taxonomy.py`)

- **condition** T0 floor spot, T1 dustbin, T2 chair, T3 shoes, T4 standing fan, T5 broom (+ distractor brooms of
  other colours), T6 door, TX other objects
- **block** A in view + gesture, B in view + gesture + name, C out of view + gesture, D out of view + gesture + name
- **distance** near (target within ~1 m of the person) -> "Come ...", far (> 2 m) -> "Go ..."
- **wording** exactly the real one: "Come here and stop", "Go there and stop", "Come/Go to that <noun> and stop",
  "Go to those shoes and stop"; no paraphrases (augmentation later)
- **categories** (sim targets): core 3000, long horizon 1000 (4.5-14 m routes), ambiguity 1500 (2-3 candidates,
  labelled from geometry: second candidate < 10 deg from the pointing line = ambiguous -> the robot turns to them,
  stops and asks "Do you mean the red broom or the blue broom?" on `/voice/say`; > 25 deg, or a name that singles
  one out -> go; ask / go balanced), person present not pointing 300 ("Go to the <noun> and stop"), test 500 on an
  unseen scan (MP3D) incl. 100 clear / ambiguous pairs (same person, robot, target; only the distractors move)
- **horizon** every episode is tagged short (< 2 m), medium (2-4.5 m) or long (>= 4.5 m)
- **timeline** the arm is up and held >= 3 s before the robot moves (the VLA's gesture window), the instruction is
  said while pointing (0.3 s / word), the arm comes down 0.8-1.5 s after the robot starts; events in the bag

## Run it

```bash
make synth-setup                     # once: mcap writer into .deps (the conda env env_isaaclab is not modified)
make synth-assets                    # once: props -> USD + catalog (+ lineup image), MP3D scan, storey caches
make synth-episode CATEGORY=ambiguity SEED=3        # one episode in the GUI (follow view + robot camera window)
make synth-episode SPEC=data/synthetic/SYN-v1/train/core/ep_000012/spec.json   # replay a planned one
make synth-plan                      # all specs (~6,300) + chunks -> data/synthetic/SYN-v1 (SCALE=0.01 to try)
make synth-run WORKERS=2             # headless, resumable, stops below 40 GB free, keeps the machine awake
make synth-summary                   # counts + dataset README
```

One Isaac process runs a chunk (~30 episodes, one environment, one person: Kit crashes when a skinned person is
removed from a live stage). On the RTX 4080: ~30-40 s per episode once loaded, 2 workers in parallel.

## Output (`data/synthetic/SYN-v1/`)

```
README.md  summary.json  manifest.jsonl  plan/  logs/
train/{core,long_horizon,ambiguity,no_pointing}/ep_NNNNNN/      each folder = a session for make export
test/{core,long_horizon,ambiguity,ambiguity_pairs,no_pointing}/ep_NNNNNN/
  ep_NNNNNN_0.mcap, metadata.yaml   rosbag2 (mcap): the real recorder's topics + depth + commands + speech
  episode.json                      as the real one + t_go + taxonomy fields + synthetic block
  gt.json.gz                        spec, result, 50 Hz trajectory; per frame: robot / camera pose, person
                                    keypoints (3D + image, visible or not), target and props in the image
  spec.json  contact.jpg  topdown.png  [preview.mp4 every 20th]
```

| Topic | Type | Rate | vs the real bags |
|---|---|---|---|
| `/orbbec/color/image_raw/compressed` (+ `camera_info`) | CompressedImage JPEG | 15 Hz | same; centred principal point, no distortion |
| `/orbbec/depth/image_raw` (+ `camera_info`) | Image 16UC1 mm, 320x240, registered | 5 Hz | extra |
| `/odom`, `/tf`, `/imu`, `/go2_states`, `/joint_states` | as the Go2 driver | 50 Hz | real ~18 Hz (joint_states 1 Hz) |
| `/tf_static` | map -> odom, base_link -> orbbec_link -> optical | once | + map and the camera mount |
| `/scan` | LaserScan, base_link, 361 beams | 10 Hz | PhysX rays at 0.15 / 0.35 / 0.60 m |
| `/cmd_vel_out` | Twist | 50 Hz | the operator's command (empty in the real bags) |
| `/stt/transcript` | String | once | the instruction, when the sentence ends |
| `/voice/say` | String | once | ask episodes: the robot's question |
| `/episode/event` | String (JSON) | | start, point_start, point_held, speech_start, speech_end, go, point_end, ask, end |

Checked: the fine-tune branch's `deictic_export` reads synthetic sessions unchanged (labels from odometry, lag 0 s,
t_go from episode.json, no problems).

## Files

`taxonomy.py` specs, `props.py` + `prepare_assets.py` objects, `scene_prep.py` + `scene_geom.py` environments,
`characters.py` + `human.py` the person, `sim_episode.py` the simulator (one scene, many episodes), `run_batch.py`
one chunk, `generate.py` plan / run / summary, `run_episode.py` one episode (GUI), `driver.py`, `go2_policy.py`,
`bag.py` + `msgdefs.json` the rosbag writer, `preview.py`, `look.py`, `glb_io.py`.

## Known limits

- 7 environments (3 HM3D example scans by storey + 1 MP3D): far fewer than the 50+ the plan asks for. More need the
  HM3D (or MP3D) download token from Matterport; then `scene_prep.py` + the scan conversion add them.
- Camera position along the body (0.20 m ahead of centre) and pitch (0) are guesses: the real bags have no
  base -> camera transform.
- No speech audio (the transcript and the speech timing are in the bag).
