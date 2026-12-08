"""
docs/srs/make_srs_diagrams.py  -  every diagram of the printed SRS, in black and white

    python -E -P docs/srs/make_srs_diagrams.py              # all of them
    python -E -P docs/srs/make_srs_diagrams.py dataflow     # only the ones named

The SRS is printed in black and white, so no diagram relies on colour. The kinds of box are told
apart by fill and border instead:

    neural (learned from data)          grey fill, thin border
    symbolic (rules a person can read)  white fill, thin border
    what the user sees                  white fill, thick border
    storage and outside the system      white fill, dashed border

Each diagram is drawn at the size it is printed (at most 6.5 in wide, the text width of the page),
so a font size here is the size on paper, and nothing is smaller than 7.5 pt. The diagrams go to
diagrams/ as 300 dpi PNGs; build_srs.py places them at that natural size. The colour versions for
the slides stay in make_srs_figures.py.
"""

import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                                    # noqa: E402
from matplotlib.patches import (Arc, Circle, Ellipse, FancyArrowPatch, FancyBboxPatch,  # noqa: E402
                                Polygon, Rectangle)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "diagrams")
DPI = 300
TW = 6.5                                     # text width of the page, inches

INK, INK2 = "#000000", "#333333"             # main text and lines; secondary text
GREY = "#D2D2D2"                             # neural fill: a clear light grey on any printer
PALE = "#ECECEC"                             # header rows of class and entity boxes
FH, FB, FS = 9.0, 8.0, 7.5                   # heading, body and smallest font sizes (pt)
LW = 0.9

KIND = {
    "neural":   dict(fc=GREY, lw=LW, ls="-"),
    "symbolic": dict(fc="white", lw=LW, ls="-"),
    "plain":    dict(fc="white", lw=LW, ls="-"),
    "out":      dict(fc="white", lw=2.1, ls="-"),
    "store":    dict(fc="white", lw=LW, ls=(0, (3.5, 2.2))),
}
KEY_TEXT = {"neural": "neural: learned from data", "symbolic": "symbolic: rules a person can read",
            "out": "what the user sees", "store": "storage and outside the system"}

matplotlib.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
    "figure.facecolor": "white", "savefig.facecolor": "white", "lines.solid_capstyle": "butt",
})


# ====================================================================================== drawing kit
def canvas(w, h):
    fig = plt.figure(figsize=(w, h))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name + ".png")
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    print("wrote diagrams/%s.png" % name)


def lh(fs, ls=1.2):
    """Height of one line of text, in inches."""
    return ls * fs / 72.0


def tl(fs, ls=1.15):
    """The pitch matplotlib really gives each line of a multi-line text block, in inches (Arial: 0.9 em)."""
    return ls * 0.9 * fs / 72.0


def nlines(s):
    return s.count("\n") + 1 if s else 0


def block(ax, cx, cy, head, lines=(), fh=FH, fb=FB, ha="center", gap=0.035, ls=1.2, z=4, head_ital=False):
    """A bold heading over lines of body text, centred as one block on (cx, cy)."""
    hh = lh(fh, ls) * nlines(head)
    bh = lh(fb, ls) * len(lines)
    top = cy + (hh + (gap if head and lines else 0) + bh) / 2
    if head:
        ax.text(cx, top, head, ha=ha, va="top", fontsize=fh, fontweight="bold", color=INK, linespacing=ls,
                zorder=z, style="italic" if head_ital else "normal")
    if lines:
        ax.text(cx, top - hh - (gap if head else 0), "\n".join(lines), ha=ha, va="top", fontsize=fb,
                color=INK2, linespacing=ls, zorder=z)


def box(ax, x, y, w, h, kind="symbolic", head="", lines=(), fh=FH, fb=FB, r=0.06, z=2, square=False, fc=None,
        ls=None):
    """A box of one kind; (x, y) is its lower-left corner. fc and ls override the kind's fill and border."""
    k = KIND[kind]
    style = "square,pad=0" if square else "round,pad=0,rounding_size=%.3f" % r
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, fc=fc or k["fc"], ec=INK, lw=k["lw"],
                                ls=ls or k["ls"], zorder=z))
    if head or lines:
        block(ax, x + w / 2, y + h / 2, head, lines, fh, fb, z=z + 1)
    return (x, y, w, h)


def line(ax, pts, lw=LW, ls="-", color=INK, z=1.5):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, ls=ls, zorder=z, solid_capstyle="butt", dash_capstyle="butt")


def arrow(ax, pts, lw=LW, ls="-", head="filled", color=INK, z=1.5, start=None):
    """A polyline with an arrowhead at its last point. head: filled (UML call), open (UML return or
    dependency). start='filled' adds a head at the first point too. Dashed shafts keep a solid head."""
    pts = [tuple(p) for p in pts]
    style = {"filled": "-|>,head_width=2.5,head_length=4.8", "open": "->,head_width=2.7,head_length=5.2"}[head]
    if ls == "-" and not start:
        if len(pts) > 2:
            line(ax, pts[:-1], lw, ls, color, z)
        ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle=style, lw=lw, color=color, shrinkA=0, shrinkB=0,
                                     zorder=z, joinstyle="miter", capstyle="butt"))
        return
    line(ax, pts, lw, ls, color, z)
    for (p0, p1) in ([(pts[-2], pts[-1])] + ([(pts[1], pts[0])] if start else [])):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        n = math.hypot(dx, dy) or 1.0
        a = (p1[0] - 0.07 * dx / n, p1[1] - 0.07 * dy / n)
        ax.add_patch(FancyArrowPatch(a, p1, arrowstyle=style, lw=lw, color=color, shrinkA=0, shrinkB=0, zorder=z,
                                     joinstyle="miter", capstyle="butt"))


def label(ax, x, y, s, fs=FS, ha="center", va="center", bold=False, ital=False, bg=True, color=INK, z=5, ls=1.15):
    ax.text(x, y, s, ha=ha, va=va, fontsize=fs, fontweight="bold" if bold else "normal",
            style="italic" if ital else "normal", color=color, zorder=z, linespacing=ls,
            bbox=dict(fc="white", ec="none", pad=0.6) if bg else None)


def dot(ax, x, y, r=0.035, z=3):
    ax.add_patch(Circle((x, y), r, fc=INK, ec=INK, lw=0, zorder=z))


def key(ax, x, y, kinds, step=None, fs=FB, w=0.32, h=0.17):
    """One row of sample boxes with what each kind means; step=None packs them by text length."""
    xx = x
    for kind in kinds:
        k = KIND[kind]
        ax.add_patch(FancyBboxPatch((xx, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.03",
                                    fc=k["fc"], ec=INK, lw=k["lw"], ls=k["ls"], zorder=2))
        ax.text(xx + w + 0.08, y, KEY_TEXT[kind], ha="left", va="center", fontsize=fs, color=INK, zorder=3)
        xx += step if step else w + 0.08 + 0.058 * len(KEY_TEXT[kind]) * fs / 8.0 + 0.28


def mid(b, side):
    """Middle of one side of a box (x, y, w, h): l, r, t, b."""
    x, y, w, h = b
    return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y + h), "b": (x + w / 2, y)}[side]


# ====================================================================================== B.x data flow
def dataflow():
    """The path of one recording through the system, as a snake: the first row runs left to right,
    the right-hand column carries the flow down, and the second row runs back from right to left."""
    W, H = TW, 4.62
    fig, ax = canvas(W, H)
    L, BW, G = 0.04, 1.36, 0.27
    cx = [L + i * (BW + G) for i in range(4)]                 # left edges of the four columns
    top = H - 0.04

    # row 1, left to right
    SH, SG = 0.80, 0.14                                       # the two change sources, stacked
    y1 = top - (2 * SH + SG) / 2                              # row 1 centre line
    MH = 1.06
    f = box(ax, cx[0], y1 - MH / 2, BW, MH, "symbolic", "Footage in",
            ["pole camera, drone,", "live stream, or a", "ready-made track file"])
    p = box(ax, cx[1], y1 - MH / 2, BW, MH, "neural", "Perception",
            ["detect and track", "every road user, map", "it to the ground", "in metres"])
    k = box(ax, cx[2], y1 - MH / 2, BW, MH, "symbolic", "Kinematic state",
            ["position, speed,", "heading and size in", "every frame; no", "pixels from here on"])
    q = box(ax, cx[3], top - SH, BW, SH, "neural", "Plain-English\nwhat-if",
            ["a language model turns", "a sentence into a change"], fh=8.6, fb=FS)
    s = box(ax, cx[3], top - 2 * SH - SG, BW, SH, "symbolic", "Perturbation\nsearch",
            ["the system proposes", "the changes itself"], fh=8.6, fb=FS)
    arrow(ax, [mid(f, "r"), mid(p, "l")])
    arrow(ax, [mid(p, "r"), mid(k, "l")])
    xf = cx[2] + BW + G / 2                                   # fork from the kinematic state
    line(ax, [mid(k, "r"), (xf, y1)])
    dot(ax, xf, y1)
    arrow(ax, [(xf, y1), (xf, mid(q, "l")[1]), mid(q, "l")])
    arrow(ax, [(xf, y1), (xf, mid(s, "l")[1]), mid(s, "l")])

    # row 2, right to left
    OH, OG = 0.58, 0.12                                       # the three outputs, stacked
    row2_top = s[1] - 0.40
    y2 = row2_top - (3 * OH + 2 * OG) / 2
    c = box(ax, cx[3], y2 - MH / 2, BW, MH, "symbolic", "Counterfactual\nworld",
            ["one road user replayed", "with the change; the", "other as recorded"], fh=8.8)
    ct = box(ax, cx[2], y2 - MH / 2, BW, MH, "symbolic", "Contact check",
             ["footprint rectangles", "checked in continuous", "time; every decision", "is logged"])
    arrow(ax, [mid(c, "l"), mid(ct, "r")])

    # the right-hand column: both change sources become one formal change for the counterfactual world
    xin = cx[3] + BW / 2 + 0.28
    ym = (s[1] + c[1] + c[3]) / 2
    arrow(ax, [(xin, s[1]), (xin, c[1] + c[3])])
    xr = cx[3] + BW + 0.09
    line(ax, [mid(q, "r"), (xr, mid(q, "r")[1]), (xr, ym), (xin, ym)])
    dot(ax, xin, ym)

    # the margin-search loop: contact check back up into the perturbation search
    xl = cx[3] + BW / 2 - 0.28
    yl = (s[1] + c[1] + c[3]) / 2
    arrow(ax, [mid(ct, "t"), (mid(ct, "t")[0], yl), (xl, yl), (xl, s[1])], lw=1.5)
    gy = (f[1] + row2_top) / 2                                # middle of the gap between the rows
    ax.text(mid(ct, "t")[0] - 0.10, gy + 0.03, "margin search: shrink the change and run it\nagain, until it "
            "stops causing contact", ha="right", va="bottom", fontsize=FB, fontweight="bold", color=INK,
            linespacing=1.15)
    ax.text(mid(ct, "t")[0] - 0.10, gy - 0.02, "what survives is the smallest change that\nwould have caused a "
            "collision", ha="right", va="top", fontsize=FS, style="italic", color=INK2, linespacing=1.15)

    # outputs, fed from one trunk
    ow = cx[2] - 0.26 - L
    outs = [("Ranked risk report", ["every near miss the scene held, ordered by its",
                                    "margin: “0.4 s later and these two touch”"]),
            ("Replay you can turn", ["the real world and the changed world side by",
                                     "side; scrub, rotate and zoom"]),
            ("Evidence trail", ["which frames were recorded and which simulated,",
                                "which rule fired, at which frame"])]
    xt = cx[2] - 0.13
    ys = []
    for i, (hd, ln) in enumerate(outs):
        yy = row2_top - OH - i * (OH + OG)
        box(ax, L, yy, ow, OH, "out", hd, ln, fh=8.8, fb=FB)
        ys.append(yy + OH / 2)
    line(ax, [mid(ct, "l"), (xt, mid(ct, "l")[1])])
    line(ax, [(xt, ys[0]), (xt, ys[-1])])
    dot(ax, xt, mid(ct, "l")[1])
    for yy in ys:
        arrow(ax, [(xt, yy), (L + ow, yy)])

    key(ax, 0.30, 0.13, ("neural", "symbolic", "out"))
    save(fig, "dataflow")


# ====================================================================================== 2.1 context
def text_size(s, fs):
    """Rough half-width and half-height of a text block, in inches (Arial)."""
    rows = s.split("\n")
    return 0.5 * max(len(r) for r in rows) * 0.0535 * fs / 7.5, 0.5 * len(rows) * lh(fs, 1.15)


def clip_box(cx, cy, w, h, dx, dy):
    """Where a ray from a box's centre in direction (dx, dy) leaves the box."""
    tx = (w / 2) / abs(dx) if dx else 1e9
    ty = (h / 2) / abs(dy) if dy else 1e9
    t = min(tx, ty)
    return cx + dx * t, cy + dy * t


