"""
crash_flags.py  -  "possible crash": overlapping boxes that look like a real collision, for a person to check.

The audit sets aside every pair whose boxes overlap somewhere in the recording ("touching"): on
camera footage most of them are tracking errors (two boxes merging in a queue, a box swelling
as a vehicle turns). A real crash looks different, so a pair is flagged as a POSSIBLE crash only
when all four hold:
  1. they came together: at least 0.3 m apart in the 2 s before their boxes first overlap
  2. they came together fast: closing speed at least 7 km/h (2 m/s) just before the overlap
  3. somebody stopped abruptly: one of them loses at least 3 m/s within 0.6 s of the overlap
     (5 m/s^2 or more: harder than anyone brakes for a queue; a first version allowed 1.5 s and
     flagged 368 pairs in Athens, nearly all vehicles rolling up to a queue at a signal)
  4. both then stay stopped: below 1 m/s for at least 2 s within the 6 s after the overlap
  5. the impact shows: either the other one is jolted (its speed jumps by 1 m/s or more within
     0.6 s, it was pushed), or both stop abruptly (two moving vehicles meeting). Without this rule
     130 pairs were flagged in Athens, nearly all a car stopping hard beside a parked one, whose
     nominal box overlaps it; a parked car that is really hit moves.
and the approach must be physically possible: no speed rising faster than 4.5 m/s^2 in the 2 s
before (a box that jumps from standing to 30 km/h in under a second is a tracking error; the
first pictures drawn for review were exactly that).
Nothing here is confirmed: the public datasets have no labelled crashes to test it against, so
every flag is a case for a person to look at, never a count of crashes.

    python -E -P src/crash_flags.py            # every dataset -> results/possible_crashes.csv
    python -E -P src/crash_flags.py --dataset inD
"""
import argparse, collections, csv, glob, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_margins, ssm, tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
APART_M, CLOSING_MS, DROP_MS, STOP_MS, STOP_S = 0.3, 2.0, 3.0, 1.0, 2.0


def check_pair(rec, a_id, b_id, frame):
    ka, kb = run_margins.segment(rec, a_id, frame), run_margins.segment(rec, b_id, frame)
    if ka is None or kb is None:
        return None
    fps = 1.0 / rec.dt
    f0 = max(int(rec.agents["f0"][ka]), int(rec.agents["f0"][kb]), frame - int(6 * fps))
    f1 = min(int(rec.agents["f1"][ka]), int(rec.agents["f1"][kb]), frame + int(8 * fps))
    if f1 - f0 < int(2 * fps):
        return None
    ra = slice(rec.at(ka, f0), rec.at(ka, f1) + 1); rb = slice(rec.at(kb, f0), rec.at(kb, f1) + 1)
    R = rec.rows
    La, Wa = float(rec.agents["length"][ka]), float(rec.agents["width"][ka])
    Lb, Wb = float(rec.agents["length"][kb]), float(rec.agents["width"][kb])
    if not all(np.isfinite([La, Wa, Lb, Wb])):
        return None
    g = ssm.gap(ssm.corners(R["x"][ra], R["y"][ra], R["yaw"][ra], La, Wa), ssm.corners(R["x"][rb], R["y"][rb], R["yaw"][rb], Lb, Wb))
    hit = np.nonzero(g <= 0.0)[0]
    if not len(hit):
        return None
    c = int(hit[0])
    before = g[max(0, c - int(2 * fps)):c]
    if not len(before) or before.max() < APART_M:
        return None                                        # 1. born overlapping: a queue or a tracking artefact
    va, vb = np.column_stack([R["vx"][ra], R["vy"][ra]]), np.column_stack([R["vx"][rb], R["vy"][rb]])
    k = max(0, c - 3)
    closing = float(np.hypot(*(va[k] - vb[k])))
    if closing < CLOSING_MS:
        return None                                        # 2. drifted together slowly
    sa, sb = np.hypot(va[:, 0], va[:, 1]), np.hypot(vb[:, 0], vb[:, 1])
    pre = slice(max(0, c - int(2 * fps)), c + 1)
    if len(sa[pre]) > 2 and max(np.diff(sa[pre]).max(), np.diff(sb[pre]).max()) * fps > 4.5:
        return None                                        # 0. a speed no vehicle reaches that fast: a tracking jump
    w = slice(c, min(len(sa), c + int(0.6 * fps) + 1))
    da, db = float(sa[max(0, c - 2)] - sa[w].min()), float(sb[max(0, c - 2)] - sb[w].min())
    drop = max(da, db)
    if drop < DROP_MS:
        return None                                        # 3. nobody stopped hard
    jolt = max(float(sa[w].max() - sa[max(0, c - 2)]), float(sb[w].max() - sb[max(0, c - 2)]))
    if jolt < 1.0 and min(da, db) < DROP_MS:
        return None                                        # 5. no sign of an impact
    after = (sa[c:c + int(6 * fps)] < STOP_MS) & (sb[c:c + int(6 * fps)] < STOP_MS)
    run, best = 0, 0
    for x in after:
        run = run + 1 if x else 0
        best = max(best, run)
    if best < STOP_S * fps:
        return None                                        # 4. they drove on
    return {"time_s": round((f0 + c) * rec.dt, 2), "closing_kmh": round(3.6 * closing, 1), "speed_drop_kmh": round(3.6 * drop, 1),
            "stopped_s": round(best / fps, 1), "gap_before_m": round(float(before.max()), 2), "jolt_kmh": round(3.6 * jolt, 1)}


