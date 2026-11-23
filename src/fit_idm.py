"""
fit_idm.py  -  fit the car-following physics per road-user class and per city (BO-3).

    python -E -P src/fit_idm.py                       # every converted dataset
    python -E -P src/fit_idm.py --max-recordings 3    # a quicker look

The simulator in the scope is a kinematic bicycle model for steering plus the Intelligent
Driver Model (Treiber, Hennecke and Helbing 2000) for speed, "with constants fitted from
data". This script finds every stretch where one road user follows another and fits the
five IDM constants per follower class:

    a  = a_max * [1 - (v/v0)^4 - (s*/s)^2],   s* = s0 + v*T + v*dv / (2*sqrt(a_max*b))

    v0  desired speed (m/s)     T   time headway it keeps (s)    s0  gap at standstill (m)
    a_max  how hard it speeds up (m/s^2)                        b   comfortable braking (m/s^2)
with v the follower's speed, dv how much faster it is than its leader, s the bumper gap.

Following. In the follower's own frame, the leader is the nearest road user ahead whose
footprint overlaps the follower's lane-width corridor and who heads the same way (within
30 degrees). A stretch counts when the same leader stays ahead for MIN_EPISODE_S or more.

Calibration on trajectories, not accelerations. Each stretch starts the follower at its
real speed and gap; IDM then drives it behind the real leader, and the constants are chosen
so the simulated gap stays close to the real one over the whole stretch. A first version
fitted the observed accelerations directly and failed: at junctions drivers slow for
signals and turns IDM knows nothing about, and in dense traffic they follow closely without
braking, so the acceleration fit drove every constant to its bound and predicted worse
than "acceleration zero". The trajectory fit is the standard remedy (Treiber and Kesting).

Honest scoring. Each city's stretches are split by time: the first half fits, the second
half scores, against a follower that does not react at all (keeps its starting speed). The
last table swaps constants between cities: the measurable version of "works on any clip".

Writes results/idm_fit.txt and results/idm_params.json.
"""

import argparse
import glob
import json
import os
import sys
import time

import numpy as np
from scipy.optimize import least_squares

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
LINES = []
HZ = 5.0                 # follow-states sampled 5 times a second
MIN_EPISODE_S = 5.0
MAX_EPISODE_S = 15.0     # longer stretches are cut into pieces of this length
MAX_GAP = 50.0
MIN_START_SPEED = 1.0    # the follower must be moving when the stretch starts
LAT_SLACK = 0.5          # metres beyond half the two widths that still counts as the same lane
MIN_EPISODES = 40
BOUNDS = ([2.0, 0.1, 0.1, 0.3, 0.3], [30.0, 3.0, 6.0, 5.0, 8.0])   # v0, T, s0, a_max, b
START = [12.0, 1.0, 2.0, 1.5, 2.0]
NAMES = ("v0", "T", "s0", "a_max", "b")


def say(s=""):
    print(s)
    LINES.append(s)


def idm(p, v, dv, s):
    v0, T, s0, a, b = p
    star = s0 + np.maximum(0.0, v * T + v * dv / (2.0 * np.sqrt(a * b)))
    return a * (1.0 - (np.maximum(v, 0.0) / v0) ** 4 - (star / np.maximum(s, 0.2)) ** 2)


