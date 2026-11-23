"""
docs/srs/make_srs_figures.py  -  the four design diagrams of the SRS (and Presentation II)

Same house style as docs/make_workflow.py (Arial, Okabe and Ito palette): blue is neural
(learned from data), green is symbolic (explicit rules you can read), orange is what the
user sees, grey is storage and outside services.

    python -E -P docs/srs/make_srs_figures.py

Writes fig_architecture.png, fig_usecases.png, fig_job_states.png and fig_data_model.png
next to this file (200 dpi).
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                    # noqa: E402
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Ellipse, Circle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BLUE, GREEN, ORANGE, GREY = "#0072B2", "#009E73", "#E69F00", "#7F7F7F"
TXT, TXT2 = "#222222", "#555555"
FILL = {"neural": "#DCEBF5", "symbolic": "#DCF0E9", "out": "#FBEEDA", "store": "#EEEEEE", "plain": "#FFFFFF"}
EDGE = {"neural": BLUE, "symbolic": GREEN, "out": ORANGE, "store": GREY, "plain": GREY}

matplotlib.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
    "figure.facecolor": "white", "savefig.facecolor": "white",
})


def canvas(w, h):
    fig = plt.figure(figsize=(w, h))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, kind, head, lines=(), fs=9.0, sub=7.4, lw=1.1, align="center"):
    """A rounded box; (x, y) is its lower-left corner, in inches."""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.07",
                                fc=FILL[kind], ec=EDGE[kind], lw=lw, zorder=2))
    if lines:
        ax.text(x + w / 2, y + h - 0.17, head, ha="center", va="center", fontsize=fs,
                fontweight="bold", color=TXT, zorder=3)
        ax.text(x + w / 2, y + (h - 0.30) / 2, "\n".join(lines), ha="center", va="center",
                fontsize=sub, color=TXT2, linespacing=1.15, zorder=3)
    else:
        ax.text(x + w / 2, y + h / 2, head, ha="center", va="center", fontsize=fs,
                fontweight="bold", color=TXT, zorder=3)


def band(ax, x, y, w, h, title, colour):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.10",
                                fc="none", ec=colour, lw=1.0, ls=(0, (4, 3)), zorder=1))
    ax.text(x + 0.12, y + h - 0.14, title, ha="left", va="center", fontsize=8.6,
            fontweight="bold", color=colour, zorder=3)


def arrow(ax, x0, y0, x1, y1, colour=TXT, lw=1.1, both=False, rad=0.0, ls="-"):
    style = "<|-|>" if both else "-|>"
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle=style + ",head_width=2.6,head_length=4.5",
                                 connectionstyle="arc3,rad=%.2f" % rad, lw=lw, color=colour,
                                 linestyle=ls, zorder=1.5, shrinkA=0, shrinkB=0))


def legend(ax, x, y, items, fs=8.0):
    for k, (kind, label) in enumerate(items):
        xx = x + k * 2.55
        ax.add_patch(FancyBboxPatch((xx, y - 0.09), 0.36, 0.18, boxstyle="round,pad=0,rounding_size=0.04",
                                    fc=FILL[kind], ec=EDGE[kind], lw=1.0))
        ax.text(xx + 0.46, y, label, ha="left", va="center", fontsize=fs, color=TXT)


def save(fig, name):
    path = os.path.join(HERE, name)
    fig.savefig(path, dpi=200)
    plt.close(fig)
    if name.endswith("_p.png"):              # portrait versions: trim the empty margin
        from PIL import Image, ImageChops
        im = Image.open(path).convert("RGB")
        box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
        if box:
            m = 10
            im.crop((max(0, box[0] - m), max(0, box[1] - m), min(im.width, box[2] + m),
                     min(im.height, box[3] + m))).save(path)
    print("wrote", name)


# ------------------------------------------------------------------ 1. architecture
def architecture():
    W, H = 12.0, 8.4
    fig, ax = canvas(W, H)
    L, R = 0.25, 9.35                    # main stack from L to R; outside services to the right

    # users
    band(ax, L, 7.45, R - L, 0.80, "Users (any web browser)", ORANGE)
    users = ["Traffic engineer / Safe City operator", "Road safety researcher", "Insurer / investigator",
             "Project team reviewer"]
    uw = (R - L - 0.30 - 0.15 * 3) / 4
    for k, u in enumerate(users):
        box(ax, L + 0.15 + k * (uw + 0.15), 7.55, uw, 0.42, "plain", u, fs=8.0)

    # presentation
    band(ax, L, 5.95, R - L, 1.32, "Presentation layer: web pages (HTML, CSS, JavaScript) and printable reports", ORANGE)
    pages = [("Overview", "sites ranked"), ("Site", "risk map, action sheet"), ("Control room", "feeds and alerts"),
             ("Near miss", "replay, what-if lab"), ("What if", "two worlds compared"), ("Add footage", "4-step wizard")]
    pw = (R - L - 0.30 - 0.12 * 5) / 6
    for k, (p, s) in enumerate(pages):
        box(ax, L + 0.15 + k * (pw + 0.12), 6.43, pw, 0.56, "out", p, [s], fs=8.4, sub=7.0)
    ax.text(L + 0.15, 6.18, "also: Clip player, Find and export, Compare, Hand review, Incident report, Audits running, "
            "Method; static HTML risk report, replay and action sheet per site", ha="left", va="center",
            fontsize=7.3, color=TXT2)

    # application
    band(ax, L, 4.55, R - L, 1.22, "Application layer: Python web server (FastAPI + Uvicorn on 127.0.0.1:8050)", GREEN)
    apps = [("REST API", ["server.py", "JSON over HTTP"]), ("Engine adapter", ["engine.py", "scenes, what-ifs"]),
            ("Job queue and runner", ["jobs.py, run_job.py", "one audit at a time"]),
            ("Results builder", ["build.py", "small files per page"])]
    aw = (R - L - 0.30 - 0.15 * 3) / 4
    for k, (a, s) in enumerate(apps):
        box(ax, L + 0.15 + k * (aw + 0.15), 4.65, aw, 0.72, "symbolic", a, s, fs=8.6, sub=7.0)

    # core engine
    band(ax, L, 2.68, R - L, 1.70, "Core engine: symbolic reasoning (every decision is logged)", GREEN)
    eng = [("Conflict scan", ["TTC, PET, gap", "scan_conflicts, ssm"]),
           ("Margin search", ["bisection, continuous", "contact; margin.py"]),
           ("What-if sweep", ["up to 120 changes", "scene_audit.py"]),
           ("World model", ["everyone reacts", "world.py, scenario.py"])]
    eng2 = [("Plain-English reader", ["language model or rules", "whatif.py"], "neural"),
            ("Reports", ["report, replay,", "action sheet"], "symbolic"),
            ("Evaluation", ["labels, crash records,", "possible crashes"], "symbolic")]
    ew = (R - L - 0.30 - 0.15 * 3) / 4
    for k, (a, s) in enumerate(eng):
        box(ax, L + 0.15 + k * (ew + 0.15), 3.50, ew, 0.66, "symbolic", a, s, fs=8.6, sub=7.0)
    ew2 = (R - L - 0.30 - 0.15 * 2) / 3
    for k, (a, s, kind) in enumerate(eng2):
        box(ax, L + 0.15 + k * (ew2 + 0.15), 2.76, ew2, 0.62, kind, a, s, fs=8.6, sub=7.0)

    # perception and data
    band(ax, L, 1.30, R - L, 1.20, "Perception and data preparation", BLUE)
    per = [("Perception", ["YOLO11 + UVH-26, ByteTrack,", "homography to metres"], "neural"),
           ("Dataset converters", ["six open datasets,", "any CSV of tracks"], "symbolic"),
           ("Kinematic state", ["Kalman + RTS smoother,", "heading, footprints"], "symbolic"),
           ("Physics fitting", ["IDM per road-user type", "and per city"], "symbolic")]
    for k, (a, s, kind) in enumerate(per):
        box(ax, L + 0.15 + k * (ew + 0.15), 1.38, ew, 0.70, kind, a, s, fs=8.6, sub=7.0)

    # storage
    band(ax, L, 0.10, R - L, 1.02, "Storage: files on the local disk (no database server)", GREY)
    sto = [("Common tracks", [".npz per recording"]), ("Results", ["conflicts, margins, sweeps"]),
           ("Camera files", ["cam.json ground points"]), ("Uploads", ["deleted after tracking"])]
    for k, (a, s) in enumerate(sto):
        box(ax, L + 0.15 + k * (ew + 0.15), 0.20, ew, 0.58, "store", a, s, fs=8.6, sub=7.0)

    # vertical flow between layers
    xm = (L + R) / 2
    for y0, y1 in ((7.45, 7.27), (5.95, 5.77), (4.55, 4.38), (2.68, 2.50), (1.30, 1.12)):
        arrow(ax, xm, y0, xm, y1, both=True, colour=TXT, lw=1.0)

    # key (top right)
    X0, XW = 9.65, 2.15
    ax.text(X0, 8.05, "Key", ha="left", va="center", fontsize=8.8, fontweight="bold", color=TXT)
    for k, (kind, label) in enumerate((("neural", "neural: learned from data"),
                                       ("symbolic", "symbolic: rules you can read"),
                                       ("out", "what the user sees"),
                                       ("store", "storage and outside services"))):
        yy = 7.72 - 0.34 * k
        ax.add_patch(FancyBboxPatch((X0, yy - 0.09), 0.34, 0.18, boxstyle="round,pad=0,rounding_size=0.04",
                                    fc=FILL[kind], ec=EDGE[kind], lw=1.0))
        ax.text(X0 + 0.44, yy, label, ha="left", va="center", fontsize=7.6, color=TXT)

    # outside services, each level with the layer it talks to
    ax.text(X0 + XW / 2, 4.62, "Outside the system", ha="center", va="center", fontsize=8.8,
            fontweight="bold", color=GREY)
    box(ax, X0, 3.55, XW, 0.72, "neural", "Language model service", ["Groq API over HTTPS;", "optional"], fs=8.4, sub=7.0)
    arrow(ax, R, 3.91, X0, 3.91, both=True, colour=GREY, lw=0.9)
    box(ax, X0, 2.76, XW, 0.62, "store", "Crash records", ["police data with positions"], fs=8.4, sub=7.0)
    arrow(ax, X0, 3.07, R, 3.07, colour=GREY, lw=0.9)
    for y, t in ((2.10, "Live camera: RTSP, HTTP, webcam"), (1.70, "Video files from any camera"),
                 (1.30, "Open datasets (six)")):
        box(ax, X0, y, XW, 0.34, "store", t, fs=7.6)
        arrow(ax, X0, y + 0.17, R, y + 0.17, colour=GREY, lw=0.9)
    save(fig, "fig_architecture.png")


# ------------------------------------------------------------------ 2. use cases
def stick(ax, x, y, label, colour=TXT, fs=8.4):
    ax.add_patch(Circle((x, y + 0.42), 0.11, fc="white", ec=colour, lw=1.2, zorder=3))
    ax.plot([x, x], [y + 0.31, y + 0.02], color=colour, lw=1.2, zorder=3)
    ax.plot([x - 0.18, x + 0.18], [y + 0.22, y + 0.22], color=colour, lw=1.2, zorder=3)
    ax.plot([x, x - 0.15], [y + 0.02, y - 0.22], color=colour, lw=1.2, zorder=3)
    ax.plot([x, x + 0.15], [y + 0.02, y - 0.22], color=colour, lw=1.2, zorder=3)
    ax.text(x, y - 0.36, label, ha="center", va="top", fontsize=fs, color=colour, linespacing=1.1, zorder=4,
            bbox=dict(fc="white", ec="none", pad=1.0))


def usecases():
    W, H = 10.6, 7.9
    fig, ax = canvas(W, H)
    bx, by, bw, bh = 2.75, 0.18, 5.1, 7.55
    ax.add_patch(FancyBboxPatch((bx, by), bw, bh, boxstyle="round,pad=0,rounding_size=0.12",
                                fc="#FAFAFA", ec=TXT, lw=1.2, zorder=0))
    ax.text(bx + bw / 2, by + bh - 0.22, "Latent Risk Auditor", ha="center", va="center",
            fontsize=10.5, fontweight="bold", color=TXT)
    cx, ew, eh = bx + bw / 2, 3.55, 0.42
    names = ["Add footage or tracks", "Mark ground points (calibrate the camera)", "Run an audit in the background",
             "View sites ranked by risk", "Read a site's risk map and action sheet", "Watch the control room",
             "Inspect a near miss in the what-if lab", "Ask a what-if in plain English",
             "Run a scene what-if (world model)", "Find, filter, compare and export near misses",
             "Print an incident report", "Check against labelled conflicts and crash records",
             "Review near misses by hand"]
    ys = [7.0 - 0.53 * k for k in range(len(names))]
    for t, y in zip(names, ys):
        ax.add_patch(Ellipse((cx, y), ew, eh, fc="white", ec=GREEN, lw=1.1, zorder=2))
        ax.text(cx, y, t, ha="center", va="center", fontsize=7.9, color=TXT, zorder=3)

    actors = {"eng": (1.05, 4.95, "Traffic engineer /\nSafe City operator", TXT),
              "res": (1.05, 1.95, "Road safety\nresearcher", TXT),
              "cam": (9.55, 6.55, "Camera or\nfootage source", GREY),
              "llm": (9.55, 3.55, "Language model\nservice", GREY),
              "team": (9.55, 0.95, "Project team\nreviewer", TXT)}
    for k, (x, y, t, c) in actors.items():
        stick(ax, x, y, t, colour=c)

    def link(a, i, colour=TXT2):
        x, y = actors[a][0], actors[a][1] + 0.15
        left = x < cx
        ax.plot([x + (0.25 if left else -0.25), cx - ew / 2 if left else cx + ew / 2], [y, ys[i]],
                color=colour, lw=0.75, zorder=1)

    for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10):
        link("eng", i)
    for i in (3, 4, 6, 7, 8, 9, 11):
        link("res", i)
    link("cam", 0, GREY)
    link("llm", 7, GREY)
    link("team", 6)
    link("team", 12)
    save(fig, "fig_usecases.png")


# ------------------------------------------------------------------ 3. job states
def job_states():
    W, H = 12.0, 3.9
    fig, ax = canvas(W, H)
    box(ax, 0.25, 1.55, 1.55, 0.80, "out", "Queued", ["submitted from", "Add footage or What if"], fs=9.2, sub=7.0)
    # running, with its stages
    ax.add_patch(FancyBboxPatch((2.35, 0.55), 6.25, 2.80, boxstyle="round,pad=0,rounding_size=0.10",
                                fc=FILL["symbolic"], ec=GREEN, lw=1.2, zorder=1))
    ax.text(2.50, 3.13, "Running  (own process; progress, frames a second and stage shown live; resumable)",
            ha="left", va="center", fontsize=8.8, fontweight="bold", color=TXT)
    stages = [("1  Perception", "detect, track,\nmetres"), ("2  Tracks", "common format;\nvideo deleted*"),
              ("3  Kinematics", "smooth, heading,\nfootprints"), ("4  Conflict scan", "TTC, PET,\nclosest gap"),
              ("5  Margin search", "smallest change\nthat collides"), ("6  What-if sweep", "up to 120\nper encounter"),
              ("7  Build results", "report, replay,\naction sheet")]
    sw, gap = 1.40, 0.13
    for k, (a, b) in enumerate(stages):
        row, col = divmod(k, 4)
        x = 2.55 + col * (sw + gap)
        y = 1.85 if row == 0 else 0.75
        box(ax, x, y, sw, 0.95, "plain", a, [b], fs=8.0, sub=7.0)
        if k < len(stages) - 1:
            if col < 3 and k != 3:
                arrow(ax, x + sw, y + 0.47, x + sw + gap, y + 0.47, lw=1.0)
    # row 1 ends at stage 4; an elbow carries the flow down to stage 5
    xa, xb, ymid = 2.55 + 3 * (sw + gap) + sw / 2, 2.55 + 0.5 * sw, 1.775
    ax.plot([xa, xa, xb], [1.85, ymid, ymid], color=TXT, lw=1.0, zorder=1.5)
    arrow(ax, xb, ymid, xb, 1.70, lw=1.0)
    box(ax, 9.20, 2.45, 1.40, 0.70, "out", "Done", ["new site in the app"], fs=9.2, sub=7.0)
    box(ax, 9.20, 1.45, 1.40, 0.70, "store", "Failed", ["error kept in the log"], fs=9.2, sub=7.0)
    box(ax, 9.20, 0.45, 1.40, 0.70, "store", "Cancelled", ["by the user"], fs=9.2, sub=7.0)
    arrow(ax, 1.80, 1.95, 2.35, 1.95)
    arrow(ax, 8.60, 2.80, 9.20, 2.80)
    arrow(ax, 8.60, 1.80, 9.20, 1.80)
    arrow(ax, 8.60, 0.80, 9.20, 0.80)
    arrow(ax, 10.60, 1.80, 11.05, 1.80, colour=TXT2)
    arrow(ax, 10.60, 0.80, 11.05, 0.80, colour=TXT2)
    ax.plot([11.05, 11.05], [0.80, 3.62], color=TXT2, lw=1.0)
    ax.plot([11.05, 1.02], [3.62, 3.62], color=TXT2, lw=1.0)
    arrow(ax, 1.02, 3.62, 1.02, 2.35, colour=TXT2)
    ax.text(6.0, 3.74, "run again: finished stages are skipped", ha="center", va="center", fontsize=7.6,
            color=TXT2, style="italic")
    ax.text(2.40, 0.30, "* the uploaded video is deleted once its tracks exist, unless the user ticked "
            "\"keep the video\"", ha="left", va="center", fontsize=7.2, color=TXT2)
    save(fig, "fig_job_states.png")


# ------------------------------------------------------------------ 4. data model
def entity(ax, x, y, w, name, fields, kind="symbolic"):
    h = 0.30 + 0.205 * len(fields)
    ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.05",
                                fc="white", ec=EDGE[kind], lw=1.1, zorder=2))
    ax.add_patch(FancyBboxPatch((x, y - 0.30), w, 0.30, boxstyle="round,pad=0,rounding_size=0.05",
                                fc=FILL[kind], ec=EDGE[kind], lw=1.1, zorder=2))
    ax.text(x + w / 2, y - 0.15, name, ha="center", va="center", fontsize=8.6, fontweight="bold",
            color=TXT, zorder=3)
    for k, f in enumerate(fields):
        ax.text(x + 0.09, y - 0.42 - 0.205 * k, f, ha="left", va="center", fontsize=7.2, color=TXT2, zorder=3)
    return (x, y, w, h)


def rel(ax, a, b, sa, sb, la="", lb="", side=("r", "l")):
    def port(e, s):
        x, y, w, h = e
        return {"r": (x + w, y - h / 2), "l": (x, y - h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y - h)}[s]
    (x0, y0), (x1, y1) = port(a, side[0]), port(b, side[1])
    ax.plot([x0, x1], [y0, y1], color=TXT2, lw=0.9, zorder=1)
    def lab(x, y, t):
        ax.text(x, y, t, ha="center", va="center", fontsize=7.2, color=TXT, zorder=3,
                bbox=dict(fc="white", ec="none", pad=0.4))
    dx, dy = x1 - x0, y1 - y0
    n = max((dx * dx + dy * dy) ** 0.5, 1e-6)
    ux, uy = dx / n, dy / n                 # along the line
    px, py = -uy, ux                        # across it: labels sit beside the line, not on it
    if abs(py) < 1e-9 and px < 0:           # downward lines: put the labels on the right
        px = -px
    if py < 0:                              # never below a sloping line
        px, py = -px, -py
    off, k = min(0.22, 0.26 * n), 0.11
    lab(x0 + off * ux + k * px, y0 + off * uy + k * py, sa)
    lab(x1 - off * ux + k * px, y1 - off * uy + k * py, sb)
    if la:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 - 0.13, la, ha="center", va="center", fontsize=6.9,
                color=TXT2, style="italic", zorder=3)


def data_model():
    W, H = 12.0, 6.7
    fig, ax = canvas(W, H)
    site = entity(ax, 0.25, 6.45, 2.15, "Site", ["key, name, city, country", "sensor (drone or CCTV)",
                                                  "background picture", "licence and credit"], "out")
    rec = entity(ax, 3.20, 6.45, 2.35, "Recording", ["file name, site key", "frame rate, duration",
                                                     "start time", "source dataset or upload"])
    cam = entity(ax, 6.40, 6.45, 2.45, "Camera calibration", ["image points, ground points (m)",
                                                              "check points, homography", "position error (m)"], "neural")
    user = entity(ax, 9.55, 6.45, 2.20, "Road user track", ["agent id, common class", "source label",
                                                            "footprint length, width", "per frame: x, y, vx, vy, yaw"])
    enc = entity(ax, 3.20, 3.75, 2.35, "Encounter", ["road users A and B", "time of closest approach",
                                                     "min TTC, PET, closest gap", "conflict type, quality gate"])
    mar = entity(ax, 6.40, 3.75, 2.45, "Margin result", ["timing, braking, speed margins", "who changes, which way",
                                                          "near-miss flag", "evidence: every contact check"])
    wif = entity(ax, 9.55, 3.75, 2.20, "What-if result", ["change kind and size", "contact moment, place",
                                                          "weight (how ordinary)"])
    rev = entity(ax, 0.25, 1.30, 2.15, "Review verdict", ["real / tracking error / unsure", "note, reviewer name",
                                                          "time saved"], "out")
    scn = entity(ax, 3.20, 1.30, 2.35, "Scenario (two worlds)", ["change, who, stretch", "near misses new and gone",
                                                                 "sign-test chance", "contacts not avoided"])
    crash = entity(ax, 0.25, 3.75, 2.15, "Crash record", ["position, year", "kind, severity"], "store")
    fl = entity(ax, 6.40, 1.30, 2.45, "Possible-crash flag", ["pair and moment", "closing speed, speed drop",
                                                              "for a person to check"])
    rel(ax, site, rec, "1", "*", side=("r", "l"))
    rel(ax, rec, cam, "1", "0..1", side=("r", "l"))
    rel(ax, rec, enc, "1", "*", side=("b", "t"))
    rel(ax, enc, mar, "1", "1", side=("r", "l"))
    rel(ax, mar, wif, "1", "*", side=("r", "l"))
    rel(ax, enc, rev, "1", "0..1", side=("l", "t"))
    rel(ax, enc, scn, "*", "*", side=("b", "t"))
    rel(ax, site, crash, "1", "*", side=("b", "t"))
    rel(ax, mar, fl, "1", "0..1", side=("b", "t"))
    # recording has many road users: drawn over the top
    x0, y0 = rec[0] + rec[2] / 2 + 0.5, rec[1]
    x1, y1 = user[0] + user[2] / 2, user[1]
    ax.plot([x0, x0, x1, x1], [y0, y0 + 0.13, y0 + 0.13, y1], color=TXT2, lw=0.9)
    ax.text(x0 + 0.12, y0 + 0.02, "1", fontsize=7.2, color=TXT, va="bottom")
    ax.text(x1 + 0.12, y1 + 0.02, "*", fontsize=7.2, color=TXT, va="bottom")
    ax.text(9.6, 1.05, "Encounter links two Road user tracks.\nEvery entity is a file on disk:\n"
            ".npz tracks, JSON and CSV results.", ha="left", va="top", fontsize=7.4, color=TXT2, style="italic")
    save(fig, "fig_data_model.png")


# ======================================================================================
# Portrait versions for the printed SRS: drawn at about 7.3 in wide, so that the text
# stays readable (about 6.5 pt and up) when the figure is placed at the 6.5 in text width.
# The wide versions above are for slides.
# ======================================================================================
def chip_key(ax, y, xs):
    keys = (("neural", "neural: learned from data"), ("symbolic", "symbolic: readable rules"),
            ("out", "what the user sees"), ("store", "storage, outside services"))
    for (kind, label), xx in zip(keys, xs):
        ax.add_patch(FancyBboxPatch((xx, y - 0.08), 0.30, 0.16, boxstyle="round,pad=0,rounding_size=0.03",
                                    fc=FILL[kind], ec=EDGE[kind], lw=1.0))
        ax.text(xx + 0.38, y, label, ha="left", va="center", fontsize=7.6, color=TXT)


def architecture_p():
    W, H = 7.3, 9.3
    fig, ax = canvas(W, H)
    L, RF, RL = 0.08, 7.22, 5.55
    chip_key(ax, 9.12, [0.10, 1.92, 3.74, 5.42])

    band(ax, L, 8.05, RF - L, 0.85, "Users (any web browser)", ORANGE)
    users = ["Traffic engineer /\nSafe City operator", "Road safety\nresearcher", "Insurer /\ninvestigator",
             "Project team\nreviewer"]
    uw = (RF - L - 0.24 - 0.10 * 3) / 4
    for k, u in enumerate(users):
        box(ax, L + 0.12 + k * (uw + 0.10), 8.11, uw, 0.50, "plain", u, fs=7.9)

    band(ax, L, 6.55, RF - L, 1.33, "Presentation layer: web pages and printable reports", ORANGE)
    pages = [("Overview", "sites ranked"), ("Site", "risk map, action sheet"), ("Control room", "feeds and alerts"),
             ("Near miss", "replay, what-if lab"), ("What if", "two worlds"), ("Add footage", "4-step wizard")]
    pw = (RF - L - 0.24 - 0.08 * 5) / 6
    for k, (p, s) in enumerate(pages):
        box(ax, L + 0.12 + k * (pw + 0.08), 6.97, pw, 0.60, "out", p, [s], fs=8.0, sub=6.8)
    ax.text(L + 0.12, 6.74, "also: Clip player, Find and export, Compare, Hand review, Incident report, Audits running,\n"
            "Method; static HTML risk report, replay and action sheet for each site", ha="left", va="center",
            fontsize=6.8, color=TXT2, linespacing=1.15)

    band(ax, L, 5.33, RF - L, 1.07, "Application layer: Python web server (FastAPI, Uvicorn) on 127.0.0.1:8050", GREEN)
    apps = [("REST API", ["server.py", "JSON over HTTP"]), ("Engine adapter", ["engine.py", "scenes, what-ifs"]),
            ("Job queue and runner", ["jobs.py, run_job.py", "one audit at a time"]),
            ("Results builder", ["build.py", "small files per page"])]
    aw = (RF - L - 0.24 - 0.10 * 3) / 4
    for k, (a, s) in enumerate(apps):
        box(ax, L + 0.12 + k * (aw + 0.10), 5.41, aw, 0.72, "symbolic", a, s, fs=8.2, sub=6.8)

    band(ax, L, 3.25, RL - L, 1.93, "Core engine: symbolic reasoning, every decision logged", GREEN)
    eng = [("Conflict scan", ["TTC, PET, gap", "scan_conflicts, ssm"]),
           ("Margin search", ["bisection, contact", "in continuous time"]),
           ("What-if sweep", ["up to 120 changes", "scene_audit.py"]),
           ("World model", ["everyone reacts", "world.py, scenario.py"])]
    ew = (RL - L - 0.24 - 0.08 * 3) / 4
    for k, (a, s) in enumerate(eng):
        box(ax, L + 0.12 + k * (ew + 0.08), 4.18, ew, 0.72, "symbolic", a, s, fs=8.0, sub=6.8)
    eng2 = [("Plain-English reader", ["language model or rules", "whatif.py"], "neural"),
            ("Reports", ["report, replay,", "action sheet"], "symbolic"),
            ("Evaluation", ["labels, crash records,", "possible crashes"], "symbolic")]
    ew2 = (RL - L - 0.24 - 0.08 * 2) / 3
    for k, (a, s, kind) in enumerate(eng2):
        box(ax, L + 0.12 + k * (ew2 + 0.08), 3.33, ew2, 0.72, kind, a, s, fs=8.0, sub=6.8)

    band(ax, L, 1.95, RL - L, 1.15, "Perception and data preparation", BLUE)
    per = [("Perception", ["YOLO11, UVH-26,", "ByteTrack, homography"], "neural"),
           ("Converters", ["six open datasets,", "any CSV of tracks"], "symbolic"),
           ("Kinematic state", ["Kalman + RTS,", "heading, footprints"], "symbolic"),
           ("Physics fitting", ["IDM per type", "and per city"], "symbolic")]
    for k, (a, s, kind) in enumerate(per):
        box(ax, L + 0.12 + k * (ew + 0.08), 2.04, ew, 0.78, kind, a, s, fs=8.0, sub=6.8)

    band(ax, L, 0.72, RF - L, 1.08, "Storage: files on the local disk (no database server)", GREY)
    sto = [("Common tracks", [".npz per recording"]), ("Results", ["conflicts, margins, sweeps"]),
           ("Camera files", ["cam.json ground points"]), ("Uploads", ["deleted after tracking"])]
    for k, (a, s) in enumerate(sto):
        box(ax, L + 0.12 + k * (aw + 0.10), 0.80, aw, 0.62, "store", a, s, fs=8.2, sub=6.8)

    for y0, y1 in ((8.05, 7.88), (6.55, 6.40), (5.33, 5.18), (3.25, 3.10), (1.95, 1.80)):
        arrow(ax, 2.75, y0, 2.75, y1, both=True, lw=1.0)

    X0, XW = 5.72, 1.50
    ax.text(X0 + XW / 2, 5.06, "Outside the system", ha="center", va="center", fontsize=8.2,
            fontweight="bold", color=GREY)
    box(ax, X0, 4.18, XW, 0.72, "neural", "Language model", ["Groq API, HTTPS;", "optional"], fs=8.0, sub=6.8)
    arrow(ax, RL, 4.54, X0, 4.54, both=True, colour=GREY, lw=0.9)
    box(ax, X0, 3.40, XW, 0.64, "store", "Crash records", ["police data, positions"], fs=8.0, sub=6.8)
    arrow(ax, X0, 3.72, RL, 3.72, colour=GREY, lw=0.9)
    for y, t in ((2.72, "Live camera stream"), (2.36, "Video files"), (2.00, "Open datasets (six)")):
        box(ax, X0, y, XW, 0.30, "store", t, fs=7.4)
        arrow(ax, X0, y + 0.15, RL, y + 0.15, colour=GREY, lw=0.9)
    save(fig, "fig_architecture_p.png")


def usecases_p():
    W, H = 7.3, 7.9
    fig, ax = canvas(W, H)
    bx, by, bw, bh = 1.55, 0.15, 4.2, 7.62
    ax.add_patch(FancyBboxPatch((bx, by), bw, bh, boxstyle="round,pad=0,rounding_size=0.12",
                                fc="#FAFAFA", ec=TXT, lw=1.2, zorder=0))
    ax.text(bx + bw / 2, by + bh - 0.22, "Latent Risk Auditor", ha="center", va="center",
            fontsize=10, fontweight="bold", color=TXT)
    cx, ew, eh = bx + bw / 2, 3.85, 0.42
    names = ["Add footage or tracks", "Mark ground points (calibrate the camera)", "Run an audit in the background",
             "View sites ranked by risk", "Read a site's risk map and action sheet", "Watch the control room",
             "Inspect a near miss in the what-if lab", "Ask a what-if in plain English",
             "Run a scene what-if (world model)", "Find, filter, compare and export near misses",
             "Print an incident report", "Check against labelled conflicts and crash records",
             "Review near misses by hand"]
    ys = [7.0 - 0.53 * k for k in range(len(names))]
    for t, y in zip(names, ys):
        ax.add_patch(Ellipse((cx, y), ew, eh, fc="white", ec=GREEN, lw=1.1, zorder=2))
        ax.text(cx, y, t, ha="center", va="center", fontsize=7.7, color=TXT, zorder=3)
    actors = {"eng": (0.72, 4.95, "Traffic engineer /\nSafe City operator", TXT),
              "res": (0.72, 1.95, "Road safety\nresearcher", TXT),
              "cam": (6.55, 6.55, "Camera or\nfootage source", GREY),
              "llm": (6.55, 3.55, "Language model\nservice", GREY),
              "team": (6.55, 0.95, "Project team\nreviewer", TXT)}
    for k, (x, y, t, c) in actors.items():
        stick(ax, x, y, t, colour=c, fs=7.6)

    def link(a, i, colour=TXT2):
        x, y = actors[a][0], actors[a][1] + 0.15
        left = x < cx
        ax.plot([x + (0.25 if left else -0.25), cx - ew / 2 if left else cx + ew / 2], [y, ys[i]],
                color=colour, lw=0.75, zorder=1)

    for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10):
        link("eng", i)
    for i in (3, 4, 6, 7, 8, 9, 11):
        link("res", i)
    link("cam", 0, GREY)
    link("llm", 7, GREY)
    link("team", 6)
    link("team", 12)
    save(fig, "fig_usecases_p.png")


def job_states_p():
    W, H = 7.3, 4.8
    fig, ax = canvas(W, H)
    box(ax, 0.10, 3.80, 1.75, 0.62, "out", "Queued", ["from Add footage or What if"], fs=8.8, sub=6.9)
    ax.add_patch(FancyBboxPatch((0.10, 0.55), 5.45, 2.95, boxstyle="round,pad=0,rounding_size=0.10",
                                fc=FILL["symbolic"], ec=GREEN, lw=1.2, zorder=1))
    ax.text(0.22, 3.32, "Running: own process; stage and speed shown live; resumable", ha="left", va="center",
            fontsize=8.2, fontweight="bold", color=TXT)
    stages = [("1  Perception", "detect, track,\nmetres"), ("2  Tracks", "common format;\nvideo deleted*"),
              ("3  Kinematics", "smooth, heading,\nfootprints"), ("4  Conflict scan", "TTC, PET,\nclosest gap"),
              ("5  Margin search", "smallest change\nthat collides"), ("6  What-if sweep", "up to 120\nper encounter"),
              ("7  Build results", "report, replay,\naction sheet")]
    sw, gap = 1.22, 0.12
    for k, (a, b) in enumerate(stages):
        row, col = divmod(k, 4)
        x = 0.22 + col * (sw + gap)
        y = 2.12 if row == 0 else 0.75
        box(ax, x, y, sw, 0.92, "plain", a, [b], fs=7.8, sub=6.8)
        if col < 3 and k not in (3, 6):
            arrow(ax, x + sw, y + 0.46, x + sw + gap, y + 0.46, lw=1.0)
    xa, xb, ym = 0.22 + 3 * (sw + gap) + sw / 2, 0.22 + 0.5 * sw, 1.90
    ax.plot([xa, xa, xb], [2.12, ym, ym], color=TXT, lw=1.0, zorder=1.5)
    arrow(ax, xb, ym, xb, 1.67, lw=1.0)
    arrow(ax, 0.97, 3.80, 0.97, 3.50, lw=1.0)
    for y, kind, head, sub in ((2.62, "out", "Done", "new site in the app"),
                               (1.72, "store", "Failed", "error kept in the log"),
                               (0.82, "store", "Cancelled", "by the user")):
        box(ax, 5.80, y, 1.22, 0.62, kind, head, [sub], fs=8.6, sub=6.8)
        arrow(ax, 5.55, y + 0.31, 5.80, y + 0.31, lw=1.0)
    for y in (2.03, 1.13):
        ax.plot([7.02, 7.16], [y, y], color=TXT2, lw=1.0)
    ax.plot([7.16, 7.16], [1.13, 4.62], color=TXT2, lw=1.0)
    ax.plot([7.16, 0.97], [4.62, 4.62], color=TXT2, lw=1.0)
    arrow(ax, 0.97, 4.62, 0.97, 4.42, colour=TXT2)
    ax.text(4.0, 4.71, "run again: finished stages are skipped", ha="center", va="center", fontsize=7.4,
            color=TXT2, style="italic")
    ax.text(0.12, 0.30, "* the uploaded video is deleted once its tracks exist, unless the user ticked "
            "\"keep the video\".  A job that starts from tracks skips stage 1.", ha="left", va="center",
            fontsize=6.9, color=TXT2)
    save(fig, "fig_job_states_p.png")


def data_model_p():
    W, H = 7.3, 7.25
    fig, ax = canvas(W, H)
    cx = [0.08, 2.60, 5.12]
    w = 2.08
    r = [7.15, 5.41, 3.67, 1.93]
    site = entity(ax, cx[0], r[0], w, "Site", ["key, name, city, country", "sensor (drone or CCTV)",
                                               "background picture", "licence and credit"], "out")
    rec = entity(ax, cx[1], r[0], w, "Recording", ["file name, site key", "frame rate, duration",
                                                   "start time", "source dataset or upload"])
    cam = entity(ax, cx[2], r[0], w, "Camera calibration", ["image and ground points (m)",
                                                            "check points, homography", "position error (m)"],
                 "neural")
    crash = entity(ax, cx[0], r[1], w, "Crash record", ["position, year", "kind, severity"], "store")
    enc = entity(ax, cx[1], r[1], w, "Encounter", ["road users A and B", "time of closest approach",
                                                   "min TTC, PET, closest gap", "conflict type, quality gate"])
    user = entity(ax, cx[2], r[1], w, "Road user track", ["agent id, common class", "source label",
                                                          "footprint length, width", "per frame: x, y, v, yaw"])
    scn = entity(ax, cx[0], r[2], w, "Scenario (two worlds)", ["change, who, stretch", "near misses new, gone",
                                                               "sign-test chance", "contacts not avoided"])
    mar = entity(ax, cx[1], r[2], w, "Margin result", ["timing, braking, speed", "who changes, which way",
                                                       "near-miss flag", "evidence: contact checks"])
    wif = entity(ax, cx[2], r[2], w, "What-if result", ["change kind and size", "contact moment, place",
                                                        "weight (how ordinary)"])
    fl = entity(ax, cx[1], r[3], w, "Possible-crash flag", ["pair and moment", "closing speed, speed drop",
                                                            "for a person to check"])
    rev = entity(ax, cx[2], r[3], w, "Review verdict", ["real / tracking error / unsure", "note, reviewer name",
                                                        "time saved"], "out")
    rel(ax, site, rec, "1", "*", side=("r", "l"))
    rel(ax, rec, cam, "1", "0..1", side=("r", "l"))
    rel(ax, site, crash, "1", "*", side=("b", "t"))
    rel(ax, rec, enc, "1", "*", side=("b", "t"))
    rel(ax, enc, user, "*", "2", side=("r", "l"))
    rel(ax, enc, mar, "1", "1", side=("b", "t"))
    rel(ax, mar, wif, "1", "*", side=("r", "l"))
    rel(ax, mar, fl, "1", "0..1", side=("b", "t"))
    rel(ax, enc, scn, "*", "*", side=("l", "t"))
    # recording to its road-user tracks
    x0, y0 = rec[0] + rec[2] - 0.30, rec[1] - rec[3]
    x1, y1 = user[0] + user[2] / 2, user[1]
    ax.plot([x0, x1], [y0, y1], color=TXT2, lw=0.9, zorder=1)
    ax.text(x0 + 0.16, y0 - 0.10, "1", fontsize=7.2, color=TXT, ha="center")
    ax.text(x1 - 0.20, y1 + 0.10, "*", fontsize=7.2, color=TXT, ha="center")
    # margin result (a near miss) to its review verdict
    x0, y0 = mar[0] + mar[2] - 0.30, mar[1] - mar[3]
    x1, y1 = rev[0] + rev[2] / 2, rev[1]
    ax.plot([x0, x1], [y0, y1], color=TXT2, lw=0.9, zorder=1)
    ax.text(x0 + 0.16, y0 - 0.10, "1", fontsize=7.2, color=TXT, ha="center")
    ax.text(x1 - 0.26, y1 + 0.10, "0..1", fontsize=7.2, color=TXT, ha="center")
    ax.text(0.10, 1.70, "Every entity is stored as files\non disk: .npz tracks, and JSON\nand CSV results.",
            ha="left", va="top", fontsize=7.4, color=TXT2, style="italic")
    save(fig, "fig_data_model_p.png")


if __name__ == "__main__":
    architecture()
    usecases()
    job_states()
    data_model()
    architecture_p()
    usecases_p()
    job_states_p()
    data_model_p()
