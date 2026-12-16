"""Slide-ready figures of the gesture injection study (docs/injection_study.md): one PDF, plus one PNG per page.

  python scripts/injection_figures.py [--out ../Diectic-VLA-FYP/docs/injection_study_figures]

Reads the NaVILA runs (runs/inj-*), the StreamVLN runs if they have been evaluated (runs/sinj-eval), and
example frames from data/streamvln/inj. Run it again when the StreamVLN evaluation finishes: its page
switches from "in progress" to the results. Env: deictic_export (matplotlib, Pillow).
"""

from __future__ import annotations

import argparse
import json
import os
import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO.parent
DATA = Path(os.environ.get("INJ_DATA", ROOT / "Diectic-VLA-FYP" / "data" / "streamvln"))
RUNS = ROOT / "runs"

# reference palette (dataviz skill, light mode): categorical slots in fixed order, text inks, surface
S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID, SURF, PANEL = "#191919", "#666666", "#e4e4e4", "#ffffff", "#f5f5f5"
W, H = 13.333, 7.5  # 16:9 slide, inches

NAVILA_METHODS = ["raw", "give_ray", "eye_tip_2d", "highlight", "text_est", "text_oracle", "text_oracle_odom"]
LABEL = {"raw": "Raw RGB", "give_ray": "Hand ray", "eye_tip_2d": "Eye-fingertip ray", "highlight": "Highlight hand",
         "text_est": "Text, estimated", "text_oracle": "Text, true bearing*", "text_oracle_odom": "Text, true + odometry*"}
EX_REAL, EX_SYN = "S1-R1_ep_119", "SYN1-test-core-mp3d@0-T1C-far-00014"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": GRID, "axes.linewidth": 1,
                     "pdf.fonttype": 42})


# --- helpers ------------------------------------------------------------------------------------------------

def page(title: str, subtitle: str = ""):
    fig = plt.figure(figsize=(W, H), facecolor=SURF)
    fig.text(0.04, 0.93, title, fontsize=26, weight="bold", va="top")
    if subtitle:
        fig.text(0.04, 0.855, subtitle, fontsize=14, color=INK2, va="top")
    return fig


def footer(fig, text: str):
    import textwrap
    lines = [w for para in text.split("\n") for w in textwrap.wrap(para, 165)]
    fig.text(0.04, 0.03, "\n".join(lines), fontsize=10.5, color=INK2, va="bottom", linespacing=1.4)


def runs(fig, x, y, parts, size=12):
    """Texts side by side on one line: parts = [(text, color, weight), ...]."""
    r = fig.canvas.get_renderer()
    for t, c, wgt in parts:
        tx = fig.text(x, y, t, fontsize=size, color=c, weight=wgt, va="center")
        x += tx.get_window_extent(r).width / fig.bbox.width


def style(ax, ygrid=True):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
    if ygrid:
        ax.yaxis.grid(True, color=GRID, lw=1)
        ax.set_axisbelow(True)


def box(fig, x, y, w, h, text, fc=PANEL, ec=None, size=13, weight="normal", color=INK):
    ax = fig.add_axes([0, 0, 1, 1], facecolor="none")
    ax.set_axis_off()
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.012", fc=fc,
                                ec=ec or fc, lw=1.5, transform=fig.transFigure))
    fig.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, weight=weight, color=color,
             linespacing=1.35)


def arrow(fig, a, b):
    fig.patches.append(FancyArrowPatch(a, b, transform=fig.transFigure, arrowstyle="-|>", mutation_scale=18,
                                       color=INK2, lw=1.6))


def image(fig, rect, path: Path, caption: str = "", crop=None):
    ax = fig.add_axes(rect)
    im = Image.open(path).convert("RGB")
    if crop:
        im = im.crop(crop)
    ax.imshow(im)
    ax.set_axis_off()
    if caption:
        ax.set_title(caption, fontsize=13, weight="bold", pad=6)
    return ax