def context():
    """Level-0 data flow diagram: the whole system as one process, the outside world around it."""
    W, H = TW, 5.45
    fig, ax = canvas(W, H)

    def Y(y):                                   # laid out for 6.15 in and pressed to 5.45 in, so that it fits
        if y <= 3.05:                           # on one page with the opening of section 2.1. The crowded
            return 0.30 + (y - 0.30) * 0.943    # lower half keeps its spacing; the upper half gives the room.
        return 0.30 + 2.75 * 0.943 + (y - 3.05) * 0.822

    P, R = (3.25, Y(3.05)), 0.82
    ax.add_patch(Circle(P, R, fc="white", ec=INK, lw=1.6, zorder=3))
    ax.text(P[0], P[1] + 0.47, "0", ha="center", va="center", fontsize=FB, color=INK, zorder=4)
    ax.plot([P[0] - 0.62, P[0] + 0.62], [P[1] + 0.33, P[1] + 0.33], color=INK, lw=0.7, zorder=4)
    ax.text(P[0], P[1] + 0.02, "Latent Risk\nAuditor", ha="center", va="center", fontsize=10.5, fontweight="bold",
            color=INK, linespacing=1.15, zorder=4)
    ax.text(P[0], P[1] - 0.42, "the whole system", ha="center", va="center", fontsize=FS, style="italic",
            color=INK2, zorder=4)

    EW, EH = 1.42, 0.50
    ents = {                                    # the six user classes of Table 3, and four outside systems
        "eng": (0.76, 5.50, "Traffic engineer /\nSafe City operator"),
        "res": (0.76, 3.55, "Road safety\nresearcher"),
        "pso": (0.76, 2.10, "Plant safety\nofficer"),
        "ins": (0.76, 0.62, "Insurer /\ninvestigator"),
        "rev": (3.25, 5.82, "Project team\nreviewer"),
        "adm": (3.25, 0.30, "Administrator"),
        "cam": (5.74, 5.50, "Camera or\nfootage source"),
        "dat": (5.74, 3.92, "Open datasets\n(six hosts)"),
        "gpu": (5.74, 2.18, "GPU notebook\n(Colab, SAM3)"),
        "llm": (5.74, 0.62, "Language model\nservice (Groq)"),
    }
    ents = {k: (x, Y(y), t) for k, (x, y, t) in ents.items()}
    for k, (x, y, t) in ents.items():
        ax.add_patch(Rectangle((x - EW / 2, y - EH / 2), EW, EH, fc="white", ec=INK, lw=1.2, zorder=3))
        ax.text(x, y, t, ha="center", va="center", fontsize=FB, fontweight="bold", color=INK, linespacing=1.12,
                zorder=4)

    # (entity, into the system?, offset across the line, text, where the text goes). The place is a point,
    # or a fraction of the way along the arrow (0 at the entity), with the text set just outside its own line.
    flows = [
        ("eng", True, 1, "footage, ground points,\naudit requests, what-ifs", (2.36, 4.66)),
        ("eng", False, -1, "ranked sites, risk maps,\naction sheets, alerts", (0.80, 4.62)),
        ("res", True, 1, "what-if questions,\nscene changes", 0.45),
        ("res", False, -1, "near misses, checks,\nCSV exports", 0.20),
        ("pso", True, 1, "own footage", 0.15),
        ("pso", False, -1, "site page,\nnear misses", 0.20),
        ("ins", True, 1, "place and time", (1.15, 1.57)),
        ("ins", False, -1, "incident report", (2.40, 1.64)),
        ("rev", False, 1, "sampled near\nmisses, replays", (2.66, 5.05)),
        ("rev", True, -1, "verdicts\nand notes", (3.78, 5.05)),
        ("adm", False, 1, "job status\nand logs", (2.74, 1.16)),
        ("adm", True, -1, "dataset downloads,\nbatch audits", (3.94, 1.16)),
        ("cam", True, 0, "video files or a live\nstream (RTSP, HTTP)", (4.20, 4.72)),
        ("dat", True, 0, "trajectory files", (4.47, 3.74)),
        ("gpu", False, 1, "video frames", 0.45),
        ("gpu", True, -1, "boxes, names\nand scores", 0.45),
        ("llm", True, -1, "a change,\nas JSON", (5.42, 1.62)),
        ("llm", False, 1, "the question\ntext only", (4.62, 0.95)),
    ]
    for k, inward, side, text, at in flows:
        ex, ey, _ = ents[k]
        dx, dy = P[0] - ex, P[1] - ey
        n = math.hypot(dx, dy)
        ux, uy = dx / n, dy / n
        nx, ny = -uy, ux                                     # normal, to the left of entity -> process
        off = 0.075 * side
        p0 = (ex + nx * off, ey + ny * off)                  # the offset line, clipped by the box ...
        t = min((EW / 2 - math.copysign(1, ux) * (p0[0] - ex)) / abs(ux) if ux else 1e9,
                (EH / 2 - math.copysign(1, uy) * (p0[1] - ey)) / abs(uy) if uy else 1e9)
        a = (p0[0] + ux * t, p0[1] + uy * t)
        q = math.sqrt(R * R - off * off)                     # ... and by the circle
        b = (P[0] + nx * off - ux * q, P[1] + ny * off - uy * q)
        arrow(ax, [a, b] if inward else [b, a])
        if isinstance(at, tuple):
            lx, ly = at[0], Y(at[1])
        else:
            hw, hh = text_size(text, FS)
            px, py = a[0] + (b[0] - a[0]) * at, a[1] + (b[1] - a[1]) * at
            d = 0.06 + abs(nx) * hw + abs(ny) * hh
            lx, ly = px + side * nx * d, py + side * ny * d
        ax.text(lx, ly, text, ha="center", va="center", fontsize=FS, color=INK, linespacing=1.15, zorder=5)
    save(fig, "context")


# ====================================================================================== 2.1 architecture
BAND_FC, BAND_EC = "#F4F4F4", "#444444"


def band(ax, x, y, w, h, title, fs=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.09", fc=BAND_FC, ec=BAND_EC,
                                lw=0.7, zorder=1))
    ax.text(x + 0.10, y + h - 0.13, title, ha="left", va="center", fontsize=fs, fontweight="bold", color=INK,
            zorder=3)


def row(ax, x0, x1, y, h, items, gap=0.07, pad=0.08, fh=8.5, fb=FS):
    """Boxes side by side across a band: items are (kind, head, lines)."""
    n = len(items)
    w = (x1 - x0 - 2 * pad - gap * (n - 1)) / n
    out = []
    for i, (kind, head, lines) in enumerate(items):
        out.append(box(ax, x0 + pad + i * (w + gap), y, w, h, kind, head, lines, fh=fh, fb=fb))
    return out


def architecture():
    # the layers are laid from the bottom up; G is the gap between two layers, where the arrows are
    G, PB = 0.17, 0.08                                         # gap between layers, padding under a row
    yS = 0.02                                                  # storage
    yP = yS + 0.86 + G                                         # perception and data preparation
    yC = yP + 1.00 + G                                         # core engine
    yA = yC + 1.80 + G                                         # application layer
    yPr = yA + 0.98 + G                                        # presentation layer
    yU = yPr + 1.22 + G                                        # users
    H = yU + 0.76 + 0.50
    W = TW
    fig, ax = canvas(W, H)
    L, RF, RL = 0.03, TW - 0.03, 4.86
    key(ax, 0.10, H - 0.12, ("neural", "symbolic"), step=3.25)
    key(ax, 0.10, H - 0.34, ("out", "store"), step=3.25)

    band(ax, L, yU, RF - L, 0.76, "Users (any web browser)")
    row(ax, L, RF, yU + PB, 0.42, [("plain", "Traffic engineer /\nSafe City operator", ()),
                                   ("plain", "Road safety\nresearcher", ()),
                                   ("plain", "Insurer /\ninvestigator", ()),
                                   ("plain", "Plant safety\nofficer", ()),
                                   ("plain", "Project team\nreviewer", ())], fh=8.0)

    band(ax, L, yPr, RF - L, 1.22, "Presentation layer: web pages and printable reports")
    row(ax, L, RF, yPr + 0.38, 0.60, [("out", "Overview", ["sites ranked"]),
                                      ("out", "Site", ["risk map,", "action sheet"]),
                                      ("out", "Control room", ["feeds and", "alerts"]),
                                      ("out", "Near miss", ["replay,", "what-if lab"]),
                                      ("out", "What if", ["two worlds"]),
                                      ("out", "Add footage", ["4-step wizard"])], gap=0.06)
    ax.text(L + 0.10, yPr + 0.20, "also: Clip player, Find and export, Compare, Hand review, Incident report, "
            "Audits running, Method;\nstatic HTML risk report, replay and action sheet for each site", ha="left",
            va="center", fontsize=FS, color=INK2, linespacing=1.15, zorder=3)

    band(ax, L, yA, RF - L, 0.98, "Application layer: Python web server (FastAPI, Uvicorn) on 127.0.0.1:8050")
    row(ax, L, RF, yA + PB, 0.64, [("symbolic", "REST API", ["server.py", "JSON over HTTP"]),
                                   ("symbolic", "Engine adapter", ["engine.py", "near misses, what-ifs"]),
                                   ("symbolic", "Job queue and runner", ["jobs.py, run_job.py",
                                                                         "one audit at a time"]),
                                   ("symbolic", "Results builder", ["build.py", "small files per page"])])

    r2, r1 = yC + PB, yC + PB + 0.66 + 0.12                    # the core's two rows
    band(ax, L, yC, RL - L, 1.80, "Core engine: symbolic reasoning, every decision logged")
    row(ax, L, RL, r1, 0.66, [("symbolic", "Conflict scan", ["TTC, PET, gap", "scan_conflicts.py"]),
                              ("symbolic", "Margin search", ["bisection, contact", "in continuous time"]),
                              ("symbolic", "What-if sweep", ["up to 120 changes", "scene_audit.py"]),
                              ("symbolic", "World model", ["everyone reacts;", "world.py,", "scenario.py"])],
        fh=8.3)
    row(ax, L, RL, r2, 0.66, [("neural", "Plain-English reader", ["language model or rules", "whatif.py"]),
                              ("symbolic", "Reports", ["report, replay,", "action sheet"]),
                              ("symbolic", "Evaluation", ["labelled conflicts,", "possible crashes"])],
        fh=8.3)

    band(ax, L, yP, RL - L, 1.00, "Perception and data preparation")
    row(ax, L, RL, yP + PB, 0.66, [("neural", "Perception", ["SAM3 or YOLO,", "ByteTrack,", "homography"]),
                                   ("symbolic", "Converters", ["six open datasets,", "any CSV of tracks"]),
                                   ("symbolic", "Kinematic state", ["Kalman + RTS,", "heading, footprints"]),
                                   ("symbolic", "Physics fitting", ["IDM per type", "and per city"])], fh=8.3)

    band(ax, L, yS, RF - L, 0.86, "Storage: files on the local disk (no database server)")
    row(ax, L, RF, yS + PB, 0.50, [("store", "Common tracks", [".npz per recording"]),
                                   ("store", "Results", ["conflicts, margins, sweeps"]),
                                   ("store", "Camera files", ["cam.json ground points"]),
                                   ("store", "Uploads", ["deleted after tracking"])])

    xm = 2.48                                                  # flow between the layers
    for y0 in (yU, yPr, yA, yC, yP):                          # small heads, so a shaft shows between them
        ax.add_patch(FancyArrowPatch((xm, y0 - G), (xm, y0), arrowstyle="<|-|>,head_width=2.0,head_length=3.0",
                                     lw=LW, color=INK, shrinkA=0, shrinkB=0, zorder=1.5))

    X0, XW = 5.12, RF - 5.12                                   # outside the system, beside what uses it
    ax.text(X0 + XW / 2, yC + 1.80 - 0.13, "Outside the system", ha="center", va="center", fontsize=8.5,
            fontweight="bold", color=INK)
    ym = (r1 + r2) / 2                                         # the language model, level with the core
    box(ax, X0, ym, XW, 0.66, "neural", "Language model", ["Groq API over", "HTTPS; optional"], fh=8.3,
        ls=KIND["store"]["ls"])
    arrow(ax, [(RL, ym + 0.33), (X0, ym + 0.33)], start="filled")
    outs = (("neural", "GPU notebook (SAM3)", "filled"), ("store", "Video and cameras", None),
            ("store", "Open datasets (six)", None))                # the GPU sends boxes back for each frame
    for k, (kind, t, back) in enumerate(outs):
        y = yP + 0.06 + 0.30 * (2 - k)
        box(ax, X0, y, XW, 0.25, kind, t, fh=8.0, ls=KIND["store"]["ls"])
        arrow(ax, [(X0, y + 0.125), (RL, y + 0.125)], start=back)
    save(fig, "architecture")


# ====================================================================================== 6.4 components
def comp(ax, x, y, w, h, name, sub=(), kind="symbolic", stereo="«component»", fh=8.5, fb=FS, icon=True,
         ls=None, top=False):
    """A UML component: a box with the component icon in its top-right corner. top=True puts the text at the
    top of the box (for a component that holds parts)."""
    k = KIND[kind]
    ax.add_patch(Rectangle((x, y), w, h, fc=k["fc"], ec=INK, lw=k["lw"] if kind != "out" else 1.6,
                           ls=ls or k["ls"], zorder=2))
    if icon:
        ix, iy = x + w - 0.24, y + h - 0.20
        ax.add_patch(Rectangle((ix, iy), 0.15, 0.12, fc="white", ec=INK, lw=0.7, zorder=3))
        for dy in (0.018, 0.072):
            ax.add_patch(Rectangle((ix - 0.035, iy + dy), 0.07, 0.03, fc="white", ec=INK, lw=0.7, zorder=4))
    n_st = 1 if stereo else 0
    hh = lh(FS) * n_st + lh(fh) * nlines(name) + lh(fb) * len(sub)
    yt = y + h - 0.07 if top else y + h / 2 + hh / 2
    if stereo:
        ax.text(x + w / 2, yt, stereo, ha="center", va="top", fontsize=FS, color=INK2, zorder=4)
        yt -= lh(FS)
    ax.text(x + w / 2, yt, name, ha="center", va="top", fontsize=fh, fontweight="bold", color=INK, zorder=4,
            linespacing=1.2)
    yt -= lh(fh) * nlines(name)
    if sub:
        ax.text(x + w / 2, yt, "\n".join(sub), ha="center", va="top", fontsize=fb, color=INK2, zorder=4,
                linespacing=1.2)
    return (x, y, w, h)


def lollipop(ax, cx, cy, provider, r=0.06, R=0.10):
    """Ball (provided interface) at (cx, cy) inside a socket (required interface) that opens toward the
    provider: provider is 'below', 'above', 'left' or 'right' of the ball."""
    ax.add_patch(Circle((cx, cy), r, fc="white", ec=INK, lw=LW, zorder=4))
    t1, t2 = {"below": (0, 180), "above": (180, 360), "left": (-90, 90), "right": (90, 270)}[provider]
    ax.add_patch(Arc((cx, cy), 2 * R, 2 * R, theta1=t1, theta2=t2, color=INK, lw=LW, zorder=4))


