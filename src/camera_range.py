"""
camera_range.py  -  how far down the road a pole camera can be trusted (BO-2, BO-6).

    python -E -P src/camera_range.py              # every DhaTraX recording with margins
    python -E -P src/camera_range.py --dataset OWN

On a pole camera the bottom half of the image covers only the first ten metres or so of road,
and everything further away is squeezed into the top half. Positions far from the camera are
coarser, so more encounters there have overlapping boxes, jumping tracks, or gaps too small to
resolve. This script places every replayed encounter at the midpoint of its two road users at
the riskiest moment and counts, per distance band from the camera, how many could be
measured and how many are near misses. For DhaTraX, world y = 0 is the bottom of the image
(checked from each site's homography) and y grows away from the camera.

Writes results/camera_range.txt.
"""
import argparse, glob, os, sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, run_margins, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
BANDS = [(0, 10), (10, 20), (20, 40), (40, None)]


def band_of(y):
    for lo, hi in BANDS:
        if y < (hi if hi is not None else np.inf):
            return (lo, hi)
    return BANDS[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="DhaTraX")
    a = ap.parse_args()
    rows = am.load(a.dataset)
    tab = defaultdict(lambda: np.zeros(5, int))   # replayed, set aside, too close, resolvable, near
    for f in sorted({r["file"] for r in rows}):
        rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", f + ".npz"))[0])
        for r in (x for x in rows if x["file"] == f):
            fr = int(round(float(r["t_star"]) / rec.dt))
            ys = []
            for aid in (int(r["a_id"]), int(r["b_id"])):
                ag = run_margins.segment(rec, aid, fr)
                k = rec.at(ag, fr) if ag is not None else -1
                if k >= 0:
                    ys.append(float(rec.rows["y"][k]))
            if not ys:
                continue
            t = tab[(r["site"], band_of(max(float(np.mean(ys)), 0.0)))]
            t += [1, int(r["touching"] or r["reverses"] or r["fragment"]), int(r["close_call"]),
                  int(r["resolvable"]), int(r["near"])]
    lines = ["MEASURABLE ENCOUNTERS BY DISTANCE FROM THE CAMERA (%s)" % a.dataset,
             "midpoint of the pair at the riskiest moment; y = 0 is the bottom of the image",
             "%-6s %-10s %9s %10s %10s %11s %6s" % ("site", "distance", "replayed", "set aside", "too close", "resolvable", "near")]
    for (site, (lo, hi)), t in sorted(tab.items(), key=lambda kv: (kv[0][0], kv[0][1][0])):
        lines.append("%-6s %-10s %9d %9d%% %9d%% %10d%% %6d" % (
            site, "%d-%s m" % (lo, hi) if hi is not None else "%d m +" % lo, t[0],
            round(100 * t[1] / t[0]), round(100 * t[2] / t[0]), round(100 * t[3] / t[0]), t[4]))
    print("\n".join(lines))
    with open(os.path.join(ROOT, "results", "camera_range.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    import json
    with open(os.path.join(ROOT, "results", "camera_range.json"), "w", encoding="utf-8") as fh:
        json.dump({"dataset": a.dataset, "columns": ["replayed", "set_aside", "too_close", "resolvable", "near"],
                   "rows": [{"site": site, "from_m": lo, "to_m": hi, "counts": [int(v) for v in t]}
                            for (site, (lo, hi)), t in sorted(tab.items(), key=lambda kv: (kv[0][0], kv[0][1][0]))]},
                  fh, indent=1)


if __name__ == "__main__":
    main()
