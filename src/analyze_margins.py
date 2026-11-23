"""
analyze_margins.py  -  what the risk margin finds, set against TTC and PET.

    python -E -P src/analyze_margins.py
    python -E -P src/analyze_margins.py --dataset FLUID

Reads results/margins/*.csv (run_margins.py, plus add_rec_gap.py for the first FLUID run)
and FLUID's labels, and writes results/margins_summary.txt and
results/latent_risk_report_<dataset>_<site>.csv.

Five groups, kept apart because they mean different things:
    touching           the rectangles overlap somewhere in the recording. No change is
                       needed; on drone data that is mostly two boxes on one road user or
                       boxes a little too big. Set aside.
    track reverses     one road user's recorded direction of travel flips during the replay
                       (run_margins.track_reverses): the tracked point jumped, so its motion
                       there is not real. Set aside.
    fragment           one road user's piece of track lasts under 2 s (run_margins.short_track),
                       so its motion rests on a handful of points. Set aside.
    too close to call  the rectangles came within resolve_line() metres in the recording. The
                       margin is then near zero by construction, and smaller than what the
                       boxes can resolve. Reported on their own, as the closest calls.
    resolvable         everything else: here a margin measures something real.

A resolvable pair is a NEAR MISS when one small change in timing would have made it a
collision: arriving at most NEAR["shift_s"] earlier or later, or braking at most
NEAR["brake_s"] later. Section 3 shows how the counts move with that line, so no conclusion
rests on one choice of line.

The speed margin is computed and shown for every pair but does not make a near miss on its
own. A speed change is held from T_REF before the riskiest moment to the end of the replay,
so its effect grows with time: on the speed-only "near misses" of the first analysis, contact
came a median 1.9 s (FLUID) to 2.4 s (Athens) after the riskiest moment, by which time the
change had moved the road user a median 3.0 to 3.5 m further along its path. On FLUID that is
the same effect as a timing change of about 1 s (median 1.01 s, quartiles 0.70 and 1.45),
twice the line used for timing, on slow road users (median 11 km/h, half of them rear ends).
The timing change has no such drift: it moves the road user by the same amount of time all
along. Encounters found only by a speed change of at most SPEED_LINE km/h are still counted,
separately.
"""

import argparse
import collections
import csv
import glob
import json
import os
import sys

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LINES = []
RESOLVE = 0.2            # metres; what a box can resolve (drone boxes: perhaps 10 to 20 cm)
# A pole camera resolves far less: on DhaTraX the smoother's residual has a 95th percentile of
# 0.37 m (median over its 35 hours, 0.29 to 0.69), and the sizes are nominal on top of that.
RESOLVE_BY = {"DhaTraX": 0.5, "OWN": 0.5}   # OWN: our own pole-camera footage


NEAR = {"shift_s": 0.5, "brake_s": 0.5}
SPEED_LINE = 5.0         # km/h; encounters found only by a speed change this small are counted apart
TTC_LINE = 2.0           # seconds; FLUID's own conflict labels use TTC <= 2 s
PET_LINES = (1.0, 2.0)   # seconds; PET <= 1 s is the usual line for a serious conflict, 2 s a lenient one
PET_LINE = PET_LINES[0]


def on_foot(a_cls, b_cls):
    """True for a pair of two pedestrians: left out of every near-miss count."""
    return a_cls == "pedestrian" and b_cls == "pedestrian"


def resolve_line(dataset):
    """Recorded gap below which a pair is too close to call, for this dataset's sensor."""
    return RESOLVE_BY.get(dataset, RESOLVE)


def seen_by(r, pet_line=PET_LINE):
    """Which baseline flags this pair: 'TTC', 'PET' (PET only), 'neither', or 'unknown'."""
    if r["min_ttc"] <= TTC_LINE:
        return "TTC"
    if not r["pet_known"]:
        return "unknown"
    return "PET" if r["pet"] <= pet_line else "neither"


def say(s=""):
    print(s)
    LINES.append(s)


def num(v):
    return float(v) if v not in ("", None) else np.inf


def pct(n, d):
    return 100.0 * n / d if d else 0.0


