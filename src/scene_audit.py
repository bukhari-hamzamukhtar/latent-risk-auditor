"""
scene_audit.py  -  the scene audit: many what-ifs for every road user, the crashes they produce,
and where and when those crashes cluster.

    python -E -P src/scene_audit.py                    # every recording with margins (resumable)
    python -E -P src/scene_audit.py BS_20260406080004  # chosen recordings
    python -E -P src/scene_audit.py --summary          # only rebuild the per-site summaries
    python -E -P src/scene_audit.py FI_20250120_video --redo   # sweep again even if up to date

The margin search answers one question per encounter: the smallest change that collides. The
scene audit asks the auditor's question: across ordinary variations in behaviour, how many
crashes did this place come close to, and where and when? For every close encounter it replays
a fixed sweep of what-ifs, on each of the two road users:

    timing   arriving 0.1, 0.2, ... 1.0 s earlier or later              (20 worlds)
    speed    1, 2, ... 10 km/h faster or slower, from 3 s before        (20 worlds per road user)
    braking  starting the braking it really did 0.1, ... 1.0 s later    (10 worlds per road user that brakes)
    steering drifting 0.1, 0.2, ... 1.0 m to either side, eased in      (20 worlds per road user)
             over 2 s from 3 s before, only as far as its tightest turn allows

and records every world that ends in contact: which change, how big, when and where the two
footprints touch. Each crash world also gets a weight for how ordinary its change is (a normal
curve: 0.5 s for timing and braking, 2.5 km/h for speed, because a speed change held for seconds
builds up: 5 km/h had the effect of about 1 s of timing on FLUID; 0.3 m for a drift, about how
much a road user sways within its lane). The weighted sum is the encounter's risk score. It
ranks places and moments; it is not a number of crashes.

A drift keeps the recorded timing and moves the path sideways; the heading turns with it. A
drift that would need a tighter turn than the road user can make at its speed (the kinematic
bicycle model's limit, kinematics.R_MIN) is not tried: a car crawling at 1 m/s cannot move a
metre sideways in 2 s.

Per site the summary then ranks:
    when    2-second windows of each recording by risk score, the busiest moments first
    where   squares of the ground (5 m, smaller on a narrow road) by risk score, drawn as a map
    what    which kind of change produces the crashes, and between which road users

Encounters the data-quality gates set aside (boxes already overlapping, tracks that run
backwards, fragments) are left out; pairs too close to call are kept and counted separately,
because they are the closest real passes even though their exact margin cannot be resolved.

Writes results/scene/<recording>.csv (one row per encounter), results/scene/<recording>.npz
(every crash world), and results/scene/summary_<dataset>_<site>.json plus figures, which the
audit report page shows.
"""
import csv, functools, glob, json, os, sys, time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, kinematics, margin, plot_case, run_margins, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results", "scene")

SHIFTS = np.round(np.concatenate([-np.arange(1, 11)[::-1], np.arange(1, 11)]) * 0.1, 2)   # s
SPEEDS = np.concatenate([-np.arange(1, 11)[::-1], np.arange(1, 11)]).astype(float)        # km/h
BRAKES = np.round(np.arange(1, 11) * 0.1, 2)                                              # s
STEERS = np.round(np.concatenate([-np.arange(1, 11)[::-1], np.arange(1, 11)]) * 0.1, 2)   # m, left positive
RAMP_S = 2.0                                                                              # a drift eases in over 2 s
SIGMA = {"shift": 0.5, "speed": 2.5, "brake": 0.5, "steer": 0.3}   # speed matched to timing: 5 km/h held for seconds acts like about 1 s
FAMS = ["shift", "speed", "brake", "steer"]                         # the family index stored in the .npz
WINDOW_S, CELL_M = 2.0, 5.0
FAM_WORDS = {"shift": "arriving earlier or later", "speed": "faster or slower", "brake": "braking later",
             "steer": "drifting sideways"}


def weight(fam, v):
    return float(np.exp(-0.5 * (abs(v) / SIGMA[fam]) ** 2))