def bar_labels(ax, bars, fmt="{:.0f}", inside=False):
    for b in bars:
        v = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, v + 1.2, fmt.format(v), ha="center", va="bottom", fontsize=10.5,
                color=INK)


# --- data ---------------------------------------------------------------------------------------------------

def navila() -> dict:
    out = {}
    for m in NAVILA_METHODS:
        r = json.loads((RUNS / f"inj-{m}-s0-lora/eval/report.json").read_text())["scores"]
        b = json.loads((RUNS / f"inj-base/{m}/report.json").read_text())["scores"]["base"]
        f = lambda v: 100 * r[v]["first decision"]["direction accuracy"]  # noqa: E731
        out[m] = {"base": 100 * b["first decision"]["direction accuracy"], "adapter": f("adapter"),
                  "dropped": f("adapter-ablate"), "removed": f("adapter-nogesture"), "blind": f("adapter-blind")}
    for m in NAVILA_METHODS:  # |true - predicted| of every first decision where both are turns (degrees)
        r = json.loads((RUNS / f"inj-{m}-s0-lora/eval/report.json").read_text())["scores"]
        for key, v in (("angle", "adapter"), ("angle_removed", "adapter-nogesture")):
            out[m][key] = [abs(x["gold_deg"] - x["pred_deg"]) for x in r[v]["rows"]
                           if x["step"] == 0 and x["gold_deg"] is not None and x["pred_deg"] is not None]
    ng = json.loads((RUNS / "inj-base/nogesture/report.json").read_text())["scores"]["base-nogesture"]
    out["_base_removed"] = 100 * ng["first decision"]["direction accuracy"]
    return out


def streamvln() -> dict | None:
    """First-move accuracy per group from runs/sinj-eval (training/streamvln/report_study.py's groups)."""
    ev = RUNS / "sinj-eval"

    def load(name):
        f = ev / name / "per_episode.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else None

    def group(e):
        if e["subset"] == "test/S1-R1":
            return "S1-R1 (real)"
        if e["subset"] == "test/no_pointing":
            return "No pointing"
        return "Synthetic, named" if e["named"] else "Synthetic, unnamed"

    runs = {k: load(k) for k in ("base-raw", "base-nogesture", "raw-s0", "raw-s0-nogesture", "text_oracle-s0",
                                 "text_oracle-s0-nogesture")}
    if not runs["raw-s0"]:
        return None
    res = {}
    for k, eps in runs.items():
        if eps:
            res[k] = {}
            for g in ("Synthetic, unnamed", "Synthetic, named", "S1-R1 (real)", "No pointing"):
                sel = [e["first"]["correct"] for e in eps if group(e) == g]
                res[k][g] = (100 * sum(sel) / len(sel), len(sel)) if sel else None
    return res


# --- pages --------------------------------------------------------------------------------------------------

def p_title(pdf, nav):
    fig = plt.figure(figsize=(W, H), facecolor=SURF)
    fig.text(0.06, 0.72, "Gesture injection study", fontsize=40, weight="bold")
    fig.text(0.06, 0.63, "Which way of showing a pointing gesture lets a vision-language-action model\n"
                         "go where the person points?", fontsize=19, color=INK2, va="top", linespacing=1.4)
    stats = [(f"{nav['raw']['base']:.0f}% → {nav['raw']['adapter']:.0f}%", "first turn correct,\nbefore → after fine-tuning"),
             (f"{nav['raw']['removed']:.0f}%", "with the person masked out:\nabout chance"),
             ("7", "ways of showing the gesture,\nsame data and settings")]
    for i, (v, l) in enumerate(stats):
        x = 0.06 + i * 0.30
        fig.text(x, 0.36, v, fontsize=40, weight="bold", color=S1)
        fig.text(x, 0.30, l, fontsize=14, color=INK2, va="top", linespacing=1.35)
    footer(fig, "NaVILA-8B LoRA fine-tuned on 95 real pointing episodes (S1-R1, Unitree Go2), tested on 23 held-out "
                "episodes of the same room. Seed 0, 4-bit evaluation.")
    pdf.savefig(fig)
    return fig