def assembly(ax, x, y_provider, y_consumer, yb, text, side="right"):
    """A vertical assembly connector: the provider below, the consumer above, the ball at height yb."""
    lollipop(ax, x, yb, "below")
    line(ax, [(x, y_provider), (x, yb - 0.06)])
    line(ax, [(x, yb + 0.10), (x, y_consumer)])
    if side == "right":
        ax.text(x + 0.15, yb, text, ha="left", va="center", fontsize=FS, color=INK, zorder=5, linespacing=1.12)
    else:
        ax.text(x - 0.15, yb, text, ha="right", va="center", fontsize=FS, color=INK, zorder=5, linespacing=1.12)


DASH = (0, (3.2, 2.2))


def depend(ax, pts, text=None, at=None, ha="left", fs=FS, z=1.5):
    """A UML dependency: dashed line, open arrowhead."""
    arrow(ax, pts, ls=DASH, head="open", z=z)
    if text:
        ax.text(at[0], at[1], text, ha=ha, va="center", fontsize=fs, color=INK, zorder=5, linespacing=1.12)


def components():
    W, H = TW, 7.90
    fig, ax = canvas(W, H)
    ax.set_ylim(-0.50, 7.40)                                 # the extra half inch goes under the old origin
    lane_l, lane_r = 0.10, 6.40
    x0, x1 = 0.24, 6.18
    R3, R3H = 3.84, 0.74                                     # third row of components

    web = comp(ax, 1.65, 6.50, 3.20, 0.82, "Web pages", ["index.html, main.js, views/*.js", "(runs in the browser)"],
               kind="out")
    api = comp(ax, 1.65, 5.12, 3.20, 0.70, "REST API server", ["server.py (FastAPI, Uvicorn)"])
    bld = comp(ax, x0, R3, 1.90, R3H, "Results builder", ["build.py"])
    jobs = comp(ax, 2.30, R3, 1.86, R3H, "Job manager", ["jobs.py, run_job.py"])
    eng = comp(ax, 4.34, R3, x1 - 4.34, R3H, "Engine adapter", ["engine.py"])
    pipe = comp(ax, x0, 1.46, 3.92, 1.92, "Audit pipeline", ["audit.py runs the parts in order"], top=True)
    rdr = comp(ax, 4.62, 2.32, x1 - 4.62, 0.74, "Plain-English\nreader", ["whatif.py"], kind="neural", fh=8.3)
    llm = comp(ax, 4.62, 1.10, x1 - 4.62, 0.66, "Groq chat API", ["outside the system"], kind="neural",
               stereo="«external»", icon=False, ls=KIND["store"]["ls"], fh=8.3)
    sto = comp(ax, x0, -0.44, x1 - x0, 0.70, "Track and result store",
               ["data/tracks/*.npz, results/ (CSV, JSON, HTML), data/cameras/, data/uploads/"], kind="store")
    gpu = comp(ax, x0, 0.38, 1.85, 0.52, "GPU detector", ["SAM3 on Colab or Kaggle"], kind="neural",
               stereo="«external»", icon=False, ls=KIND["store"]["ls"], fh=8.3)

    # parts of the audit pipeline, in the order they run: the first row left to right, the second back
    parts = [("Perception", "neural"), ("Converters", "symbolic"), ("Kinematic\nstate", "symbolic"),
             ("Conflict\nscan", "symbolic"),
             ("Margin\nsearch", "symbolic"), ("What-if\nsweep", "symbolic"), ("Reports", "symbolic"),
             ("World model,\nscenarios", "symbolic")]
    pw, ph, pg = 0.88, 0.50, 0.06
    px0 = pipe[0] + (pipe[2] - 4 * pw - 3 * pg) / 2
    cells = {}
    for i, (nm, kd) in enumerate(parts):
        r, c = divmod(i, 4)
        if r == 1:
            c = 3 - c
        bx, by = px0 + c * (pw + pg), 2.30 - r * (ph + 0.14)
        comp(ax, bx, by, pw, ph, nm, kind=kd, stereo=None, fh=7.8, icon=False)
        cells[nm.split("\n")[0]] = (bx, by, pw, ph)

    # provided and required interfaces
    assembly(ax, 3.25, api[1] + api[3], web[1], 6.24, "HTTP + JSON API\n(127.0.0.1:8050)")
    assembly(ax, 2.75, jobs[1] + jobs[3], api[1], 4.88, "job control:\ncreate, status, cancel")
    assembly(ax, 4.62, eng[1] + eng[3], api[1], 4.88, "near misses,\nwhat-ifs, questions")
    xr = 5.30
    assembly(ax, xr, rdr[1] + rdr[3], eng[1], 3.44, "parse a\nsentence")
    assembly(ax, xr, llm[1] + llm[3], rdr[1], 2.03, "chat completions\nover HTTPS")
    assembly(ax, 0.90, gpu[1] + gpu[3], pipe[1], 1.18, "boxes for each\nvideo frame")

    # dependencies
    depend(ax, [(3.62, jobs[1]), (3.62, pipe[1] + pipe[3])], "«starts»\nas a process", (3.70, 3.60))
    depend(ax, [(2.55, jobs[1]), (2.55, 3.62), (1.19, 3.62), (1.19, bld[1])])
    ax.text(1.87, 3.50, "«runs» after an audit", ha="center", va="center", fontsize=FS, color=INK,
            zorder=5)
    m = cells["Margin"]
    depend(ax, [(4.46, eng[1]), (4.46, m[1] + m[3] / 2), (m[0] + m[2], m[1] + m[3] / 2)], z=3)
    ax.text(4.52, 3.62, "«use»\nreplays", ha="left", va="center", fontsize=FS, color=INK, zorder=5,
            linespacing=1.12)
    depend(ax, [(api[0] + api[2], api[1] + 0.35), (lane_r, api[1] + 0.35), (lane_r, sto[1] + sto[3])])
    ax.text(lane_r - 0.06, api[1] + 0.47, "«read» results", ha="right", va="center", fontsize=FS,
            color=INK, zorder=5)
    depend(ax, [(bld[0], bld[1] + 0.37), (lane_l, bld[1] + 0.37), (lane_l, sto[1] + sto[3])])
    ax.text(lane_l + 0.02, bld[1] + R3H + 0.12, "«write» page files", ha="left", va="center", fontsize=FS,
            color=INK, zorder=5)
    arrow(ax, [(2.20, pipe[1]), (2.20, sto[1] + sto[3])], start="filled")
    ax.text(2.30, (pipe[1] + sto[1] + sto[3]) / 2, "read tracks, write results", ha="left", va="center",
            fontsize=FS, color=INK, zorder=5)
    save(fig, "components")


# ====================================================================================== 2.4 deployment
def node(ax, x, y, w, h, stereo, name, sub=(), d=0.10, ls="-", fc="white", fh=8.5, z=1.2):
    """A UML node: a box drawn in three dimensions, its name at the top left."""
    ax.add_patch(Polygon([(x, y + h), (x + d, y + h + d), (x + w + d, y + h + d), (x + w, y + h)], closed=True,
                         fc=fc, ec=INK, lw=LW, ls=ls, zorder=z))
    ax.add_patch(Polygon([(x + w, y), (x + w + d, y + d), (x + w + d, y + h + d), (x + w, y + h)], closed=True,
                         fc=fc, ec=INK, lw=LW, ls=ls, zorder=z))
    ax.add_patch(Rectangle((x, y), w, h, fc=fc, ec=INK, lw=LW, ls=ls, zorder=z))
    yt = y + h - 0.06
    ax.text(x + 0.08, yt, stereo, ha="left", va="top", fontsize=FS, color=INK2, zorder=z + 0.5)
    yt -= lh(FS)
    ax.text(x + 0.08, yt, name, ha="left", va="top", fontsize=fh, fontweight="bold", color=INK, zorder=z + 0.5,
            linespacing=1.15)
    yt -= lh(fh) * nlines(name)
    if sub:
        ax.text(x + 0.08, yt, "\n".join(sub), ha="left", va="top", fontsize=FS, color=INK2, zorder=z + 0.5,
                linespacing=1.15)
    return (x, y, w, h)


def artifact(ax, x, y, w, h, name, sub=(), z=3):
    """A UML artifact: a box with a folded-page icon, «artifact» and its name."""
    ax.add_patch(Rectangle((x, y), w, h, fc="white", ec=INK, lw=LW, zorder=z))
    ix, iy, iw, ih, f = x + w - 0.17, y + h - 0.20, 0.10, 0.13, 0.04
    ax.add_patch(Polygon([(ix, iy), (ix + iw, iy), (ix + iw, iy + ih - f), (ix + iw - f, iy + ih), (ix, iy + ih)],
                         closed=True, fc="white", ec=INK, lw=0.7, zorder=z + 0.2))
    ax.plot([ix + iw - f, ix + iw - f, ix + iw], [iy + ih, iy + ih - f, iy + ih - f], color=INK, lw=0.7,
            zorder=z + 0.3)
    top = y + h / 2 + (lh(FS) + lh(8.2) * nlines(name) + lh(FS) * len(sub)) / 2
    ax.text(x + 0.08, top, "«artifact»", ha="left", va="top", fontsize=FS, color=INK2, zorder=z + 0.5)
    ax.text(x + 0.08, top - lh(FS), name, ha="left", va="top", fontsize=8.2, fontweight="bold", color=INK,
            zorder=z + 0.5)
    if sub:
        ax.text(x + 0.08, top - lh(FS) - lh(8.2) * nlines(name), "\n".join(sub), ha="left", va="top", fontsize=FS,
                color=INK2, zorder=z + 0.5, linespacing=1.15)
    return (x, y, w, h)


def deployment():
    W, H = TW, 6.55
    fig, ax = canvas(W, H)
    pc = node(ax, 0.04, 0.06, 3.86, 6.30, "«device»", "Analyst's computer",
              ["reference: Intel Core i5-8350U, 8 GB RAM, no GPU;", "Windows 10 or 11, or Linux"], fh=9)
    br = node(ax, 0.20, 4.62, 3.50, 0.98, "«execution environment»", "Web browser (Chrome, Edge or Firefox)",
              d=0.07, z=2)
    artifact(ax, 0.36, 4.70, 3.18, 0.44, "web pages", [], z=3)
    ax.text(1.40, 4.92, "index.html, main.js, views/*.js", ha="left", va="center", fontsize=FS, color=INK2,
            zorder=4)
    py = node(ax, 0.20, 2.10, 3.50, 2.16, "«execution environment»", "Python 3.11 or newer", d=0.07, z=2)
    artifact(ax, 0.36, 3.22, 3.18, 0.56, "server.py", ["FastAPI app on Uvicorn, 127.0.0.1:8050"])
    artifact(ax, 0.36, 2.20, 3.18, 0.92, "run_job.py, audit.py, build.py",
             ["one audit at a time, each in its own process,", "with FYP_WORKERS worker processes (4)",
              "for the slow steps"])
    dk = node(ax, 0.20, 0.18, 3.50, 1.56, "«device»", "Local disk", d=0.07, z=2)
    for (xx, yy, nm, sb) in ((0.36, 0.80, "data/tracks/*.npz", "common tracks"),
                             (1.98, 0.80, "results/", "CSV, JSON, HTML"),
                             (0.36, 0.26, "data/cameras/*.json", "ground points"),
                             (1.98, 0.26, "data/uploads/", "deleted after tracking")):
        artifact(ax, xx, yy, 1.56, 0.48, nm, [sb])

    # paths inside the computer
    line(ax, [(1.95, br[1]), (1.95, py[1] + py[3] + 0.07)], lw=1.1)
    ax.text(2.05, (br[1] + py[1] + py[3]) / 2 + 0.03, "HTTP, JSON", ha="left", va="center", fontsize=FS, color=INK,
            zorder=5)
    line(ax, [(1.95, py[1]), (1.95, dk[1] + dk[3] + 0.07)], lw=1.1)
    ax.text(2.05, (py[1] + dk[1] + dk[3]) / 2 + 0.03, "file reads and writes", ha="left", va="center", fontsize=FS,
            color=INK, zorder=5)

    # other nodes, each joined to the computer
    RX, RW = 4.76, 1.60
    xe = pc[0] + pc[2] + 0.10
    outs = [
        (5.30, 0.80, "«device»", "IP camera or\nCCTV recorder", [], "-", "RTSP or HTTP\nstream"),
        (4.20, 0.80, "«cloud service»", "Groq API", ["optional"], DASH, "HTTPS: the\nquestion only"),
        (3.10, 0.80, "«cloud service»", "Dataset hosts", ["Figshare, Zenodo,", "levelXdata"], "-",
         "HTTPS\ndownloads"),
        (2.00, 0.80, "«cloud service»", "GPU notebook", ["Google Colab (T4), SAM3;", "Kaggle as a fallback"], "-",
         "video out,\nboxes back"),
        (0.06, 1.40, "«device»", "Team copy (AWS)", ["EC2 server, Ubuntu;", "Caddy gives HTTPS and",
                                                     "a shared password;", "backed up to a private",
                                                     "Hugging Face dataset"], "-", "same code\nand results"),
    ]
    for (y, h, st, nm, sb, lsx, path) in outs:
        node(ax, RX, y, RW, h, st, nm, sb, ls=lsx, d=0.08, fh=8.3)
        ym = y + h / 2 if h < 1 else y + 0.70
        line(ax, [(xe, ym), (RX, ym)], lw=1.0, ls=lsx)
        ax.text((xe + RX) / 2, ym + 0.19, path, ha="center", va="center", fontsize=FS, color=INK, zorder=5,
                linespacing=1.12)
    ax.text(RX + RW / 2 + 0.04, 1.77, "dashed: optional", ha="center", va="center", fontsize=FS, style="italic",
            color=INK2)
    save(fig, "deployment")


