"""
compare_fluid.py  -  our TTC / DGT baseline against FLUID's own 855 labelled conflicts.

    python -E -P src/compare_fluid.py

Needs results/conflicts/*.csv from scan_conflicts.py. Writes results/compare_fluid.txt.

1. Pair by pair: for each labelled conflict, our TTC at THEIR frame (recomputed here from
   our tracks), our minimum TTC over the whole pair, our DGT, and our conflict type.
2. Detection: with FLUID's own rule (motor vehicles only, minimum TTC <= 2 s, DGT <= 4 s),
   how many of their conflicts we find, and how many we find that they do not list.
3. Beyond FLUID: the same rule over every class, mopeds and pedestrians included.
"""

import collections
import csv
import glob
import os
import sys

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ssm      # noqa: E402
import tracks   # noqa: E402

ROOT = os.path.dirname(HERE)
MV = {"car", "bus", "truck", "three_wheeler"}       # FLUID's motor vehicles (tricycles included)
LINES = []


def say(s=""):
    print(s)
    LINES.append(s)


def load_labels():
    out = []
    for j in ("FI", "FIDRT", "TI"):
        p = glob.glob(os.path.join(ROOT, "data", "fluid", j, "conflict", "*.csv"))[0]
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                a, b = int(r["Car 1 ID"]), int(r["Car 2 ID"])
                out.append({"site": j, "rec": r["Scene"].replace("_Traj", ""), "a": a, "b": b,
                            "frame": int(r["Frame"]), "ttc": float(r["TTC"]), "dgt": float(r["DGT/PET"]),
                            "type": r["conflict_type"].strip()})
    return out


def load_ours():
    out = {}
    for p in glob.glob(os.path.join(ROOT, "results", "conflicts", "*.csv")):
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                a, b = int(r["a_id"]), int(r["b_id"])
                key = (r["site"], r["recording"], min(a, b), max(a, b))
                out[key] = r
    return out


def ttc_at(rec, ida, idb, frame):
    """Our TTC between two FLUID ids at one frame, from our tracks."""
    ids = rec.agents["agent_id"]
    a, b = np.nonzero(ids == ida)[0], np.nonzero(ids == idb)[0]
    if not len(a) or not len(b):
        return None
    a, b = a[0], b[0]
    ra, rb = rec.at(a, frame), rec.at(b, frame)
    if ra < 0 or rb < 0:
        return None
    R, A = rec.rows, rec.agents
    c = ssm.corners(np.array([R["x"][ra], R["x"][rb]]), np.array([R["y"][ra], R["y"][rb]]),
                    np.array([R["yaw"][ra], R["yaw"][rb]]), A["length"][[a, b]], A["width"][[a, b]])
    v = np.array([[R["vx"][ra], R["vy"][ra]], [R["vx"][rb], R["vy"][rb]]], float)
    return float(ssm.ttc2d(c[:1], c[1:], v[:1], v[1:])[0])


def num(s):
    return float(s) if s not in ("", None) else np.inf


