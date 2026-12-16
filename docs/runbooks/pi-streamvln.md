# StreamVLN on Roxy with only the Pi

Type an instruction on a web page and Roxy walks it with StreamVLN. No laptop bringup, voice or joystick: the Pi
runs everything on the robot side and reaches the model on the GPU server (Aberdeen) through an SSH tunnel.

```
browser ──HTTP──> Pi on Roxy ──────────────────────────────┐            Aberdeen
                  web     control page :8080               │            robot_server.py
                  nav     frames + text -> actions         ├─ SSH ────> 127.0.0.1:8001
                  camera  Orbbec      tunnel ──────────────┘            StreamVLN-7B
                  go2     WebRTC ──Wi-Fi──> Go2
```

StreamVLN sees one frame per 25 cm or 15 degrees walked (8 past + the current one) and answers with a plan of up to 4
steps, e.g. `→↑↑STOP`. The Pi carries out the whole plan on the Go2's odometry, then asks again. A STOP anywhere in a
plan ends the run there; so do 30 plans. If a move is blocked, the rest of its plan is dropped (a STOP still counts).

## Network

The Pi needs the Go2 and the internet at the same time, so put the Go2 on the same Wi-Fi as the Pi (STA mode, set in
the Unitree app). If the Go2 is in its own AP mode instead, the Pi needs an Ethernet cable for the internet.

## Once

On the Pi, in `.env`: `GO2_AES_KEY`, `GPU_SSH=user@host` (with `GPU_SSH_PORT` / `GPU_SSH_JUMP` if needed). Then:

```bash
make nav-setup       # controller from the NaVILA fork + a thin image on top of deictic/pi:humble
make nav-ssh-setup   # the Pi's key onto the GPU server; asks for your password there
```

## Each run

1. **Aberdeen.** The base model runs in a tmux session and stays up between runs (`make nav-up` and look at the
   StreamVLN light first). After a reboot there, or to move it to another card (`nvidia-smi`, the GPUs are shared):

   ```bash
   tmux kill-session -t pi-streamvln
   tmux new -d -s pi-streamvln "GPU=1 ~/deictic/pi-streamvln/start.sh"
   tail -f ~/deictic/pi-streamvln/server.log    # up at "ready on 127.0.0.1:8001", ~1 min
   ```

   `~/deictic/pi-streamvln` is a copy of `training/` from this branch, so it doesn't depend on
   the branch checked out in the repo there. 4-bit, 6.4 GB at rest and 8.2 at the
   peak, capped at 9 (`MEM_GB`) to leave room for other people's jobs; `BITS=16 MEM_GB=18` for fp16. Port 8001 = `GPU_SERVER_PORT`
   in the Pi's `.env`. No `--adapter`: the base model is the right one for plain instructions. The pointing
   adapters need other camera settings (`configs/robots/roxy_pi_nav.yaml`).

2. **Pi.** Switch the Go2 on and wait until it stands. Close the Unitree app, the Go2 takes one client.

   ```bash
   make nav-find-go2    # its IP: GO2_IP in .env
   make nav-up          # stops the data collection containers, starts this stack
   ```

3. **Browser**: `http://<pi>:8080`. All three lights green, then type an instruction. It starts as a **dry run**: the
   decisions appear, the robot stays still. Tick **Let the robot move** when they look sensible.

`make nav-down` stops it. Data collection again: `make pi-collect` in `~/projects/deictic-collect`.

## Check the robot before the model

With **Let the robot move** on, type `forward 50 cm, then turn left 90`. Lines made only of exact moves (`forward N
cm|m` up to 5 m, `turn left|right N`) run as typed, without StreamVLN, and the log shows what odometry measured once
the robot stood still. If that is about right, anything odd after it is the model.

Everything else goes to StreamVLN, and the page says which of the two is driving. StreamVLN follows descriptions of
what it sees ("Walk past the table to the door and stop"). It does not measure: distances and angles inside a
prompt mean little to it.

## What to expect from the model

The base model is not reliable at stopping. Measured 2026-12-12 on 30 synthetic "go to the X and stop" episodes
(SYN-v1 test/no_pointing, unseen house), following the recorded path and asking every 4 steps:

| | within 1 m of the goal | too early | never |
|---|---|---|---|
| only a STOP at the start of a plan counts (this stack until 2026-12-12) | 4 | 1 | 25 |
| **STOP anywhere in the plan (now)** | 15 | 6 | 9 |
| the same, asked in StreamVLN's own dialogue (`MODE=native`) | 11 | 1 | 18 |

- At the goal it answers `↑STOP` far more often than `STOP`, so expect it to end up to 25 cm further on.
- 4-bit is not the reason: unquantized (fp32, CPU), 53 of 60 plans were identical, and at the goal both said STOP in
  20 of 30.
- `MODE=native` answers in 0.7 s instead of 2 and stops early less often, but also misses more stops. To try it:
  `tmux new -d -s pi-streamvln "MODE=native ~/deictic/pi-streamvln/start.sh"` (kill the running one first). The Pi
  notices by itself. The two have not been compared on the robot.

Script and raw answers: `~/deictic/pi-streamvln/format_check.py`, `format_check.jsonl`, `format_cpu.jsonl` on Aberdeen.

## Stopping

- **STOP** on the page, or Esc. Sends the Go2's StopMove.
- Closing the page or losing its connection stops a moving robot after 3 s (`operator_timeout`).
- A failed or slow (30 s) model answer, a dead tunnel, or no camera or odometry for 0.5 s also holds it still.
- There is no obstacle avoidance here. Keep the Unitree remote in hand and space around the robot.
- The page has no login: anyone on that Wi-Fi can open it and drive the robot.

## When a light is red

| | |
|---|---|
| No camera | `make nav-logs S=camera`. USB drops are usually power: `robot/pi/README.md` |
| Go2 not connected | `make nav-find-go2`. Found, but the page says the Go2 is busy: close the Unitree app, the robot takes one client. Otherwise check `GO2_AES_KEY`. `make nav-logs S=go2`; it retries by itself |
| StreamVLN not reachable | `make nav-logs S=tunnel`. `Permission denied` or `Host key`: `make nav-ssh-setup`. Tunnel open but still red: `robot_server.py` is not running or still loading |
| Go2 at 0 Hz although it is on | The link died without the driver noticing: `docker restart roxy-nav-go2-1` |
| It only turns, or ignores the instruction | Look at the frames on the page, they are what the model got. The dome must not be in them: `orbbec_cut_bottom` |