# ====================================================================================== B.x use cases
def actor(ax, x, y, name, fs=FB, side="below"):
    """A UML actor: a stick figure standing on (x, y), its name underneath or on its left."""
    k = dict(color=INK, lw=1.0, zorder=3, solid_capstyle="round")
    ax.add_patch(Circle((x, y + 0.50), 0.085, fc="white", ec=INK, lw=1.0, zorder=3))
    ax.plot([x, x], [y + 0.415, y + 0.16], **k)
    ax.plot([x - 0.15, x + 0.15], [y + 0.33, y + 0.33], **k)
    ax.plot([x, x - 0.12], [y + 0.16, y], **k)
    ax.plot([x, x + 0.12], [y + 0.16, y], **k)
    if side == "below":
        ax.text(x, y - 0.06, name, ha="center", va="top", fontsize=fs, fontweight="bold", color=INK,
                linespacing=1.12, zorder=4)
    else:
        ax.text(x - 0.22, y + 0.30, name, ha="right", va="center", fontsize=fs, fontweight="bold", color=INK,
                linespacing=1.12, zorder=4)


def system_actor(ax, cx, cy, name, w=1.22, h=0.54):
    """An actor that is another system: a box with the «system» keyword."""
    ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc="white", ec=INK, lw=1.0, zorder=3))
    ax.text(cx, cy + h / 2 - 0.05, "«system»", ha="center", va="top", fontsize=FS, color=INK2, zorder=4)
    ax.text(cx, cy - 0.07, name, ha="center", va="center", fontsize=FB, fontweight="bold", color=INK,
            linespacing=1.12, zorder=4)


def usecases():
    W, H = TW, 7.92
    fig, ax = canvas(W, H)
    bx0, bx1, by0, by1 = 1.55, 5.05, 0.08, 7.82
    ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc="white", ec=INK, lw=1.2, zorder=0.5))
    ax.text((bx0 + bx1) / 2, by1 - 0.08, "Latent Risk Auditor", ha="center", va="top", fontsize=9.5,
            fontweight="bold", color=INK, zorder=4)
    cx, a, b = (bx0 + bx1) / 2, 1.52, 0.20
    names = ["Mark ground points (calibrate the camera)", "Add footage or tracks", "Run an audit in the background",
             "View sites ranked by risk", "Read a site's risk map and action sheet", "Watch the control room",
             "Ask a what-if in plain English", "Inspect a near miss in the what-if lab",
             "Review near misses by hand", "Run a scene what-if (world model)",
             "Find, filter, compare and export near misses", "Print an incident report",
             "Check labelled conflicts and possible crashes", "Run batch audits and the team copy"]
    ys = [7.22 - 0.52 * k for k in range(len(names))]
    for t, y in zip(names, ys):
        ax.add_patch(Ellipse((cx, y), 2 * a, 2 * b, fc="white", ec=INK, lw=LW, zorder=2))
        ax.text(cx, y, t, ha="center", va="center", fontsize=7.8, color=INK, zorder=3)

    # the four outside user classes on the left; other systems, the reviewer and the administrator on the right
    actor(ax, 1.00, 5.75, "Plant safety\nofficer", side="left")
    actor(ax, 1.00, 4.15, "Traffic\nengineer /\nSafe City\noperator", side="left")
    actor(ax, 1.00, 2.20, "Road safety\nresearcher", side="left")
    actor(ax, 1.00, 0.55, "Insurer /\ninvestigator", side="left")
    cam, gpu = ys[1] + 0.27, ys[2] - 0.27
    system_actor(ax, 5.86, cam, "Camera or\nfootage source", w=1.18)
    system_actor(ax, 5.86, gpu, "GPU notebook\n(Colab, SAM3)", w=1.18)
    system_actor(ax, 5.86, ys[6], "Language model\nservice (Groq)", w=1.18)
    actor(ax, 5.86, 2.70, "Project team\nreviewer")
    actor(ax, 5.86, 0.45, "Administrator")
    links = {(1.15, 6.08): (1, 4), (1.15, 4.48): (0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11),
             (1.15, 2.53): (3, 4, 6, 7, 9, 10, 12), (1.15, 0.88): (10, 11),
             (5.27, cam): (1,), (5.27, gpu): (2,), (5.27, ys[6]): (6,), (5.66, 3.03): (7, 8), (5.66, 0.78): (13,)}
    for (x0, y0), idx in links.items():
        for i in idx:
            tip = cx - a if x0 < cx else cx + a
            line(ax, [(x0, y0), (tip, ys[i])], lw=0.8, z=1)

    # «extend» and «include» between neighbouring use cases, near their right ends
    xe = cx + 1.05
    dy = b * math.sqrt(1 - (1.05 / a) ** 2)
    for i, j, kw in ((0, 1, "«extend»"), (1, 2, "«include»"), (6, 7, "«extend»")):
        y0 = ys[i] - dy if ys[i] > ys[j] else ys[i] + dy
        y1 = ys[j] + dy if ys[i] > ys[j] else ys[j] - dy
        arrow(ax, [(xe, y0), (xe, y1)], ls=DASH, head="open", z=3)
        ax.text(xe + 0.06, (ys[i] + ys[j]) / 2, kw, ha="left", va="center", fontsize=FS, color=INK, zorder=4)
    save(fig, "usecases")


# ====================================================================================== B.x classes
def class_height(over, attrs, ops, fn=8.3):
    hn = 0.05 + (lh(FS, 1.15) if over else 0) + lh(fn, 1.15) + 0.04
    lt = tl(FS)
    return hn, (0.075 + lt * len(attrs) if attrs else 0.09), (0.075 + lt * len(ops) if ops else 0.09)


def uml_class(ax, x, top, w, name, over="", attrs=(), ops=(), neural=False, fn=8.3):
    """A UML class hanging from its top edge: name, attributes, operations. over is the small line above the
    name (the file, and «module» for a Python module). Neural classes get a grey name compartment."""
    hn, ha_, ho = class_height(over, attrs, ops, fn)
    h = hn + ha_ + ho
    ax.add_patch(Rectangle((x, top - h), w, h, fc="white", ec=INK, lw=LW, zorder=2))
    if neural:
        ax.add_patch(Rectangle((x, top - hn), w, hn, fc=GREY, ec=INK, lw=LW, zorder=2.1))
    line(ax, [(x, top - hn), (x + w, top - hn)], z=2.2)
    line(ax, [(x, top - hn - ha_), (x + w, top - hn - ha_)], z=2.2)
    yy = top - 0.05
    if over:
        ax.text(x + w / 2, yy, over, ha="center", va="top", fontsize=FS, color=INK2, zorder=3)
        yy -= lh(FS, 1.15)
    ax.text(x + w / 2, yy, name, ha="center", va="top", fontsize=fn, fontweight="bold", color=INK, zorder=3)
    for rows, y0 in ((attrs, top - hn), (ops, top - hn - ha_)):
        if rows:
            ax.text(x + 0.06, y0 - 0.035, "\n".join(rows), ha="left", va="top", fontsize=FS, color=INK,
                    linespacing=1.15, zorder=3)
    return (x, top - h, w, h)


def diamond(ax, p, u, filled, L=0.17, D=0.10):
    """An aggregation (hollow) or composition (filled) diamond at p, pointing away along u. Returns its far tip."""
    px, py = -u[1], u[0]
    pts = [p, (p[0] + u[0] * L / 2 + px * D / 2, p[1] + u[1] * L / 2 + py * D / 2),
           (p[0] + u[0] * L, p[1] + u[1] * L), (p[0] + u[0] * L / 2 - px * D / 2, p[1] + u[1] * L / 2 - py * D / 2)]
    ax.add_patch(Polygon(pts, closed=True, fc=INK if filled else "white", ec=INK, lw=LW, zorder=4))
    return pts[2]


def classes():
    xs, w, G = (0.01, 2.17, 4.33), 1.86, 0.36
    spec = [
        [("api", "REST API", "«module» server.py", ["- app : FastAPI", "- sites : list"],
          ["+ api_sites(), api_site(key)", "+ api_event(file, a, b, t)", "+ api_ask(body), api_whatif(…)",
           "+ api_job_start(body)", "+ api_review(body)"], False),
         ("queue", "Job queue", "«module» jobs.py", ["- JOBS : folder of job files", "- _proc : running processes"],
          ["+ create(kind, params) : Job", "+ status(job) : Job", "+ kick()", "+ cancel(jid)"], False),
         ("job", "Job", "«record» jobs/<id>.json", ["id : str", "kind : str", "params : dict", "state : str",
                                                   "created, started, ended : time", "pid, exit : int"], [], False)],
        [("eng", "Engine adapter", "«module» engine.py", [],
          ["+ chunk(file, t0, t1, hz)", "+ event(file, a, b, t)", "+ try_change(file, a, b, t, …)",
           "+ ask(file, a, b, t, text)"], False),
         ("runner", "Job runner", "«module» run_job.py", [], ["+ main(jid)", "+ run(args)", "+ forget_video(p)"],
          False),
         ("scen", "Scenario", "«module» scenario.py", [],
          ["+ run(file, t0, minutes, who, …)", "+ sign_test(a, b) : chance", "+ summarise(rows, pts, hits, …)"],
          False)],
        [("reader", "Plain-English reader", "«module» whatif.py", [],
          ["+ lm_parse(q) : change", "+ rule_parse(q) : change", "+ apply(rec, e, ch, cls)"], True),
         ("audit", "Audit pipeline", "«module» audit.py", [],
          ["+ main()", "+ audit_recordings(names, …)", "+ build_outputs(names, ex)"], False),
         ("world", "World model", "«module» world.py", [],
          ["+ simulate(rec, t0, t1, who, …)", "+ collisions(paths, frames, …)"], False)],
        [("motion", "Motion", "margin.py", ["t, x, y, yaw, v, s : array", "L, W : float (metres)"],
          ["+ shifted(T, deltas)", "+ sped(T, fracs, t_ref)", "+ braked_later(T, deltas, t_b)"], False),
         ("margin", "Margin search", "«module» margin.py", [],
          ["+ contact(x, y, yaw, present, …)", "+ search(make, other, …, hi)", "+ pair_margins(ma, mb, t_star)",
           "+ summary(results)"], False),
         ("path", "Path", "world.py", ["t, x, y, s, v : array", "L, W, length : float", "cls, id"],
          ["+ xy(s)", "+ pos(s, d)", "+ heading(s)"], False)],
        [("perc", "Perception", "«module» perception.py", [],
          ["+ detect(source, fps, …) : rows", "+ fit_h(img, world) : H", "+ to_world(H, u, v)",
           "+ to_tracks(rows, H, fps, …)"], True),
         ("scan", "Conflict scan", "«module» scan_conflicts.py", [],
          ["+ scan(path)", "+ ssm.ttc2d(ca, cb, va, vb)", "+ ssm.gap(ca, cb)", "+ ssm.pet_dgt(occ_a, occ_b)"],
          False),
         ("rec", "Recording", "tracks.py", ["rows, agents : arrays", "meta : dict", "dt : float"],
          ["+ n_agents : int", "+ track(a) : dict", "+ at(a, frame) : row", "+ present(frame) : agents"], False)],
    ]
    hs = [max(sum(class_height(c[2], c[3], c[4])) for c in r) for r in spec]
    H = 0.04 + sum(hs) + 4 * G + 0.20 + 0.40
    fig, ax = canvas(TW, H)
    T, B = [], {}
    top = H - 0.04
    for r, cls in zip(hs, spec):
        T.append(top)
        for x, (k, name, over, attrs, ops, neural) in zip(xs, cls):
            B[k] = uml_class(ax, x, top, w, name, over, attrs, ops, neural)
        top -= r + G
    cA, cB, cC = (x + w / 2 for x in xs)
    R = lambda k: B[k][0] + B[k][2]                          # noqa: E731  right edge
    Bo = lambda k: B[k][1]                                   # noqa: E731  bottom edge
    lab = lambda x, y, s, ha="left": ax.text(x, y, s, ha=ha, va="center", fontsize=FS, color=INK, zorder=5,  # noqa
                                             linespacing=1.12)

    # row 1
    y = T[0] - 0.62
    depend(ax, [(R("api"), y), (xs[1], y)])
    tip = diamond(ax, (R("queue"), y), (1, 0), filled=False)
    line(ax, [tip, (xs[2], y)])
    ax.text(xs[2] - 0.025, y + 0.055, "0..*", ha="right", va="bottom", fontsize=FS, color=INK, zorder=5)
    depend(ax, [(cA, Bo("api")), (cA, T[1])])
    depend(ax, [(cB, Bo("queue")), (cB, T[1])])
    lab(cB + 0.07, (Bo("queue") + T[1]) / 2, "«starts» as a\nprocess")
    # row 2
    y = T[1] - 0.45
    depend(ax, [(R("runner"), y), (xs[2], y)])
    depend(ax, [(cA, Bo("eng")), (cA, T[2])])
    depend(ax, [(cB, Bo("runner")), (cB, T[2])])
    depend(ax, [(cC, Bo("scen")), (cC, T[2])])
    lab(cC + 0.07, (Bo("scen") + T[2]) / 2, "«use» without and\nwith the change")
    xl = (R("eng") + xs[1]) / 2                             # lane between columns A and B
    depend(ax, [(R("eng"), T[1] - 0.40), (xl, T[1] - 0.40), (xl, T[3] - 0.25), (xs[1], T[3] - 0.25)])
    # row 3
    depend(ax, [(cA, Bo("reader")), (cA, T[3])])
    lab(cA + 0.07, (Bo("reader") + T[3]) / 2, "«create»")
    depend(ax, [(cB, Bo("audit")), (cB, T[3])])
    tip = diamond(ax, (cC, Bo("world")), (0, -1), filled=True)
    line(ax, [tip, (cC, T[3])])
    lab(cC + 0.07, T[3] + 0.09, "1..*")
    xr = R("world") + 0.16                                  # lane on the right
    depend(ax, [(R("world"), T[2] - 0.40), (xr, T[2] - 0.40), (xr, T[4] - 0.30), (R("rec"), T[4] - 0.30)])
    # the audit pipeline uses perception and the conflict scan: one dashed trunk, two heads
    y45 = T[4] + G / 2
    xm = (R("audit") + xs[2]) / 2
    line(ax, [(R("audit"), T[2] - 0.55), (xm, T[2] - 0.55), (xm, y45), (cA, y45)], ls=DASH)
    dot(ax, cB, y45, r=0.025)
    depend(ax, [(cB, y45), (cB, T[4])])
    depend(ax, [(cA, y45), (cA, T[4])])
    # row 4
    y = T[3] - 0.75
    depend(ax, [(xs[1], y), (R("motion"), y)])
    # row 5
    y = T[4] - 0.50
    depend(ax, [(R("scan"), y), (xs[2], y)])
    yb = min(Bo(k) for k in ("perc", "scan", "rec")) - 0.14
    depend(ax, [(cA, Bo("perc")), (cA, yb), (cC, yb), (cC, Bo("rec"))])
    lab(cB, yb + 0.10, "«create» the tracks of a recording", ha="center")

    ax.text(0.02, 0.04, "Dashed arrow: depends on (calls or reads).  Hollow diamond: the queue holds jobs.  Filled "
            "diamond: a world is made of\npaths.  Grey name: neural (learned from data).  A Python module is drawn "
            "as a class with the «module» keyword.", ha="left", va="bottom", fontsize=FS, style="italic", color=INK2,
            linespacing=1.2)
    save(fig, "classes")


