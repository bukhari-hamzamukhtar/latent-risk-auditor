"""
scan_conflicts.py  -  the TTC / PET baseline over every pair of road users (BO-6), and the
candidate list the margin search works through.

    python -E -P src/scan_conflicts.py                  # every converted recording
    python -E -P src/scan_conflicts.py FI_20250120_video
    python -E -P src/scan_conflicts.py INT_20260419080000 --workers 2
    python -E -P src/scan_conflicts.py BM_20260420080006 --split   # one big hour on all cores

For every frame, every pair of road users within RADIUS metres, at least one of them moving,
gets a two-dimensional TTC between their rectangles (ssm.ttc2d). Pairs that come close also
get the true gap between their rectangles (ssm.gap), as long as they move relative to each
other, so two cars parked side by side are not counted. Per pair the scan keeps

    min_ttc  and the frame it happened     the TTC baseline
    min_gap  and the frame it happened     how close they really came

and writes out every pair with min_ttc <= TTC_KEEP or min_gap <= GAP_KEEP. Keeping the gap
matters: a driver who brakes in time keeps TTC large, so a TTC-only list would never even
hand that near miss to the margin search. Pairs with a TTC below TTC_KEEP also get PET and
FLUID's DGT from a +-WINDOW seconds stretch of both tracks. Every class is scanned, mopeds
and pedestrians included; FLUID's own labels cover motor vehicles only.

Writes results/conflicts/<recording>.csv.
"""

import csv
import glob
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ssm      # noqa: E402
import tracks   # noqa: E402

ROOT = os.path.dirname(HERE)
TRACKS = os.path.join(ROOT, "data", "tracks")
OUT = os.path.join(ROOT, "results", "conflicts")

RADIUS = 30.0      # metres between centres; a pair further apart cannot reach TTC <= 4 s here
MOVING = 0.5       # m/s; at least one of the two must move (FLUID's condition too)
REL_MOVING = 0.5   # m/s; for the gap, the two must also move relative to each other
TTC_KEEP = 4.0     # seconds (FLUID's conflicts use <= 2)
GAP_KEEP = 3.0     # metres between rectangles
WINDOW = 6.0       # seconds either side of the riskiest frame for PET and DGT

FIELDS = ["dataset", "site", "recording", "a_id", "b_id", "a_cls", "b_cls", "frame", "time_s",
          "min_ttc", "ttc_frame", "frames_ttc_le2", "min_gap", "gap_frame", "overlap_frames",
          "gap_m", "speed_a", "speed_b", "rel_speed", "pet", "dgt", "shared_cells", "type"]


def sizes(A):
    L = A["length"].astype(np.float64)
    W = A["width"].astype(np.float64)
    return np.where(np.isfinite(L) & (L > 0), L, 4.5), np.where(np.isfinite(W) & (W > 0), W, 1.8)


