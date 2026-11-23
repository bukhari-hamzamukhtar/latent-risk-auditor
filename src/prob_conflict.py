"""
prob_conflict.py  -  probability that each close encounter was a conflict, given position
uncertainty (after Jiao et al., "A Unified Probabilistic Approach to Traffic Conflict
Detection", arXiv 2407.10959). Pairs closer than the camera can resolve keep a probability
instead of being thrown away.

    python -E -P src/prob_conflict.py        # resumable: finished recordings are skipped

Model: the recorded closest gap g between the two footprints is off by Gaussian noise with
sigma per sensor (drone 0.10 m, pole CCTV 0.30 m, about the smoothers' residuals). A timing
change t moves the road user by about v*t, so the timing margin m carries noise sigma/v_rel.
P(conflict) = P(true gap <= 0) combined with P(true margin <= 0.5 s):
    p = 1 - (1 - Phi(-g/sigma)) * (1 - Phi((0.5 - m) / (sigma / v)))
Expected conflicts per hour are the sum of p. Writes results/prob/<recording>.csv and
results/prob_summary.txt.
"""
import csv, glob, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results", "prob")
SIGMA = {"FLUID": 0.10, "pNEUMA": 0.10, "DhaTraX": 0.30, "inD": 0.10, "India": 0.10, "Songdo": 0.10, "OWN": 0.30}


def one(f):
    out = os.path.join(OUT, f + ".csv")
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(os.path.join(ROOT, "results", "margins", f + ".csv")):
        return f, None                                     # done and up to date
    rows = [r for r in am.load(None, [f]) if not (r["touching"] or r["reverses"] or r["fragment"])]
    # relative speed at the riskiest frame comes from the scan, matched on pair and time
    rel = {}
    with open(os.path.join(ROOT, "results", "conflicts", f + ".csv"), newline="", encoding="utf-8") as fh:
        for c in csv.DictReader(fh):
            rel[(c["a_id"], c["b_id"], round(float(c["time_s"]), 2))] = float(c["rel_speed"] or 0)
    res = []
    for r in rows:
        s = SIGMA[r["dataset"]]
        g = r["rec_min_gap"] if np.isfinite(r["rec_min_gap"]) else 9.0
        m = r["timing"] if np.isfinite(r["timing"]) else 9.0
        v = max(rel.get((r["a_id"], r["b_id"], round(float(r["t_star"]), 2)), 2.0), 0.5)
        p_gap = norm.cdf(-g / s)
        p_m = norm.cdf((am.NEAR["shift_s"] - m) / (s / v))
        p = 1 - (1 - p_gap) * (1 - p_m)
        res.append((r["a_id"], r["b_id"], r["t_star"], round(g, 3), round(m, 3), round(p, 5)))
    tmp = out + ".part"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["a_id", "b_id", "t_star", "gap", "timing", "p_conflict"]); w.writerows(res)
    os.replace(tmp, out)          # atomic: a power cut never leaves a half file counted as done
    return f, len(res)


def main():
    os.makedirs(OUT, exist_ok=True)
    files = sorted({os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "results", "margins", "*.csv"))})
    with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
        for f, n in ex.map(one, files):
            print(f, "skipped (done)" if n is None else "%d pairs" % n, flush=True)
    lines = ["EXPECTED CONFLICTS (sum of probabilities) vs hard-threshold near misses"]
    every = am.load(None)                                  # once, not once per file and dataset
    for ds in sorted(SIGMA):
        mine = {r["file"] for r in every if r["dataset"] == ds}
        ps = []
        for f in files:
            if f in mine:
                ps += [float(r["p_conflict"]) for r in csv.DictReader(open(os.path.join(OUT, f + ".csv"), encoding="utf-8"))]
        near = sum(r["near"] for r in every if r["dataset"] == ds)
        lines.append("%-8s expected conflicts %8.1f   near misses (hard line) %6d" % (ds, sum(ps), near))
    print("\n".join(lines))
    open(os.path.join(ROOT, "results", "prob_summary.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