def p_methods(pdf):
    fig = page("Seven ways to give the model the gesture",
               "Same episodes, same LoRA settings, same steps: only how the pointing reaches the model changes")
    d = DATA / "inj"
    real_raw = DATA / "S1-R1/images" / EX_REAL / "rgb/001.jpg"
    imgs = [("Raw RGB", real_raw, "the camera frame as recorded"),
            ("Hand ray", d / "give_ray/frame0" / f"{EX_REAL}.jpg", "MediaPipe hand: finger ray\nto the frame edge"),
            ("Eye-fingertip ray", d / "eye_tip_2d/frame0" / f"{EX_REAL}.jpg", "line from the eyes\nthrough the fingertip"),
            ("Highlight hand", d / "highlight/frame0" / f"{EX_REAL}.jpg", "everything but the arm\ndarkened to 50%")]
    for i, (t, p, c) in enumerate(imgs):
        x = 0.04 + i * 0.235
        image(fig, [x, 0.455, 0.215, 0.30], p, t)
        fig.text(x + 0.1075, 0.44, c, ha="center", va="top", fontsize=11.5, color=INK2, linespacing=1.3)
    fig.text(0.04, 0.31, "Text methods keep the frames and add one sentence to the instruction:", fontsize=13,
             weight="bold")
    rows = [("Text, estimated", "Go to that door and stop. ", "The person is pointing about 55 degrees to your left.",
             "bearing from MediaPipe pose + camera geometry"),
            ("Text, true bearing*", "Go to that door and stop. ", "The person is pointing about 60 degrees to your left.",
             "bearing from the robot's own turn (upper bound)"),
            ("Text, true + odometry*", "", "The target is now about 15 degrees to your left.",
             "re-stated each step as the robot turns")]
    for i, (n, a, b, why) in enumerate(rows):
        y = 0.25 - i * 0.068
        fig.text(0.04, y, n, fontsize=12, weight="bold", va="center")
        runs(fig, 0.215, y, [("“" + a, INK2, "normal"), (b + "”", S1, "bold")])
        fig.text(0.215, y - 0.027, why, fontsize=10.5, color=INK2, va="center")
    footer(fig, "* oracle: uses odometry the robot would not have at deployment. Example: S1-R1 episode 119, frame at go.")
    pdf.savefig(fig)
    return fig


def p_pipeline(pdf):
    fig = page("How the study is run", "One export, seven training sets, every model scored on the same episodes")
    y, h = 0.52, 0.16
    steps = [(0.04, "Robot recordings\n130 episodes\nGo2 + Orbbec, odometry"),
             (0.235, "Export\nframes + action labels\n95 train / 23 test"),
             (0.43, "Inject the gesture\n7 methods\n(MediaPipe pose, hand)"),
             (0.625, "LoRA fine-tune\nNaVILA-8B, r16\n1 epoch, same mix"),
             (0.82, "Evaluate\nfirst turn of each\ntest episode")]
    for i, (x, t) in enumerate(steps):
        box(fig, x, y, 0.155, h, t, fc=PANEL, size=12.5)
        if i:
            arrow(fig, (x - 0.036, y + h / 2), (x - 0.004, y + h / 2))
    fig.text(0.04, 0.40, "Each adapter is tested four ways:", fontsize=14, weight="bold")
    tests = [(S1, "With the gesture", "its own input, as trained"),
             (S2, "Pointing frames dropped", "only the frame at go\n(the arm may still show)"),
             (S3, "Gesture removed", "person under a grey box,\noriginal instruction, same for all"),
             (S4, "Blind", "every frame grey,\nown instruction")]
    for i, (c, t, s) in enumerate(tests):
        x = 0.04 + i * 0.235
        box(fig, x, 0.14, 0.215, 0.20, "", fc=PANEL)
        fig.add_artist(plt.Rectangle((x, 0.14), 0.008, 0.20, transform=fig.transFigure, color=c))
        fig.text(x + 0.02, 0.305, t, fontsize=13.5, weight="bold", va="top")
        fig.text(x + 0.02, 0.255, s, fontsize=11.5, color=INK2, va="top", linespacing=1.35)
    footer(fig, "Kept equal across methods: episodes and split, mirrored copies, 2,000 English RxR replay records, "
                "LoRA r16 / alpha 32, lr 1e-4, 209 steps, 8-frame history.")
    pdf.savefig(fig)
    return fig