# ====================================================================================== B.x entity-relationship
def entity(ax, x, top, w, name, rows, kc=0.42):
    """An entity: its name, then one attribute a row with its key marks (PK, FK) in a narrow left column."""
    lt = tl(FS)
    hn = 0.25
    h = hn + lt * len(rows) + 0.09
    ax.add_patch(Rectangle((x, top - h), w, h, fc="white", ec=INK, lw=LW, zorder=2))
    line(ax, [(x, top - hn), (x + w, top - hn)], z=2.2)
    line(ax, [(x + kc, top - h), (x + kc, top - hn)], lw=0.5, z=2.2)
    ax.text(x + w / 2, top - hn / 2, name, ha="center", va="center", fontsize=8.5, fontweight="bold", color=INK,
            zorder=3)
    ax.text(x + 0.05, top - hn - 0.04, "\n".join(k for k, _ in rows), ha="left", va="top", fontsize=FS,
            fontweight="bold", color=INK, linespacing=1.15, zorder=3)
    ax.text(x + kc + 0.06, top - hn - 0.04, "\n".join(v for _, v in rows), ha="left", va="top", fontsize=FS,
            color=INK, linespacing=1.15, zorder=3)
    return (x, top - h, w, h)


def crow(ax, p, u, kind):
    """A crow's-foot end at p on an entity's edge; u points along the line, away from the entity.
    one: exactly one (||); zero_one: zero or one (o|); many: one or more (|<); zero_many: zero or more (o<)."""
    px, py = -u[1], u[0]

    def at(d, s=0.0):
        return (p[0] + u[0] * d + px * s, p[1] + u[1] * d + py * s)

    def tick(d):
        line(ax, [at(d, -0.065), at(d, 0.065)], z=3)

    def ring(d):
        ax.add_patch(Circle(at(d), 0.035, fc="white", ec=INK, lw=LW, zorder=4))

    if kind in ("many", "zero_many"):
        for s in (-0.07, 0.0, 0.07):
            line(ax, [at(0.12), at(0, s)], z=3)
    {"one": lambda: (tick(0.06), tick(0.10)), "zero_one": lambda: (tick(0.06), ring(0.14)),
     "many": lambda: tick(0.17), "zero_many": lambda: ring(0.18)}[kind]()


def relate(ax, pts, a, b):
    """A relationship line through pts with crow's-foot ends a (at the first point) and b (at the last)."""
    line(ax, pts, z=1.5)
    for p, q, kind in ((pts[0], pts[1], a), (pts[-1], pts[-2], b)):
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = math.hypot(dx, dy)
        crow(ax, p, (dx / n, dy / n), kind)


def er():
    xs, w, G = (0.02, 2.34, 4.66), 1.82, 0.45
    spec = [
        [None,
         ("site", "Site", [("PK", "key"), ("", "name, city, country"), ("", "sensor (drone or CCTV)"),
                           ("", "licence and credit"), ("", "public (yes or no)")]),
         ("cam", "Camera calibration", [("PK", "camera"), ("", "image points (px)"), ("", "ground points (m)"),
                                        ("", "homography H"), ("", "position error (m)")])],
        [("scen", "Scenario", [("PK", "tag"), ("FK", "file"), ("", "t0, minutes"), ("", "who, change"),
                               ("", "near misses new, gone"), ("", "sign-test chance")]),
         ("rec", "Recording", [("PK", "file"), ("FK", "site_key"), ("FK", "camera (optional)"),
                               ("", "fps, duration (s)"), ("", "source: dataset, upload")]),
         ("track", "Road user track", [("PK, FK", "file"), ("PK", "agent_id, first frame"), ("", "class, source label"),
                                       ("", "length, width (m)"), ("", "per frame x, y, v, yaw")])],
        [("flag", "Possible-crash flag", [("PK, FK", "encounter_id"), ("", "closing speed"), ("", "speed drop"),
                                          ("", "drawing (PNG file)")]),
         ("enc", "Encounter", [("PK", "encounter_id"), ("FK", "file"), ("FK", "a_id, b_id"),
                               ("", "t* (closest moment)"), ("", "min TTC, PET, gap"), ("", "conflict type"),
                               ("", "quality gate")]),
         None],
        [("rev", "Review verdict", [("PK, FK", "encounter_id"), ("", "verdict"), ("", "note"),
                                    ("", "by, at (reviewer, time)")]),
         ("mar", "Margin result", [("PK, FK", "encounter_id"), ("", "shift, speed, brake"),
                                   ("", "who changes, which way"), ("", "near miss (yes or no)"),
                                   ("", "evidence: contact checks")]),
         ("wif", "What-if result", [("PK, FK", "encounter_id"), ("PK", "change, size"), ("", "contact time, place"),
                                    ("", "weight (how ordinary)")])],
    ]
    hs = [max(0.34 + tl(FS) * len(e[2]) for e in r if e) for r in spec]
    H = 0.04 + sum(hs) + 3 * G + 0.04
    fig, ax = canvas(TW, H)
    T, B = [], {}
    top = H - 0.04
    for r, ents in zip(hs, spec):
        T.append(top)
        for x, e in zip(xs, ents):
            if e:
                B[e[0]] = entity(ax, x, top, w, e[1], e[2])
        top -= r + G
    cB = xs[1] + w / 2
    R = lambda k: B[k][0] + B[k][2]                          # noqa: E731
    Bo = lambda k: B[k][1]                                   # noqa: E731
    lane = (R("site") + xs[2]) / 2

    relate(ax, [(cB, Bo("site")), (cB, T[1])], "one", "many")
    relate(ax, [(xs[2], T[0] - 0.70), (lane, T[0] - 0.70), (lane, T[1] - 0.36), (R("rec"), T[1] - 0.36)],
           "zero_one", "zero_many")
    relate(ax, [(xs[1], T[1] - 0.50), (R("scen"), T[1] - 0.50)], "one", "zero_many")
    relate(ax, [(R("rec"), T[1] - 0.65), (xs[2], T[1] - 0.65)], "one", "many")
    relate(ax, [(cB, Bo("rec")), (cB, T[2])], "one", "zero_many")
    for xx, yy, s in ((xs[2] + 0.14, T[2] - 0.32, "as A"), (xs[2] + 0.30, T[2] - 0.66, "as B")):
        relate(ax, [(xx, Bo("track")), (xx, yy), (R("enc"), yy)], "one", "zero_many")
        ax.text(R("enc") + 0.24, yy + 0.08, s, ha="left", va="center", fontsize=FS, color=INK, zorder=5)
    relate(ax, [(xs[1], T[2] - 0.45), (R("flag"), T[2] - 0.45)], "one", "zero_one")
    relate(ax, [(cB, Bo("enc")), (cB, T[3])], "one", "zero_one")
    relate(ax, [(R("mar"), T[3] - 0.45), (xs[2], T[3] - 0.45)], "one", "zero_many")
    relate(ax, [(xs[1], T[3] - 0.45), (R("rev"), T[3] - 0.45)], "one", "zero_one")

    # how to read it, in the free cell beside the encounter
    kx, ky = xs[2] + 0.56, T[2] - 0.08
    for i, (kind, s) in enumerate((("one", "exactly one"), ("zero_one", "zero or one"), ("many", "one or more"),
                                   ("zero_many", "zero or more"))):
        yy = ky - 0.06 - i * 0.17
        line(ax, [(kx, yy), (kx + 0.34, yy)], z=1.5)
        crow(ax, (kx, yy), (1, 0), kind)
        ax.text(kx + 0.42, yy, s, ha="left", va="center", fontsize=FS, color=INK, zorder=5)
    ax.text(xs[2] + 0.04, ky - 0.76, "PK primary key, FK foreign key.\nencounter_id is file | a | b | t*.\n"
            "Each entity is kept in files on\ndisk (.npz, JSON, CSV); there is\nno database server.", ha="left",
            va="top", fontsize=FS, style="italic", color=INK2, linespacing=1.15, zorder=5)
    save(fig, "er")


# ====================================================================================== B.x sequences
BAR = 0.09                                   # width of an activation bar
LIFE = (0, (3.0, 2.4))                       # dash of a lifeline


def small_actor(ax, x, top, name):
    """A stick figure for the head of a lifeline, its name under it."""
    k = dict(color=INK, lw=0.9, zorder=3, solid_capstyle="round")
    ax.add_patch(Circle((x, top - 0.07), 0.055, fc="white", ec=INK, lw=0.9, zorder=3))
    ax.plot([x, x], [top - 0.125, top - 0.29], **k)
    ax.plot([x - 0.10, x + 0.10], [top - 0.18, top - 0.18], **k)
    ax.plot([x, x - 0.08], [top - 0.29, top - 0.38], **k)
    ax.plot([x, x + 0.08], [top - 0.29, top - 0.38], **k)
    ax.text(x, top - 0.40, name, ha="center", va="top", fontsize=FS, fontweight="bold", color=INK, zorder=4,
            linespacing=1.1)


def sequence(name, lifes, steps, frames=(), acts=(), DY=0.205, head_h=0.50, head_w=0.82):
    """A UML sequence diagram.
    lifes:  (key, x, title, sub, kind); kind is actor, plain, neural (grey head) or external (dashed head).
    steps:  ("m", a, b, text) a call, ("r", a, b, text) a reply, ("s", a, text) a call to itself;
            an optional last item {"ha": "right"} moves the label to the other end of the arrow.
    frames: (operator, guard, first step, last step, x left, x right, [(step, guard of the next operand)]).
    acts:   (key, first step, last step, level): an activation bar from the message that starts it to the
            message that ends it; level 1 is a call nested in another."""
    X = {k: x for k, x, *_ in lifes}
    starts, ends, seps = {}, {}, {}
    for n, f in enumerate(frames):
        starts.setdefault(f[2], []).append(n)
        ends.setdefault(f[3], []).append(n)
        for i, g in f[6]:
            seps[i] = (n, g)
    ftop, fbot, sepy, ay, ey = {}, {}, {}, [], []
    y = 0.0
    for i, st in enumerate(steps):
        if i in seps:
            sepy[i] = y - 0.01
            y -= 0.23
        for n in sorted(starts.get(i, []), key=lambda n: frames[n][2] - frames[n][3]):
            ftop[n] = y - 0.02
            y -= 0.27
        text = st[2] if st[0] == "s" else st[3]
        extra = 0.112 * text.count("\n")
        if st[0] == "s":
            a0 = y - 0.08 - max(0.0, extra - 0.10) / 2
            a1 = a0 - 0.17
            y = min(a1, a0 - extra) - 0.08
        else:
            a0 = a1 = y - 0.12 - extra
            y = a0 - (DY - 0.12)
        ay.append(a0)
        ey.append(a1)
        for n in sorted(ends.get(i, []), key=lambda n: frames[n][3] - frames[n][2]):
            y -= 0.06
            fbot[n] = y
            y -= 0.03
    H = 0.06 + head_h + 0.16 - y + 0.08
    fig, ax = canvas(TW, H)
    top = H - 0.06
    base = top - head_h - 0.16                               # y = 0 of the layout
    Y = lambda v: base + v                                   # noqa: E731

    # heads and lifelines
    for k, x, title, sub, kind in lifes:
        if kind == "actor":
            small_actor(ax, x, top, title)
        else:
            ax.add_patch(Rectangle((x - head_w / 2, top - head_h), head_w, head_h, zorder=3, ec=INK,
                                   fc=GREY if kind == "neural" else "white", lw=1.0,
                                   ls=KIND["store"]["ls"] if kind == "external" else "-"))
            block(ax, x, top - head_h / 2, title, [sub] if sub else (), fh=8.0, fb=FS, ls=1.1, z=4)
        line(ax, [(x, top - head_h - (0.02 if kind != "actor" else 0.12)), (x, 0.04)], lw=0.7, ls=LIFE,
             color=INK2, z=1)

    # activation bars
    bars = []
    for k, i0, i1, lv in acts:
        t, b = Y(ay[i0]) + 0.025, Y(ey[i1]) - 0.025
        bars.append((k, t, b, lv))
        ax.add_patch(Rectangle((X[k] - BAR / 2 + lv * BAR / 2, b), BAR, t - b, fc="white", ec=INK, lw=0.8,
                               zorder=3 + lv * 0.1))

    def edge(k, yy, right):
        lv = [l for kk, t, b, l in bars if kk == k and b - 1e-6 <= yy <= t + 1e-6]
        if not lv:
            return X[k]
        return X[k] + BAR / 2 + max(lv) * BAR / 2 if right else X[k] - BAR / 2

    # frames
    for n, (op, guard, i0, i1, xl, xr, sp, *gx) in enumerate(frames):
        t, b = Y(ftop[n]), Y(fbot[n])
        ax.add_patch(Rectangle((xl, b), xr - xl, t - b, fc="none", ec=INK, lw=0.8, zorder=2))
        tw = 0.075 * len(op) + 0.14
        ax.add_patch(Polygon([(xl, t), (xl + tw, t), (xl + tw, t - 0.11), (xl + tw - 0.06, t - 0.17), (xl, t - 0.17)],
                             closed=True, fc="white", ec=INK, lw=0.8, zorder=2.5))
        ax.text(xl + 0.06, t - 0.085, op, ha="left", va="center", fontsize=FS, fontweight="bold", color=INK, zorder=5)
        if guard:                                            # gx puts the guard clear of the activation bars
            ax.text(gx[0] if gx else xl + tw + 0.07, t - 0.085, "[%s]" % guard, ha="left", va="center", fontsize=FS,
                    color=INK, zorder=5, bbox=dict(fc="white", ec="none", pad=0.4))
        for i, g in sp:
            ys_ = Y(sepy[i])
            line(ax, [(xl, ys_), (xr, ys_)], lw=0.8, ls=(0, (4, 3)), z=2)
            ax.text(xl + 0.08, ys_ - 0.10, "[%s]" % g, ha="left", va="center", fontsize=FS, color=INK, zorder=5,
                    bbox=dict(fc="white", ec="none", pad=0.4))      # a lifeline passes behind the guard

    # messages
    num = 0
    for i, st in enumerate(steps):
        opt = st[-1] if isinstance(st[-1], dict) else {}
        num += 1
        if st[0] == "s":
            k, text = st[1], st[2]
            y0, y1 = Y(ay[i]), Y(ey[i])
            x0 = edge(k, y0 + 0.03, True)
            x1 = edge(k, y1, True)
            xo = X[k] + 0.30
            arrow(ax, [(x0, y0), (xo, y0), (xo, y1), (x1, y1)], z=4)
            ax.text(xo + 0.06, (y0 + y1) / 2, "%d: %s" % (num, text), ha="left", va="center", fontsize=FS,
                    color=INK, zorder=5, linespacing=1.12, bbox=dict(fc="white", ec="none", pad=0.4))
            continue
        kind, a, b, text = st[:4]
        yy = Y(ay[i])
        right = X[b] > X[a]
        x0, x1 = edge(a, yy, right), edge(b, yy, not right)
        if kind == "m":
            arrow(ax, [(x0, yy), (x1, yy)], z=4)
        else:
            arrow(ax, [(x0, yy), (x1, yy)], ls=(0, (3.5, 2.2)), head="open", z=4)
        lo, hi = min(x0, x1), max(x0, x1)
        if opt.get("ha") == "right":
            tx, ha = hi - 0.06, "right"
        else:
            tx, ha = lo + 0.06, "left"
        ax.text(tx, yy + 0.025, "%d: %s" % (num, text), ha=ha, va="bottom", fontsize=FS, color=INK, zorder=5,
                linespacing=1.12, bbox=dict(fc="white", ec="none", pad=0.4))
    save(fig, name)


