"""Hide the person in every deictic eval frame, for the `noperson` ablation of eval_navila.py.

The old `ablate` variant keeps only the frame at go, and that frame still shows the arm held out, so
it never removed the gesture. Here every person Mask R-CNN finds (COCO person, score >= --score) is
covered by a grey box that is symmetric about their body axis (the median x of the lower third of
the mask, i.e. the legs). A symmetric box hides which side the arm is on; its half-width is at least
--min-half x the person's height, so how far the arm reaches is mostly hidden too. What stays is where
the person stands in the frame, which is the shortcut this ablation is meant to leave in.

  python training/mask_person.py                       # writes deictic/frames_noperson + report
  python training/mask_person.py --sheet out.jpg       # also a contact sheet of the first decisions
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw

GREY = (128, 128, 128)


def person_boxes(model, im: Image.Image, score: float, min_half: float, margin: int) -> tuple[list, int]:
    import torchvision.transforms.functional as F

    with torch.no_grad():
        o = model([F.to_tensor(im).cuda()])[0]
    W, H = im.size
    boxes, widened = [], 0
    for label, s, m in zip(o["labels"], o["scores"], o["masks"]):
        if int(label) != 1 or float(s) < score:
            continue
        mask = (m[0] > 0.5).cpu().numpy()
        ys, xs = np.nonzero(mask)
        if len(xs) == 0:
            continue
        top, bottom = ys.min(), ys.max()
        h = bottom - top + 1
        legs = xs[ys >= top + 2 * h / 3]
        axis = float(np.median(legs if len(legs) else xs))
        reach = float(np.max(np.abs(xs - axis))) + margin
        half = max(reach, min_half * h)
        widened += int(reach > min_half * h)  # the arm reached past the default width: the box shows it
        boxes.append((max(0, axis - half), max(0, top - margin), min(W, axis + half), min(H, bottom + margin)))
    return boxes, widened


def main():
    repo = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mix", type=Path, default=repo / "data" / "navila_mix")
    ap.add_argument("--score", type=float, default=0.5)
    ap.add_argument("--min-half", type=float, default=0.6, help="box half-width as a share of person height")
    ap.add_argument("--margin", type=int, default=12, help="pixels around the mask")
    ap.add_argument("--sheet", type=Path, help="contact sheet of the masked first decisions")
    args = ap.parse_args()

    from torchvision.models.detection import MaskRCNN_ResNet50_FPN_V2_Weights, maskrcnn_resnet50_fpn_v2
    model = maskrcnn_resnet50_fpn_v2(weights=MaskRCNN_ResNet50_FPN_V2_Weights.DEFAULT).eval().cuda()

    src = args.mix / "deictic" / "frames"
    dst = args.mix / "deictic" / "frames_noperson"
    records = json.loads((args.mix / "deictic" / "eval.json").read_text())
    frames = sorted({f for r in records for f in r["frames"]})
    first = {f for r in records if r["video_id"].endswith("-0") for f in r["frames"]}

    per_frame, no_person_first, widened = {}, [], 0
    for i, f in enumerate(frames, 1):
        im = Image.open(src / f).convert("RGB")
        boxes, w = person_boxes(model, im, args.score, args.min_half, args.margin)
        widened += w
        draw = ImageDraw.Draw(im)
        for b in boxes:
            draw.rectangle(b, fill=GREY)
        (dst / f).parent.mkdir(parents=True, exist_ok=True)
        im.save(dst / f, quality=95)
        per_frame[f] = len(boxes)
        if f in first and not boxes:
            no_person_first.append(f)
        if i % 100 == 0 or i == len(frames):
            print(f"  {i}/{len(frames)}", flush=True)

    report = {
        "frames": len(frames), "first-decision frames": len(first),
        "frames with a person masked": sum(1 for n in per_frame.values() if n),
        "first-decision frames with no person found": no_person_first,
        "boxes widened past min-half (arm extent visible)": widened,
        "settings": {"score": args.score, "min_half": args.min_half, "margin": args.margin},
        "per frame": per_frame,
    }
    (dst / "mask_report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "per frame"}, indent=1))

    if args.sheet:
        eps = [r for r in records if r["video_id"].endswith("-0")]
        S, cols = 160, max(len(r["frames"]) for r in eps)
        sheet = Image.new("RGB", (S * cols, S * len(eps)), "white")
        for y, r in enumerate(eps):
            for x, f in enumerate(r["frames"]):
                sheet.paste(Image.open(dst / f).resize((S, S)), (x * S, y * S))
        sheet.save(args.sheet)


if __name__ == "__main__":
    main()