def drift(me, T, offsets, t_ref, ramp=RAMP_S, r_min=0.0):
    """Road user `me` (a margin.Motion) on its recorded timing, its path moved sideways by `offsets`
    metres (left of its heading positive), eased in from t_ref over `ramp` seconds and then held.
    Returns x, y, yaw, present as [G, nT] like the margin module's changes. Rows that would need a
    tighter turn than 1/r_min at the road user's slowest speed in the ramp come back with present
    all False, so they can never collide."""
    off = np.asarray(offsets, float)[:, None]
    T = np.asarray(T, float)
    u = np.clip((T - t_ref) / ramp, 0.0, 1.0)
    ease = 0.5 - 0.5 * np.cos(np.pi * u)                                      # 0 -> 1, smooth
    rate = np.where((u > 0) & (u < 1), 0.5 * np.pi / ramp * np.sin(np.pi * u), 0.0)
    x, y, yaw, present = me.at(T)
    v = np.maximum(np.interp(T, me.t, me.v), 0.1)
    X = x[None, :] - off * ease[None, :] * np.sin(yaw)[None, :]
    Y = y[None, :] + off * ease[None, :] * np.cos(yaw)[None, :]
    YAW = yaw[None, :] + np.arctan(off * rate[None, :] / v[None, :])
    P = np.repeat(present[None, :], len(off), 0)
    win = (T >= t_ref) & (T <= t_ref + ramp)
    if r_min > 0 and win.any():
        # the added curvature peaks at |offset| pi^2 / (2 ramp^2 v^2), worst at the slowest moment
        kappa = np.abs(off[:, 0]) * np.pi ** 2 / (2.0 * ramp ** 2 * float(v[win].min()) ** 2)
        P[kappa > 1.0 / r_min, :] = False
    return X, Y, YAW, P


def sweep(rec, r):
    """All what-ifs for one encounter -> list of crash worlds (fam, who, value, t, x, y)."""
    e = plot_case.evidence(r["file"], int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
    a_id, b_id = e["pair"]
    ts = e["t_star"]
    f = int(round(ts / rec.dt))
    lo, hi = ts - margin.BEFORE - run_margins.PAD, ts + margin.AFTER + run_margins.PAD
    ma, mb = run_margins.motion(rec, a_id, lo, hi, f), run_margins.motion(rec, b_id, lo, hi, f)
    if ma is None or mb is None:
        return []
    h = float(np.median(np.diff(ma.t))) / margin.SUB
    T = np.arange(max(min(ma.t0, mb.t0), ts - margin.BEFORE), min(max(ma.t1, mb.t1), ts + margin.AFTER) + 1e-9, h)
    if len(T) < 2:
        return []
    real = {"A": ma.at(T), "B": mb.at(T)}
    worlds = []

    def run(fam, who, me, other_xy, values, made):
        x, y, yaw, pres = made
        first = margin.contact(x, y, yaw, pres, other_xy, me.L, me.W, (mb if me is ma else ma).L,
                               (mb if me is ma else ma).W, h)
        for g in np.nonzero(first >= 0)[0]:
            k = int(first[g])
            worlds.append((fam, who, float(values[g]), float(T[k] - ts),
                           float(0.5 * (x[g, k] + other_xy[0][k])), float(0.5 * (y[g, k] + other_xy[1][k]))))

    run("shift", "A", ma, real["B"], SHIFTS, ma.shifted(T, SHIFTS))      # a shift of A by +d is B by -d
    cls = {int(r["a_id"]): r["a_cls"], int(r["b_id"]): r["b_cls"]}
    for who, me, other, c in (("A", ma, real["B"], cls.get(int(a_id), "other")), ("B", mb, real["A"], cls.get(int(b_id), "other"))):
        t_ref = max(me.t0, ts - margin.T_REF)
        v_ref = max(float(np.interp(t_ref, me.t, me.v)), 0.5)
        fr = np.clip(SPEEDS / 3.6 / v_ref, -1.0, 1.0)                     # at most double or stop
        run("speed", who, me, other, SPEEDS, me.sped(T, fr, t_ref))
        t_b = me.braking_onset(ts)
        if t_b is not None:
            run("brake", who, me, other, BRAKES, me.braked_later(T, BRAKES, t_b))
        run("steer", who, me, other, STEERS, drift(me, T, STEERS, t_ref, r_min=kinematics.R_MIN.get(c, 5.0)))
    return worlds


def one(name, redo=False):
    """Every encounter of one recording; resumable (a finished recording is skipped unless redo)."""
    out_csv = os.path.join(OUT, name + ".csv")
    if not redo and os.path.exists(out_csv) and os.path.getmtime(out_csv) >= os.path.getmtime(os.path.join(ROOT, "results", "margins", name + ".csv")):
        return name, None, 0.0
    t0 = time.time()
    rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
    rows = [r for r in am.load(None, [name]) if r["resolvable"] or r["close_call"]]
    table, pts = [], []
    for i, r in enumerate(rows):
        try:
            ws = sweep(rec, r)
        except ValueError:
            continue
        score = sum(weight(w[0], w[2]) for w in ws)
        by = {fam: sum(w[0] == fam for w in ws) for fam in SIGMA}
        table.append({"a_id": r["a_id"], "b_id": r["b_id"], "a_cls": r["a_cls"], "b_cls": r["b_cls"],
                      "t_star": r["t_star"], "close_call": int(r["close_call"]), "near": int(r["near"]),
                      "crash_worlds": len(ws), "shift_crashes": by["shift"], "speed_crashes": by["speed"],
                      "brake_crashes": by["brake"], "steer_crashes": by["steer"], "risk_score": round(score, 4)})
        for w in ws:
            pts.append((i, FAMS.index(w[0]), 0 if w[1] == "A" else 1, w[2],
                        float(r["t_star"]) + w[3], w[4], w[5], weight(w[0], w[2])))
    os.makedirs(OUT, exist_ok=True)
    p = np.array(pts, float).reshape(-1, 8)
    np.savez_compressed(os.path.join(OUT, name + ".npz"), worlds=p,
                        columns=np.array(["encounter", "family", "who", "value", "t", "x", "y", "weight"]))
    tmp = out_csv + ".part"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0].keys()) if table else ["a_id"])
        w.writeheader(); w.writerows(table)
    os.replace(tmp, out_csv)                                   # a recording only counts as done when whole
    return name, len(table), time.time() - t0


