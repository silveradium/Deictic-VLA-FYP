"""YOLO-World over HTTP, for Roxy's "This one?" check (ros_ws/src/navila_node/navila_node/ask.py). Nothing is trained.

  python scripts/yoloworld_server.py --weights ../models/yolo-world/yolov8x-worldv2.pt --port 5802    (`make detect-gpu`)

  POST /detect?classes=chair,person[&conf=0.2]   body = one JPEG  -> {"size": [w, h], "ms": 21.0,
                                                  "boxes": [{"name": "chair", "conf": 0.93, "xyxy": [x0, y0, x1, y1]}]}
  GET  /health                                                    -> {"ok": true, ...}

The object names come with each request (open vocabulary); the last few sets stay encoded. Listens on DETECT_HOST
(default 0.0.0.0, like the policy servers of the live demo). There is no authentication: keep the port closed except
on tailscale0, or set DETECT_HOST=127.0.0.1 and use an SSH tunnel.
"""

import argparse
import json
import os
import sys
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import cv2
import numpy as np

MAX_BODY, MAX_CLASSES, CACHE = 8 << 20, 64, 32


class Detector:
    def __init__(self, weights, device):
        from ultralytics import YOLOWorld
        self.model = YOLOWorld(weights).to(device)
        self.device = device
        self.text = OrderedDict()  # class names -> their text embeddings
        self.current = None

    def set_classes(self, classes):
        if classes == self.current:
            return
        net = self.model.model
        if classes in self.text:
            self.text.move_to_end(classes)
            # as YOLOWorld.set_classes, without running the text encoder again
            net.txt_feats, net.model[-1].nc = self.text[classes], len(classes)
            net.names = list(classes)
            if self.model.predictor:
                self.model.predictor.model.names = list(classes)
        else:
            self.model.set_classes(list(classes))
            self.text[classes] = net.txt_feats
            if len(self.text) > CACHE:
                self.text.popitem(last=False)
        self.model.predictor = None  # it keeps its own copy of the names
        self.current = classes

    def __call__(self, bgr, classes, conf):
        self.set_classes(classes)
        r = self.model.predict(bgr, conf=conf, device=self.device, verbose=False)[0].boxes
        return [{"name": classes[int(c)], "conf": round(p, 3), "xyxy": [round(v, 1) for v in box]}
                for c, p, box in zip(r.cls.tolist(), r.conf.tolist(), r.xyxy.tolist())]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--weights", required=True)
    ap.add_argument("--port", type=int, default=5802)
    ap.add_argument("--device", default="cuda:0")
    args = ap.parse_args()
    host = os.environ.get("DETECT_HOST", "0.0.0.0")
    sys.stdout.reconfigure(line_buffering=True)
    detector = Detector(args.weights, args.device)
    detector(np.zeros((480, 640, 3), np.uint8), ("chair",), 0.2)  # warm up: the first real request is fast
    info = {"ok": True, "detector": os.path.basename(args.weights), "device": args.device}

    class Handler(BaseHTTPRequestHandler):
        timeout = 10  # s: a client that stalls must not block the next one

        def reply(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            ok = self.path == "/health"
            self.reply(info if ok else {"error": "unknown path"}, 200 if ok else 404)

        def do_POST(self):
            url = urlparse(self.path)
            n = int(self.headers.get("Content-Length", 0))
            if url.path != "/detect" or not 0 < n <= MAX_BODY:
                self.close_connection = True
                return self.reply({"error": "POST one JPEG to /detect"}, 400)
            try:
                img = cv2.imdecode(np.frombuffer(self.rfile.read(n), np.uint8), cv2.IMREAD_COLOR)
                q = parse_qs(url.query)
                classes = tuple(c.strip() for c in q.get("classes", [""])[0].split(",") if c.strip())
                if img is None or not 0 < len(classes) <= MAX_CLASSES:
                    return self.reply({"error": f"need a JPEG and 1 to {MAX_CLASSES} classes"}, 400)
                t0 = time.time()
                boxes = detector(img, classes, float(q.get("conf", ["0.2"])[0]))
                ms = round((time.time() - t0) * 1000, 1)
                print(f"[detect] {', '.join(classes[:4])}{' ...' if len(classes) > 4 else ''}: "
                      f"{[(b['name'], b['conf']) for b in boxes]} ({ms} ms)")
                self.reply({"size": [img.shape[1], img.shape[0]], "ms": ms, "boxes": boxes})
            except Exception as e:  # noqa: BLE001  (tell the client, keep serving)
                print(f"[detect] failed: {e!r}")
                self.reply({"error": repr(e)[:300]}, 500)

        def log_message(self, *a):
            pass

    print(f"[detect] ready on {host}:{args.port}: {info}")
    HTTPServer((host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