def load(dataset, files=None, folder=None):
    """Every margin row (of one dataset, or of the named recording files only). folder: another
    margins folder (scenario.py keeps its simulated worlds' rows apart from the real audit)."""
    rows = []
    paths = sorted(glob.glob(os.path.join(folder or os.path.join(ROOT, "results", "margins"), "*.csv")))
    if files:
        paths = [p for p in paths if os.path.basename(p)[:-4] in set(files)]
    for p in paths:
        with open(p, newline="", encoding="utf-8") as fh:
            got = list(csv.DictReader(fh))
        # the file name, not the recording name, finds the tracks: FLUID's FI and FIDRT both
        # have a recording called 20250120_video, and DhaTraX names its hours without the site
        for r in got:
            r["file"] = os.path.basename(p)[:-4]
        rows += got
    if dataset:
        rows = [r for r in rows if r["dataset"] == dataset]
    for r in rows:
        # PET: the scan computed it for every pair whose TTC fell to 4 s, and there an empty
        # value means infinite (the footprints never shared ground). Pairs kept only for their
        # gap got no PET from the scan; fill_pet.py adds it for the near misses among them.
        filled = r.get("pet_filled", "")
        r["pet_known"] = r["min_ttc"] != "" or filled != ""
        if r["min_ttc"] == "" and filled != "":
            r["pet"] = filled
        for k in ("min_ttc", "min_gap", "pet", "shift_s", "speed_kmh", "brake_s", "rec_min_gap"):
            r[k] = num(r.get(k, ""))
        # two people on foot do not crash into each other: walking close together is normal, so
        # such pairs are set aside before anything else and never count as near misses
        r["on_foot"] = on_foot(r.get("a_cls"), r.get("b_cls"))
        r["touching"] = not r["on_foot"] and r["touching_in_recording"] == "1"
        r["reverses"] = not (r["on_foot"] or r["touching"]) and r.get("track_reverses", "") == "1"
        r["fragment"] = not (r["on_foot"] or r["touching"] or r["reverses"]) and r.get("short_track", "") == "1"
        r["close_call"] = not (r["on_foot"] or r["touching"] or r["reverses"] or r["fragment"]) \
            and r["rec_min_gap"] < resolve_line(r["dataset"])
        r["resolvable"] = not (r["on_foot"] or r["touching"] or r["reverses"] or r["fragment"] or r["close_call"])
        r["near"] = r["resolvable"] and any(r[k] <= v for k, v in NEAR.items())
        r["speed_only"] = r["resolvable"] and not r["near"] and r["speed_kmh"] <= SPEED_LINE
        r["timing"] = min(r["shift_s"], r["brake_s"])
    return rows