def p_finetune(pdf, nav):
    fig = page("Fine-tuning teaches the model to follow the point",
               "First turn in the right direction, 23 test episodes: base model zero-shot vs fine-tuned, per method")
    ax = fig.add_axes([0.20, 0.15, 0.74, 0.58])
    ms = NAVILA_METHODS[::-1]
    for i, m in enumerate(ms):
        b, a = nav[m]["base"], nav[m]["adapter"]
        ax.plot([b, a], [i, i], color=GRID, lw=3, zorder=1)
        ax.scatter([b], [i], s=110, color=S2, zorder=3, edgecolor=SURF, linewidth=2)
        ax.scatter([a], [i], s=110, color=S1, zorder=3, edgecolor=SURF, linewidth=2)
        ax.text(b - 2, i, f"{b:.0f}%", ha="right", va="center", fontsize=11.5)
        ax.text(a + 2, i, f"{a:.0f}%", ha="left", va="center", fontsize=11.5)
    ax.set_yticks(range(len(ms)), [LABEL[m] for m in ms], fontsize=13, color=INK)
    ax.set_xlim(-8, 112)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    style(ax, ygrid=False)
    ax.xaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.scatter([], [], s=90, color=S2, label="Base NaVILA, zero-shot")
    ax.scatter([], [], s=90, color=S1, label="Fine-tuned (LoRA)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.02), ncol=2, frameon=False, fontsize=12.5)
    footer(fig, "Every non-oracle method gets the same 22 of 23 right (one episode = 4.3 points); the miss is the only "
                "straight-ahead target. Pairwise McNemar p = 1.00: the methods cannot be ranked on this set.")
    pdf.savefig(fig)
    return fig


def p_angle(pdf, nav):
    fig = page("How far off is the turn?",
               "Angle error of the first turn, fine-tuned models: share of turns by error, with the gesture and with it removed")
    bins = [("exact", lambda e: e == 0, "#84b9f3"), ("15° off", lambda e: e == 15, "#338ced"),
            ("30-45° off", lambda e: 30 <= e <= 45, "#1b64be"), ("60° or more (turned the wrong way)", lambda e: e >= 60, "#0e3d7e")]
    ax = fig.add_axes([0.22, 0.13, 0.62, 0.60])
    rows = []
    for m in NAVILA_METHODS:
        rows += [(LABEL[m], nav[m]["angle"]), ("  gesture removed", nav[m]["angle_removed"])]
    rows = rows[::-1]
    for i, (_, errs) in enumerate(rows):
        left = 0.0
        for _, test, c in bins:
            w = 100 * sum(map(test, errs)) / len(errs)
            if w:
                ax.barh(i, w - 0.4, left=left + 0.2, height=0.72, color=c, zorder=2)
                if w >= 7:
                    ax.text(left + w / 2, i, f"{w:.0f}", ha="center", va="center", fontsize=10,
                            color=INK if c == "#84b9f3" else SURF)
            left += w
        mean = sum(errs) / len(errs)
        ax.text(102, i, f"{mean:.0f}°", va="center", fontsize=11.5, weight="bold" if "removed" not in rows[i][0] else "normal",
                color=INK if "removed" not in rows[i][0] else INK2)
    ax.text(102, len(rows) - 0.2, "mean", fontsize=11, color=INK2, va="bottom")
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=11.5)
    for t, (name, _) in zip(ax.get_yticklabels(), rows):
        t.set_color(INK2 if "removed" in name else INK)
        t.set_fontweight("normal" if "removed" in name else "bold")
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100% of turns"])
    style(ax, ygrid=False)
    ax.spines["bottom"].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in bins]
    ax.legend(handles, [b[0] for b in bins], loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=4, frameon=False,
              fontsize=11.5)
    footer(fig, "The model answers in 15° steps, so with the gesture every turn is exact or one step off (mean 0-4°). "
                "22 turning episodes; the gesture-removed bars count only answers that were turns (21-22). The base model "
                "almost never turns (it answers 'forward'), so it has no angle error to show.")
    pdf.savefig(fig)
    return fig