def draw_where(W, rec, cell, out, title=None, width=8.5, font=10):
    """Map of where the what-ifs end in crashes, over the recording's traffic in grey.

    The figure is cut to the map (wide junctions and narrow roads alike), so it can be shown
    at any width; width=3.4 and font=7 give a figure for one column of a paper. A road much
    longer than it is wide (a pole camera looking down one street) is drawn a quarter turn
    clockwise, so it runs across the page; the axes keep their real x and y labels."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.axes_grid1 import make_axes_locatable
    xb = np.arange(np.floor(W[:, 5].min() / cell) * cell, W[:, 5].max() + cell, cell)
    yb = np.arange(np.floor(W[:, 6].min() / cell) * cell, W[:, 6].max() + cell, cell)
    tx, ty = rec.rows["x"], rec.rows["y"]
    x0, x1 = min(np.percentile(tx, 0.5), xb[0]), max(np.percentile(tx, 99.5), xb[-1])
    y0, y1 = min(np.percentile(ty, 0.5), yb[0]), max(np.percentile(ty, 99.5), yb[-1])
    ar = (y1 - y0) / max(x1 - x0, 1e-6)
    turn = ar > 1.6
    shown = 1.0 / ar if turn else ar                                  # height over width as drawn
    with plt.rc_context({"font.size": font}):
        fig, ax = plt.subplots(figsize=(width, width * float(np.clip(shown, 0.25, 1.6)) + 0.25 * width))
        step = max(1, len(tx) // 200000)
        ax.scatter(*((ty[::step], tx[::step]) if turn else (tx[::step], ty[::step])), s=0.3 * font / 10,
                   color="#6f6d66", alpha=0.3, linewidths=0, rasterized=True)
        H, xe, ye = np.histogram2d(W[:, 5], W[:, 6], weights=W[:, 7], bins=[xb, yb])
        # low scores are see-through so the traffic underneath stays visible; hot squares are solid
        ramp = plt.get_cmap("OrRd")(np.linspace(0.1, 1.0, 256))
        ramp[:, 3] = np.linspace(0.3, 0.95, 256)
        cmap = matplotlib.colors.ListedColormap(ramp)
        if turn:                     # y across, x down: a quarter turn clockwise, not a mirror image
            im = ax.pcolormesh(ye, xe, np.ma.masked_where(H <= 0, H), cmap=cmap, shading="flat", rasterized=True)
            ax.set_xlim(y0, y1); ax.set_ylim(x1, x0)
            ax.set_xlabel("y (m)"); ax.set_ylabel("x (m)")
        else:
            im = ax.pcolormesh(xe, ye, np.ma.masked_where(H.T <= 0, H.T), cmap=cmap, shading="flat", rasterized=True)
            ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
            ax.set_xlabel("x (m)"); ax.set_ylabel("y (m)")
        ax.set_aspect("equal")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        label = "risk score per %g m square" % cell
        if shown < 0.35:             # a long strip: the colour bar goes underneath, across
            cax = make_axes_locatable(ax).append_axes("bottom", size=0.12, pad=0.45)
            fig.colorbar(im, cax=cax, orientation="horizontal", label=label)
        else:
            cax = make_axes_locatable(ax).append_axes("right", size="3%", pad=0.08)
            fig.colorbar(im, cax=cax, label=label)
        if title:
            ax.set_title(title + (" (turned a quarter turn)" if turn else ""), loc="left", fontsize=font)
        fig.savefig(out, dpi=300 if width < 5 else 150, bbox_inches="tight", pad_inches=0.03)
        plt.close(fig)


def summary():
    """Per site: when, where and what, from every recording's crash worlds."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    by_site = {}
    for p in glob.glob(os.path.join(ROOT, "results", "margins", "*.csv")):
        name = os.path.basename(p)[:-4]
        if not os.path.exists(os.path.join(OUT, name + ".csv")):
            continue
        rec_meta = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
        by_site.setdefault((rec_meta.meta["dataset"], rec_meta.meta["site"]), []).append((name, rec_meta))
    for (ds, site), recs in sorted(by_site.items()):
        moments, cells, fams, pairs_by_cls, totals = [], {}, {f: [0, 0.0] for f in SIGMA}, {}, [0, 0.0, 0, 0]
        hours = 0.0
        near_total = 0
        allW = {name: np.load(os.path.join(OUT, name + ".npz"))["worlds"] for name, _ in recs}
        pts = np.concatenate([w[:, 5:7] for w in allW.values() if len(w)] or [np.zeros((1, 2))])
        span = float(min(np.ptp(pts[:, 0]), np.ptp(pts[:, 1]))) or CELL_M * 8
        cell = float(np.clip(np.round(span / 8 * 2) / 2, 1.0, CELL_M))   # at least ~8 squares across the narrow side
        for name, rec in recs:
            table = list(csv.DictReader(open(os.path.join(OUT, name + ".csv"), encoding="utf-8")))
            W = allW[name]
            # sweeps made before two people on foot were set aside still hold such pairs: drop them here
            walk = np.array([am.on_foot(t["a_cls"], t["b_cls"]) for t in table], bool)
            if len(W) and walk.any():
                W = W[~walk[W[:, 0].astype(int)]]
            kept = [t for t, wk in zip(table, walk) if not wk]
            fr = rec.rows["frame"]
            hours += len(np.unique(fr)) * rec.dt / 3600          # frames actually recorded (Dhaka files have gaps)
            totals[0] += len(W); totals[1] += float(W[:, 7].sum()) if len(W) else 0.0
            totals[2] += len(kept); totals[3] += sum(int(t["crash_worlds"]) > 0 for t in kept)
            near_total += sum(int(t["near"]) for t in kept)
            for k, fam in enumerate(FAMS):
                m = W[:, 1] == k if len(W) else np.array([], bool)
                fams[fam][0] += int(m.sum()); fams[fam][1] += float(W[m, 7].sum()) if m.any() else 0.0
            for t in kept:
                key = " and ".join(sorted((t["a_cls"].replace("_", " "), t["b_cls"].replace("_", " "))))
                pairs_by_cls[key] = pairs_by_cls.get(key, 0.0) + float(t["risk_score"])
            if len(W):
                win = np.floor(W[:, 4] / WINDOW_S).astype(int)
                for wv in np.unique(win):
                    m = win == wv
                    enc = sorted({int(i) for i in W[m, 0]})
                    moments.append({"recording": rec.meta["recording"], "file": name, "t0": float(wv * WINDOW_S),
                                    "crash_worlds": int(m.sum()), "score": round(float(W[m, 7].sum()), 2),
                                    "encounters": len(enc),
                                    "who": ", ".join(sorted({"%s #%s and %s #%s" % (table[i]["a_cls"], table[i]["a_id"], table[i]["b_cls"], table[i]["b_id"]) for i in enc}))[:200]})
                cx = np.floor(W[:, 5] / cell).astype(int); cy = np.floor(W[:, 6] / cell).astype(int)
                for (a, b), s in zip(zip(cx, cy), W[:, 7]):
                    c = cells.setdefault((name, int(a), int(b)), [0, 0.0]); c[0] += 1; c[1] += float(s)
        moments.sort(key=lambda m: -m["score"])
        top_cells = sorted(cells.items(), key=lambda kv: -kv[1][1])[:15]
        figs = {}
        # where: one map per recording that has crash worlds, the traffic drawn faintly underneath
        os.makedirs(os.path.join(OUT, "fig"), exist_ok=True)
        best_rec = max(recs, key=lambda nr: sum(v[1] for (n, *_), v in cells.items() if n == nr[0]) if cells else 0)
        name, rec = best_rec
        W = allW[name]
        if len(W):
            figs["where"] = os.path.relpath(os.path.join(OUT, "fig", "where_%s_%s.png" % (ds, site)), os.path.join(ROOT, "results")).replace("\\", "/")
            draw_where(W, rec, cell, os.path.join(ROOT, "results", figs["where"]),
                       title="%s %s, %s\nwhere the what-ifs end in crashes" % (ds, site, rec.meta["recording"]))
        # when: risk score per 2-second window over the busiest recording
        Wt = W
        if len(Wt):
            fig, ax = plt.subplots(figsize=(8.5, 2.6))
            bins = np.arange(np.floor(Wt[:, 4].min()), Wt[:, 4].max() + WINDOW_S, WINDOW_S)
            hv, _ = np.histogram(Wt[:, 4], bins=bins, weights=Wt[:, 7])
            ax.bar(bins[:-1] / 60, hv, width=WINDOW_S / 60, color="#2a78d6", edgecolor="#fcfcfb", linewidth=0.3)
            ax.set_xlabel("minute of the recording"); ax.set_ylabel("risk score\nper 2 s")
            ax.set_title("%s %s, %s: when" % (ds, site, rec.meta["recording"]), loc="left", fontsize=10)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            fig.tight_layout()
            figs["when"] = os.path.relpath(os.path.join(OUT, "fig", "when_%s_%s.png" % (ds, site)), os.path.join(ROOT, "results")).replace("\\", "/")
            fig.savefig(os.path.join(ROOT, "results", figs["when"]), dpi=150); plt.close(fig)
        s = {"dataset": ds, "site": site, "recordings": [n for n, _ in recs], "hours": round(hours, 2),
             "encounters": totals[2], "encounters_with_a_crash_world": totals[3],
             "crash_whatifs": totals[0], "risk_score": round(totals[1], 1),
             "risk_score_per_hour": round(totals[1] / hours, 1) if hours else None,
             "near_misses": near_total, "near_misses_per_hour": round(near_total / hours, 1) if hours else None,
             "by_change": {FAM_WORDS[f]: {"crash_whatifs": v[0], "risk_score": round(v[1], 1)} for f, v in fams.items()},
             "by_road_users": sorted(([k, round(v, 1)] for k, v in pairs_by_cls.items()), key=lambda kv: -kv[1])[:8],
             "top_moments": moments[:15],
             "top_cells": [{"file": n, "x0": a * cell, "y0": b * cell, "crash_worlds": v[0], "score": round(v[1], 2)} for (n, a, b), v in top_cells],
             "figures": figs, "map_recording": name, "sweep": {"timing_s": SHIFTS.tolist(), "speed_kmh": SPEEDS.tolist(), "braking_s": BRAKES.tolist(),
                                        "steer_m": STEERS.tolist(), "steer_ramp_s": RAMP_S,
                                        "sigma": SIGMA, "window_s": WINDOW_S, "cell_m": cell}}
        with open(os.path.join(OUT, "summary_%s_%s.json" % (ds, site)), "w", encoding="utf-8") as fh:
            json.dump(s, fh, indent=1)
        print("%-8s %-6s %6.2f h  %6d encounters  %5d near misses  %8d crash what-ifs  risk score %8.1f"
              % (ds, site, hours, totals[2], near_total, totals[0], totals[1]), flush=True)


def main(argv):
    if "--summary" not in argv:
        names = [a for a in argv if not a.startswith("--")] or sorted(
            os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "results", "margins", "*.csv")))
        names.sort(key=lambda n: -os.path.getsize(os.path.join(ROOT, "results", "margins", n + ".csv")))
        with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
            for name, n, sec in ex.map(functools.partial(one, redo="--redo" in argv), names):
                print("%-26s %s" % (name, "already done" if n is None else "%6d encounters swept in %5.0f s" % (n, sec)), flush=True)
    summary()


if __name__ == "__main__":
    main(sys.argv[1:])