def _pass(path, part=0, parts=1):
    """The frame loop over every parts-th frame starting at `part`: per pair, the smallest
    TTC and gap and the frames they happened at, plus the frame counts. Returns
    {(a, b): [min_ttc, ttc_frame, frames_le2, overlap_frames, min_gap, gap_frame]}."""
    rec = tracks.load(path)
    R, A = rec.rows, rec.agents
    order = np.argsort(R["frame"], kind="stable")
    frames, starts = np.unique(R["frame"][order], return_index=True)
    ends = np.append(starts[1:], len(order))
    L, W = sizes(A)
    half_diag = np.hypot(L, W) / 2

    best = {}
    acc = {"k": [], "f": [], "t": [], "o": [], "g": []}

    def flush():
        """Fold the buffered (pair, frame) rows into `best` with array operations. Dense
        traffic gives thousands of close pairs per frame, and doing this per row in Python
        was what made a Dhaka rush hour take over an hour to scan."""
        if not acc["k"]:
            return
        K, F = np.concatenate(acc["k"]), np.concatenate(acc["f"])
        TT, O, G = np.concatenate(acc["t"]), np.concatenate(acc["o"]), np.concatenate(acc["g"])
        for v in acc.values():
            v.clear()
        uk, inv = np.unique(K, return_inverse=True)
        n = len(uk)
        n_ov = np.bincount(inv, weights=O.astype(float), minlength=n)
        tv = np.where(O, np.inf, TT)                    # overlapping frames do not count as approaches
        gv = np.where(O, np.inf, G)
        n_le2 = np.bincount(inv, weights=(tv <= 2.0).astype(float), minlength=n)
        ot = np.lexsort((tv, inv))                      # stable: ties keep the earliest frame
        it = ot[np.unique(inv[ot], return_index=True)[1]]
        og = np.lexsort((gv, inv))
        ig = og[np.unique(inv[og], return_index=True)[1]]
        for q in range(n):
            key = (int(uk[q] >> 32), int(uk[q] & 0xFFFFFFFF))
            r = best.get(key)
            if r is None:
                r = best[key] = [np.inf, -1, 0, 0, np.inf, -1]
            r[2] += int(n_le2[q])
            r[3] += int(n_ov[q])
            if tv[it[q]] < r[0]:
                r[0], r[1] = float(tv[it[q]]), int(F[it[q]])
            if gv[ig[q]] < r[4]:
                r[4], r[5] = float(gv[ig[q]]), int(F[ig[q]])

    done = 0
    for f, s, e in list(zip(frames, starts, ends))[part::parts]:
        done += 1
        if done % 2000 == 0:
            flush()
        idx = order[s:e]
        n = len(idx)
        if n < 2:
            continue
        ag = R["agent"][idx]
        x, y = R["x"][idx].astype(np.float64), R["y"][idx].astype(np.float64)
        vx, vy = R["vx"][idx].astype(np.float64), R["vy"][idx].astype(np.float64)
        moving = np.hypot(vx, vy) > MOVING
        i, j = np.triu_indices(n, 1)
        dist = np.hypot(x[i] - x[j], y[i] - y[j])
        near = (dist < RADIUS) & (moving[i] | moving[j])
        i, j, dist = i[near], j[near], dist[near]
        if not len(i):
            continue
        c = ssm.corners(x, y, R["yaw"][idx].astype(np.float64), L[ag], W[ag])
        ov = ssm.overlap(c[i], c[j])
        ttc = ssm.ttc2d(c[i], c[j], np.stack([vx[i], vy[i]], 1), np.stack([vx[j], vy[j]], 1))
        # true rectangle gap only where it can be small and the two move relative to each other
        close = (dist <= half_diag[ag[i]] + half_diag[ag[j]] + GAP_KEEP) & \
                (np.hypot(vx[i] - vx[j], vy[i] - vy[j]) >= REL_MOVING)
        g = np.full(len(i), np.inf)
        if close.any():
            g[close] = ssm.gap(c[i[close]], c[j[close]])
        keep = (ttc <= TTC_KEEP) | ov | (g <= GAP_KEEP)
        if keep.any():
            a, b = ag[i[keep]].astype(np.int64), ag[j[keep]].astype(np.int64)
            lo_, hi_ = np.minimum(a, b), np.maximum(a, b)
            acc["k"].append((lo_ << 32) | hi_)
            acc["f"].append(np.full(len(a), int(f), np.int64))
            acc["t"].append(ttc[keep])
            acc["o"].append(ov[keep])          # rectangles overlap: a collision or a detection error
            acc["g"].append(g[keep])
    flush()
    return best, len(frames)


def _merge(bests):
    """Combine the passes: smallest values win, the earlier frame on a tie, counts add up."""
    out = {}
    for best in bests:
        for key, (mt, ft, n2, nov, mg, fg) in best.items():
            r = out.get(key)
            if r is None:
                out[key] = [mt, ft, n2, nov, mg, fg]
                continue
            r[2] += n2
            r[3] += nov
            if mt < r[0] or (mt == r[0] and np.isfinite(mt) and ft < r[1]):
                r[0], r[1] = mt, ft
            if mg < r[4] or (mg == r[4] and np.isfinite(mg) and fg < r[5]):
                r[4], r[5] = mg, fg
    return out