def p_removed(pdf, nav):
    fig = page("Remove the person, and the model falls to chance",
               "First turn correct (%), fine-tuned models, 23 test episodes: so the models do read the arm")
    ax = fig.add_axes([0.06, 0.22, 0.90, 0.50])
    keys = [("adapter", "With the gesture", S1), ("dropped", "Pointing frames dropped", S2),
            ("removed", "Gesture removed", S3), ("blind", "Blind (grey frames)", S4)]
    n, w = len(NAVILA_METHODS), 0.2
    for k, (key, lab, c) in enumerate(keys):
        xs = [i + (k - 1.5) * w for i in range(n)]
        bars = ax.bar(xs, [nav[m][key] for m in NAVILA_METHODS], w - 0.03, color=c, label=lab, zorder=2)
        bar_labels(ax, bars)
    ax.axhline(56.5, color=INK2, lw=1.2, ls=(0, (4, 3)), zorder=3, label="Always 'turn right' (56.5%)")
    ax.set_xticks(range(n), [LABEL[m].replace(", ", ",\n").replace(" + ", " +\n") for m in NAVILA_METHODS], fontsize=11.5,
                  color=INK)
    ax.set_ylim(0, 110)
    ax.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
    style(ax)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.03), ncol=5, frameon=False, fontsize=11.5)
    footer(fig, f"Gesture removed = the same masked frames and original instruction for every method (base model: "
                f"{nav['_base_removed']:.0f}%). Dropping the pointing frames hid little: the frame at go still shows the arm, "
                "and the text methods keep their sentence.\nBlind: image methods answer 'forward' on grey frames; only the "
                "odometry sentence works alone.")
    pdf.savefig(fig)
    return fig


def p_armfix(pdf):
    fig = page("A fix found on the way: which arm is pointing?",
               "Picking the arm by its upper arm often chose the relaxed one; picking by the forearm does not")
    ax = fig.add_axes([0.08, 0.20, 0.86, 0.52])
    cats = ["Same arm in an episode\nand its mirror image\n(real)", "Same arm in an episode\nand its mirror image\n(synthetic)",
            "Bearing on the side of\nthe robot's first turn\n(real)", "Bearing on the side of\nthe robot's first turn\n(synthetic)",
            "Person NOT pointing\nwrongly counted as pointing\n(synthetic, lower is better)"]
    old, new = [75.6, 79.8, 89.0, 88.6, 83.9], [100.0, 97.0, 98.9, 96.1, 21.9]
    x = range(len(cats))
    b1 = ax.bar([i - 0.19 for i in x], old, 0.36, color=S2, label="Upper-arm rule (NaVILA sets)", zorder=2)
    b2 = ax.bar([i + 0.19 for i in x], new, 0.36, color=S1, label="Forearm rule (StreamVLN sets)", zorder=2)
    bar_labels(ax, b1)
    bar_labels(ax, b2)
    ax.set_xticks(list(x), cats, fontsize=11, color=INK)
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
    style(ax)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.03), ncol=2, frameon=False, fontsize=12.5)
    footer(fig, "Measured on training episodes: 190 real (S1-R1 with mirrored copies), 1,428 synthetic pointing and 565 "
                "synthetic not-pointing frames. The NaVILA overlay and text_est results above used the old rule.")
    pdf.savefig(fig)
    return fig