def main():
    labels = load_labels()
    ours = load_ours()
    if not ours:
        sys.exit("run src/scan_conflicts.py first")
    say("FLUID labelled conflicts: %d" % len(labels))

    # ------------------------------------------------------------- 1. pair by pair
    recs = {}
    their_ttc, our_at, our_min, their_dgt, our_dgt, dframe = [], [], [], [], [], []
    types = collections.Counter()
    not_found = collections.Counter()
    for L in labels:
        key = (L["site"], L["rec"])
        if key not in recs:
            recs[key] = tracks.load(os.path.join(ROOT, "data", "tracks", "fluid", "%s_%s.npz" % key))
        t = ttc_at(recs[key], L["a"], L["b"], L["frame"])
        if t is None:
            not_found["road user missing from the published tracks"] += 1
            continue
        r = ours.get((L["site"], L["rec"], min(L["a"], L["b"]), max(L["a"], L["b"])))
        their_ttc.append(L["ttc"]); our_at.append(t)
        if r is None or r["min_ttc"] == "":
            not_found["our minimum TTC above 4 s"] += 1
            our_min.append(np.nan); our_dgt.append(np.nan); their_dgt.append(L["dgt"]); dframe.append(np.nan)
            continue
        our_min.append(num(r["min_ttc"])); our_dgt.append(num(r["dgt"])); their_dgt.append(L["dgt"])
        dframe.append(int(r["ttc_frame"]) - L["frame"] if r["ttc_frame"] != "" else np.nan)
        types[(L["type"], r["type"])] += 1
    their_ttc, our_at, our_min = np.array(their_ttc), np.array(our_at), np.array(our_min)
    their_dgt, our_dgt, dframe = np.array(their_dgt), np.array(our_dgt), np.array(dframe)

    say("\n1. PAIR BY PAIR (%d labels found in our tracks; %s)" % (len(their_ttc), dict(not_found)))
    fin = np.isfinite(our_at)
    d = np.abs(our_at[fin] - their_ttc[fin])
    say("   TTC at their frame, ours vs theirs, %d pairs:" % fin.sum())
    say("     within 0.05 s %5.1f%%   within 0.2 s %5.1f%%   within 0.5 s %5.1f%%   median gap %.3f s"
        % (100 * np.mean(d <= 0.05), 100 * np.mean(d <= 0.2), 100 * np.mean(d <= 0.5), np.median(d)))
    say("     Spearman %.3f   Pearson %.3f" % (stats.spearmanr(our_at[fin], their_ttc[fin])[0],
                                                 stats.pearsonr(our_at[fin], their_ttc[fin])[0]))
    say("   pairs where we see no approach at all at their frame (TTC inf): %d" % (~fin).sum())
    ok = np.isfinite(our_min) & np.isfinite(dframe)
    say("   our minimum over the whole pair is at most theirs in %d of %d (it should be: it is a minimum)"
        % (np.sum(our_min[ok] <= their_ttc[ok] + 0.05), ok.sum()))
    fd = np.abs(dframe[ok])
    say("   frame of the minimum, ours vs theirs: same frame %4.1f%%, within 1 s %4.1f%%, median %d frames apart"
        % (100 * np.mean(fd == 0), 100 * np.mean(fd <= 10), np.median(fd)))
    both = ok & np.isfinite(our_dgt)
    dd = np.abs(our_dgt[both] - their_dgt[both])
    say("   DGT, ours vs theirs, %d pairs: within 0.2 s %4.1f%%, within 0.5 s %4.1f%%, median gap %.2f s, Spearman %.3f"
        % (both.sum(), 100 * np.mean(dd <= 0.2), 100 * np.mean(dd <= 0.5), np.median(dd),
           stats.spearmanr(our_dgt[both], their_dgt[both])[0]))
    names = ["rear end", "sideswipe", "angle", "head on"]
    say("   conflict type, rows theirs, columns ours:")
    say("     %-10s" % "" + "".join("%11s" % n for n in names))
    for a in names:
        say("     %-10s" % a + "".join("%11d" % types[(a, b)] for b in names))
    agree = sum(types[(a, a)] for a in names)
    say("     same type: %d of %d (%.1f%%)" % (agree, sum(types.values()), 100 * agree / max(1, sum(types.values()))))

    # ------------------------------------------------------------- 2. detection with their rule
    theirs = {(L["site"], L["rec"], min(L["a"], L["b"]), max(L["a"], L["b"])) for L in labels}
    def rule(r, classes=MV, ttc=2.0, dgt=4.0, overlaps_ok=False):
        return (r["a_cls"] in classes and r["b_cls"] in classes and num(r["min_ttc"]) <= ttc
                and num(r["dgt"]) <= dgt and (overlaps_ok or int(r["overlap_frames"]) == 0))
    say("\n2. DETECTION WITH FLUID'S RULE (motor vehicles, minimum TTC <= 2 s, DGT <= 4 s, rectangles never overlapping)")
    for label, kw in [("their rule", {}), ("their rule, overlaps allowed", {"overlaps_ok": True}),
                      ("TTC only, no DGT check", {"dgt": np.inf}),
                      ("TTC only, overlaps allowed", {"dgt": np.inf, "overlaps_ok": True}),
                      ("their rule, TTC <= 1.5 s", {"ttc": 1.5})]:
        mine = {k for k, r in ours.items() if rule(r, **kw)}
        hit = len(mine & theirs)
        say("   %-28s ours %4d   theirs %4d   both %4d   recall %5.1f%%   of ours also theirs %5.1f%%"
            % (label, len(mine), len(theirs), hit, 100 * hit / len(theirs), 100 * hit / max(1, len(mine))))
    ov = sum(1 for k, r in ours.items() if k in theirs and int(r["overlap_frames"]) > 0)
    say("   their conflicts whose rectangles overlap at some frame in our tracks: %d" % ov)

    # ------------------------------------------------------------- 3. every class
    allc = set(tracks.CLASSES)
    mine = [r for r in ours.values() if rule(r, classes=allc)]
    say("\n3. THE SAME RULE OVER EVERY CLASS: %d conflicts (FLUID lists %d)" % (len(mine), len(theirs)))
    pairs = collections.Counter(tuple(sorted((r["a_cls"], r["b_cls"]))) for r in mine)
    for (a, b), n in pairs.most_common(12):
        say("   %-14s %-14s %5d" % (a, b, n))
    two = sum(n for (a, b), n in pairs.items() if "motorcycle" in (a, b))
    ped = sum(n for (a, b), n in pairs.items() if "pedestrian" in (a, b))
    say("   involving a motorcycle or moped: %d (%.0f%%)   involving a pedestrian: %d (%.0f%%)"
        % (two, 100 * two / len(mine), ped, 100 * ped / len(mine)))

    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "compare_fluid.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")


if __name__ == "__main__":
    main()