def seq_audit():
    L = [("eng", 0.30, "Traffic\nengineer", None, "actor"), ("br", 1.10, "Browser", "web pages", "plain"),
         ("api", 2.20, "REST API", "server.py", "plain"), ("q", 3.24, "Job queue", "jobs.py", "plain"),
         ("run", 4.12, "Job runner", "run_job.py", "plain"), ("aud", 4.98, "Audit\npipeline", "audit.py", "plain"),
         ("fs", 5.95, "File store", "local disk", "plain")]
    S = [("m", "eng", "br", "choose a video, name the site"),         # 0
         ("m", "br", "api", "POST /api/uploads"),
         ("r", "api", "br", "upload id"),
         ("m", "br", "api", "PUT /api/uploads/{id}"),                  # 3  loop
         ("m", "api", "fs", "append the piece"),
         ("r", "api", "br", "received, done"),
         ("m", "eng", "br", "mark 4 or more ground points"),          # 6
         ("m", "br", "api", "POST /api/cameras"),
         ("s", "api", "fit the homography,\nmeasure the position error"),
         ("m", "api", "fs", "write cameras/<name>.json"),
         ("r", "api", "br", "position error"),
         ("m", "eng", "br", "start the audit"),                       # 11
         ("m", "br", "api", "POST /api/jobs (kind: video)"),
         ("m", "api", "q", "create(kind, params)"),
         ("m", "q", "fs", "save the job: queued"),
         ("m", "q", "run", "kick(): start run_job.py"),               # 15
         ("r", "q", "api", "job"),
         ("r", "api", "br", "job id"),
         ("m", "run", "aud", "audit.py video"),                       # 18  par
         ("s", "aud", "perception, scan,\nmargins, sweep"),
         ("m", "aud", "fs", "write tracks, results"),
         ("m", "run", "fs", "delete the video unless kept"),
         ("m", "run", "fs", "build.py: write page files"),
         ("r", "run", "q", "exit 0"),
         ("m", "q", "fs", "save the job: done"),
         ("m", "br", "api", "GET /api/jobs/{id}"),                    # 25  loop in par
         ("m", "api", "q", "status(job)"),
         ("r", "q", "api", "stage, percent"),
         ("r", "api", "br", "progress"),
         ("r", "br", "eng", "the new site appears")]                   # 29
    F = [("loop", "for each piece of the file", 3, 5, 0.86, 6.40, []),
         ("par", "", 18, 28, 0.86, 6.44, [(25, "meanwhile, the page asks")]),
         ("loop", "every few seconds, until the job ends", 25, 28, 0.92, 3.64, [])]
    A = [("br", 1, 2, 0), ("api", 1, 2, 0), ("br", 3, 5, 0), ("api", 3, 5, 0), ("br", 7, 10, 0), ("api", 7, 10, 0),
         ("api", 8, 8, 1), ("br", 12, 17, 0), ("api", 12, 17, 0), ("q", 13, 16, 0), ("run", 15, 23, 0),
         ("aud", 18, 20, 0), ("aud", 19, 19, 1), ("q", 23, 24, 0), ("br", 25, 28, 0), ("api", 25, 28, 0),
         ("q", 26, 27, 0)]
    sequence("seq_audit", L, S, F, A)


def seq_ask():
    L = [("u", 0.30, "Analyst", None, "actor"), ("br", 1.10, "Browser", "what-if lab", "plain"),
         ("api", 2.00, "REST API", "server.py", "plain"), ("eng", 3.08, "Engine\nadapter", "engine.py", "plain"),
         ("rdr", 4.18, "Plain-English\nreader", "whatif.py", "neural"),
         ("llm", 5.12, "Groq API", "outside service", "external"),
         ("mar", 6.00, "Margin\nsearch", "margin.py", "plain")]
    S = [("m", "u", "br", "type a what-if, e.g.\n“brake 0.3 s later”"),     # 0
         ("m", "br", "api", "POST /api/ask"),
         ("m", "api", "eng", "ask(file, a, b, t, text)"),
         ("s", "eng", "find the encounter,\npick road user A or B"),
         ("m", "eng", "rdr", "lm_parse(sentence)"),                      # 4
         ("m", "rdr", "llm", "chat completion"),                        # 5 opt
         ("r", "llm", "rdr", "JSON change"),
         ("r", "rdr", "eng", "change or None"),
         ("m", "eng", "rdr", "rule_parse(sentence)"),                    # 8 opt
         ("r", "rdr", "eng", "change or error"),
         ("r", "eng", "api", "not understood"),                          # 10 alt
         ("s", "eng", "rebuild the\nchanged path"),                     # 11 else
         ("m", "eng", "rdr", "apply(rec, e, change)"),
         ("m", "rdr", "mar", "contact(…) in continuous time"),
         ("r", "mar", "rdr", "contact moment, or none"),
         ("r", "rdr", "eng", "hit, moment"),
         ("r", "eng", "api", "result, read as"),                         # 16
         ("r", "api", "br", "JSON"),
         ("r", "br", "u", "both worlds, and how\nthe sentence was read")]
    F = [("opt", "GROQ_API_KEY is set", 5, 6, 3.50, 5.50, [], 4.30),
         ("opt", "no change yet", 8, 9, 2.50, 4.60, [], 3.20),
         ("alt", "no change could be read", 10, 16, 1.50, 6.44, [(11, "else")], 3.20)]
    A = [("br", 1, 17, 0), ("api", 1, 17, 0), ("eng", 2, 16, 0), ("eng", 3, 3, 1), ("rdr", 4, 7, 0), ("llm", 5, 6, 0),
         ("rdr", 8, 9, 0), ("eng", 11, 11, 1), ("rdr", 12, 15, 0), ("mar", 13, 14, 0)]
    sequence("seq_ask", L, S, F, A)


def seq_review():
    L = [("rev", 0.40, "Reviewer", None, "actor"), ("br", 1.80, "Browser", "Hand review and\nNear miss pages", "plain"),
         ("api", 3.62, "REST API", "server.py", "plain"), ("fs", 5.62, "File store", "results/", "plain")]
    S = [("m", "rev", "br", "open Hand review"),                         # 0
         ("m", "br", "api", "GET /api/handreview"),
         ("m", "api", "fs", "read review_sheet.csv"),
         ("r", "api", "br", "cases, each with its near miss"),
         ("m", "rev", "br", "start the shared review"),                  # 4
         ("m", "br", "api", "POST /api/review/next"),
         ("s", "api", "choose a case nobody has judged\nor holds; hold it for 10 minutes"),
         ("r", "api", "br", "case id"),
         ("m", "br", "api", "GET /api/event (file, a, b, t)"),           # 8 loop
         ("r", "api", "br", "tracks, replay, evidence"),
         ("r", "br", "rev", "replay of the near miss"),
         ("m", "rev", "br", "press 1, 2 or 3\n(real, artefact, unsure)"),
         ("m", "br", "api", "POST /api/reviews (id, verdict)"),
         ("m", "api", "fs", "write reviews.json\n(temp file, then rename)"),
         ("s", "api", "release the hold"),
         ("r", "api", "br", "saved: verdict, by, at"),
         ("m", "br", "api", "POST /api/review/next (after)"),
         ("r", "api", "br", "next case id, or none left"),              # 17
         ("m", "rev", "br", "write the verdicts\nto the sheet"),           # 18
         ("m", "br", "api", "POST /api/handreview/write"),
         ("m", "api", "fs", "fill the verdict and notes\ncolumns of review_sheet.csv"),
         ("r", "api", "br", "number of verdicts written")]
    F = [("loop", "while cases without a verdict are left", 8, 17, 0.14, 6.40, [])]
    A = [("br", 1, 3, 0), ("api", 1, 3, 0), ("br", 5, 7, 0), ("api", 5, 7, 0), ("api", 6, 6, 1),
         ("br", 8, 9, 0), ("api", 8, 9, 0), ("br", 12, 17, 0), ("api", 12, 15, 0), ("api", 14, 14, 1),
         ("api", 16, 17, 0), ("br", 19, 21, 0), ("api", 19, 21, 0)]
    sequence("seq_review", L, S, F, A, head_w=1.06)


# ====================================================================================== B.x activities, states
FA = 7.8                                     # text in action and state boxes
DH, DW = 0.12, 0.16                          # half height and half width of a decision diamond


def ah(text, fs=FA):
    """Height of an action or state box that holds this text."""
    return tl(fs) * nlines(text) + 0.13


def act(ax, cx, cy, text, w, kind="symbolic", fs=FA, r=0.09, rake=False):
    """A UML action, or a simple state: a rounded box centred on (cx, cy). Returns its anchor points."""
    h = ah(text, fs)
    k = KIND[kind]
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle="round,pad=0,rounding_size=%.3f" % r,
                                fc=k["fc"], ec=INK, lw=k["lw"], ls=k["ls"], zorder=2))
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fs, color=INK, linespacing=1.15, zorder=3)
    if rake:                                 # a call behaviour action: another diagram shows its inside
        x, y = cx + w / 2 - 0.11, cy - h / 2 + 0.045
        line(ax, [(x, y + 0.10), (x, y)], lw=0.8, z=3)
        line(ax, [(x - 0.045, y), (x - 0.045, y + 0.05), (x + 0.045, y + 0.05), (x + 0.045, y)], lw=0.8, z=3)
    return dict(cx=cx, cy=cy, w=w, h=h, t=(cx, cy + h / 2), b=(cx, cy - h / 2), l=(cx - w / 2, cy),
                r=(cx + w / 2, cy))


def choice(ax, cx, cy):
    """A decision or merge node."""
    ax.add_patch(Polygon([(cx, cy + DH), (cx + DW, cy), (cx, cy - DH), (cx - DW, cy)], closed=True, fc="white",
                         ec=INK, lw=LW, zorder=2))
    return dict(cx=cx, cy=cy, t=(cx, cy + DH), b=(cx, cy - DH), l=(cx - DW, cy), r=(cx + DW, cy))


def initial(ax, cx, cy, r=0.07):
    dot(ax, cx, cy, r)


def final(ax, cx, cy, r=0.09):
    ax.add_patch(Circle((cx, cy), r, fc="white", ec=INK, lw=LW, zorder=2))
    dot(ax, cx, cy, r * 0.58)


def fork_bar(ax, x0, x1, y, t=0.05):
    ax.add_patch(Rectangle((x0, y - t / 2), x1 - x0, t, fc=INK, ec=INK, lw=0, zorder=2))


def flow(ax, pts):
    """A control flow or a transition: a solid line with an open arrowhead."""
    arrow(ax, pts, head="open")


def guard(ax, x, y, s, ha="left", va="center"):
    label(ax, x, y, s, fs=FS, ha=ha, va=va)


def note(ax, x, top, w, text, fs=FS, fold=0.10):
    """A UML note: a box with a folded corner; (x, top) is its top-left corner."""
    h = tl(fs) * nlines(text) + 0.13
    y = top - h
    ax.add_patch(Polygon([(x, y), (x + w, y), (x + w, top - fold), (x + w - fold, top), (x, top)], closed=True,
                         fc="white", ec=INK, lw=0.8, zorder=2))
    line(ax, [(x + w - fold, top), (x + w - fold, top - fold), (x + w, top - fold)], lw=0.8, z=2.1)
    ax.text(x + 0.07, top - 0.065, text, ha="left", va="top", fontsize=fs, color=INK, linespacing=1.15, zorder=3)
    return (x, y, w, h)


