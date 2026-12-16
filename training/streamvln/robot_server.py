"""StreamVLN behind NaVILA's HTTP API, so navila_node drives the real Go2 with it unchanged.

  CUDA_VISIBLE_DEVICES=0 python training/streamvln/robot_server.py --adapter ../runs/streamvln-s1r1-vstop-lora

  GET  /health -> {"ok": true, "num_frames": 9, ...}
  POST /act    {"instruction": str, "frames": [base64 jpeg, ...]}  (oldest first, last = current view)
            -> {"text": "The next action is turn left 30 degree.", "raw": "←←↑STOP", "actions": [2, 2, 1, 0], ...}

Carry out all of "actions" (0 stop, 1 forward 25 cm, 2 / 3 left / right 15 deg), as navila_node does. "text" is only
their first run: enough for the S1-R1 adapters, whose training answers are a single run, but the base model answers
with a plan, and at the goal that is nearly always "↑STOP". With "text" alone the STOP is lost: on 30 synthetic test
episodes (2026-12-12) it would have stopped within 1 m of the goal in 4, with "actions" in 15.

For the adapters of training/streamvln_lora.py (runs/streamvln-s1r1-*). The model, prompt and decoding are
eval_vla.StreamVLN's, the code those adapters were scored with. The base model works too. Not for adapters of
train_lora.py / train_study.py: those stream one frame per 4 actions, see policy_server.py.

Frames: 9 = 8 of history + the current one. For 9 frames or more the client's sampling picks the same frames
as mix_common.resample_exact does in training. Shorter histories arrive padded with black frames, which
StreamVLN never saw in training: they are dropped here.

Listens on localhost only (there is no authentication): reach it through an SSH tunnel.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TRAINING = Path(__file__).resolve().parents[1]
ROOT = TRAINING.parents[1]
NUM_FRAMES = 9
ACTIONS = {"STOP": 0, "↑": 1, "←": 2, "→": 3}  # StreamVLN's action ids


def decode_frames(encoded: list[str]) -> list:
    """RGB PIL images, without the client's black padding at the front."""
    from PIL import Image
    frames = [Image.open(io.BytesIO(base64.b64decode(f))).convert("RGB") for f in encoded]
    while len(frames) > 1 and max(hi for _, hi in frames[0].getextrema()) < 8:
        frames.pop(0)
    return frames


def make_handler(model, info: dict):
    import torch

    class Handler(BaseHTTPRequestHandler):
        def _send(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._send(info)
            else:
                self._send({"error": "unknown path"}, 404)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.path != "/act":
                return self._send({"error": "unknown path"}, 404)
            try:
                d = json.loads(body)
                frames = decode_frames(d["frames"])
                instruction = d["instruction"].strip().rstrip(".!")  # the training instructions end without one
                t0 = time.time()
                raw = model.answer("nav", instruction, frames)
                latency = time.time() - t0
                peak, held = torch.cuda.max_memory_allocated() / 2**30, torch.cuda.memory_allocated() / 2**30
                torch.cuda.empty_cache()  # PyTorch keeps freed blocks otherwise: 6 -> 12 GB within 15 requests
                actions = [ACTIONS[s] for s in re.findall("|".join(ACTIONS), raw)]
                if not actions:
                    # streamvln_to_navila would turn this into "forward 25 cm": on a robot, fail instead (it stops)
                    raise ValueError(f"no action in the model's answer: {raw!r}")
                text = model.to_navila(raw)
            except Exception as e:  # noqa: BLE001  (navila_node stops the robot on an error)
                traceback.print_exc()
                return self._send({"error": repr(e)[:500]}, 500)
            print(f"[robot_server] {latency:.2f}s  {len(frames)} frames  {instruction!r}: {raw!r}  "
                  f"[{held:.1f} GB, peak {peak:.1f}]", flush=True)
            self._send({"text": text, "raw": raw, "actions": actions, "latency_s": latency})

        def log_message(self, *a):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default=str(ROOT / "models" / "StreamVLN-7B-realworld"))
    ap.add_argument("--adapter", type=Path, help="omit for the base model")
    ap.add_argument("--siglip", default=str(ROOT / "models" / "siglip-so400m-patch14-384"))
    ap.add_argument("--streamvln", type=Path, default=ROOT / "StreamVLN")
    ap.add_argument("--bits", type=int, choices=(4, 16), default=16, help="4 = nf4 language model, 16 = fp16")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--mem-gb", type=float, default=float(os.environ.get("MEM_GB", 0)),
                    help="cap on this process's GPU memory, for a card shared with other people's jobs; 0 = none")
    args = ap.parse_args()
    if args.adapter and not (args.adapter / "adapter_config.json").exists():
        sys.exit(f"no adapter in {args.adapter}")

    sys.path.insert(0, str(TRAINING))
    import torch
    from eval_vla import StreamVLN
    if args.mem_gb:
        torch.cuda.set_per_process_memory_fraction(args.mem_gb * 2**30 / torch.cuda.get_device_properties(0).total_memory)
    model = StreamVLN(args.model, args.adapter, 0, args.siglip, args.streamvln.resolve(), bits=args.bits)
    info = {"ok": True, "model": Path(args.model).name, "precision": "4bit" if args.bits == 4 else "fp16", "num_frames": NUM_FRAMES,
            "adapter": args.adapter.name if args.adapter else None}
    server = HTTPServer(("127.0.0.1", args.port), make_handler(model, info))
    print(f"[robot_server] ready on 127.0.0.1:{args.port}: {info}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