def episodes(path):
    """Car-following stretches in one recording: dicts with class, start time, v, v_lead, gap."""
    rec = tracks.load(path)
    R, A = rec.rows, rec.agents
    dt = rec.dt
    speed = np.hypot(R["vx"], R["vy"]).astype(np.float64)
    step = max(1, int(round(1.0 / (HZ * dt))))
    order = np.argsort(R["frame"], kind="stable")
    frames, starts = np.unique(R["frame"][order], return_index=True)
    ends = np.append(starts[1:], len(order))
    L = np.where(np.isfinite(A["length"]), A["length"], 4.5).astype(np.float64)
    W = np.where(np.isfinite(A["width"]), A["width"], 1.8).astype(np.float64)
    runs = {}
    for f, s0, e0 in list(zip(frames, starts, ends))[::step]:
        idx = order[s0:e0]
        if len(idx) < 2:
            continue
        ag = R["agent"][idx]
        x, y, yaw = R["x"][idx].astype(np.float64), R["y"][idx].astype(np.float64), R["yaw"][idx].astype(np.float64)
        c, sn = np.cos(yaw), np.sin(yaw)
        dx = x[None, :] - x[:, None]
        dy = y[None, :] - y[:, None]
        lon = c[:, None] * dx + sn[:, None] * dy
        lat = -sn[:, None] * dx + c[:, None] * dy
        same_way = np.cos(yaw[None, :] - yaw[:, None]) > np.cos(np.radians(30))
        corridor = np.abs(lat) < 0.5 * (W[ag][:, None] + W[ag][None, :]) + LAT_SLACK
        gap = lon - 0.5 * (L[ag][:, None] + L[ag][None, :])
        ok = (lon > 0) & corridor & same_way & (gap > 0) & (gap < MAX_GAP)
        np.fill_diagonal(ok, False)
        gap_ok = np.where(ok, gap, np.inf)
        lead = np.argmin(gap_ok, axis=1)
        for i in np.nonzero(np.isfinite(gap_ok[np.arange(len(idx)), lead]))[0]:
            j = lead[i]
            vj = R["vx"][idx[j]] * c[i] + R["vy"][idx[j]] * sn[i]
            runs.setdefault((int(ag[i]), int(ag[j])), []).append((int(f), speed[idx[i]], vj, gap_ok[i, j]))
    out = []
    n_max = int(round(MAX_EPISODE_S * HZ))
    for (fi, lj), v in runs.items():
        v = np.array(v)
        cut = np.nonzero(np.diff(v[:, 0]) > 1.5 * step)[0] + 1
        for seg in np.split(v, cut):
            for k in range(0, len(seg), n_max):
                piece = seg[k:k + n_max]
                if len(piece) < MIN_EPISODE_S * HZ or piece[0, 1] < MIN_START_SPEED:
                    continue
                out.append({"cls": str(A["cls"][fi]), "t0": piece[0, 0] * dt, "v": piece[:, 1],
                            "vl": piece[:, 2], "s": piece[:, 3]})
    return rec.meta["dataset"], out


def pack(eps):
    n = max(len(e["s"]) for e in eps)
    E = len(eps)
    vl, s, m = np.zeros((E, n)), np.zeros((E, n)), np.zeros((E, n), bool)
    v0 = np.array([e["v"][0] for e in eps])
    for i, e in enumerate(eps):
        k = len(e["s"])
        vl[i, :k], s[i, :k], m[i, :k] = e["vl"], e["s"], True
        vl[i, k:] = e["vl"][-1]
    return v0, vl, s, m


def simulate(p, v_start, vl, s_obs, dt):
    """IDM follower behind the recorded leader, from the recorded starting speed and gap."""
    E, n = vl.shape
    v = v_start.copy()
    s = s_obs[:, 0].copy()
    out = np.empty((E, n))
    for k in range(n):
        out[:, k] = s
        a = idm(p, v, v - vl[:, k], s)
        v_new = np.maximum(0.0, v + a * dt)
        s = s + (vl[:, k] - 0.5 * (v + v_new)) * dt
        v = v_new
    return out


def no_reaction(v_start, vl, s_obs, dt):
    """The follower keeps its starting speed whatever the leader does."""
    return s_obs[:, :1] + np.cumsum(np.concatenate([np.zeros((len(vl), 1)), (vl[:, :-1] - v_start[:, None]) * dt], 1), 1)


def gap_rmse(sim, s_obs, m):
    return float(np.sqrt(np.mean((sim - s_obs)[m] ** 2)))


def fit(eps):
    v0, vl, s, m = pack(eps)
    dt = 1.0 / HZ
    res = least_squares(lambda p: (simulate(p, v0, vl, s, dt) - s)[m], START, bounds=BOUNDS,
                        loss="soft_l1", f_scale=2.0, diff_step=1e-3, max_nfev=200)
    return res.x


