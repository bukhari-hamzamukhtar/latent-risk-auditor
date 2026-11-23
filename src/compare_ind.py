"""
compare_ind.py  -  our audit of inD against the conflicts FLUID's authors labelled on inD.

    python -E -P src/compare_ind.py

FLUID's Conflict.zip (Figshare 29974954, CC BY 4.0) also lists conflicts its authors extracted
from inD with their own rule (motor vehicles, minimum TTC <= 2 s and DGT, or PET, <= 4 s): 165
pairs at the four Aachen junctions. That is a second set of labels, made by other people, on a
dataset from another country, so it is the check of whether the audit transfers. Writes
results/compare_ind.txt.

1. Pair by pair: our TTC at their frame against theirs (frames are 25 Hz there, 12.5 Hz here),
   our conflict type against theirs.
2. Detection with their rule over our scan: how many of their conflicts we find.
3. The margin: how many of their conflicts the audit calls a near miss (a change of at most
   0.5 s in timing or braking collides), how many it sets aside for data quality, and how the
   margin ranks their conflicts against every other encounter.
"""
import collections, csv, io, os, sys, zipfile

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_margins as am  # noqa: E402
import compare_fluid as cf  # noqa: E402
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
STEP = 2                     # convert_ind keeps every second inD frame
LINES = []


def say(s=""):
    print(s)
    LINES.append(s)


def load_labels():
    zp = os.path.join(ROOT, "data", "fluid", "Conflict.zip")
    out = []
    with zipfile.ZipFile(zp) as z:
        for loc in (1, 2, 3, 4):
            name = "Conflict/inD/loc%d.csv" % loc
            if name not in z.namelist():
                continue
            for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
                rec = r["Scene"].replace("_tracks", "")
                out.append({"site": "loc%d" % loc, "rec": rec, "file": "loc%d_%s" % (loc, rec),
                            "a": int(r["Car 1 ID"]), "b": int(r["Car 2 ID"]), "frame": int(r["Frame"]),
                            "ttc": float(r["TTC"]), "dgt": float(r["DGT/PET"]),
                            "type": r["conflict_type"].split("（")[0].strip()})
    return out


