"""
add_rec_gap.py  -  add the closest recorded gap to margin files written before run_margins.py
recorded it (the first FLUID run), without redoing the margin search.

    python -E -P src/add_rec_gap.py            # every results/margins/*.csv that lacks it

Uses the same smoothed motion and the same replay window as the margin search, so the gap
is measured exactly where the margins were.
"""

import csv
import glob
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import margin       # noqa: E402
import run_margins  # noqa: E402
import tracks       # noqa: E402

ROOT = os.path.dirname(HERE)


def fill(path):
    name = os.path.basename(path)[:-4]
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or "rec_min_gap" in rows[0]:
        return name, 0
    rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
    for r in rows:
        t_star = float(r["t_star"])
        lo, hi = t_star - margin.BEFORE - run_margins.PAD, t_star + margin.AFTER + run_margins.PAD
        f_star = int(round(t_star / rec.dt))
        ma = run_margins.motion(rec, int(r["a_id"]), lo, hi, f_star)
        mb = run_margins.motion(rec, int(r["b_id"]), lo, hi, f_star)
        if ma is None or mb is None:
            r["rec_min_gap"] = ""
            continue
        T = np.arange(max(min(ma.t0, mb.t0), t_star - margin.BEFORE),
                      min(max(ma.t1, mb.t1), t_star + margin.AFTER) + 1e-9, float(np.median(np.diff(ma.t))) / margin.SUB)
        g = margin.recorded_min_gap(ma, mb, T)
        r["rec_min_gap"] = round(g, 3) if np.isfinite(g) else ""
    fields = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return name, len(rows)


def main():
    paths = sorted(glob.glob(os.path.join(ROOT, "results", "margins", "*.csv")))
    with ProcessPoolExecutor(max_workers=min(2, tracks.workers())) as ex:
        for name, n in ex.map(fill, paths):
            print("%-26s %s" % (name, "%d pairs filled" % n if n else "already has it"), flush=True)


if __name__ == "__main__":
    main()