def score(p, eps):
    v0, vl, s, m = pack(eps)
    dt = 1.0 / HZ
    return gap_rmse(simulate(p, v0, vl, s, dt), s, m), gap_rmse(no_reaction(v0, vl, s, dt), s, m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-recordings", type=int, default=0, help="per dataset, 0 = all")
    args = ap.parse_args()
    data = {}
    for folder in sorted(glob.glob(os.path.join(ROOT, "data", "tracks", "*"))):
        if os.path.basename(folder) == "scenario":
            continue                         # simulated worlds (world.py) are not data to fit on
        paths = sorted(glob.glob(os.path.join(folder, "*.npz")))
        if args.max_recordings:
            paths = paths[:args.max_recordings]
        for p in paths:
            t0 = time.time()
            ds, eps = episodes(p)
            for e in eps:
                e["rec"] = os.path.basename(p)
            data.setdefault(ds, []).extend(eps)
            print("  %-34s %6d following stretches  %4.0f s" % (os.path.basename(p), len(eps), time.time() - t0), flush=True)

    params, held = {}, {}
    say("IDM CONSTANTS PER CITY AND FOLLOWER CLASS")
    say("fitted on each city's earlier stretches, scored on its later ones: gap error over a %d-%d s stretch" % (MIN_EPISODE_S, MAX_EPISODE_S))
    say("  %-8s %-14s %8s  %5s %5s %5s %5s %5s   %s" % ("city", "class", "stretches", "v0", "T", "s0", "a_max", "b", "gap RMSE: IDM / no reaction"))
    for ds, eps in sorted(data.items()):
        for c in sorted({e["cls"] for e in eps}):
            ce = sorted((e for e in eps if e["cls"] == c), key=lambda e: (e["rec"], e["t0"]))
            if len(ce) < 2 * MIN_EPISODES:
                continue
            half = len(ce) // 2
            tr, te = ce[:half], ce[half:]
            p = fit(tr)
            e_idm, e_nr = score(p, te)
            params.setdefault(ds, {})[c] = dict(zip(NAMES, map(float, p)), stretches=len(ce), gap_rmse_test=e_idm, gap_rmse_no_reaction=e_nr)
            held[(ds, c)] = te
            say("  %-8s %-14s %8d  %5.1f %5.2f %5.2f %5.2f %5.2f   %5.2f m / %5.2f m"
                % (ds, c, len(ce), p[0], p[1], p[2], p[3], p[4], e_idm, e_nr))

    # pooled: every city's earlier stretches together, per class ("train on all of it")
    pooled = {}
    for c in sorted({c for (_, c) in held}):
        tr = []
        for ds, eps in data.items():
            ce = sorted((e for e in eps if e["cls"] == c), key=lambda e: (e["rec"], e["t0"]))
            if len(ce) >= 2 * MIN_EPISODES:
                tr += ce[:len(ce) // 2]
        if len(tr) >= MIN_EPISODES:
            p = fit(tr)
            pooled[c] = dict(zip(NAMES, map(float, p)), stretches=len(tr))
    params["ALL"] = pooled
    say("\nPOOLED over every city (their earlier halves together):")
    for c, q in sorted(pooled.items()):
        say("  %-8s %-14s %8d  %5.1f %5.2f %5.2f %5.2f %5.2f" % ("ALL", c, q["stretches"], q["v0"], q["T"], q["s0"], q["a_max"], q["b"]))

    # leave one city out: constants from the OTHER cities only, scored on this one. This is
    # the honest stand-in for a city the system has never seen, such as a Pakistani junction.
    def earlier(ds, c):
        ce = sorted((e for e in data[ds] if e["cls"] == c), key=lambda e: (e["rec"], e["t0"]))
        return ce[:len(ce) // 2] if len(ce) >= 2 * MIN_EPISODES else []
    loo = {}
    for (ds, c) in held:
        tr = [e for other in data if other != ds for e in earlier(other, c)]
        if len(tr) >= MIN_EPISODES:
            loo[(ds, c)] = fit(tr)
    params["LEAVE_ONE_OUT"] = {"%s|%s" % k: dict(zip(NAMES, map(float, p))) for k, p in loo.items()}

    say("\nDOES IT TRANSFER? Gap RMSE (m) on each city's later stretches, by the city whose constants are used")
    say("  'others' = fitted on the OTHER cities only, never this one: the test for an unseen city")
    cities = sorted(k for k in params if k != "LEAVE_ONE_OUT")
    say("  %-8s %-14s " % ("scored on", "class") + "".join("%10s" % c for c in cities) + "%10s%14s" % ("others", "no reaction"))
    for (ds, c), te in sorted(held.items()):
        cells = []
        for src in cities:
            if c in params.get(src, {}):
                p = [params[src][c][k] for k in NAMES]
                cells.append("%10.2f" % score(p, te)[0])
            else:
                cells.append("%10s" % "-")
        cells.append("%10.2f" % score(loo[(ds, c)], te)[0] if (ds, c) in loo else "%10s" % "-")
        cells.append("%14.2f" % score(START, te)[1])
        say("  %-8s %-14s " % (ds, c) + "".join(cells))

    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "idm_params.json"), "w", encoding="utf-8") as fh:
        json.dump(params, fh, indent=1)
    with open(os.path.join(ROOT, "results", "idm_fit.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")


if __name__ == "__main__":
    main()