def main():
    labels = load_labels()
    have = {os.path.basename(p)[:-4] for p in os.listdir(os.path.join(ROOT, "data", "tracks", "ind"))} if \
        os.path.isdir(os.path.join(ROOT, "data", "tracks", "ind")) else set()
    have = {f[:-4] if f.endswith(".npz") else f for f in have}
    say("FLUID's labelled inD conflicts: %d, at %d recordings" % (len(labels), len({L['file'] for L in labels})))
    missing = sorted({L["file"] for L in labels if L["file"] not in have})
    if missing:
        say("   recordings not converted here (part of the download missing): %s" % ", ".join(missing))
    labels = [L for L in labels if L["file"] in have]
    say("   compared: %d labels" % len(labels))

    # ------------------------------------------------------------- 1. pair by pair
    ours = {}
    for f in sorted({L["file"] for L in labels}):
        p = os.path.join(ROOT, "results", "conflicts", f + ".csv")
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                ours[(f, min(int(r["a_id"]), int(r["b_id"])), max(int(r["a_id"]), int(r["b_id"])))] = r
    recs, their, at, types, nf = {}, [], [], collections.Counter(), collections.Counter()
    for L in labels:
        if L["file"] not in recs:
            recs[L["file"]] = tracks.load(os.path.join(ROOT, "data", "tracks", "ind", L["file"] + ".npz"))
        t = cf.ttc_at(recs[L["file"]], L["a"], L["b"], L["frame"] // STEP)
        if t is None:
            nf["road user not on screen at their frame"] += 1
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
    say("\n1. PAIR BY PAIR (%s)" % (dict(nf) or "every pair found"))
    say("   TTC at their frame, ours vs theirs, %d pairs: within 0.2 s %.1f%%, within 0.5 s %.1f%%, median gap %.3f s, Spearman %.3f"
        % (fin.sum(), 100 * np.mean(d <= 0.2), 100 * np.mean(d <= 0.5), np.median(d), stats.spearmanr(at[fin], their[fin])[0]))
    say("   no approach at their frame in our tracks (TTC infinite): %d" % (~fin).sum())
    names = ["rear end", "sideswipe", "angle", "head on"]
    say("   conflict type, rows theirs, columns ours:")
    say("     %-10s" % "" + "".join("%11s" % n for n in names))
    for a in names:
        say("     %-10s" % a + "".join("%11d" % types[(a, b)] for b in names))
    agree = sum(types[(a, a)] for a in names)
    say("     same type: %d of %d (%.1f%%)" % (agree, sum(types.values()), 100 * agree / max(1, sum(types.values()))))

    # ------------------------------------------------------------- 2. their rule over our scan
    theirs = {(L["file"], min(L["a"], L["b"]), max(L["a"], L["b"])) for L in labels}
    files = sorted(have)
    scan = {}
    for f in files:
        p = os.path.join(ROOT, "results", "conflicts", f + ".csv")
        if not os.path.exists(p):
            continue
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                scan[(f, min(int(r["a_id"]), int(r["b_id"])), max(int(r["a_id"]), int(r["b_id"])))] = r
    say("\n2. THEIR RULE OVER OUR SCAN (motor vehicles, minimum TTC <= 2 s, DGT <= 4 s)")
    for label, kw in [("their rule", {}), ("their rule, overlaps allowed", {"overlaps_ok": True}),
                      ("TTC only, overlaps allowed", {"dgt": np.inf, "overlaps_ok": True})]:
        mine = {k for k, r in scan.items() if cf_rule(r, **kw)}
        hit = len(mine & theirs)
        say("   %-30s ours %4d   theirs %4d   both %4d   recall %5.1f%%" % (label, len(mine), len(theirs), hit, 100 * hit / max(1, len(theirs))))

    # ------------------------------------------------------------- 3. the margin
    rows = am.load("inD")
    by = {}
    for r in rows:
        k = (r["file"], min(int(r["a_id"]), int(r["b_id"])), max(int(r["a_id"]), int(r["b_id"])))
        if k not in by or r["timing"] < by[k]["timing"]:
            by[k] = r
    hit = [by[k] for k in theirs if k in by]
    say("\n3. THE MARGIN ON THEIR CONFLICTS (%d of %d replayed by the margin search)" % (len(hit), len(theirs)))
    cnt = collections.Counter("set aside: boxes touch" if r["touching"] else "set aside: track turns back" if r["reverses"]
                              else "set aside: short fragment" if r["fragment"] else "set aside: closer than measurable" if r["close_call"]
                              else "near miss" if r["near"] else "examined, margin above 0.5 s" for r in hit)
    for k, n in cnt.most_common():
        say("   %-34s %4d" % (k, n))
    res = [r for r in hit if r["resolvable"]]
    if res:
        near = sum(r["near"] for r in res)
        say("   of the %d that pass the data-quality gates, %d (%.0f%%) are near misses" % (len(res), near, 100 * near / len(res)))
        say("   their median margin %.2f s; every other examined motor-vehicle encounter %.2f s"
            % (np.median([min(r["timing"], 5) for r in res]),
               np.median([min(r["timing"], 5) for k, r in by.items() if k not in theirs and r["resolvable"]
                          and r["a_cls"] in cf.MV and r["b_cls"] in cf.MV])))
        others = [min(r["timing"], 5) for k, r in by.items() if k not in theirs and r["resolvable"]
                  and r["a_cls"] in cf.MV and r["b_cls"] in cf.MV]
        # scipy's U counts the pairs where the FIRST sample is larger (ties half), so the chance that
        # one of their conflicts has the SMALLER margin is one minus U over the number of pairs
        u = stats.mannwhitneyu([min(r["timing"], 5) for r in res], others).statistic
        say("   other examined motor-vehicle encounters with any colliding change within the search range: %.0f%%"
            % (100 * np.mean(np.array(others) < 5)))
        say("   chance that one of their conflicts has a smaller margin than another motor-vehicle encounter "
            "(ties count half): %.2f" % (1 - u / (len(res) * len(others))))
    near_all = [r for r in by.values() if r["near"]]
    mv = [r for r in near_all if r["a_cls"] in cf.MV and r["b_cls"] in cf.MV]
    say("   our near misses at these recordings: %d, of them between two motor vehicles %d, of those labelled by FLUID %d"
        % (len(near_all), len(mv), sum(1 for k, r in by.items() if r["near"] and k in theirs)))

    with open(os.path.join(ROOT, "results", "compare_ind.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")


def cf_rule(r, ttc=2.0, dgt=4.0, overlaps_ok=False):
    return (r["a_cls"] in cf.MV and r["b_cls"] in cf.MV and cf.num(r["min_ttc"]) <= ttc and cf.num(r["dgt"]) <= dgt
            and (overlaps_ok or int(r["overlap_frames"]) == 0))


if __name__ == "__main__":
    main()
