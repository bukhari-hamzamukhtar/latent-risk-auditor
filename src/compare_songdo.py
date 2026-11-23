"""
compare_songdo.py  -  our audit of Songdo against the conflicts FLUID's authors labelled there.

    python -E -P src/compare_songdo.py

FLUID's Conflict.zip (Figshare 29974954) lists 11,224 conflicts its authors extracted from Songdo
Traffic with their rule (motor vehicles, minimum TTC at most 2 s and DGT, or PET, at most 4 s).
We converted the sessions that carry most of them (convert_songdo.py), so this is a third outside
check of the baseline, after FLUID's own labels and theirs on inD (compare_ind.py), on traffic
from a third country. A label gives the session, a time in seconds from the session's start, the
two vehicle ids and their positions in EPSG:5186.

0. The source data's clock: in two sessions it stops near the end, and every vehicle recorded
   after that carries one and the same timestamp (vehicle 441 of 2022-10-04_H_PM3: 2316 rows,
   all at 16:47:03.640). Those vehicles cannot be placed in time, and a conflict labelled at
   that instant pairs vehicles that were on the road minutes apart. Such labels are counted and
   set aside before anything else is compared.
1. Clock and place: our positions of the two vehicles at their time against theirs.
2. Pair by pair: our TTC at their moment against theirs, and the conflict type.
3. Their rule over our scan: how many of their conflicts we find.
4. The margin: how many of their conflicts the audit calls a near miss.
Writes results/compare_songdo.txt.
"""
import collections, csv, glob, io, json, os, sys, zipfile

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_margins as am  # noqa: E402
import compare_fluid as cf  # noqa: E402
import compare_ind as ci  # noqa: E402
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
LINES = []


def say(s=""):
    print(s)
    LINES.append(s)


def load_labels(have):
    out = []
    with zipfile.ZipFile(os.path.join(ROOT, "data", "fluid", "Conflict.zip")) as z:
        for r in csv.DictReader(io.TextIOWrapper(z.open("Conflict/SongdoTraffic/SongdoTraffic.csv"), encoding="utf-8-sig")):
            if r["Scene"] not in have:
                continue
            out.append({"file": r["Scene"], "a": int(r["Car 1 ID"]), "b": int(r["Car 2 ID"]), "t": float(r["Time"]),
                        "ax": float(r["Car 1 X"]), "ay": float(r["Car 1 Y"]), "bx": float(r["Car 2 X"]), "by": float(r["Car 2 Y"]),
                        "ttc": float(r["TTC"]), "dgt": float(r["DGT/PET"]), "type": r["conflict_type"].split("（")[0].strip()})
    return out


def frozen_clock(file):
    """(time in s from the session start at which the clock stops, vehicles stuck on it), or None.
    A vehicle is stuck when all of its rows (more than ten) carry one timestamp."""
    import pandas as pd
    date, inter, sess = file.split("_")
    with zipfile.ZipFile(os.path.join(ROOT, "data", "songdo", "%s_%s.zip" % (date, inter))) as z:
        df = pd.read_csv(z.open(file + ".csv"), usecols=["Vehicle_ID", "Local_Time"])
    h, m, sec = df["Local_Time"].astype(str).str.split(":", expand=True).T.values
    t = h.astype(float) * 3600 + m.astype(float) * 60 + sec.astype(float)
    df = df.assign(t=t - t.min())
    g = df.groupby("Vehicle_ID")["t"].agg(["min", "max", "size"])
    stuck = g[(g["max"] - g["min"] < 1e-6) & (g["size"] > 10)]
    if not len(stuck):
        return None
    return float(stuck["min"].median()), int(len(stuck))


def position_at(rec, aid, t):
    """Our position of a vehicle at time t (interpolated between our samples), or None."""
    for k in np.nonzero(rec.agents["agent_id"] == aid)[0]:
        tr = rec.track(int(k))
        tt = tr["frame"] * rec.dt
        if tt[0] - 1e-6 <= t <= tt[-1] + 1e-6:
            return float(np.interp(t, tt, tr["x"])), float(np.interp(t, tt, tr["y"]))
    return None


