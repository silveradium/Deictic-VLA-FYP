"""StreamVLN as a driving policy over HTTP, the way StreamVLN drives its own real Go2.

  python training/streamvln/policy_server.py --port 5801                                    # base model
  python training/streamvln/policy_server.py --port 5801 --adapter data/streamvln/runs/run2-syn-v1
  python training/streamvln/policy_server.py --port 5801 --replay data/streamvln/SYN-v1      # no model, see below
  STREAMVLN_DIR=../StreamVLN SIGLIP_DIR=../models/siglip-so400m-patch14-384 python training/streamvln/policy_server.py \
      --port 8001 --model ../models/StreamVLN-7B-realworld --precision fp16 --attn sdpa --mem-gb 9    # aberdeen

  POST /reset   {"instruction": "...", "episode_id": "..."}   new episode: memory cleared
  POST /act     body = one JPEG frame (RGB, 640x480)          -> {"actions": [1, 1, 3, 0], "text": ..., "generate_s": ...}
  GET  /health                                                 -> {"ok": true, ...}

Protocol and inference are those of third_party/StreamVLN/streamvln/http_realworld_server.py + streamvln_agent.py
(VLNEvaluator, used unedited): one frame per request; the model runs on it and returns its next actions (normally 4;
0 = STOP, 1 = forward 25 cm, 2 = left 15 deg, 3 = right 15 deg); the streaming memory (KV cache, history frames)
lives here between requests, and after STOP every request answers [0]. data_pipeline/synthetic/closed_loop.py is
the client in Isaac Sim; on Roxy it is navila_node (docs/runbooks/pi-streamvln.md), which picks this protocol when
/health says "protocol": "stream". Without an episode /act answers 409: after a restart the memory is gone, and the
robot has to stop instead of driving on without it.

The model is loaded exactly as eval_openloop.py loads it (4-bit, adapter, --vision), without its scoring patch.

--replay <converted data root>: no model. Each episode answers with its own ground-truth actions (from the
converted annotations, 4 per request, then STOP). Driving those open-loop through the controller gives the
ceiling of the closed-loop test: how often the recorded action sequence itself ends at the goal.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.stdout.reconfigure(line_buffering=True)


MAX_ANSWER_TOKENS = 32   # an answer is 4 symbols; VLNEvaluator's own limit is 10000, minutes if one ever ran away


def stub_unused_imports():
    """streamvln_agent.py imports these but a served VLNEvaluator never uses them: only Habitat setups have them."""
    import importlib.machinery
    import importlib.util
    import types
    for name, attr in (("quaternion", None), ("omegaconf", "OmegaConf"), ("depth_camera_filtering", "filter_depth")):
        if importlib.util.find_spec(name) is None:
            sys.modules[name] = types.ModuleType(name)
            sys.modules[name].__spec__ = importlib.machinery.ModuleSpec(name, None)   # transformers looks for it
            if attr:
                setattr(sys.modules[name], attr, None)


class ModelPolicy:
    def __init__(self, args):
        import numpy as np
        import torch
        sys.path.insert(0, str(HERE))
        if args.mem_gb:
            torch.cuda.set_per_process_memory_fraction(
                args.mem_gb * 2**30 / torch.cuda.get_device_properties(0).total_memory)
        stub_unused_imports()
        import eval_openloop as eo
        sys.path[:0] = [str(eo.STREAMVLN), str(eo.STREAMVLN / "streamvln")]
        import os
        os.chdir(eo.STREAMVLN)
        model, tok, _ = eo.load(args.model, args.adapter, args.bits, args.precision, args.attn, args.vision,
                                capture=False)
        base = model.get_base_model() if hasattr(model, "get_base_model") else model   # LoRA layers live in base
        base.reset(1)
        generate, dtype = base.generate, torch.float16 if args.precision == "fp16" else torch.bfloat16
        # VLNEvaluator casts the images to bf16, and the projector takes them in the precision they come in
        base.generate = lambda *a, images, **k: generate(
            *a, images=images.to(dtype), **{**k, "max_new_tokens": MAX_ANSWER_TOKENS})
        from streamvln.streamvln_agent import VLNEvaluator
        cam = {"fx": 461.3, "fy": 461.3, "cx": 320.0, "cy": 240.0}           # data_pipeline/synthetic/taxonomy.py CAMERA
        K = np.array([[cam["fx"], 0, cam["cx"], 0], [0, cam["fy"], cam["cy"], 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)
        self.ev = VLNEvaluator({"camera_intrinsic": K}, model=base, tokenizer=tok,
                               args=argparse.Namespace(num_frames=32, num_future_steps=4, num_history=8))
        self.instruction, self.done = "", False

    def reset(self, instruction, episode_id):
        self.ev.reset_memory()
        self.instruction, self.done = instruction, False

    def act(self, rgb):
        """http_realworld_server.eval_vln: 4 agent steps per frame, the model runs on the first."""
        if self.done:
            return [0], "", 0.0
        actions, text, gen = [0, 0, 0, 0], "", 0.0
        for _ in range(4):
            a, g, out = self.ev.step(0, rgb, self.instruction, run_model=(self.ev.step_id % 4 == 0))
            if a is not None:
                actions, text, gen = list(a), out, g
            self.ev.step_id += 1
        import torch
        torch.cuda.empty_cache()   # PyTorch keeps freed blocks otherwise, on a card other people's jobs share
        if 0 in actions:
            self.done = True
        return actions, text, gen


class ReplayPolicy:
    def __init__(self, args):
        self.gt = {}
        for ann in Path(args.replay).glob("*/*/annotations.json"):
            for e in json.loads(ann.read_text()):
                self.gt[e.get("meta", {}).get("episode_id") or e["video"]] = e["actions"][1:] + [0]
        print(f"[replay] {len(self.gt)} episodes' ground-truth actions from {args.replay}")
        self.queue, self.done = [], False

    def reset(self, instruction, episode_id):
        if episode_id not in self.gt:
            raise KeyError(f"no ground truth for {episode_id}")
        self.queue, self.done = list(self.gt[episode_id]), False

    def act(self, rgb):
        if self.done or not self.queue:
            self.done = True
            return [0], "replay", 0.0
        chunk, self.queue = self.queue[:4], self.queue[4:]
        if 0 in chunk:
            self.done = True
        return chunk, "replay", 0.0


def main():
    import eval_openloop as eo
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=5801)
    ap.add_argument("--model", default=str(eo.DEFAULT_MODEL))
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--vision", default="checkpoint", choices=["checkpoint", "siglip"])
    ap.add_argument("--bits", type=int, default=4, choices=[4, 8, 16])
    ap.add_argument("--precision", default="bf16", choices=["bf16", "fp16"])   # fp16: Turing cards (aberdeen)
    ap.add_argument("--attn", default="flash_attention_2", choices=["flash_attention_2", "sdpa"])
    ap.add_argument("--mem-gb", type=float, default=0, help="cap on this process's GPU memory (shared cards); 0 = none")
    ap.add_argument("--replay", default=None, help="converted data root: answer with ground-truth actions, no model")
    args = ap.parse_args()
    if args.adapter:
        args.adapter = str(Path(args.adapter).resolve())
    args.model = str(Path(args.model).resolve())
    if args.replay:
        args.replay = str(Path(args.replay).resolve())
    t0 = time.time()
    policy = ReplayPolicy(args) if args.replay else ModelPolicy(args)
    info = {"ok": True, "adapter": args.adapter, "vision": args.vision, "replay": args.replay,
            "model": args.model, "bits": args.bits, "protocol": "stream"}
    episode = {"instruction": None}
    print(f"[server] ready in {time.time() - t0:.0f} s on port {args.port}: {info}")

    class Handler(BaseHTTPRequestHandler):
        def _send(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send(info if self.path == "/health" else {"error": "unknown path"}, 200 if self.path == "/health" else 404)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            try:
                if self.path == "/reset":
                    d = json.loads(body)
                    policy.reset(d["instruction"], d.get("episode_id", ""))
                    episode["instruction"] = d["instruction"]
                    print(f"[server] reset {d.get('episode_id', '')}: {d['instruction']}")
                    self._send({"ok": True})
                elif self.path == "/act" and episode["instruction"] is None:
                    self._send({"error": "no episode: POST /reset first (the server was restarted?)"}, 409)
                elif self.path == "/act":
                    import numpy as np
                    from PIL import Image
                    rgb = np.asarray(Image.open(io.BytesIO(body)).convert("RGB"))
                    t = time.time()
                    actions, text, gen = policy.act(rgb)
                    print(f"[server] act -> {actions} ({time.time() - t:.2f} s)")
                    self._send({"actions": actions, "text": text, "generate_s": round(gen, 3)})
                else:
                    self._send({"error": "unknown path"}, 404)
            except Exception as e:   # noqa: BLE001  (report to the client, keep serving)
                import traceback
                traceback.print_exc()
                if self.path == "/act":
                    episode["instruction"] = None   # the dialogue is half written: start over
                self._send({"error": repr(e)[:500]}, 500)

        def log_message(self, *a):
            pass

    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main()
