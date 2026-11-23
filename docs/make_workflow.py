"""
fyp/make_workflow.py  —  the workflow diagram for the title defense slides

Same house style as paper_exp/figures/make_figures.py (Arial, Okabe and Ito palette).
Colour says which half of "neurosymbolic" each stage belongs to.

    python fyp/make_workflow.py

Writes fyp/workflow.png (300 dpi, for PowerPoint) and fyp/workflow.pdf (vector).
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                        # noqa: E402
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

BLUE, GREEN, ORANGE, GREY = "#0072B2", "#009E73", "#E69F00", "#7F7F7F"
TXT, TXT2 = "#222222", "#555555"
FILL = {"neural": "#DCEBF5", "symbolic": "#DCF0E9", "out": "#FBEEDA"}
EDGE = {"neural": BLUE, "symbolic": GREEN, "out": ORANGE}

matplotlib.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
    "pdf.fonttype": 42, "ps.fonttype": 42,
    "figure.facecolor": "white", "savefig.facecolor": "white",
})

W, H = 12.0, 5.4
fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")


def box(x, y, w, h, kind, head, lines, fs=10.3):
    """One stage of the pipeline. (x, y) is the centre, in figure coordinates."""
    ax.add_patch(FancyBboxPatch(
        (x - w / 2, y - h / 2), w, h,
        boxstyle="round,pad=0.006,rounding_size=0.012",
        fc=FILL[kind], ec=EDGE[kind], lw=1.2, zorder=2))
    ax.text(x, y + h / 2 - 0.052, head, ha="center", va="center",
            fontsize=fs, fontweight="bold", color=TXT, zorder=3)
    ax.text(x, y + h / 2 - 0.052 - 0.045 - 0.020 * (len(lines) - 1) / 2,
            "\n".join(lines), ha="center", va="center",
            fontsize=8, color=TXT2, linespacing=1.0, zorder=3)


def arrow(x0, y0, x1, y1, rad=0.0, colour=TXT, lw=1.3, ls="-"):
    ax.add_patch(FancyArrowPatch(
        (x0, y0), (x1, y1), connectionstyle="arc3,rad=%.3f" % rad,
        arrowstyle="-|>,head_width=3.2,head_length=5.5",
        lw=lw, color=colour, linestyle=ls, zorder=1,
        shrinkA=0, shrinkB=0, mutation_scale=1.0))


BW, BH = 0.126, 0.26           # standard box
ROW = 0.615                    # main row centre
c = [0.083, 0.232, 0.381, 0.545, 0.709, 0.858]

# ---------------------------------------------------------------- main row
box(c[0], ROW, BW, BH, "symbolic", "Footage in",
    ["pole camera, drone,", "or a ready-made", "trajectory file"])

box(c[1], ROW, BW, BH, "neural", "Perception",
    ["detect and track", "every road user,", "map to the ground plane"])

box(c[2], ROW, BW, BH, "symbolic", "Kinematic state",
    ["position, velocity,", "heading, size, per frame.", "No pixels from here on"])

# --- the intervention column: two stacked sources feeding one formal edit
box(c[3], ROW + 0.088, BW, 0.155, "symbolic", "Perturbation search",
    ["the system proposes", "the changes by itself"], fs=8.6)
box(c[3], ROW - 0.092, BW, 0.155, "neural", "Plain-English what-if",
    ["a language model turns", "a sentence into the same edit"], fs=8.6)

box(c[4], ROW, BW, BH, "symbolic", "Counterfactual world",
    ["one road user replayed", "with the change, the other", "exactly as recorded"])

box(c[5], ROW, BW, BH, "symbolic", "Contact check",
    ["rectangle footprints,", "checked in continuous time.", "Every decision is logged"])

for i in (0, 1):
    arrow(c[i] + BW / 2, ROW, c[i + 1] - BW / 2, ROW)
arrow(c[2] + BW / 2, ROW, c[3] - BW / 2, ROW + 0.088, rad=-0.10)
arrow(c[2] + BW / 2, ROW, c[3] - BW / 2, ROW - 0.092, rad=0.10)
arrow(c[3] + BW / 2, ROW + 0.088, c[4] - BW / 2, ROW + 0.030, rad=-0.10)
arrow(c[3] + BW / 2, ROW - 0.092, c[4] - BW / 2, ROW - 0.030, rad=0.10)
arrow(c[4] + BW / 2, ROW, c[5] - BW / 2, ROW)

# ---------------------------------------------------------------- the loop
LY = 0.800
TOPB = ROW + 0.088 + 0.155 / 2          # top of the perturbation box
ax.plot([c[5], c[5]], [ROW + BH / 2, LY], color=ORANGE, lw=1.3, zorder=1)
ax.plot([c[3], c[5]], [LY, LY], color=ORANGE, lw=1.3, zorder=1)
arrow(c[3], LY, c[3], TOPB, colour=ORANGE)
ax.text((c[3] + c[5]) / 2, LY + 0.058,
        "margin search: shrink the change and run it again, until it stops causing contact",
        ha="center", va="bottom", fontsize=8.6, color=ORANGE, fontweight="bold")
ax.text((c[3] + c[5]) / 2, LY + 0.022,
        "what survives is the smallest change that would have caused a collision",
        ha="center", va="bottom", fontsize=7.6, color=TXT2, style="italic")

# ---------------------------------------------------------------- outputs
OY = 0.205
ow, oh = 0.245, 0.175
ox = [0.235, 0.520, 0.805]
outs = [
    ("Ranked risk report", ["every near-miss the scene contained, ordered by margin:",
                            "“0.4 s later and these two touch”"]),
    ("Replay you can turn", ["the real world and the changed world side by side,",
                             "scrub, rotate, zoom"]),
    ("Evidence trail", ["which frames were recorded and which were simulated,",
                        "which rule fired, at which frame"]),
]
for x, (head, lines) in zip(ox, outs):
    ax.add_patch(FancyBboxPatch(
        (x - ow / 2, OY - oh / 2), ow, oh,
        boxstyle="round,pad=0.006,rounding_size=0.012",
        fc=FILL["out"], ec=EDGE["out"], lw=1.2, zorder=2))
    ax.text(x, OY + oh / 2 - 0.050, head, ha="center", va="center",
            fontsize=9.0, fontweight="bold", color=TXT, zorder=3)
    ax.text(x, OY - 0.028, "\n".join(lines), ha="center", va="center",
            fontsize=7.2, color=TXT2, linespacing=1.45, zorder=3)

# one trunk down from the contact check, then a fan into the three outputs
TY = OY + oh / 2
ax.plot([c[5], c[5]], [ROW - BH / 2, TY + 0.105], color=TXT, lw=1.3, zorder=1)
ax.plot([ox[0], ox[2]], [TY + 0.105, TY + 0.105], color=TXT, lw=1.3, zorder=1)
for x in ox:
    arrow(x, TY + 0.105, x, TY)

# ---------------------------------------------------------------- legend
ly = 0.052
for i, (kind, lab) in enumerate([("neural", "neural: learned from data"),
                                 ("symbolic", "symbolic: explicit state and rules you can read"),
                                 ("out", "what the user gets")]):
    x = 0.105 + i * 0.300
    ax.add_patch(FancyBboxPatch(
        (x, ly - 0.014), 0.028, 0.028,
        boxstyle="round,pad=0.002,rounding_size=0.006",
        fc=FILL[kind], ec=EDGE[kind], lw=1.2))
    ax.text(x + 0.040, ly, lab, ha="left", va="center", fontsize=8.2, color=TXT)

fig.savefig(os.path.join(HERE, "workflow.png"), dpi=300)
fig.savefig(os.path.join(HERE, "workflow.pdf"))
print("wrote fyp/workflow.png and fyp/workflow.pdf")