def flag_file(file):
    """Possible crashes of one audited recording (its conflict scan must exist)."""
    cf = os.path.join(ROOT, "results", "conflicts", file + ".csv")
    tp = [p for p in glob.glob(os.path.join(ROOT, "data", "tracks", "*", file + ".npz")) if os.sep + "scenario" + os.sep not in p]
    if not os.path.exists(cf) or not tp:
        return []
    rows = [r for r in csv.DictReader(open(cf, encoding="utf-8")) if r.get("overlap_frames") not in ("0", "", None)
            and not (r["a_cls"] == "pedestrian" and r["b_cls"] == "pedestrian")]
    rec, out = tracks.load(tp[0]), []
    for r in rows:
        got = check_pair(rec, int(r["a_id"]), int(r["b_id"]), int(r["gap_frame"] or r["frame"]))
        if got:
            out.append(dict(dataset=r["dataset"], site=r["site"], file=file, a_id=r["a_id"], b_id=r["b_id"],
                            a_cls=r["a_cls"], b_cls=r["b_cls"], **got))
    return out


def draw(rec, case, path):
    """A picture for the reviewer: both footprints every 0.5 s from 4 s before to 3 s after, and speeds."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    fps = 1.0 / rec.dt
    f = int(round(float(case["time_s"]) * fps))
    fig, (ax, sp) = plt.subplots(1, 2, figsize=(10, 4.2), dpi=110, gridspec_kw={"width_ratios": [1.3, 1]})
    for aid, col in ((int(case["a_id"]), "#1f5fbf"), (int(case["b_id"]), "#c0392b")):
        k = run_margins.segment(rec, aid, f)
        L, W = float(rec.agents["length"][k]), float(rec.agents["width"][k])
        cls = str(rec.agents["cls"][k])
        ts, vs = [], []
        for d in np.arange(-4.0, 3.01, 0.5):
            i = rec.at(k, f + int(round(d * fps)))
            if i < 0:
                continue
            c = ssm.corners(rec.rows["x"][i], rec.rows["y"][i], rec.rows["yaw"][i], L, W)
            ax.add_patch(Polygon(c, closed=True, fill=d == 0, alpha=0.9 if d == 0 else 0.25, ec=col, fc=col, lw=1))
        for d in np.arange(-4.0, 3.01, 1.0 / fps):
            i = rec.at(k, f + int(round(d * fps)))
            if i >= 0:
                ts.append(d); vs.append(3.6 * float(np.hypot(rec.rows["vx"][i], rec.rows["vy"][i])))
        sp.plot(ts, vs, color=col, label="%s #%d" % (cls, aid))
    ax.autoscale_view(); ax.set_aspect("equal"); ax.set_title("footprints every 0.5 s (filled: first overlap)", fontsize=9)
    sp.axvline(0, color="#888", lw=0.8); sp.set_xlabel("seconds from the first overlap"); sp.set_ylabel("speed, km/h"); sp.legend(fontsize=8)
    fig.suptitle("Possible crash for review: %s %s, %s s, closing %s km/h, speed drop %s km/h, both stopped %s s"
                 % (case["dataset"], case["file"], case["time_s"], case["closing_kmh"], case["speed_drop_kmh"], case["stopped_s"]), fontsize=9)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset")
    ap.add_argument("--draw", type=int, default=0, help="also draw the first n flagged cases of each dataset for review")
    a = ap.parse_args()
    out, seen = [], collections.Counter()
    t0 = time.time()
    for cf in sorted(glob.glob(os.path.join(ROOT, "results", "conflicts", "*.csv"))):
        rows = [r for r in csv.DictReader(open(cf, encoding="utf-8")) if r.get("overlap_frames") not in ("0", "", None)
                and not (r["a_cls"] == "pedestrian" and r["b_cls"] == "pedestrian")]
        if a.dataset:
            rows = [r for r in rows if r["dataset"] == a.dataset]
        if not rows:
            continue
        file = os.path.basename(cf)[:-4]
        tp = [p for p in glob.glob(os.path.join(ROOT, "data", "tracks", "*", file + ".npz")) if os.sep + "scenario" + os.sep not in p]
        if not tp:
            continue
        rec = tracks.load(tp[0])
        for r in rows:
            seen[r["dataset"]] += 1
            got = check_pair(rec, int(r["a_id"]), int(r["b_id"]), int(r["gap_frame"] or r["frame"]))
            if got:
                out.append(dict(dataset=r["dataset"], site=r["site"], file=file, a_id=r["a_id"], b_id=r["b_id"],
                                a_cls=r["a_cls"], b_cls=r["b_cls"], **got))
    path = os.path.join(ROOT, "results", "possible_crashes.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=["dataset", "site", "file", "a_id", "b_id", "a_cls", "b_cls", "time_s", "closing_kmh",
                                            "speed_drop_kmh", "stopped_s", "gap_before_m", "jolt_kmh"])
        wr.writeheader(); wr.writerows(out)
    flagged = collections.Counter(r["dataset"] for r in out)
    if a.draw:
        fold = os.path.join(ROOT, "results", "possible_crashes")
        os.makedirs(fold, exist_ok=True)
        done = collections.Counter()
        for c in out:
            if done[c["dataset"]] >= a.draw:
                continue
            done[c["dataset"]] += 1
            tp = [p for p in glob.glob(os.path.join(ROOT, "data", "tracks", "*", c["file"] + ".npz")) if os.sep + "scenario" + os.sep not in p]
            draw(tracks.load(tp[0]), c, os.path.join(fold, "%s_%s_%s_%s.png" % (c["dataset"], c["file"], c["a_id"], c["b_id"])))
    for ds in sorted(seen):
        print("%-8s overlapping pairs %7d -> possible crashes %4d" % (ds, seen[ds], flagged[ds]))
    print("%d flagged of %d overlapping pairs in %.0f s -> %s" % (len(out), sum(seen.values()), time.time() - t0, path))


if __name__ == "__main__":
    main()
