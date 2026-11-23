"""
react.py  -  can the fitted car-following model decide whether a near miss survives a
follower that reacts? (BO-3; the answer measured here is no, and this script is the evidence)

    python -E -P src/react.py                     # every dataset with margins
    python -E -P src/react.py --dataset FLUID TI_20250529_video-1 ...

The margin search changes one road user and lets the other do exactly what it did. That
measures how close an encounter came, but a driver following a car that suddenly sits closer
would brake. This script tries the obvious fix: put the car-following model fitted per city
and class (fit_idm.py, results/idm_params.json) into the replay, so that in every rear-end
near miss the FOLLOWER reacts to the changed world after a reaction time, and ask whether the
two still touch.

It does not work, for a reason the summary measures. At the gaps where a collision is decided
IDM's interaction term, which grows with the inverse square of the gap, asks for far more
braking than a tyre can give, so the outcome is set by the braking limit imposed here and not
by the fitted constants; and the outcome moves the wrong way with the reaction time (a slower
driver comes out safer). IDM was fitted to ordinary following and its gap error over 5 to 15 s
(2.5 to 5 m) is ten times the distances that decide a contact. So the margin keeps its
no-reaction definition, stated in every report, and IDM is used to describe how each city
drives and to test transfer between cities.

The reaction time is modelled the way Treiber's Human Driver Model does: the driver knows its
own speed now, sees the leader one reaction time late, and carries that gap forward by the
closing speed. Delaying its own speed as well made IDM over-brake even more.

The follower keeps its own recorded motion plus a correction: the difference between what
IDM would do in the changed world and what it would do in the recorded one, both seen one
reaction time late. With no change the correction is zero, so the recording is reproduced
exactly, and a reaction slower than the encounter reproduces the margin search's own
collision; both are checked on every run. The follower's total deceleration is held to
8 m/s^2, about the most a tyre can give, and it never reverses.

Left out: near misses whose change is the follower braking later (letting it react would
only undo the change), and pairs that are not rear-end (crossing traffic is not described by
car following). The change is applied 0.01 s beyond its margin, so that without a reaction
the pair certainly touches.

Writes results/react/<recording>.csv and results/react_summary.txt.
"""
import argparse, csv, glob, json, os, sys, time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, fit_idm, margin, plot_case, run_margins, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results", "react")
REACTION_S = (0.5, 1.0, 1.5)
A_MIN = -8.0               # m/s^2, about the hardest a tyre can brake
EPS = 0.01                 # s beyond the margin, so the unreacting pair certainly touches
_P = None


def params(ds, cls):
    """IDM constants for a follower class in a city; the pooled ones if the city has too few."""
    global _P
    if _P is None:
        _P = json.load(open(os.path.join(ROOT, "results", "idm_params.json"), encoding="utf-8"))
    p = _P.get(ds, {}).get(cls) or _P["ALL"].get(cls) or _P["ALL"]["car"]
    return [p[k] for k in fit_idm.NAMES]


def situation(xf, yf, yawf, vf, xl, yl, vxl, vyl, Lf, Ll):
    """Bumper gap ahead of the follower and how much faster it is than the leader."""
    c, s = np.cos(yawf), np.sin(yawf)
    gap = (xl - xf) * c + (yl - yf) * s - 0.5 * (Lf + Ll)
    return gap, vf - (vxl * c + vyl * s)


