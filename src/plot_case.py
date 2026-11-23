"""
plot_case.py  -  draw one near miss from above: what happened, and the smallest change that
would have made it a collision.

    python -E -P src/plot_case.py FI_20250120_video 1234 1240            # pair by FLUID ids
    python -E -P src/plot_case.py FI_20250120_video 1234 1240 --family brake

Left panel, the recording: both paths, footprints every half second, and the closest moment.
Right panel, the changed world: the changed road user's new path, and both footprints at the
instant they touch. The caption states the change, the margin and the assumption it rests
on, so the picture can go straight into a report. Writes results/cases/<recording>_<a>_<b>.png.
"""

import argparse
import glob
import json
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
from matplotlib.patches import Polygon              # noqa: E402
import numpy as np                                  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import margin       # noqa: E402
import ssm          # noqa: E402
import tracks       # noqa: E402
import run_margins  # noqa: E402

ROOT = os.path.dirname(HERE)
CA, CB, CHG = "#0072B2", "#D55E00", "#009E73"       # Okabe and Ito: blue, vermilion, green


def box(ax, x, y, yaw, L, W, color, alpha=1.0, fill=False, lw=1.2):
    c = ssm.corners(np.array([x]), np.array([y]), np.array([yaw]), np.array([L]), np.array([W]))[0]
    ax.add_patch(Polygon(c, closed=True, fill=fill, facecolor=color if fill else "none",
                         edgecolor=color, alpha=alpha, lw=lw))


_INDEX = {}   # evidence file -> (modification time, {pair: [byte offsets of its lines]})
_PAIR = re.compile(rb'\{"pair": \[(\d+), (\d+)\]')


def _index(path):
    """Where each pair's lines start in an evidence file, read once per file and process.

    Reading and parsing the whole file for every lookup made the what-if sweep quadratic:
    0.73 s per encounter on a 28 MB file (2.6 hours for one recording) against 0.04 s on a
    small one. Only the pair at the start of each line is read here; whole lines are parsed
    only when asked for."""
    m = os.path.getmtime(path)
    if path in _INDEX and _INDEX[path][0] == m:
        return _INDEX[path][1]
    idx, off = {}, 0
    with open(path, "rb") as fh:
        for line in fh:
            hit = _PAIR.match(line)
            pair = (int(hit.group(1)), int(hit.group(2))) if hit else tuple(json.loads(line)["pair"])
            idx.setdefault(tuple(sorted(pair)), []).append(off)
            off += len(line)
    if len(_INDEX) >= 4:                       # a worker handles one recording at a time
        _INDEX.clear()
    _INDEX[path] = (m, idx)
    return idx


def evidence(rec_name, a, b, t_star=None):
    """The evidence line for a pair. One id pair can meet more than once (split tracks), so
    with t_star given, the encounter nearest that moment is the one returned (the first in
    the file on a tie, as before)."""
    path = os.path.join(ROOT, "results", "margins", rec_name + ".jsonl")
    offs = _index(path).get(tuple(sorted((int(a), int(b)))))
    if not offs:
        raise ValueError("pair %d-%d not in results/margins/%s.jsonl" % (a, b, rec_name))
    found = []
    with open(path, "rb") as fh:
        for o in (offs[:1] if t_star is None else offs):
            fh.seek(o)
            found.append(json.loads(fh.readline()))
    if t_star is None:
        return found[0]
    return min(found, key=lambda e: abs(e["t_star"] - t_star))