def lanes(ax, xs, y0, y1, titles, hh=0.40):
    """Activity partitions (swimlanes) side by side: lane edges xs, a header row hh tall."""
    ax.add_patch(Rectangle((xs[0], y0), xs[-1] - xs[0], y1 - y0, fc="none", ec=INK, lw=LW, zorder=1))
    line(ax, [(xs[0], y1 - hh), (xs[-1], y1 - hh)], z=1)
    for x in xs[1:-1]:
        line(ax, [(x, y0), (x, y1)], z=1)
    for (a, b), (name, sub) in zip(zip(xs, xs[1:]), titles):
        cx = (a + b) / 2
        if sub:
            ax.text(cx, y1 - hh / 2 + 0.01, name, ha="center", va="bottom", fontsize=8.5, fontweight="bold",
                    color=INK, zorder=3)
            ax.text(cx, y1 - hh / 2 - 0.01, sub, ha="center", va="top", fontsize=FS, color=INK2, zorder=3)
        else:
            ax.text(cx, y1 - hh / 2, name, ha="center", va="center", fontsize=8.5, fontweight="bold", color=INK,
                    zorder=3)


def pin(ax, cx, cy, w=0.27, h=0.08):
    """An expansion node: the collection that goes into or comes out of an expansion region."""
    ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc="white", ec=INK, lw=0.8, zorder=3))
    for k in (1, 2):
        x = cx - w / 2 + k * w / 3
        line(ax, [(x, cy - h / 2), (x, cy + h / 2)], lw=0.8, z=3.1)


def connector(ax, cx, cy, name="A", r=0.11):
    """An activity connector: the flow leaves at one and comes back in at the other of the same name."""
    ax.add_patch(Circle((cx, cy), r, fc="white", ec=INK, lw=LW, zorder=2))
    ax.text(cx, cy, name, ha="center", va="center", fontsize=8.5, fontweight="bold", color=INK, zorder=3)


def composite(ax, x, y, w, h, name, inner="", r=0.12):
    """A composite state: a rounded box with its name and internal activities on top and a line under
    them. Returns the y of that line."""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=%.3f" % r, fc="white", ec=INK,
                                lw=LW, zorder=1))
    yl = y + h - 0.07
    ax.text(x + 0.12, yl, name, ha="left", va="top", fontsize=8.5, fontweight="bold", color=INK, zorder=3)
    yl -= lh(8.5, 1.15)
    if inner:
        ax.text(x + 0.12, yl - 0.01, inner, ha="left", va="top", fontsize=FS, color=INK, linespacing=1.15,
                zorder=3)
        yl -= tl(FS) * nlines(inner) + 0.03
    yl -= 0.05
    line(ax, [(x, yl), (x + w, yl)], z=1.2)
    return yl


class Stack:
    """Places shapes down the page: put() gives the centre offset (from the top) of the next shape."""

    def __init__(self, start, gap):
        self.o, self.g = start, gap

    def put(self, h, gap=None):
        c = self.o + (self.g if gap is None else gap) + h / 2
        self.o = c + h / 2
        return c


def act_audit():
    """Activity: auditing new footage, from the upload to the new site in the ranked list."""
    X = (0.02, 1.84, 3.62, 6.48)                   # lane edges: user | web app | audit job
    cu, cw, ca = 0.97, 2.73, 5.05
    cl, cr = 4.37, 5.80                            # two columns in the audit job's lane
    wu, ww, wl, wr = 1.40, 1.42, 1.26, 1.20
    HD, R0, RF, BT = 0.40, 0.07, 0.09, 0.05
    T = dict(
        choose="Upload a video or a tracks\nCSV, or give a live\ncamera’s address",
        mark="Mark at least 4 ground\npoints, each with its\nposition in metres",
        fit="Fit the homography and\nshow its position error",
        start="Start the audit; tick\n‘keep the video’ to keep it",
        queue="Queue the job; start it\nwhen no other job runs",
        watch="Watch the stage and\npercent; the page asks\nevery few seconds",
        detect="Find road users with\nthe detector, track them,\ndelete the video\nunless it is kept",
        convert="Convert the\nCSV to tracks",
        scan="Scan every pair for\nclose encounters (TTC\n≤ 4 s or gap ≤ 3 m)",
        margin="Search the smallest\nchange that collides;\nadd PET, flags",
        sweep="Sweep the what-ifs:\nwhere and when each\nchange collides",
        report="Write the report and\nreplay, build the pages,\nsave the job as done",
        show="Show the new site in\nthe ranked list",
        open="Open the site’s risk\nmap and action sheet",
    )
    hs = {k: ah(v) for k, v in T.items()}
    s = Stack(HD + 0.10, 0.14)
    o = {}
    o["start"] = s.put(2 * R0, 0.0)
    o["choose"] = s.put(hs["choose"])
    o["src"] = s.put(2 * DH)
    o["mark"] = s.put(max(hs["mark"], hs["fit"]), 0.17)
    o["err"] = s.put(2 * DH)
    o["merge"] = s.put(2 * DH, 0.18)
    o["start2"] = s.put(max(hs["start"], hs["queue"]))
    o["fork"] = s.put(BT)
    o["watch"] = s.o + 0.14 + hs["watch"] / 2
    o["kind"] = s.put(2 * DH)
    o["detect"] = s.put(max(hs["detect"], hs["convert"]), 0.17)
    o["merge2"] = s.put(2 * DH)
    o["rowA"] = s.put(max(hs["scan"], hs["margin"]))
    o["rowB"] = s.put(max(hs["sweep"], hs["report"]), 0.18)
    o["join"] = s.put(BT)
    o["show"] = s.put(max(hs["show"], hs["open"]))
    o["end"] = s.put(2 * RF)
    H = s.o + 0.10
    Y = {k: H - v for k, v in o.items()}
    fig, ax = canvas(TW, H)
    lanes(ax, X, 0.02, H - 0.02, [("User", ""), ("Web app", "browser and REST API"),
                                   ("Audit job", "run_job.py, audit.py, build.py")])

    # the user brings footage and, for a camera, calibrates it
    initial(ax, cu, Y["start"], R0)
    ch = act(ax, cu, Y["choose"], T["choose"], wu)
    flow(ax, [(cu, Y["start"] - R0), ch["t"]])
    src = choice(ax, cu, Y["src"])
    flow(ax, [ch["b"], src["t"]])
    mk = act(ax, cu, Y["mark"], T["mark"], wu)
    fit = act(ax, cw, Y["mark"], T["fit"], ww)
    flow(ax, [src["b"], mk["t"]])
    guard(ax, cu + 0.07, (src["b"][1] + mk["t"][1]) / 2, "[video or live]")
    mg = choice(ax, cu, Y["merge"])
    xc = 3.54                                      # the CSV's way past the camera steps
    flow(ax, [src["r"], (xc, Y["src"]), (xc, Y["merge"]), mg["r"]])
    guard(ax, 2.66, Y["src"] + 0.085, "[tracks CSV: no camera needed]", ha="center")
    flow(ax, [mk["r"], fit["l"]])
    er = choice(ax, cu, Y["err"])
    flow(ax, [fit["b"], (cw, Y["err"]), er["r"]])
    xl = 0.10
    flow(ax, [er["l"], (xl, Y["err"]), (xl, Y["mark"]), mk["l"]])
    guard(ax, 0.50, Y["err"] + 0.135, "[error too\nlarge]", ha="center")
    flow(ax, [er["b"], mg["t"]])
    guard(ax, cu + 0.07, (er["b"][1] + mg["t"][1]) / 2, "[error small\nenough]")

    # the audit is queued; the user watches while the job runs
    s2 = act(ax, cu, Y["start2"], T["start"], wu)
    qu = act(ax, cw, Y["start2"], T["queue"], ww)
    flow(ax, [mg["b"], s2["t"]])
    flow(ax, [s2["r"], qu["l"]])
    fork_bar(ax, 0.55, 5.40, Y["fork"], BT)
    flow(ax, [qu["b"], (cw, Y["fork"] + BT / 2)])
    wa = act(ax, cu, H - o["watch"], T["watch"], wu)
    flow(ax, [(cu, Y["fork"] - BT / 2), wa["t"]])
    kd = choice(ax, ca, Y["kind"])
    flow(ax, [(ca, Y["fork"] - BT / 2), kd["t"]])
    de = act(ax, cl, Y["detect"], T["detect"], wl, kind="neural")
    cv = act(ax, cr, Y["detect"] + (hs["detect"] - hs["convert"]) / 2, T["convert"], wr)
    flow(ax, [kd["l"], (cl, Y["kind"]), de["t"]])
    flow(ax, [kd["r"], (cr, Y["kind"]), cv["t"]])
    guard(ax, kd["l"][0] - 0.03, Y["kind"] + 0.085, "[video or live]", ha="right")
    guard(ax, kd["r"][0] + 0.03, Y["kind"] + 0.085, "[tracks CSV]")
    m2 = choice(ax, cl, Y["merge2"])
    flow(ax, [de["b"], m2["t"]])
    flow(ax, [cv["b"], (cr, Y["merge2"]), m2["r"]])
    sc = act(ax, cl, Y["rowA"], T["scan"], wl)
    mr = act(ax, cr, Y["rowA"], T["margin"], wr, rake=True)
    flow(ax, [m2["b"], sc["t"]])
    flow(ax, [sc["r"], mr["l"]])
    sw = act(ax, cr, Y["rowB"], T["sweep"], wr)
    rp = act(ax, cl, Y["rowB"], T["report"], wl)
    flow(ax, [mr["b"], sw["t"]])
    flow(ax, [sw["l"], rp["r"]])
    note(ax, cw - 0.78, (Y["fork"] + Y["join"]) / 2 + 0.46, 1.56,
         "Each step is skipped when\nits output is newer than\nits input, so a rerun goes\non where it stopped.\n"
         "A step that fails ends\nthe job as failed, with\nits log.")

    # both flows end, the new site is listed
    fork_bar(ax, 0.55, 4.75, Y["join"], BT)
    flow(ax, [rp["b"], (cl, Y["join"] + BT / 2)])
    flow(ax, [wa["b"], (cu, Y["join"] + BT / 2)])
    sh = act(ax, cw, Y["show"], T["show"], ww)
    op = act(ax, cu, Y["show"], T["open"], wu)
    flow(ax, [(cw, Y["join"] - BT / 2), sh["t"]])
    flow(ax, [sh["l"], op["r"]])
    final(ax, cu, Y["end"], RF)
    flow(ax, [op["b"], (cu, Y["end"] + RF)])
    key(ax, 3.80, Y["show"] + 0.11, ["neural"], fs=FS, w=0.30, h=0.15)
    key(ax, 3.80, Y["show"] - 0.13, ["symbolic"], fs=FS, w=0.30, h=0.15)
    save(fig, "act_audit")