def replay(rec, r, ds):
    """One rear-end near miss -> dict with the outcome per reaction time, or a reason it is left out."""
    e = plot_case.evidence(r["file"], int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
    a_id, b_id = e["pair"]
    ts = e["t_star"]
    f = int(round(ts / rec.dt))
    lo, hi = ts - margin.BEFORE - run_margins.PAD, ts + margin.AFTER + run_margins.PAD
    ma, mb = run_margins.motion(rec, a_id, lo, hi, f), run_margins.motion(rec, b_id, lo, hi, f)
    if ma is None or mb is None:
        return {"why": "no motion"}
    h = float(np.median(np.diff(ma.t))) / margin.SUB
    T = np.arange(max(min(ma.t0, mb.t0), ts - margin.BEFORE), min(max(ma.t1, mb.t1), ts + margin.AFTER) + 1e-9, h)
    if len(T) < 3:
        return {"why": "window too short"}
    xa, ya, yawa, _ = ma.at(np.array([ts]))
    xb, yb, _, _ = mb.at(np.array([ts]))
    a_leads = float(((xa - xb) * np.cos(yawa) + (ya - yb) * np.sin(yawa))[0]) > 0   # A ahead along A's heading
    lead, foll = (ma, mb) if a_leads else (mb, ma)
    foll_cls = r["a_cls"] if foll is ma else r["b_cls"]
    # the change that makes it a near miss: the smaller of the timing and braking margins
    if np.isfinite(r["shift_s"]) and not (r["shift_s"] > r["brake_s"]):
        fam, changed = "shift", ma                                   # a shift is always stored on A
        delta = (r["shift_s"] + EPS) * (1 if r["shift_who"].endswith("later") else -1)
    else:
        fam, changed = "brake", (ma if int(r["brake_who"]) == a_id else mb)
        delta = r["brake_s"] + EPS
        if changed is foll:
            return {"why": "the change is the follower braking later"}
    # the changed world before anyone reacts
    t_b = changed.braking_onset(ts) if fam == "brake" else None
    if fam == "brake" and t_b is None:
        return {"why": "no braking found"}

    def world(d):
        """Leader positions and velocities, and the follower's own planned distance, for a change of size d."""
        if fam == "shift":
            cx, cy, cyaw, cp = (v[0] for v in changed.shifted(T, [d]))
        else:
            cx, cy, cyaw, cp = (v[0] for v in changed.braked_later(T, [d], t_b))
        lx, ly, lyaw, lp = (cx, cy, cyaw, cp) if changed is lead else lead.at(T)
        own = d if (fam == "shift" and changed is foll) else 0.0
        fp = cp if changed is foll else foll.at(T)[3]
        return lx, ly, lyaw, lp, np.gradient(lx, T), np.gradient(ly, T), foll.dist_at(T - own), fp, own

    lx, ly, lyaw, lp, lvx, lvy, df, fp, own = world(delta)
    vf = np.gradient(df, T)
    af = np.gradient(vf, T)
    # the world without the change, on the follower's own clock: what its recorded motion answered.
    # Built with the same functions, so with no change the correction below is exactly zero.
    if fam == "brake" and changed is lead:
        nlx, nly, nlyaw, _ = (v[0] for v in lead.braked_later(T - own, [0.0], t_b))
    else:
        nlx, nly, nlyaw, _ = lead.at(T - own)
    ndf = foll.dist_at(T - own)
    nfx, nfy, nfyaw = foll.along(ndf)
    nvf = np.gradient(ndf, T)
    nv = np.maximum(nvf, 0.0)
    g0, dv0 = situation(nfx, nfy, nfyaw, nv, nlx, nly, np.gradient(nlx, T), np.gradient(nly, T), foll.L, lead.L)
    p = params(ds, foll_cls)
    out = {"fam": fam, "follower": foll_cls, "leader": r["b_cls"] if foll is ma else r["a_cls"]}
    n = len(T)
    # A reaction time the way Treiber's Human Driver Model treats it: the driver knows its own speed
    # now, sees the leader one reaction time late, and carries that gap forward by the closing speed.
    # Delaying its own speed as well makes IDM over-brake, so that a slower driver looked safer.
    for tau in REACTION_S + (99.0,):
        k_tau = int(round(tau / h))
        dd, dvel = np.zeros(n), np.zeros(n)
        fx, fy, fyaw = (np.zeros(n) for _ in range(3))
        fx[0], fy[0], fyaw[0] = (float(v) for v in foll.along(df[0]))
        steps = capped = 0
        for k in range(n - 1):
            kd = k - k_tau
            acc = 0.0
            if kd >= 0:
                vk = max(vf[k] + dvel[k], 0.0)                         # its own speed, now
                g1, dv1 = situation(fx[kd], fy[kd], fyaw[kd], max(vf[kd] + dvel[kd], 0.0), lx[kd], ly[kd],
                                    lvx[kd], lvy[kd], foll.L, lead.L)
                acc = float(fit_idm.idm(p, vk, dv1, g1 - tau * dv1)
                            - fit_idm.idm(p, nv[k], dv0[kd], g0[kd] - tau * dv0[kd]))
                steps += 1
                capped += acc < A_MIN - af[k]                          # IDM asked for more than a tyre gives
                acc = max(acc, A_MIN - af[k])                          # no harder than a tyre can brake
                acc = max(acc, -(vf[k] + dvel[k]) / h)                 # and never backwards
            dvel[k + 1] = dvel[k] + acc * h
            dd[k + 1] = dd[k] + 0.5 * (dvel[k] + dvel[k + 1]) * h
            fx[k + 1], fy[k + 1], fyaw[k + 1] = (float(v) for v in foll.along(df[k + 1] + dd[k + 1]))
        hit = margin.contact(fx[None], fy[None], fyaw[None], fp[None], (lx, ly, lyaw, lp),
                             foll.L, foll.W, lead.L, lead.W, h)[0] >= 0
        out["hit_%g" % tau] = int(hit)
        out["slow_%g" % tau] = round(float(-dvel.min() * 3.6), 2)     # km/h the reaction took off
        out["capped_%g" % tau] = round(capped / steps, 3) if steps else ""
    return out


def one(name):
    """Every rear-end near miss of one recording; resumable."""
    out_csv = os.path.join(OUT, name + ".csv")
    if os.path.exists(out_csv) and os.path.getmtime(out_csv) >= os.path.getmtime(os.path.join(ROOT, "results", "margins", name + ".csv")):
        return name, None
    rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
    rows = [r for r in am.load(None, [name]) if r["near"] and r["type"] == "rear end"]
    table = []
    for r in rows:
        try:
            res = replay(rec, r, r["dataset"])
        except ValueError as ex:
            res = {"why": "replay failed: %s" % ex}
        table.append(dict({"a_id": r["a_id"], "b_id": r["b_id"], "t_star": r["t_star"], "dataset": r["dataset"]}, **res))
    os.makedirs(OUT, exist_ok=True)
    keys = ["a_id", "b_id", "t_star", "dataset", "why", "fam", "follower", "leader"] + \
           ["%s_%g" % (k, t) for t in REACTION_S + (99.0,) for k in ("hit", "slow", "capped")]
    tmp = out_csv + ".part"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, restval="")
        w.writeheader(); w.writerows(table)
    os.replace(tmp, out_csv)
    return name, len(table)