def _rows(path, items):
    """One output row per kept pair, with PET and DGT from the tracks around its riskiest frame."""
    rec = tracks.load(path)
    R, A = rec.rows, rec.agents
    L, W = sizes(A)
    rows = []
    for (a, b), (mt, ft, n2, nov, mg, fg) in items:
        if not (mt <= TTC_KEEP or mg <= GAP_KEEP):
            continue                       # only ever overlapping, never a clean approach
        if A["cls"][a] == "pedestrian" and A["cls"][b] == "pedestrian":
            continue                       # two people on foot do not crash into each other
        f = ft if np.isfinite(mt) else fg
        ra, rb = rec.at(a, f), rec.at(b, f)
        xa, ya, xb, yb = R["x"][ra], R["y"][ra], R["x"][rb], R["y"][rb]
        ca = ssm.corners(np.array([xa]), np.array([ya]), np.array([R["yaw"][ra]]), L[a:a + 1], W[a:a + 1])
        cb = ssm.corners(np.array([xb]), np.array([yb]), np.array([R["yaw"][rb]]), L[b:b + 1], W[b:b + 1])
        pet = dgt = np.inf
        cells = 0
        if np.isfinite(mt):
            occ = []
            for k in (a, b):
                tr = rec.track(k)
                m = (tr["frame"] >= f - WINDOW / rec.dt) & (tr["frame"] <= f + WINDOW / rec.dt)
                occ.append(ssm.occupancy(tr["x"][m], tr["y"][m], tr["yaw"][m], L[k], W[k], tr["frame"][m] * rec.dt))
            pet, dgt, cells = ssm.pet_dgt(occ[0], occ[1])
        va = np.hypot(R["vx"][ra], R["vy"][ra])
        vb = np.hypot(R["vx"][rb], R["vy"][rb])
        fmt = lambda v, d=3: round(v, d) if np.isfinite(v) else ""
        rows.append(((a, b), {
            "dataset": rec.meta["dataset"], "site": rec.meta["site"], "recording": rec.meta["recording"],
            "a_id": int(A["agent_id"][a]), "b_id": int(A["agent_id"][b]),
            "a_cls": str(A["cls"][a]), "b_cls": str(A["cls"][b]),
            "frame": f, "time_s": round(f * rec.dt, 2),
            "min_ttc": fmt(mt), "ttc_frame": ft if np.isfinite(mt) else "", "frames_ttc_le2": n2,
            "min_gap": fmt(mg), "gap_frame": fg if np.isfinite(mg) else "", "overlap_frames": nov,
            "gap_m": round(float(ssm.gap(ca, cb)[0]), 3),
            "speed_a": round(float(va), 2), "speed_b": round(float(vb), 2),
            "rel_speed": round(float(np.hypot(R["vx"][ra] - R["vx"][rb], R["vy"][ra] - R["vy"][rb])), 2),
            "pet": fmt(pet), "dgt": fmt(dgt), "shared_cells": cells,
            "type": str(ssm.conflict_type(xa, ya, R["yaw"][ra], xb, yb, R["yaw"][rb])),
        }))
    return rows


def _write(path, rows):
    """Lowest TTC first, then the closest gap; ties in a fixed order (the two agent rows), so a
    scan split across processes writes exactly what a single process writes."""
    rows.sort(key=lambda kr: (kr[1]["min_ttc"] if kr[1]["min_ttc"] != "" else 99.0,
                              kr[1]["min_gap"] if kr[1]["min_gap"] != "" else 99.0, kr[0]))
    rows = [r for _, r in rows]
    os.makedirs(OUT, exist_ok=True)
    name = os.path.basename(path).replace(".npz", "")
    with open(os.path.join(OUT, name + ".csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    n_ttc = sum(r["min_ttc"] != "" for r in rows)
    return name, len(rows), n_ttc, len(rows) - n_ttc


def scan(path):
    """One recording in one process."""
    t0 = time.time()
    best, nf = _pass(path)
    name, n, n_ttc, n_gap = _write(path, _rows(path, list(best.items())))
    return name, nf, n, n_ttc, n_gap, time.time() - t0


def scan_split(path, ex, parts):
    """One recording with every worker on it: the frames are dealt out in turn, the passes
    merged, and the per-pair rows (PET is most of the time) shared out in chunks."""
    t0 = time.time()
    got = list(ex.map(_pass, [path] * parts, range(parts), [parts] * parts))
    best = _merge([b for b, _ in got])
    items = list(best.items())
    chunks = [items[k::parts * 4] for k in range(parts * 4)]
    rows = [r for part in ex.map(_rows, [path] * len(chunks), chunks) for r in part]
    name, n, n_ttc, n_gap = _write(path, rows)
    return name, got[0][1], n, n_ttc, n_gap, time.time() - t0


def main(names):
    workers = tracks.workers()
    if "--workers" in names:
        k = names.index("--workers")
        workers = int(names[k + 1])
        names = names[:k] + names[k + 2:]
    split = "--split" in names
    names = [n for n in names if n != "--split"]
    paths = sorted(p for p in glob.glob(os.path.join(TRACKS, "*", "*.npz"))
                   if os.path.basename(os.path.dirname(p)) != "scenario")     # simulated worlds: scenario.py
    if names:
        paths = [p for p in paths if os.path.basename(p).replace(".npz", "") in names]
    if not paths:
        sys.exit("no converted recordings found under " + TRACKS)
    # biggest first, so the four workers finish together
    paths.sort(key=lambda p: -os.path.getsize(p))
    report = "%-26s %6d frames  %6d pairs kept: %6d with TTC<=4 s, %6d only by the gap  %5.0f s"
    with ProcessPoolExecutor(max_workers=min(workers, len(paths)) if not split else workers) as ex:
        if split:                          # one recording at a time, all workers on it
            for p in paths:
                print(report % scan_split(p, ex, workers), flush=True)
        else:
            for out in ex.map(scan, paths):
                print(report % out, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