def left_out(files):
    """Pairs a capped run left out because their boxes overlap in the scan (run_margins.py)."""
    n = 0
    for f in files:
        p = os.path.join(ROOT, "results", "margins", f + ".meta.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                n += json.load(fh).get("left_out_overlapping", 0)
    return n


def labels():
    out = set()
    for j in ("FI", "FIDRT", "TI"):
        for p in glob.glob(os.path.join(ROOT, "data", "fluid", j, "conflict", "*.csv")):
            with open(p, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    a, b = int(r["Car 1 ID"]), int(r["Car 2 ID"])
                    out.add((j, r["Scene"].replace("_Traj", ""), min(a, b), max(a, b)))
    return out


def key(r):
    a, b = int(r["a_id"]), int(r["b_id"])
    return (r["site"], r["recording"], min(a, b), max(a, b))


def classes(r):
    return tuple(sorted((r["a_cls"], r["b_cls"])))


def fmt(v):
    return "%.2f" % v if np.isfinite(v) else "-"


def report(rows, lab, tag):
    res = [r for r in rows if r["resolvable"]]
    near = [r for r in res if r["near"]]
    say("=" * 100)
    say("%s: %d candidate pairs from %d recordings" % (tag, len(rows), len({r["file"] for r in rows})))
    say("=" * 100)

    say("\n1. THE GROUPS")
    left = left_out({r["file"] for r in rows})
    if left:
        say("   left out before the search: boxes overlap in the scan    %6d  (a capped run keeps its budget" % left)
        say("   for pairs that can be measured; these would only have been set aside as touching)")
    nw = sum(r["on_foot"] for r in rows)
    nt = sum(r["touching"] for r in rows)
    nr = sum(r["reverses"] for r in rows)
    nf = sum(r["fragment"] for r in rows)
    nc = sum(r["close_call"] for r in rows)
    say("   two people on foot (set aside)             %6d  %5.1f%%" % (nw, pct(nw, len(rows))))
    say("   touching in the recording (set aside)      %6d  %5.1f%%" % (nt, pct(nt, len(rows))))
    say("   a track reverses in the replay (set aside) %6d  %5.1f%%" % (nr, pct(nr, len(rows))))
    say("   a track lasts under 2 s (set aside)        %6d  %5.1f%%" % (nf, pct(nf, len(rows))))
    say("   too close to call (within %.1f m)           %6d  %5.1f%%" % (resolve_line(tag), nc, pct(nc, len(rows))))
    say("   resolvable                                 %6d  %5.1f%%" % (len(res), pct(len(res), len(rows))))

    say("\n2. HOW SMALL THE MARGINS GET, resolvable pairs with a margin in the search range")
    for k, unit in (("shift_s", "s"), ("brake_s", "s"), ("speed_kmh", "km/h")):
        v = np.array([r[k] for r in res if np.isfinite(r[k])])
        if len(v):
            say("   %-10s %6d pairs  p10 %6.2f  median %6.2f %s" % (k, len(v), np.percentile(v, 10), np.median(v), unit))
    say("   NEAR MISSES (arriving <= %.1f s earlier or later, or braking <= %.1f s later): %d of %d resolvable pairs"
        % (NEAR["shift_s"], NEAR["brake_s"], len(near), len(res)))
    so = [r for r in res if r["speed_only"]]
    say("   found only by a speed change <= %.0f km/h, counted apart (see the note at the top of the script): %d" % (SPEED_LINE, len(so)))

    say("\n3. NEAR MISSES TTC CANNOT SEE: resolvable, TTC never at or below %.0f s, yet a small change makes contact" % TTC_LINE)
    say("   %-34s %10s %12s %16s" % ("line used", "near misses", "TTC-blind", "TTC never <= 4 s"))
    for sh, br in ((0.25, 0.25), (0.5, 0.5), (1.0, 1.0)):
        nm = [r for r in res if r["shift_s"] <= sh or r["brake_s"] <= br]
        bl = [r for r in nm if not r["min_ttc"] <= TTC_LINE]
        nv = [r for r in bl if not np.isfinite(r["min_ttc"])]
        say("   arriving %.2f s, braking %.2f s later      %10d %7d %3.0f%% %10d" % (sh, br, len(nm), len(bl), pct(len(bl), len(nm)), len(nv)))
    blind = [r for r in near if not r["min_ttc"] <= TTC_LINE]
    by = collections.Counter(k for r in blind for k, v in NEAR.items() if r[k] <= v)
    say("   at the main line, the TTC-blind ones are found by: " + ", ".join("%s %d" % kv for kv in by.most_common()))
    br_ = [r for r in blind if r["brake_s"] <= NEAR["brake_s"]]
    say("   'braked in time': braking 0.5 s later would have caused contact, TTC never <= %.0f s: %d" % (TTC_LINE, len(br_)))
    if blind:
        kinds = collections.Counter(r["type"] for r in blind)
        say("   kinds of the TTC-blind near misses: " + ", ".join("%s %d" % kv for kv in kinds.most_common()))

    say("\n3b. NEAR MISSES NEITHER BASELINE SEES: TTC never at or below %.0f s, and PET above the line" % TTC_LINE)
    known = [r for r in near if r["pet_known"]]
    say("   PET known for %d of %d near misses (fill_pet.py computes it where the scan did not)" % (len(known), len(near)))
    for line in PET_LINES:
        sb = collections.Counter(seen_by(r, line) for r in known)
        say("   PET line %.0f s: TTC flags %6d (%3.0f%%), only PET %6d (%3.0f%%), neither %6d (%3.0f%%)"
            % (line, sb["TTC"], pct(sb["TTC"], len(known)), sb["PET"], pct(sb["PET"], len(known)),
               sb["neither"], pct(sb["neither"], len(known))))
    nb = [r for r in known if seen_by(r) == "neither"]
    if nb:
        kinds = collections.Counter(r["type"] for r in nb)
        fam = collections.Counter(k for r in nb for k, v in NEAR.items() if r[k] <= v)
        say("   the %d seen by neither (PET line %.0f s): " % (len(nb), PET_LINE) + ", ".join("%s %d" % kv for kv in kinds.most_common())
            + "; found by " + ", ".join("%s %d" % kv for kv in fam.most_common()))

    say("\n4. AGREEMENT WITH THE BASELINES (resolvable pairs)")
    both = [r for r in res if np.isfinite(r["min_ttc"]) and np.isfinite(r["timing"])]
    if len(both) > 20:
        say("   minimum TTC vs timing margin: Spearman %.3f over %d pairs"
            % (stats.spearmanr([r["min_ttc"] for r in both], [r["timing"] for r in both])[0], len(both)))
    cr = [r for r in res if r["type"] in ("angle", "head on") and np.isfinite(r["pet"]) and r["pet"] > 0 and np.isfinite(r["shift_s"])]
    if len(cr) > 20:
        pet = np.array([r["pet"] for r in cr]); shf = np.array([r["shift_s"] for r in cr])
        say("   crossing pairs (angle, head on): timing margin vs PET, Spearman %.3f over %d pairs, median margin/PET %.2f"
            % (stats.spearmanr(pet, shf)[0], len(cr), np.median(shf / pet)))
        say("     (on the hand-solved crossing in test_margin.py the two are equal: 0.40 s and 0.40 s)")
    flag = [r for r in res if r["min_ttc"] <= 2.0]
    say("   pairs TTC flags (<= 2 s): %d, near misses by the margin: %d (%.0f%%)" % (len(flag), sum(r["near"] for r in flag), pct(sum(r["near"] for r in flag), len(flag))))
    if lab:
        lr = [r for r in rows if key(r) in lab]
        say("   FLUID's own labelled conflicts: %d here; touching %d, too close to call %d, resolvable %d of which near misses %d"
            % (len(lr), sum(r["touching"] for r in lr), sum(r["close_call"] for r in lr), sum(r["resolvable"] for r in lr), sum(r["near"] for r in lr)))

    say("\n5. WHO IS INVOLVED (near misses)")
    pc = collections.Counter(classes(r) for r in near)
    pb = collections.Counter(classes(r) for r in blind)
    for (a, b), n in pc.most_common(10):
        say("   %-14s %-14s %6d   TTC-blind %6d" % (a, b, n, pb[(a, b)]))
    two = sum(n for (a, b), n in pc.items() if "motorcycle" in (a, b))
    say("   involving a motorcycle or moped: %d of %d (%.0f%%)" % (two, len(near), pct(two, len(near))))

    say("\n6. RANKED REPORT PER SITE (smallest timing or braking margin first, then speed)")
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    cols = ["rank", "file", "recording", "time_s", "a_id", "a_cls", "b_id", "b_cls", "timing_s", "shift_s", "shift_who",
            "brake_s", "brake_who", "speed_kmh", "speed_who", "closest_recorded_gap_m", "min_ttc", "pet", "type",
            "ttc_would_flag", "flagged_by", "fluid_label"]
    for site in sorted({r["site"] for r in res}):
        rs = sorted((r for r in near if r["site"] == site), key=lambda r: (r["timing"], r["speed_kmh"]))
        path = os.path.join(ROOT, "results", "latent_risk_report_%s_%s.csv" % (rows[0]["dataset"], site))
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            for i, r in enumerate(rs, 1):
                w.writerow([i, r["file"], r["recording"], r["t_star"], r["a_id"], r["a_cls"], r["b_id"], r["b_cls"], fmt(r["timing"]),
                            fmt(r["shift_s"]), r["shift_who"], fmt(r["brake_s"]), r["brake_who"], fmt(r["speed_kmh"]),
                            r["speed_who"], fmt(r["rec_min_gap"]), fmt(r["min_ttc"]), fmt(r["pet"]), r["type"],
                            "yes" if r["min_ttc"] <= 2.0 else "no", seen_by(r), "yes" if key(r) in lab else "no"])
        say("   %s: %d near misses -> %s" % (site, len(rs), os.path.relpath(path, ROOT)))
        for r in rs[:4]:
            say("     %-22s t=%7.1f s %-10s #%-5s vs %-10s #%-5s timing %5s s  speed %5s km/h  gap %s m  TTC %5s %s"
                % (r["recording"], float(r["t_star"]), r["a_cls"], r["a_id"], r["b_cls"], r["b_id"], fmt(r["timing"]),
                   fmt(r["speed_kmh"]), fmt(r["rec_min_gap"]), fmt(r["min_ttc"]), "" if r["min_ttc"] <= 2.0 else "<- TTC would not flag it"))
    say()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=None)
    args = ap.parse_args()
    rows = load(args.dataset)
    if not rows:
        sys.exit("run src/run_margins.py first")
    if any(not np.isfinite(r["rec_min_gap"]) and r.get("rec_min_gap", "") == "" for r in rows[:1]):
        pass
    lab = labels()
    for ds in sorted({r["dataset"] for r in rows}):
        report([r for r in rows if r["dataset"] == ds], lab if ds == "FLUID" else set(), ds)
    with open(os.path.join(ROOT, "results", "margins_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")


if __name__ == "__main__":
    main()
