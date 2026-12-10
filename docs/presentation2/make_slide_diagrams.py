"""
docs/presentation2/make_slide_diagrams.py  -  slide versions of the SRS use case diagram

    python -E -P docs/presentation2/make_slide_diagrams.py

Draws the use case diagram of docs/srs/make_srs_diagrams.py once for each step of the slide walk-through:
the actor of that step, its lines and its use cases in maroon, everything else faded. The geometry is the
SRS diagram's own, so a step lines up exactly with the full diagram when the slides morph between them.
Writes img/uc_<step>.png and img/uc_regions.json (the part of the picture each step zooms to, in pixels).
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "srs"))
import make_srs_diagrams as D                                                     # noqa: E402
from matplotlib.patches import Circle, Ellipse, Rectangle                          # noqa: E402

OUT = os.path.join(HERE, "img")
MAROON, CREAM = "#6E1423", "#FBF6EC"
FADE = 0.16                                  # how much of a faded part is still visible

W, H = D.TW, 7.92
BX0, BX1, BY0, BY1 = 1.55, 5.05, 0.08, 7.82
CX, A, B = (BX0 + BX1) / 2, 1.52, 0.20
NAMES = ["Mark ground points (calibrate the camera)", "Add footage or tracks", "Run an audit in the background",
         "View sites ranked by risk", "Read a site's risk map and action sheet", "Watch the control room",
         "Ask a what-if in plain English", "Inspect a near miss in the what-if lab",
         "Review near misses by hand", "Run a scene what-if (world model)",
         "Find, filter, compare and export near misses", "Print an incident report",
         "Check labelled conflicts and possible crashes", "Run batch audits and the team copy"]
YS = [7.22 - 0.52 * k for k in range(len(NAMES))]
CAM, GPU = YS[1] + 0.27, YS[2] - 0.27

# actor key -> (how it is drawn, where its lines start, the use cases it is joined to)
ACTORS = {
    "plant":      (("person", 1.00, 5.75, "Plant safety\nofficer", "left"), (1.15, 6.08), (1, 4)),
    "engineer":   (("person", 1.00, 4.15, "Traffic\nengineer /\nSafe City\noperator", "left"), (1.15, 4.48),
                   (0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11)),
    "researcher": (("person", 1.00, 2.20, "Road safety\nresearcher", "left"), (1.15, 2.53), (3, 4, 6, 7, 9, 10, 12)),
    "insurer":    (("person", 1.00, 0.55, "Insurer /\ninvestigator", "left"), (1.15, 0.88), (10, 11)),
    "camera":     (("system", 5.86, CAM, "Camera or\nfootage source"), (5.27, CAM), (1,)),
    "gpu":        (("system", 5.86, GPU, "GPU notebook\n(Colab, SAM3)"), (5.27, GPU), (2,)),
    "lm":         (("system", 5.86, YS[6], "Language model\nservice (Groq)"), (5.27, YS[6]), (6,)),
    "reviewer":   (("person", 5.86, 2.70, "Project team\nreviewer", "below"), (5.66, 3.03), (7, 8)),
    "admin":      (("person", 5.86, 0.45, "Administrator", "below"), (5.66, 0.78), (13,)),
}
LINKS = ((0, 1, "«extend»"), (1, 2, "«include»"), (6, 7, "«extend»"))
STEPS = {                                     # step -> the actors it lights up (or "links")
    "engineer": ["engineer"], "researcher": ["researcher"], "plant": ["plant"], "insurer": ["insurer"],
    "reviewer": ["reviewer"], "admin": ["admin"], "systems": ["camera", "gpu", "lm"], "links": "links",
}


def rgba(hexc, alpha):
    h = hexc.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (alpha,)


def draw_actor(ax, spec, color, bold_color):
    if spec[0] == "person":
        _, x, y, name, side = spec
        k = dict(color=color, lw=1.0, zorder=3, solid_capstyle="round")
        ax.add_patch(Circle((x, y + 0.50), 0.085, fc="white", ec=color, lw=1.0, zorder=3))
        ax.plot([x, x], [y + 0.415, y + 0.16], **k)
        ax.plot([x - 0.15, x + 0.15], [y + 0.33, y + 0.33], **k)
        ax.plot([x, x - 0.12], [y + 0.16, y], **k)
        ax.plot([x, x + 0.12], [y + 0.16, y], **k)
        if side == "below":
            ax.text(x, y - 0.06, name, ha="center", va="top", fontsize=D.FB, fontweight="bold", color=bold_color,
                    linespacing=1.12, zorder=4)
        else:
            ax.text(x - 0.22, y + 0.30, name, ha="right", va="center", fontsize=D.FB, fontweight="bold",
                    color=bold_color, linespacing=1.12, zorder=4)
    else:
        _, cx, cy, name = spec
        w, h = 1.18, 0.54
        ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc="white", ec=color, lw=1.0, zorder=3))
        ax.text(cx, cy + h / 2 - 0.05, "«system»", ha="center", va="top", fontsize=D.FS,
                color=(D.INK2 if color == D.INK else color), zorder=4)
        ax.text(cx, cy - 0.07, name, ha="center", va="center", fontsize=D.FB, fontweight="bold", color=bold_color,
                linespacing=1.12, zorder=4)


def actor_box(spec):
    """The inches an actor covers: (x0, y0, x1, y1)."""
    if spec[0] == "person":
        _, x, y, name, side = spec
        n = name.count("\n") + 1
        if side == "below":
            return x - 0.55, y - 0.10 - 0.16 * n, x + 0.55, y + 0.62
        return x - 0.25 - 1.0, y - 0.05 - 0.08 * n, x + 0.20, y + 0.62 + 0.04 * n
    _, cx, cy, _ = spec
    return cx - 0.62, cy - 0.30, cx + 0.62, cy + 0.30


def draw(step):
    on_actors = [] if step in (None, "links") else STEPS[step]
    links_on = step == "links"
    lit = set()
    for a in on_actors:
        lit.update(ACTORS[a][2])
    if links_on:
        lit.update({0, 1, 2, 6, 7})
    full = step is None

    fig, ax = D.canvas(W, H)
    ax.add_patch(Rectangle((BX0, BY0), BX1 - BX0, BY1 - BY0, fc="white", ec=D.INK, lw=1.2, zorder=0.5))
    ax.text(CX, BY1 - 0.08, "Latent Risk Auditor", ha="center", va="top", fontsize=9.5, fontweight="bold",
            color=D.INK, zorder=4)
    for i, (t, y) in enumerate(zip(NAMES, YS)):
        on = full or i in lit
        ec = D.INK if full else (MAROON if on else rgba("#000000", FADE))
        ax.add_patch(Ellipse((CX, y), 2 * A, 2 * B, fc=(CREAM if (on and not full) else "white"), ec=ec,
                             lw=(1.5 if (on and not full) else D.LW), zorder=2))
        ax.text(CX, y, t, ha="center", va="center", fontsize=7.8, zorder=3,
                color=D.INK if on else rgba("#000000", FADE + 0.08),
                fontweight=("bold" if (on and not full) else "normal"))
    for key, (spec, (x0, y0), idx) in ACTORS.items():
        on = full or key in on_actors
        col = D.INK if full else (MAROON if on else rgba("#000000", FADE))
        draw_actor(ax, spec, col, col)
        for i in idx:
            tip = CX - A if x0 < CX else CX + A
            D.line(ax, [(x0, y0), (tip, YS[i])], lw=(1.8 if (on and not full) else 0.8), z=1, color=col)
    xe = CX + 1.05
    dy = B * math.sqrt(1 - (1.05 / A) ** 2)
    for i, j, kw in LINKS:
        on = full or links_on
        col = D.INK if full else (MAROON if on else rgba("#000000", FADE))
        y0 = YS[i] - dy if YS[i] > YS[j] else YS[i] + dy
        y1 = YS[j] + dy if YS[i] > YS[j] else YS[j] - dy
        D.arrow(ax, [(xe, y0), (xe, y1)], ls=D.DASH, head="open", z=3, color=col,
                lw=(1.5 if (on and not full) else D.LW))
        ax.text(xe + 0.06, (YS[i] + YS[j]) / 2, kw, ha="left", va="center", fontsize=D.FS, color=col, zorder=4,
                fontweight=("bold" if (on and not full) else "normal"))
    name = "uc_" + (step or "full")
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=D.DPI)
    D.plt.close(fig)

    # the region to zoom to: every lit actor and use case, in pixels from the top left
    if full:
        return None
    boxes = [actor_box(ACTORS[a][0]) for a in on_actors]
    boxes += [(CX - A, YS[i] - B, CX + A, YS[i] + B) for i in lit]
    if links_on:
        boxes.append((xe, YS[7] - B, xe + 0.75, YS[0] + B))
    x0 = max(0.0, min(b[0] for b in boxes) - 0.12)
    x1 = min(W, max(b[2] for b in boxes) + 0.12)
    y0 = max(0.0, min(b[1] for b in boxes) - 0.12)
    y1 = min(H, max(b[3] for b in boxes) + 0.12)
    px = D.DPI
    return [round(x0 * px), round((H - y1) * px), round(x1 * px), round((H - y0) * px)]


if __name__ == "__main__":
    regions = {}
    draw(None)
    for step in STEPS:
        regions[step] = draw(step)
        print("uc_%s" % step, regions[step])
    with open(os.path.join(OUT, "uc_regions.json"), "w") as f:
        json.dump({"size": [round(W * D.DPI), round(H * D.DPI)], "regions": regions}, f, indent=1)