def position(rec, aid, frame):
    k = np.nonzero(rec.agents["agent_id"] == aid)[0]
    if not len(k):
        return None
    i = rec.at(int(k[0]), frame)
    return None if i < 0 else (float(rec.rows["x"][i]), float(rec.rows["y"][i]))


def main():
    paths = sorted(glob.glob(os.path.join(ROOT, "data", "tracks", "songdo", "*.npz")))
    have = {os.path.basename(p)[:-4] for p in paths}
    labels = load_labels(have)
    say("FLUID's labelled Songdo conflicts in our %d converted sessions: %d" % (len(have), len(labels)))
    recs = {f: tracks.load(os.path.join(ROOT, "data", "tracks", "songdo", f + ".npz")) for f in have}

    # ------------------------------------------------------------- 0. the source data's clock
    say("\n0. THE SOURCE DATA'S CLOCK")
    frozen, aside = {}, []
    for f in sorted(have):
        fz = frozen_clock(f)
        n_f = sum(L["file"] == f for L in labels)
        if fz is None:
            say("   %-18s clock runs to the end; %4d labels" % (f, n_f))
            continue
        frozen[f] = fz[0]
        stuck = [L for L in labels if L["file"] == f and L["t"] >= fz[0] - 0.5]
        aside += stuck
        say("   %-18s clock stops at %.1f s: %d vehicles carry that one timestamp on every row; %d of its %d labels (%.0f%%) sit on it"
            % (f, fz[0], fz[1], len(stuck), n_f, 100 * len(stuck) / max(1, n_f)))
    if aside:
        say("   set aside: %d of %d labels (%.1f%%) are at an instant the source data cannot place in time"
            % (len(aside), len(labels), 100 * len(aside) / len(labels)))
    gone = {id(L) for L in aside}
    labels = [L for L in labels if id(L) not in gone]
    say("   compared below: the other %d labels" % len(labels))

    # ------------------------------------------------------------- 1. the clock and the place
    err, absent = [], 0
    for L in labels:
        rec = recs[L["file"]]
        ox, oy = rec.meta["origin"]
        for aid, X, Y in ((L["a"], L["ax"], L["ay"]), (L["b"], L["bx"], L["by"])):
            p = position_at(rec, aid, L["t"])
            if p:
                err.append(np.hypot(p[0] + ox - X, p[1] + oy - Y))
            else:
                absent += 1
    err = np.array(err)
    say("\n1. CLOCK AND PLACE: our position of each labelled vehicle at their time, against theirs")
    say("   %d vehicle positions: median %.2f m, 90th percentile %.2f m, 99th %.2f m (%d not on our screen then)"
        % (len(err), np.median(err), np.percentile(err, 90), np.percentile(err, 99), absent))

    # ------------------------------------------------------------- 2. pair by pair
    ours = {}
    for f in have:
        p = os.path.join(ROOT, "results", "conflicts", f + ".csv")
        if os.path.exists(p):
            for r in csv.DictReader(open(p, newline="", encoding="utf-8")):
                ours[(f, min(int(r["a_id"]), int(r["b_id"])), max(int(r["a_id"]), int(r["b_id"])))] = r
    their, at, types, nf = [], [], collections.Counter(), collections.Counter()
    for L in labels:
        rec = recs[L["file"]]
        t = cf.ttc_at(rec, L["a"], L["b"], int(round(L["t"] / rec.dt)))
        if t is None:
            nf["vehicle not on screen at their moment"] += 1
            continue
        their.append(L["ttc"]); at.append(t)
        r = ours.get((L["file"], min(L["a"], L["b"]), max(L["a"], L["b"])))
        if r is None:
            nf["pair not among our close encounters"] += 1
            continue
        types[(L["type"], r["type"])] += 1
    their, at = np.array(their), np.array(at)
    fin = np.isfinite(at)
    d = np.abs(at[fin] - their[fin])
    say("\n2. PAIR BY PAIR (%s)" % (dict(nf) or "every pair found"))
    say("   TTC at their moment, ours vs theirs, %d pairs: within 0.2 s %.1f%%, within 0.5 s %.1f%%, median gap %.3f s, Spearman %.3f"
        % (fin.sum(), 100 * np.mean(d <= 0.2), 100 * np.mean(d <= 0.5), np.median(d), stats.spearmanr(at[fin], their[fin])[0]))
    say("   no approach at their moment in our tracks (TTC infinite): %d" % (~fin).sum())
    names = ["rear end", "sideswipe", "angle", "head on"]
    say("   conflict type, rows theirs, columns ours:")
    say("     %-10s" % "" + "".join("%11s" % n for n in names))
    for a in names:
        say("     %-10s" % a + "".join("%11d" % types[(a, b)] for b in names))
    agree = sum(types[(a, a)] for a in names)
    say("     same type: %d of %d (%.1f%%)" % (agree, sum(types.values()), 100 * agree / max(1, sum(types.values()))))

    # ------------------------------------------------------------- 3. their rule over our scan
    theirs = {(L["file"], min(L["a"], L["b"]), max(L["a"], L["b"])) for L in labels}
    say("\n3. THEIR RULE OVER OUR SCAN (motor vehicles, minimum TTC <= 2 s, DGT <= 4 s)")
    for label, kw in [("their rule", {}), ("their rule, overlaps allowed", {"overlaps_ok": True}),
                      ("TTC only, overlaps allowed", {"dgt": np.inf, "overlaps_ok": True})]:
        mine = {k for k, r in ours.items() if ci.cf_rule(r, **kw)}
        hit = len(mine & theirs)
        say("   %-30s ours %5d   theirs %5d   both %5d   recall %5.1f%%" % (label, len(mine), len(theirs), hit, 100 * hit / max(1, len(theirs))))

    # ------------------------------------------------------------- 4. the margin
    rows = am.load("Songdo")
    by = {}
    for r in rows:
        k = (r["file"], min(int(r["a_id"]), int(r["b_id"])), max(int(r["a_id"]), int(r["b_id"])))
        if k not in by or r["timing"] < by[k]["timing"]:
            by[k] = r
    hit = [by[k] for k in theirs if k in by]
    say("\n4. THE MARGIN ON THEIR CONFLICTS (%d of %d replayed by the margin search)" % (len(hit), len(theirs)))
    cnt = collections.Counter("set aside: boxes touch" if r["touching"] else "set aside: track turns back" if r["reverses"]
                              else "set aside: short fragment" if r["fragment"] else "set aside: closer than measurable" if r["close_call"]
                              else "near miss" if r["near"] else "examined, margin above 0.5 s" for r in hit)
    for k, n in cnt.most_common():
        say("   %-34s %5d" % (k, n))
    res = [r for r in hit if r["resolvable"]]
    if res:
        near = sum(r["near"] for r in res)
        others = [min(r["timing"], 5) for k, r in by.items() if k not in theirs and r["resolvable"]
                  and r["a_cls"] in cf.MV and r["b_cls"] in cf.MV]
        say("   of the %d that pass the data-quality gates, %d (%.0f%%) are near misses" % (len(res), near, 100 * near / len(res)))
        if others:
            u = stats.mannwhitneyu([min(r["timing"], 5) for r in res], others).statistic
            say("   chance that one of their conflicts has a smaller margin than another motor-vehicle encounter "
                "(ties count half): %.2f" % (1 - u / (len(res) * len(others))))
    with open(os.path.join(ROOT, "results", "compare_songdo.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")


if __name__ == "__main__":
    main()