def draw(recording, a, b, family=None, t_star=None):
    """Draw one pair; returns the path of the PNG."""
    class _A:                                   # keeps the body below unchanged
        pass
    args = _A()
    args.recording, args.a, args.b, args.family = recording, a, b, family
    found = glob.glob(os.path.join(ROOT, "data", "tracks", "*", args.recording + ".npz"))
    if not found:
        raise FileNotFoundError("no data/tracks/*/%s.npz: give the file name (FI_20250120_video), "
                                "not the recording name" % args.recording)
    rec = tracks.load(found[0])
    e = evidence(args.recording, args.a, args.b, t_star)
    a_id, b_id = e["pair"]
    t_star = e["t_star"]
    lo, hi = t_star - margin.BEFORE - run_margins.PAD, t_star + margin.AFTER + run_margins.PAD
    f_star = int(round(t_star / rec.dt))
    ma, mb = run_margins.motion(rec, a_id, lo, hi, f_star), run_margins.motion(rec, b_id, lo, hi, f_star)
    found = [c for c in e["changes"] if c["margin"] is not None and (args.family is None or c["family"] == args.family)]
    if not found:
        raise ValueError("no change within the search range for this pair")
    # the case to draw: the smallest change of the asked family; with no family asked, the
    # smallest timing change (shift or brake, both in seconds), else the smallest speed change
    timing = [c for c in found if c["family"] in ("shift", "brake")]
    if timing:
        ch = min(timing, key=lambda c: c["margin"])
    else:
        ch = min(found, key=lambda c: c["kmh"] if c["family"] == "speed" else c["margin"])
    me, other = (ma, mb) if ch["who"] == "A" else (mb, ma)
    T = np.arange(max(min(ma.t0, mb.t0), t_star - margin.BEFORE), min(max(ma.t1, mb.t1), t_star + margin.AFTER), 0.02)
    if ch["family"] == "shift":
        nx, ny, nyaw, npres = me.shifted(T, [ch["sign"] * ch["margin"]])
    elif ch["family"] == "speed":
        nx, ny, nyaw, npres = me.sped(T, [ch["sign"] * ch["margin"]], ch["t_ref"])
    else:
        nx, ny, nyaw, npres = me.braked_later(T, [ch["margin"]], ch["t_brake"])
    nx, ny, nyaw, npres = nx[0], ny[0], nyaw[0], npres[0]
    tc = ch["contact_t"]
    ox, oy, oyaw, opres = other.at(T)

    fig, axs = plt.subplots(1, 2, figsize=(11, 5.2), sharex=True, sharey=True)
    for ax, title in zip(axs, ("What happened", "The smallest change that makes it a collision")):
        ax.set_title(title, fontsize=11)
        ax.set_aspect("equal")
        ax.grid(alpha=0.25)
    cls = dict(zip(e["pair"], e["classes"]))
    for m, col, rid in ((ma, CA, a_id), (mb, CB, b_id)):
        x, y, yaw, pres = m.at(T)
        axs[0].plot(x[pres], y[pres], color=col, lw=1.5, label="%s #%d" % (cls[rid], rid))
        axs[1].plot(x[pres], y[pres], color=col, lw=1.0, alpha=0.35)
        for tk in np.arange(T[0], T[-1], 0.5):
            if m.t0 <= tk <= m.t1:
                xx, yy, ww, _ = m.at(np.array([tk]))
                box(axs[0], xx[0], yy[0], ww[0], m.L, m.W, col, alpha=0.25)
        xx, yy, ww, _ = m.at(np.array([t_star]))
        box(axs[0], xx[0], yy[0], ww[0], m.L, m.W, col, fill=True, alpha=0.6)
    axs[1].plot(nx[npres], ny[npres], color=CHG, lw=1.8, label="changed path")
    k = int(np.argmin(np.abs(T - tc)))
    box(axs[1], nx[k], ny[k], nyaw[k], me.L, me.W, CHG, fill=True, alpha=0.7)
    box(axs[1], ox[k], oy[k], oyaw[k], other.L, other.W, CB if me is ma else CA, fill=True, alpha=0.7)
    axs[0].legend(fontsize=8, loc="best")
    axs[1].legend(fontsize=8, loc="best")
    who = a_id if ch["who"] == "A" else b_id
    if ch["family"] == "shift":
        what = "%s #%d arriving %.2f s %s" % (cls[who], who, ch["margin"], "later" if ch["sign"] > 0 else "earlier")
    elif ch["family"] == "speed":
        what = "%s #%d %.1f km/h %s (%.0f%%)" % (cls[who], who, ch["kmh"], "faster" if ch["sign"] > 0 else "slower", 100 * ch["margin"])
    else:
        what = "%s #%d braking %.2f s later" % (cls[who], who, ch["margin"])
    base = e["baseline"]
    ttc = "TTC never below 4 s" if base["min_ttc"] is None else "minimum TTC %.2f s" % base["min_ttc"]
    fig.suptitle("%s   t = %.1f s   %s   ->   collision if %s" % (args.recording, t_star, ttc, what), fontsize=10)
    fig.text(0.5, 0.012, "Assumption: the changed road user " + margin.ASSUME[ch["family"]] + ".",
             ha="center", va="bottom", fontsize=8, color="#555555")
    for ax in axs:
        ax.set_xlabel("x (m)")
    axs[0].set_ylabel("y (m)")
    # frame the view on the encounter: about 1.5 s of travel either side of the contact.
    # Framing on the whole replay put two motorcycles in a 100 m wide picture as specks.
    cx, cy = 0.5 * (ox[k] + nx[k]), 0.5 * (oy[k] + ny[k])
    v = max(float(np.interp(tc, ma.t, ma.v)), float(np.interp(tc, mb.t, mb.v)))
    span = float(np.clip(1.5 * v + max(ma.L, mb.L), 8.0, 25.0))
    axs[0].set_xlim(cx - span, cx + span)
    axs[0].set_ylim(cy - span * 0.8, cy + span * 0.8)
    out = os.path.join(ROOT, "results", "cases")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "%s_%d_%d_%s_t%d.png" % (args.recording, a_id, b_id, ch["family"], round(t_star)))
    fig.tight_layout(rect=(0, 0.045, 1, 0.95))
    fig.subplots_adjust(bottom=0.14)                # equal aspect moves the axes after tight_layout,
                                                    # so the assumption line needs its own strip
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recording")
    ap.add_argument("a", type=int)
    ap.add_argument("b", type=int)
    ap.add_argument("--family", choices=["shift", "speed", "brake"], default=None)
    ap.add_argument("--t", type=float, default=None, help="the encounter's time, when one pair meets twice")
    args = ap.parse_args()
    print(draw(args.recording, args.a, args.b, args.family, args.t))


if __name__ == "__main__":
    main()
