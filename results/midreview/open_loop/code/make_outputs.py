"""Slide table, bar chart and one episode preview from tables.json / runs/*. CPU only; reads, never changes, the scores.

Run with an env that has matplotlib + PIL, e.g. miniforge3/envs/deictic_export/bin/python code/make_outputs.py
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

HERE = Path(__file__).resolve().parents[1]
DATA = Path("/home/agra/deictic/Diectic-VLA-FYP/data/streamvln")
T = json.loads((HERE / "tables.json").read_text())
NAMES = {"A": "A  all-data LoRA", "B": "B  BiD-VLN r1", "C": "C  original StreamVLN", "D": "D  eye-to-fingertip rule"}
COLORS = {"A": "#257de0", "B": "#f47230", "C": "#00b894", "D": "#f2a600"}
INK, MUTED, GRID = "#1f2328", "#5b6470", "#e3e6ea"


def row(step, **kw):
    return next(r for r in T[step] if all(r.get(k) == v for k, v in kw.items()))


def pct(k, n):
    return 100 * k / n


# ---------------------------------------------------------------- chart
def chart():
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, (metric, title) in zip(axes, [(0, "First move correct"), (1, "Whole first turn within 15°")]):
        for gi, dom in enumerate(["real", "syn"]):
            for mi, m in enumerate("ABCD"):
                r = row("step2", domain=dom, model=m, split="all")
                k, n = r["_k"][metric], r["_k"][2]
                x = gi * 5 + mi
                v = pct(k, n)
                ax.bar(x, v, width=0.86, color=COLORS[m], edgecolor="white", linewidth=2, zorder=3)
                ax.text(x, v + 1.5, f"{v:.0f}%", ha="center", va="bottom", fontsize=10, color=INK)
        ax.set_xticks([1.5, 6.5])
        ax.set_xticklabels([f"Real robot (n={row('step2', domain='real', model='A', split='all')['n']})",
                            f"Synthetic (n={row('step2', domain='syn', model='A', split='all')['n']})"],
                           fontsize=11, color=INK)
        ax.set_title(title, fontsize=12, color=INK, loc="left")
        ax.set_ylim(0, 108)
        ax.yaxis.grid(True, color=GRID, zorder=0)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.set_yticklabels(["0", "25", "50", "75", "100%"], color=MUTED)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(MUTED)
        ax.tick_params(length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[m]) for m in "ABCD"]
    fig.legend(handles, [NAMES[m] for m in "ABCD"], loc="upper center", ncol=4, frameon=False, fontsize=10,
               bbox_to_anchor=(0.5, 1.0))
    a_real = row("step2", domain="real", model="A", split="all")["within_15"]
    a_syn = row("step2", domain="syn", model="A", split="all")["within_15"]
    fig.text(0.01, 0.01, "Open loop on recorded test frames, pointing episodes only. Right panel: when a model is still "
             "turning where the recording goes forward\nit is counted as off by at least 15° (A: "
             f"{a_real.split('(+')[1].split(' ')[0]} real, {a_syn.split('(+')[1].split(' ')[0]} synthetic such cases).",
             fontsize=8.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.07, 1, 0.92))
    out = HERE / "chart_first_turn.png"
    fig.savefig(out, dpi=160)
    print("wrote", out)


# ---------------------------------------------------------------- slide table
def slide_table():
    L = ["# Mid-review slide table: open-loop results on recorded test frames", "",
         "| | A all-data LoRA | B BiD-VLN r1 | C original StreamVLN | D pointing rule |", "|---|---|---|---|---|"]

    def line(label, step, metric, **kw):
        cells = []
        for m in "ABCD":
            try:
                cells.append(row(step, model=m, **kw)[metric].split(" (+")[0])
            except StopIteration:
                cells.append("–")
        L.append(f"| {label} | " + " | ".join(cells) + " |")

    line("Real: first move correct", "step2", "first_move", domain="real", split="all")
    line("Real: first turn within 15°", "step2", "within_15", domain="real", split="all")
    line("Real, target out of view: turn within 15°", "step2", "within_15", domain="real", split="out of view")
    line("Synthetic: first move correct", "step2", "first_move", domain="syn", split="all")
    line("Synthetic: first turn within 15°", "step2", "within_15", domain="syn", split="all")
    line("Real, person hidden: first move correct", "step3", "first_move", domain="real", input="person_hidden")
    line("Real: every action, whole route", "step4", "all actions", group="real")
    line("Real: stops on time", "step4", "stops on time", group="real")
    L += ["", "Real = 73 pointing episodes from S1-S3 (74 for whole-route rows). Synthetic = 332 pointing episodes "
          "(Syn1 + Syn2 multistep). \"Within 15°\" counts a model as wrong when it keeps turning after the recording "
          "goes forward. D has no whole-route or person-hidden result (it only gives a direction).", ""]
    (HERE / "slide_table.md").write_text("\n".join(L))
    print("wrote", HERE / "slide_table.md")


# ---------------------------------------------------------------- episode preview
def preds(run, eid):
    for l in open(HERE / "runs" / run / "samples.jsonl"):
        d = json.loads(l)
        if d["episode_id"] == eid and d["win"] == 0:
            return d["gt"], [max(range(len(p)), key=p.__getitem__) for p in d["p"]]


def preview(sub, eid):
    sym = "S↑←→?"
    word = {0: "STOP", 1: "↑ fwd", 2: "← left", 3: "→ right", 4: "? ask"}
    ann = next(e for e in json.loads((DATA / sub / "annotations.json").read_text()) if e["meta"]["episode_id"] == eid)
    frames = sorted((DATA / sub / ann["video"] / "rgb").resolve().glob("*.jpg"))
    gt, b = preds("B_raw", eid)
    _, a = preds("A_raw", eid)
    n = len(gt)
    cols = 6
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 2.6, rows * 2.85))
    for i, ax in enumerate(axes.flat):
        ax.axis("off")
        if i >= n:
            continue
        ax.imshow(Image.open(frames[i]))
        ok_a, ok_b = a[i] == gt[i], b[i] == gt[i]
        ax.set_title(f"step {i + 1}   recorded {word[gt[i]]}\nA says {sym[a[i]]} {'✓' if ok_a else '✗'}     "
                     f"B says {sym[b[i]]} {'✓' if ok_b else '✗'}", fontsize=9, loc="left",
                     color=INK if ok_a and ok_b else "#c0392b")
    sa, sb = sum(x == y for x, y in zip(a, gt)), sum(x == y for x, y in zip(b, gt))
    fig.suptitle(f"{eid}: \"{ann['instructions'][0]}\"  (book behind the robot, recorded turn 180° left)\n"
                 f"Each step is judged against the recording (open loop). A: {sa}/{n} steps right, B: {sb}/{n}.  (S = STOP)",
                 fontsize=11, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    out = HERE / f"preview_{eid}.png"
    fig.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    chart()
    slide_table()
    preview("S2S3-R2/test", sys.argv[1] if len(sys.argv) > 1 else "S2-R2_ep_083")