def summary():
    rows = []
    for p in sorted(glob.glob(os.path.join(OUT, "*.csv"))):
        rows += list(csv.DictReader(open(p, encoding="utf-8")))
    lines = ["DOES THE NEAR MISS SURVIVE A FOLLOWER THAT REACTS? (rear-end near misses, IDM fitted per city and class)",
             "the share that still ends in contact when the follower reacts after the given time; the last column is",
             "the check that a reaction slower than the encounter reproduces the margin search's own collision (100%)",
             "%-8s %8s %8s %12s %12s %12s %12s" % ("dataset", "rear-end", "checked", "react 0.5 s", "react 1.0 s", "react 1.5 s", "no reaction")]
    for ds in sorted({r["dataset"] for r in rows}):
        rr = [r for r in rows if r["dataset"] == ds]
        ok = [r for r in rr if not r.get("why")]
        if not ok:
            continue
        pct = lambda key: "%d%%" % round(100 * np.mean([int(r[key]) for r in ok]))
        lines.append("%-8s %8d %8d %12s %12s %12s %12s" % (ds, len(rr), len(ok), pct("hit_0.5"), pct("hit_1"), pct("hit_1.5"), pct("hit_99")))
        cap = ["%.0f%%" % (100 * np.median([float(r["capped_%g" % t]) for r in ok if r.get("capped_%g" % t) not in (None, "")]))
               for t in REACTION_S]
        wrong = sum(int(r["hit_0.5"]) == 1 and int(r["hit_1.5"]) == 0 for r in ok)
        lines.append("         IDM asked for more than a tyre gives in a median %s / %s / %s of the reacting time;"
                     % tuple(cap))
        lines.append("         a 1.5 s reaction avoided contact where a 0.5 s one did not in %d of %d" % (wrong, len(ok)))
    why = {}
    for r in rows:
        if r.get("why"):
            why[r["why"]] = why.get(r["why"], 0) + 1
    if why:
        lines.append("left out: " + "; ".join("%s %d" % kv for kv in sorted(why.items())))
    print("\n".join(lines))
    with open(os.path.join(ROOT, "results", "react_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=None)
    ap.add_argument("names", nargs="*")
    a = ap.parse_args()
    names = a.names or sorted({r["file"] for r in am.load(a.dataset)})
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
        for name, n in ex.map(one, names):
            print("%-26s %s" % (name, "already done" if n is None else "%d rear-end near misses" % n), flush=True)
    summary()
    print("%.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