def p_data(pdf):
    fig = page("A bigger test with synthetic data",
               "StreamVLN-7B fine-tuned on Isaac Sim episodes plus the real ones, tested in a house it never saw")
    shots = [(DATA / "SYN-v1/test/core/images" / EX_SYN / "rgb/001.jpg", "Synthetic (Isaac Sim)"),
             (DATA / "inj/give_ray/frame0" / f"{EX_SYN}.jpg", "Synthetic, hand ray"),
             (DATA / "S1-R1/images" / EX_REAL / "rgb/001.jpg", "Real (S1-R1)")]
    for k, (p, t) in enumerate(shots):
        image(fig, [0.04 + k * 0.315, 0.42, 0.29, 0.33], p, t)
    cols = ["Train episodes", "Test episodes", "Test: target given\nonly by the pointing", "Test location"]
    rows = [("S1-R1 (real)", S2, ["95", "23", "–", "same room"]), ("SYN-v1 (synthetic)", S1, ["5,001", "346", "163", "unseen house"])]
    for c, name in enumerate(cols):
        fig.text(0.30 + c * 0.175, 0.31, name, ha="center", va="center", fontsize=12, color=INK2, linespacing=1.3)
    for r, (name, color, vals) in enumerate(rows):
        y = 0.215 - r * 0.085
        fig.text(0.04, y, name, fontsize=14, weight="bold", color=color, va="center")
        for c, v in enumerate(vals):
            fig.text(0.30 + c * 0.175, y, v, ha="center", va="center", fontsize=22 if v[0].isdigit() else 15,
                     weight="bold")
        fig.add_artist(plt.Line2D([0.04, 0.96], [y + 0.043, y + 0.043], transform=fig.transFigure, color=GRID))
    footer(fig, "Synthetic: 7 scanned homes, 21 digital people, 40 objects, legged-robot physics; one frame per 25 cm / 15° "
                "step. Two methods trained first: raw RGB and text with the true bearing.")
    pdf.savefig(fig)
    return fig


def p_streamvln(pdf, sv):
    if sv is None:
        fig = page("StreamVLN results", "Training in progress: rerun scripts/injection_figures.py when it is done")
        footer(fig, "runs/sinj-eval has no evaluated adapter yet.")
        pdf.savefig(fig)
        return fig
    fig = page("StreamVLN: first move correct, by test group",
               "Fine-tuned on synthetic + real episodes; with the gesture, and with the person masked out")
    ax = fig.add_axes([0.06, 0.22, 0.90, 0.50])
    groups = ["Synthetic, unnamed", "Synthetic, named", "S1-R1 (real)", "No pointing"]
    series = [("base-raw", "Base StreamVLN", INK2), ("raw-s0", "Raw RGB", S1), ("raw-s0-nogesture", "Raw RGB, gesture removed", S3),
              ("text_oracle-s0", "Text, true bearing*", S2), ("text_oracle-s0-nogesture", "Text, gesture removed", S4)]
    series = [s for s in series if s[0] in sv]
    w = 0.8 / len(series)
    for k, (key, lab, c) in enumerate(series):
        xs = [i + (k - (len(series) - 1) / 2) * w for i in range(len(groups))]
        vals = [(sv[key].get(g) or (0, 0))[0] for g in groups]
        bars = ax.bar(xs, vals, w - 0.03, color=c, label=lab, zorder=2)
        bar_labels(ax, bars)
    n = {g: (sv["raw-s0"].get(g) or (0, 0))[1] for g in groups}
    ax.set_xticks(range(len(groups)), [f"{g}\nn = {n[g]}" for g in groups], fontsize=12, color=INK)
    ax.set_ylim(0, 110)
    ax.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
    style(ax)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.03), ncol=len(series), frameon=False, fontsize=11.5)
    footer(fig, "First move = turn left / turn right / forward, decided from the frame with the person pointing. Synthetic "
                "test: one unseen house. * oracle bearing from the robot's first turn.")
    pdf.savefig(fig)
    return fig