def act_margin():
    """Activity: the risk-margin search for one close encounter, then how it is classified."""
    X = (0.02, 3.22, 6.48)
    HD, R0, RF = 0.40, 0.07, 0.09
    cx, w, wi = 2.05, 2.20, 1.72                   # the search's flow, its actions, actions in the region
    T = dict(
        a1="Take one close encounter: road users\nA and B and their riskiest moment t*",
        a2="Replay from 4 s before t* to 3 s after\non Kalman-smoothed tracks; note if\nthe two boxes already touch",
        b1="Replay 21 sizes of the change,\nfrom 0 up to its cap (3 s,\nor 50 % faster or slower)",
        b2="No margin\nup to the cap",
        b3="Bisect between size i−1\nand size i, 10 times",
        b4="Record the smallest size\nthat collides and when\nthe two touch",
        a4="Keep the smallest margin of each\nkind: timing, speed, braking",
        out="Set aside with the\nreason; not ranked",
        close="Too close to call:\nlisted on their own",
        near="Near miss: ranked\nin the audit report",
        ordinary="Ordinary encounter;\none found only by a\nspeed change ≤ 5 km/h\nis counted apart",
    )
    hs = {k: ah(v) for k, v in T.items()}
    s = Stack(HD + 0.10, 0.14)
    o = {}
    o["start"] = s.put(2 * R0, 0.0)
    o["a1"] = s.put(hs["a1"])
    o["a2"] = s.put(hs["a2"])
    o["rtop"] = s.o + 0.20
    s.o = o["rtop"] + 0.04
    o["b1"] = s.put(hs["b1"])
    o["d1"] = s.put(2 * DH)
    o["b3"] = s.put(hs["b3"], 0.30)
    o["b4"] = s.put(hs["b4"])
    o["m1"] = s.put(2 * DH)
    o["rbot"] = s.o + 0.18
    s.o = o["rbot"] + 0.04
    o["a4"] = s.put(hs["a4"])
    o["conn"] = s.put(0.22)
    H = s.o + 0.12
    Y = {k: H - v for k, v in o.items()}
    fig, ax = canvas(TW, H)
    lanes(ax, X, 0.02, H - 0.02, [("Margin search", "margin.py, run_margins.py"),
                                   ("Classification", "analyze_margins.py")])

    # the search
    initial(ax, cx, Y["start"], R0)
    a1 = act(ax, cx, Y["a1"], T["a1"], w)
    a2 = act(ax, cx, Y["a2"], T["a2"], w)
    flow(ax, [(cx, Y["start"] - R0), a1["t"]])
    flow(ax, [a1["b"], a2["t"]])
    rx0, rx1 = 0.12, 3.12
    ax.add_patch(FancyBboxPatch((rx0, Y["rbot"]), rx1 - rx0, Y["rtop"] - Y["rbot"],
                                boxstyle="round,pad=0,rounding_size=0.12", fc="white", ec=INK, lw=LW,
                                ls=(0, (3.5, 2.2)), zorder=1))
    ax.text(rx0 + 0.09, Y["rtop"] - 0.07, "«iterative»\nfor each change:\nroad user A or B;\n"
            "later or earlier\n(A only); faster or\nslower; braking later\n(if it brakes)",
            ha="left", va="top", fontsize=FS, color=INK, linespacing=1.15, zorder=3)
    pin(ax, cx, Y["rtop"])
    pin(ax, cx, Y["rbot"])
    flow(ax, [a2["b"], (cx, Y["rtop"] + 0.04)])
    b1 = act(ax, cx, Y["b1"], T["b1"], wi)
    flow(ax, [(cx, Y["rtop"] - 0.04), b1["t"]])
    d1 = choice(ax, cx, Y["d1"])
    flow(ax, [b1["b"], d1["t"]])
    b3 = act(ax, cx, Y["b3"], T["b3"], wi)
    flow(ax, [d1["b"], b3["t"]])
    guard(ax, cx + 0.07, (d1["b"][1] + b3["t"][1]) / 2, "[size i is the first\nthat collides]")
    xb = 0.66
    b2 = act(ax, xb, Y["b3"], T["b2"], 0.84)
    flow(ax, [d1["l"], (xb, Y["d1"]), b2["t"]])
    guard(ax, xb + 0.06, (Y["d1"] + b2["t"][1]) / 2, "[none\ncollides]")
    b4 = act(ax, cx, Y["b4"], T["b4"], wi)
    flow(ax, [b3["b"], b4["t"]])
    m1 = choice(ax, cx, Y["m1"])
    flow(ax, [b4["b"], m1["t"]])
    flow(ax, [b2["b"], (xb, Y["m1"]), m1["l"]])
    flow(ax, [m1["b"], (cx, Y["rbot"] + 0.04)])
    a4 = act(ax, cx, Y["a4"], T["a4"], w)
    flow(ax, [(cx, Y["rbot"] - 0.04), a4["t"]])
    connector(ax, cx, Y["conn"])
    flow(ax, [a4["b"], (cx, Y["conn"] + 0.11)])

    # the classification
    c2, cb, wb, xf = 3.62, 5.50, 1.20, 6.33
    top2 = H - HD - 0.02
    connector(ax, c2, top2 - 0.21)
    nt = note(ax, 3.92, top2 - 0.08, 2.48,
              "Quality checks, in this order: the two are\npedestrians; the boxes touch in the recording;\n"
              "a track turns back within 1 s (the point\njumped); a track lasts under 2 s.\n"
              "Box resolution: 0.2 m on drone footage,\n0.5 m on a pole camera.")
    yq = min(top2 - 0.21 - 0.11 - 0.14 - DH, nt[1] - 0.34)
    rows = [(yq, "[a quality\ncheck fails]", T["out"], "symbolic"),
            (yq - 0.64, "[gap below box\nresolution]", T["close"], "symbolic"),
            (yq - 1.28, "[timing or braking\nmargin ≤ 0.5 s]", T["near"], "symbolic")]
    prev = (c2, top2 - 0.21 - 0.11)
    for i, (y, g_, txt, kind) in enumerate(rows):
        d = choice(ax, c2, y)
        flow(ax, [prev, d["t"]])
        if i:
            guard(ax, c2 - 0.06, (prev[1] + d["t"][1]) / 2, "[else]", ha="right")
        bx = act(ax, cb, y, txt, wb, kind=kind)
        flow(ax, [d["r"], bx["l"]])
        guard(ax, (d["r"][0] + bx["l"][0]) / 2, y + 0.14, g_, ha="center")
        final(ax, xf, y, RF)
        flow(ax, [bx["r"], (xf - RF, y)])
        prev = d["b"]
    yo = rows[-1][0] - DH - 0.30 - hs["ordinary"] / 2
    ob = act(ax, cb, yo, T["ordinary"], wb)
    flow(ax, [prev, (c2, yo), ob["l"]])
    guard(ax, c2 - 0.06, prev[1] - 0.16, "[else]", ha="right")
    final(ax, xf, yo, RF)
    flow(ax, [ob["r"], (xf - RF, yo)])
    save(fig, "act_margin")


def stm_job():
    """State machine: the life of an audit job (webapp/jobs.py, webapp/run_job.py)."""
    hs1 = ah("Queued")
    hs2 = ah("a\nb")
    RT = 0.80                                     # offset of the top of Running
    W = TW
    # rows inside Running, worked out from its header
    head = 0.07 + lh(8.5, 1.15) + tl(FS) + 0.03 + 0.05
    o0 = RT + head + 0.13 + hs2 / 2
    oA = o0 + hs2 + 0.30
    och = oA + hs2 / 2 + 0.15
    oB = oA + hs2 + 0.32
    RB = oB + hs2 / 2 + 0.14                      # offset of the bottom of Running
    oT = RB + 0.62 + hs1 / 2                      # the states a job ends in
    H = oT + hs1 / 2 + 0.10
    fig, ax = canvas(W, H)

    def Y(v):
        return H - v

    initial(ax, 0.36, Y(0.24))
    qu = act(ax, 1.30, Y(0.30), "Queued", 0.95)
    flow(ax, [(0.43, Y(0.24)), (qu["l"][0], Y(0.24))])
    guard(ax, 0.62, Y(0.13), "create", ha="center")
    note(ax, 3.40, Y(0.06), 3.00,
         "A job that has ended is never run again: starting\nthe audit again makes a new job, and audit.py\n"
         "skips every step whose output is already up to date.")

    yl = composite(ax, 0.25, Y(RB), 6.15, RB - RT, "Running",
                   "do / run_job.py runs the steps; the app shows the stage it reads from the job’s log")
    flow(ax, [qu["b"], (1.30, Y(RT))])
    guard(ax, 1.38, Y((0.30 + hs1 / 2 + RT) / 2), "[nothing is running and this is\nthe oldest queued job] / kick()\n"
          "starts run_job.py as a process")

    c1, cd, c2, c3, c4, ws = 0.88, 1.44, 2.62, 3.98, 5.34, 1.18
    initial(ax, 0.36, Y(oA))
    st = act(ax, c1, Y(oA), "Starting", 0.56)
    flow(ax, [(0.43, Y(oA)), st["l"]])
    d = choice(ax, cd, Y(oA))
    flow(ax, [st["r"], d["l"]])
    w1 = act(ax, c2, Y(o0), "Building the world\nwithout the change", ws)
    w2 = act(ax, c3, Y(o0), "Building the world\nwith the change", ws)
    cm = act(ax, c4, Y(o0), "Comparing the\ntwo worlds", ws)
    fr = act(ax, c2, Y(oA), "Finding road users\nin the video", ws)
    td = act(ax, c3, Y(oA), "Turning detections\ninto tracks", ws)
    fe = act(ax, c4, Y(oA), "Finding every\nclose encounter", ws)
    wr = act(ax, c2, Y(oB), "Writing the report\nand the pages", ws)
    sw = act(ax, c3, Y(oB), "Sweeping the\nwhat-ifs", ws)
    sm = act(ax, c4, Y(oB), "Searching the smallest\nchange that collides", ws + 0.10)
    flow(ax, [d["t"], (cd, Y(o0)), w1["l"]])
    guard(ax, cd - 0.06, Y((o0 + oA - DH) / 2), "[scenario]", ha="right")
    flow(ax, [d["r"], fr["l"]])
    guard(ax, (d["r"][0] + fr["l"][0]) / 2, Y(oA) + 0.15, "[video\nor live]", ha="center")
    flow(ax, [d["b"], (cd, Y(och)), (c4 - 0.30, Y(och)), (c4 - 0.30, fe["b"][1])])
    guard(ax, cd - 0.06, Y((oA + DH + och) / 2), "[tracks]", ha="right")
    for a, b in ((w1, w2), (w2, cm), (fr, td), (td, fe)):
        flow(ax, [a["r"], b["l"]])
    flow(ax, [(c4 + 0.15, fe["b"][1]), (c4 + 0.15, sm["t"][1])])
    flow(ax, [sm["l"], sw["r"]])
    flow(ax, [sw["l"], wr["r"]])

    # how a job ends
    ends = [(0.95, "Cancelled", "cancel / stop the\nprocess tree"),
            (2.40, "Done", "the process ends\n[exit code 0]"),
            (3.85, "Failed", "the process ends\n[exit code ≠ 0]"),
            (5.25, "Interrupted", "[the process is gone,\nfound by kick()]")]
    boxes = {}
    for x, name, why in ends:
        boxes[name] = act(ax, x, Y(oT), name, 0.95)
        flow(ax, [(x, Y(RB)), boxes[name]["t"]])
        guard(ax, x + 0.06, Y((RB + oT - hs1 / 2) / 2), why)
    xg = 0.12
    flow(ax, [(qu["l"][0], Y(0.36)), (xg, Y(0.36)), (xg, Y(oT)), boxes["Cancelled"]["l"]])
    guard(ax, 0.47, Y(0.47), "cancel", ha="center")
    save(fig, "stm_job")


def stm_encounter():
    """State machine: the life of one close encounter, from the scan to a hand-review verdict."""
    h1, h2 = ah("a"), ah("a\nb")
    cx, ws = 0.95, 1.10
    oC = 0.22 + 0.07 + 0.44 + h1 / 2
    oM = oC + h1 + 0.44
    oq = oM + h1 / 2 + 0.25 + DH
    orr = oq + 0.62
    on = orr + 0.62
    oO = on + DH + 0.30 + h2 / 2
    H = oO + h2 / 2 + 0.12
    fig, ax = canvas(TW, H)

    def Y(v):
        return H - v

    initial(ax, cx, Y(0.22))
    ca = act(ax, cx, Y(oC), "Candidate", ws)
    flow(ax, [(cx, Y(0.22) - 0.07), ca["t"]])
    guard(ax, cx + 0.07, Y((0.29 + oC - h1 / 2) / 2), "the scan finds TTC\n≤ 4 s or a gap ≤ 3 m")
    me = act(ax, cx, Y(oM), "Measured", ws)
    flow(ax, [ca["b"], me["t"]])
    guard(ax, cx + 0.07, Y((oC + oM) / 2), "the margin search\nreplays the pair")
    nt = note(ax, 1.91, Y(0.70), 1.40,
              "Quality checks, in order:\nthe two are pedestrians;\nthe boxes touch in the\nrecording; a track turns\n"
              "back (a jump); a track\nlasts under 2 s.\nBox resolution: 0.2 m\n(drone), 0.5 m (pole).")
    rows = [(oq, "[a quality\ncheck fails]", "Set aside\n(not ranked)"),
            (orr, "[gap below box\nresolution]", "Too close\nto call")]
    prev = me["b"]
    for i, (oy, g_, name) in enumerate(rows):
        d = choice(ax, cx, Y(oy))
        flow(ax, [prev, d["t"]])
        if i:
            guard(ax, cx - 0.06, (prev[1] + d["t"][1]) / 2, "[else]", ha="right")
        bx = act(ax, 2.55, Y(oy), name, ws)
        flow(ax, [d["r"], bx["l"]])
        guard(ax, (d["r"][0] + bx["l"][0]) / 2, Y(oy) + 0.14, g_, ha="center")
        prev = d["b"]
        if i == 0:
            line(ax, [(2.55, nt[1]), bx["t"]], lw=0.8, ls=DASH)
    dn = choice(ax, cx, Y(on))
    flow(ax, [prev, dn["t"]])
    guard(ax, cx - 0.06, (prev[1] + dn["t"][1]) / 2, "[else]", ha="right")
    ob = act(ax, cx, Y(oO), "Ordinary\nencounter", ws)
    flow(ax, [dn["b"], ob["t"]])
    guard(ax, cx - 0.06, (dn["b"][1] + ob["t"][1]) / 2, "[else]", ha="right")

    # the near miss and its review
    nx0, nx1, nt0 = 3.40, 6.45, 0.62
    nb = on + 0.26
    composite(ax, nx0, Y(nb), nx1 - nx0, nb - nt0, "Near miss", "entry / rank it in the audit report")
    flow(ax, [dn["r"], (nx0, Y(on))])
    guard(ax, (dn["r"][0] + nx0) / 2, Y(on) + 0.14, "[timing or braking\nmargin ≤ 0.5 s]", ha="center")
    jx0, jx1, jt = 5.00, 6.33, 1.25
    sub = ["Real", "Tracking error", "Unsure"]
    j_line_o = jt + 0.07 + lh(8.5, 1.15) + 0.01 + 2 * tl(FS) + 0.03 + 0.05
    so = [j_line_o + 0.12 + h1 / 2 + 0.42 * k for k in range(3)]
    jb = so[-1] + h1 / 2 + 0.12
    composite(ax, jx0, Y(jb), jx1 - jx0, jb - jt, "Judged", "key 1, 2 or 3 /\nchange the verdict")
    sx = (jx0 + jx1) / 2 + 0.05
    sb = [act(ax, sx, Y(v), n, 1.0) for v, n in zip(so, sub)]
    ux = 4.10
    initial(ax, ux, Y(so[0] - 0.12))
    un = act(ax, ux, Y(so[1]), "Unreviewed", 0.98)
    flow(ax, [(ux, Y(so[0] - 0.12) - 0.07), un["t"]])
    for k, b in enumerate(sb):
        y0 = un["cy"] + (1 - k) * 0.07
        flow(ax, [(un["r"][0], y0), b["l"]])
        xm = 4.80
        ym = y0 + (b["cy"] - y0) * (xm - un["r"][0]) / (b["l"][0] - un["r"][0])
        guard(ax, xm, ym, "key %d" % (k + 1), ha="center")
    yb = Y(jb + 0.22)
    flow(ax, [(sx, Y(jb)), (sx, yb), (ux, yb), un["b"]])
    guard(ax, (ux + sx) / 2 + 0.05, yb - 0.11, "the same key again / clear the verdict", ha="center")
    save(fig, "stm_encounter")


# ====================================================================================== main
FIGURES = {
    "act_audit": act_audit,
    "act_margin": act_margin,
    "stm_job": stm_job,
    "stm_encounter": stm_encounter,
    "seq_audit": seq_audit,
    "seq_ask": seq_ask,
    "seq_review": seq_review,
    "usecases": usecases,
    "classes": classes,
    "er": er,
    "deployment": deployment,
    "components": components,
    "context": context,
    "architecture": architecture,
    "dataflow": dataflow,
}

if __name__ == "__main__":
    names = sys.argv[1:] or list(FIGURES)
    for n in names:
        FIGURES[n]()
