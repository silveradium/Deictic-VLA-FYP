"""The study's gesture-removed test set: data/streamvln/inj/nogesture (docs/injection_study.md).

Frame 0 of every raw test episode with the person under a symmetric grey box (training/mask_person.py), and
the original instruction: the same input for every method. Only the FIRST move may be read from it; later
frames are the recorded ones and can still show the arm. Needs a GPU (~3 GB), env navila-train.

  python training/streamvln/mask_study.py [--sheet masked.jpg]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "training"))
from mask_person import GREY, person_boxes  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inj", type=Path, default=REPO / "data" / "streamvln" / "inj")
    ap.add_argument("--sheet", type=Path, help="contact sheet of every 12th masked frame")
    args = ap.parse_args()
    from torchvision.models.detection import MaskRCNN_ResNet50_FPN_V2_Weights, maskrcnn_resnet50_fpn_v2
    model = maskrcnn_resnet50_fpn_v2(weights=MaskRCNN_ResNet50_FPN_V2_Weights.DEFAULT).eval().cuda()

    out = args.inj.resolve() / "nogesture"
    (out / "frame0").mkdir(parents=True, exist_ok=True)
    missed, widened, n, done = [], 0, 0, []
    for ann in sorted((args.inj.resolve() / "raw" / "test").glob("*/annotations.json")):
        d = out / "test" / ann.parent.name
        d.mkdir(parents=True, exist_ok=True)
        entries = json.loads(ann.read_text())
        for e in entries:
            uid, video = e["meta"]["episode_id"], (ann.parent / e["video"]).resolve()
            im = Image.open(video / "rgb" / "001.jpg").convert("RGB")
            boxes, w = person_boxes(model, im, 0.5, 0.6, 12)
            for b in boxes:
                ImageDraw.Draw(im).rectangle(b, fill=GREY)
            im.save(out / "frame0" / f"{uid}.jpg", quality=95)
            e["video"] = os.path.relpath(video, d)
            e["frame0"] = os.path.relpath(out / "frame0" / f"{uid}.jpg", d)
            e["meta"]["person_masked"] = bool(boxes)
            n, widened = n + 1, widened + w
            done.append(out / "frame0" / f"{uid}.jpg")
            if not boxes:
                missed.append(uid)
        (d / "annotations.json").write_text(json.dumps(entries))
    rep = {"frames": n, "no person found (gesture still visible, left out of the report)": missed,
           "boxes widened past the default (arm extent visible)": widened}
    (out / "mask_report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    if args.sheet:
        pick, (w, h), cols = done[::12], (240, 180), 6
        s = Image.new("RGB", (w * cols, h * -(-len(pick) // cols)))
        for i, p in enumerate(pick):
            s.paste(Image.open(p).resize((w, h)), (i % cols * w, i // cols * h))
        s.save(args.sheet)


if __name__ == "__main__":
    main()
