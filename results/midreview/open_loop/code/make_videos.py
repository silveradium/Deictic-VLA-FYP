"""Full-speed videos of real test episodes from the robot's own recording (.mcap), labelled with what A and B said.

  /home/agra/deictic/miniforge3/envs/deepoint/bin/python code/make_videos.py [episode_id ...]

How the labels are placed: the models saw one frame per step (data/streamvln/S2S3-R2/images/<ep>/rgb/NNN.jpg).
Each of those frames is matched to the closest frame of the 15 fps camera stream in the .mcap (pixel difference,
in time order). Step k's label is shown from its matched frame until step k+1's. Before step 1 the person is
pointing and giving the instruction. Nothing is re-run: the predictions are the saved ones in runs/A_raw and runs/B_raw.
CPU only. Reads the sessions and runs, writes videos/ only.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from mcap.reader import make_reader
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parents[1]
DATA = Path("/home/agra/deictic/Diectic-VLA-FYP/data/streamvln/S2S3-R2")
SESS = Path("/home/agra/deictic/Diectic-VLA-FYP/data/sessions")
OUT = HERE / "videos"
CAMERA = "/orbbec/color/image_raw/compressed"
FPS = 15
PANEL_W = 400
# a static ffmpeg (pip install imageio-ffmpeg); none is installed system-wide on aberdeen
FFMPEG = os.environ.get("FFMPEG", "/tmp/claude-1005/s/298851959913/scratchpad/videnv/lib/python3.10/site-packages/"
                        "imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2")
WORD = {0: "STOP", 1: "forward", 2: "turn left", 3: "turn right", 4: "ask ?"}
SYM = "S↑←→?"
INK, MUTED, OK, BAD = (31, 35, 40), (91, 100, 112), (0, 140, 90), (192, 57, 43)

EPISODES = {  # id: what it shows
    "S2-R2_ep_057": "S2 · target in view · named (plant)",
    "S2-R2_ep_095": "S2 · target in view · \"Go there\"",
    "S2-R2_ep_083": "S2 · target behind the robot (180°) · named (book)",
    "S2-R2_ep_102": "S2 · target out of view (135°) · \"Go there\"",
    "S2-R2_ep_119": "S2 · door behind the robot (180°) · named",
    "S3-R2_ep_094": "S3 · two yellow bins · target in frame",
    "S3-R2_ep_077": "S3 · two identical chairs · target out of frame",
    "S3-R2_ep_097": "S3 · two yellow bins · target out of frame (165°)",
    "S3-R2_ep_082": "S3 · two identical chairs · 165° (a failure case)",
    "S3-R2_ep_109": "S3 · multistep: table, then yellow bin",
}


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in ("/usr/share/fonts/truetype/dejavu", str(Path(cv2.__file__).parent / "qt/fonts")):
        p = Path(d) / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    import matplotlib
    return ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts/ttf" / name), size)


def camera_frames(ep_id):
    sess, ep = ep_id.split("_ep_")
    d = SESS / sess / f"ep_{ep}"
    frames = []
    for f in sorted(d.glob("*.mcap")):
        with open(f, "rb") as fh:
            for _, ch, msg in make_reader(fh).iter_messages(topics=[CAMERA]):
                raw = msg.data
                i = raw.find(b"\xff\xd8")  # CDR CompressedImage: the JPEG is the data field, after the header
                img = cv2.imdecode(np.frombuffer(raw[i:], np.uint8), cv2.IMREAD_COLOR)
                frames.append((msg.log_time, img))
    frames.sort(key=lambda x: x[0])
    return [im for _, im in frames], json.loads((d / "episode.json").read_text())


def small(img):
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (80, 60), interpolation=cv2.INTER_AREA).astype(np.float32)


def match_steps(cam, step_imgs):
    """For each step frame, the index of the closest camera frame, keeping time order. Returns (indices, errors)."""
    cs = [small(c) for c in cam]
    out, errs, lo = [], [], 0
    for s in step_imgs:
        ss = small(s)
        d = [float(np.mean(np.abs(cs[j] - ss))) for j in range(lo, len(cs))]
        j = lo + int(np.argmin(d))
        out.append(j)
        errs.append(min(d))
        lo = j
    return out, errs


def preds(run, ep_id):
    for l in open(HERE / "runs" / run / "samples.jsonl"):
        d = json.loads(l)
        if d["episode_id"] == ep_id and d["subset"] == "S2S3-R2/test" and d["win"] == 0:
            return d["gt"], [max(range(len(p)), key=p.__getitem__) for p in d["p"]]
    raise KeyError(ep_id)


def panel(h, title, instruction, k, n, gt, a, b, sa, sb):
    img = Image.new("RGB", (PANEL_W, h), (250, 250, 248))
    dr = ImageDraw.Draw(img)
    y = 14
    dr.text((16, y), title, font=font(14), fill=MUTED)
    y += 26
    words, line, lines = instruction.split(), "", []
    for w in words:
        if dr.textlength(line + " " + w, font=font(19, True)) > PANEL_W - 32:
            lines.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    lines.append(line)
    for ln in lines:
        dr.text((16, y), ln, font=font(19, True), fill=INK)
        y += 25
    y += 12
    if k is None:
        dr.text((16, y), "Person points and speaks…", font=font(18), fill=MUTED)
        y += 30
        dr.text((16, y), "the models decide once this ends", font=font(14), fill=MUTED)
    else:
        dr.text((16, y), f"Step {k + 1} of {n}", font=font(16), fill=MUTED)
        y += 28
        dr.text((16, y), "Robot did:", font=font(18), fill=INK)
        dr.text((150, y), f"{SYM[gt[k]]}  {WORD[gt[k]]}", font=font(18, True), fill=INK)
        y += 36
        for name, p in (("A said:", a[k]), ("B said:", b[k])):
            good = p == gt[k]
            dr.text((16, y), name, font=font(18), fill=INK)
            dr.text((150, y), f"{SYM[p]}  {WORD[p]}  {'✓' if good else '✗'}", font=font(18, True),
                    fill=OK if good else BAD)
            y += 32
    # running tally, the whole route as a strip
    y = h - 118
    dr.text((16, y), "Whole route (open loop):", font=font(14), fill=MUTED)
    y += 22
    for name, p in (("rec", gt), ("A", a), ("B", b)):
        dr.text((16, y), name, font=font(14), fill=MUTED)
        x = 56
        for i, s in enumerate(p):
            col = INK if name == "rec" else (OK if s == gt[i] else BAD)
            if k is None or i > k:
                col = (200, 200, 200)
            dr.text((x, y), SYM[s], font=font(14, True), fill=col)
            x += 11
        y += 22
    dr.text((16, h - 26), f"A all-data LoRA {sa}/{n} · B BiD-VLN r1 {sb}/{n}", font=font(13), fill=MUTED)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def make(ep_id, log):
    ann = next(e for e in json.loads((DATA / "test/annotations.json").read_text()) if e["meta"]["episode_id"] == ep_id)
    steps = [cv2.imread(str(p)) for p in sorted((DATA / "images" / ep_id / "rgb").glob("*.jpg"))]
    gt, a = preds("A_raw", ep_id)
    gt_b, b = preds("B_raw", ep_id)
    assert gt == gt_b and len(gt) == len(steps), (ep_id, len(gt), len(gt_b), len(steps))
    cam, meta = camera_frames(ep_id)
    idx, errs = match_steps(cam, steps)
    n = len(gt)
    sa, sb = sum(x == y for x, y in zip(a, gt)), sum(x == y for x, y in zip(b, gt))
    log.write(f"{ep_id}: {len(cam)} camera frames, steps at {idx}, worst pixel diff {max(errs):.1f}/255\n")
    h, w = cam[0].shape[:2]
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{ep_id}.mp4"
    # H.264 so PowerPoint / browsers / VS Code play it; this OpenCV has no H.264 encoder, so pipe to ffmpeg
    ff = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                           "-s", f"{w + PANEL_W}x{h}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", str(path)],
                          stdin=subprocess.PIPE)
    cache = {}
    end = min(len(cam) - 1, idx[-1] + FPS)  # one second after the stop decision
    seq = list(range(0, end + 1)) + [end] * (2 * FPS)  # hold the last frame 2 s
    for j in seq:
        k = None
        for s, i in enumerate(idx):
            if j >= i:
                k = s
        if k not in cache:
            cache[k] = panel(h, EPISODES[ep_id], ann["instructions"][0], k, n, gt, a, b, sa, sb)
        frame = cam[j].copy()
        if k is not None and j == idx[k]:
            cv2.rectangle(frame, (2, 2), (w - 3, h - 3), (0, 200, 255), 4)  # the frame the models saw
        ff.stdin.write(np.ascontiguousarray(np.hstack([frame, cache[k]])).tobytes())
    ff.stdin.close()
    assert ff.wait() == 0, f"ffmpeg failed for {ep_id}"
    return path, sa, sb, n


if __name__ == "__main__":
    ids = sys.argv[1:] or list(EPISODES)
    OUT.mkdir(exist_ok=True)
    with open(HERE / "logs" / "videos.log", "a") as log:
        for e in ids:
            p, sa, sb, n = make(e, log)
            print(f"{p.name}: A {sa}/{n}, B {sb}/{n}", flush=True)
