"""
evt_risk.py  -  expected crashes per year per site, from the risk margins (extreme value theory).

    python -E -P src/evt_risk.py

Method (peaks over threshold, as in the traffic-conflict EVT literature, e.g. arXiv 2509.02871):
y = -timing margin (s) for every resolvable encounter; a crash is y >= 0. Above a threshold u,
y follows a generalised Pareto distribution; fitted by maximum likelihood, it extrapolates
P(y >= 0) per exceedance, times exceedances per hour, gives crashes per hour, then per year
(12 h of traffic a day). The threshold is the 90th percentile of y; a bootstrap gives a 90%
interval. Writes results/evt_risk.txt.
"""
import glob, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
HOURS_PER_YEAR = 12 * 365


def hours(files):
    h = 0.0
    for f in files:
        rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", f + ".npz"))[0])
        fr = rec.rows["frame"]
        h += (fr.max() - fr.min()) * rec.dt / 3600
    return h


def fit(y, u):
    exc = y[y > u] - u
    c, _, s = stats.genpareto.fit(exc, floc=0)
    tail = stats.genpareto.sf(-u, c, loc=0, scale=s)          # P(y >= 0 | y > u)
    return tail * len(exc), c


def site(args):
    key, y, h = args
    y = y[np.isfinite(y)]
    u = np.percentile(y, 90)
    est, c = fit(y, u)
    rng = np.random.default_rng(0)
    boot = []
    for _ in range(200):
        try:
            boot.append(fit(rng.choice(y, len(y)), u)[0])
        except Exception:
            pass
    lo, hi = np.percentile(boot, [5, 95])
    k = HOURS_PER_YEAR / h
    return key, len(y), h, c, est * k, lo * k, hi * k


def main():
    # close calls stay in: they are the tail EVT extrapolates from (dropping them, as the
    # near-miss ranking does, left a bounded tail and 0 crashes everywhere)
    rows = [r for r in am.load(None) if r["resolvable"] or r["close_call"]]
    jobs = []
    for key in sorted({(r["dataset"], r["site"]) for r in rows}):
        rs = [r for r in rows if (r["dataset"], r["site"]) == key]
        jobs.append((key, -np.array([r["timing"] for r in rs]), hours({r["file"] for r in rs})))
    lines = ["EXPECTED CRASHES PER YEAR (12 h/day), EVT peaks over threshold on -timing margin",
             "%-16s %8s %7s %7s %10s %22s" % ("site", "pairs", "hours", "shape", "crashes/y", "90% bootstrap")]
    with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
        for (ds, s), n, h, c, e, lo, hi in ex.map(site, jobs):
            lines.append("%-16s %8d %7.2f %7.2f %10.1f %10.1f .. %8.1f" % (ds + " " + s, n, h, c, e, lo, hi))
    lines.append("Caveats: pairs replayed are capped for Athens/Dhaka (rates are lower bounds there);"
                 " recorded hours are partial days; no crash records exist to check against.")
    print("\n".join(lines))
    open(os.path.join(ROOT, "results", "evt_risk.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