def p_takeaways(pdf, nav, sv):
    fig = page("What we learned")
    pts = [("Fine-tuning works.", f"Zero-shot NaVILA turns the right way on {min(nav[m]['base'] for m in NAVILA_METHODS):.0f}-"
                                  f"{max(nav[m]['base'] for m in NAVILA_METHODS):.0f}% of first decisions; every fine-tuned "
                                  "model on 96-100%, no worse on plain RxR."),
           ("The model reads the arm, not the room.", f"Masking the person drops every method to {min(nav[m]['removed'] for m in NAVILA_METHODS):.0f}-"
                                                      f"{max(nav[m]['removed'] for m in NAVILA_METHODS):.0f}%, about chance."),
           ("The real test set is too easy to rank methods.", "22 of 23 right for every method; 19 targets out of frame, "
                                                              "1 straight ahead. About 100 hard episodes are needed."),
           ("Arm choice matters.", "Selecting the pointing arm by the forearm fixes wrong-side bearings on real data."),
    ]
    if sv:
        u = "Synthetic, unnamed"
        pts.append(("StreamVLN learns the gesture from raw frames.",
                    f"Unseen house: {sv['base-raw'][u][0]:.0f}% → {sv['raw-s0'][u][0]:.0f}% first moves right, "
                    f"{sv['raw-s0-nogesture'][u][0]:.0f}% with the gesture removed; the true bearing as text "
                    f"gives {sv['text_oracle-s0'][u][0]:.0f}%."))
    pts.append(("Next.", ("Round 2: every method on all synthetic data (7,286 episodes) and three real sessions." if sv else
                          "StreamVLN on 5,001 synthetic + real episodes, tested in an unseen house (training now).")))
    step = 0.66 / max(1, len(pts) - 1)
    for i, (h, t) in enumerate(pts):
        y = 0.80 - i * step
        import textwrap
        fig.text(0.05, y, "●", fontsize=15, color=S1, va="center")
        fig.text(0.075, y, h, fontsize=17, weight="bold", va="center")
        fig.text(0.075, y - 0.035, "\n".join(textwrap.wrap(t, 125)), fontsize=13.5, color=INK2, va="top", linespacing=1.35)
    pdf.savefig(fig)
    return fig


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "Diectic-VLA-FYP" / "docs" / "injection_study_figures")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    random.seed(0)
    nav, sv = navila(), streamvln()
    pdf_path = args.out / "injection_study_figures.pdf"
    names = ["01_title", "02_methods", "03_pipeline", "04_finetuning", "05_angle_error", "06_gesture_removed",
             "07_arm_fix", "08_synthetic_data", "09_streamvln", "10_takeaways"]
    with PdfPages(pdf_path) as pdf:
        figs = [p_title(pdf, nav), p_methods(pdf), p_pipeline(pdf), p_finetune(pdf, nav), p_angle(pdf, nav), p_removed(pdf, nav),
                p_armfix(pdf), p_data(pdf), p_streamvln(pdf, sv), p_takeaways(pdf, nav, sv)]
    for name, fig in zip(names, figs):
        fig.savefig(args.out / f"{name}.png", dpi=150, facecolor=SURF)
        plt.close(fig)
    print(f"{pdf_path} (+ {len(names)} PNGs); StreamVLN results: {'yes' if sv else 'not yet'}")


if __name__ == "__main__":
    main()
