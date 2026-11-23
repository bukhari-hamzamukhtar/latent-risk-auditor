"""
run_margins.py  -  the risk margin for every candidate pair the scan found.

    python -E -P src/run_margins.py                       # every recording with a scan
    python -E -P src/run_margins.py TI_20250529_video-3
    python -E -P src/run_margins.py INT_20260419080000 --max-pairs 4000   # dense CCTV: the most critical pairs

Reads results/conflicts/<recording>.csv (scan_conflicts.py) and the tracks, and writes

    results/margins/<recording>.csv     one row per pair: the smallest margin of each family
    results/margins/<recording>.jsonl   the evidence behind every number (see EVIDENCE)

Pairs whose rectangles already overlap somewhere in the recording are kept but marked
`touching_in_recording`: no change is needed to make them touch, and on drone data that
usually means two boxes on one road user or boxes drawn a little too big, not a crash.

EVIDENCE per pair: which frames were replayed, the riskiest moment and why it was chosen
(minimum TTC, or closest gap when TTC never fell to 4 s), and for every family and road
user the margin, when contact happens, the speed at the start of a speed change, the
moment braking starts, and the assumption the number rests on.
"""

import csv
import glob
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import margin   # noqa: E402
import tracks   # noqa: E402

ROOT = os.path.dirname(HERE)
CONF = os.path.join(ROOT, "results", "conflicts")
OUT = os.path.join(ROOT, "results", "margins")
PAD = 1.5          # seconds of extra track either side of the replay, for the smoother

FIELDS = ["dataset", "site", "recording", "a_id", "b_id", "a_cls", "b_cls", "t_star", "why_t_star",
          "min_ttc", "min_gap", "pet", "type", "touching_in_recording", "rec_min_gap", "track_reverses", "short_track",
          "shift_s", "shift_who", "speed_kmh", "speed_pct", "speed_who", "brake_s", "brake_who",
          "replayed_frames"]


def num(v):
    return float(v) if v not in ("", None) else np.inf


def segment(rec, aid, frame):
    """The agent row for source id `aid` that is on screen at `frame`.

    A source id can own several rows: DhaTraX tracks are cut where detections stop for too
    long, and every piece keeps the source id so a result can still be traced back. Taking
    the first row with the id replayed the wrong piece, minutes away from the encounter,
    and an empty replay window crashed the first Dhaka run. The pieces of one id never
    overlap in time, so at most one of them holds the frame.
    """
    rows = np.nonzero(rec.agents["agent_id"] == aid)[0]
    if len(rows) == 1:
        return int(rows[0])
    f0, f1 = rec.agents["f0"][rows], rec.agents["f1"][rows]
    hold = rows[(f0 <= frame) & (frame <= f1)]
    if len(hold):
        return int(hold[0])
    return int(rows[np.argmin(np.minimum(np.abs(f0 - frame), np.abs(f1 - frame)))])


REVERSE_DEG = 120.0   # direction of travel turned this far within REVERSE_LAG seconds
REVERSE_LAG = 1.0
REVERSE_V = 0.7       # m/s; both before and after, so a stop-and-creep is not counted


def track_reverses(rec, aid, frame, lo, hi):
    """Does this road user's recorded direction of travel flip during [lo, hi] seconds?

    Traffic in a junction does not reverse at walking speed within a second. When a track
    does, the tracked point jumped: on Dhaka's CCTV a stopping bus's point ran 1.6 m back and
    1 m sideways at 2 m/s while its box changed, its heading followed, and the turned 9 m box
    "nearly hit" a motorcycle in the next lane. Such pairs are set aside, not ranked.
    """
    tr = rec.track(segment(rec, aid, frame))
    t = tr["frame"] * rec.dt
    m = (t >= lo - REVERSE_LAG) & (t <= hi)
    vx, vy, t = tr["vx"][m].astype(float), tr["vy"][m].astype(float), t[m]
    lag = int(round(REVERSE_LAG / rec.dt))
    if len(t) <= lag:
        return False
    v = np.hypot(vx, vy)
    cos = (vx[lag:] * vx[:-lag] + vy[lag:] * vy[:-lag]) / np.maximum(v[lag:] * v[:-lag], 1e-9)
    ok = (v[lag:] > REVERSE_V) & (v[:-lag] > REVERSE_V) & (t[lag:] >= lo)
    return bool(np.any(ok & (cos < np.cos(np.radians(REVERSE_DEG)))))


SHORT_S = 2.0         # seconds; a road user tracked for less than this is a fragment


def short_track(rec, aid, frame):
    """Is this road user's piece of track shorter than SHORT_S? Crossing a camera's view takes
    many seconds (about 12 s on a 60 m Dhaka view at 5 m/s), so a piece this short is a fragment
    of a track the tracker lost and found again, and its motion rests on a handful of points."""
    a = segment(rec, aid, frame)
    return bool((rec.agents["f1"][a] - rec.agents["f0"][a]) * rec.dt < SHORT_S)


def motion(rec, aid, lo, hi, frame):
    a = segment(rec, aid, frame)
    tr = rec.track(a)
    t = tr["frame"] * rec.dt
    m = (t >= lo) & (t <= hi)
    if m.sum() < 3:
        return None
    L = float(rec.agents["length"][a]) if np.isfinite(rec.agents["length"][a]) else 4.5
    W = float(rec.agents["width"][a]) if np.isfinite(rec.agents["width"][a]) else 1.8
    return margin.Motion(t[m], tr["x"][m], tr["y"][m], tr["yaw"][m], L, W, smooth=True)


def most_critical(pairs, n):
    """Keep n pairs: half with the lowest TTC, the rest with the closest gaps, no repeats.

    Pairs whose rectangles overlap somewhere in the scan are left out first. The margin step
    would only set them aside as touching (no change is needed to make them touch), and on
    dense CCTV they are the closest pairs of all, so they used to take the whole budget: on
    the busiest Dhaka hour 93% of the 4,000 pairs picked without this were set aside, while
    81% of that hour's candidates never overlap. run() records how many were left out.
    """
    if not n or len(pairs) <= n:
        return pairs
    pairs = [p for p in pairs if p["overlap_frames"] in ("0", "")]
    if len(pairs) <= n:
        return pairs
    key = lambda p: (p["a_id"], p["b_id"], p["frame"])     # one id pair can meet twice (split tracks)
    by_ttc = sorted((p for p in pairs if p["min_ttc"] != ""), key=lambda p: float(p["min_ttc"]))[: n // 2]
    seen = {key(p) for p in by_ttc}
    rest = sorted((p for p in pairs if p["min_gap"] != "" and key(p) not in seen),
                  key=lambda p: float(p["min_gap"]))[: n - len(by_ttc)]
    return by_ttc + rest


def select(name, max_pairs=0):
    """The pairs to replay for one recording, and the record of how they were chosen."""
    with open(os.path.join(CONF, name + ".csv"), newline="", encoding="utf-8") as fh:
        everything = list(csv.DictReader(fh))
    pairs = most_critical(everything, max_pairs)
    meta = {"candidates": len(everything), "replayed": len(pairs), "max_pairs": max_pairs,
            "left_out_overlapping": 0 if (not max_pairs or len(everything) <= max_pairs)
            else sum(p["overlap_frames"] not in ("0", "") for p in everything)}
    return pairs, meta


def run(name, max_pairs=0):
    """One recording in one process."""
    t0 = time.time()
    pairs, meta = select(name, max_pairs)
    rows, ev = work(name, pairs)
    write(name, rows, ev, meta)
    return name, len(pairs), len(rows), time.time() - t0


def run_split(name, max_pairs, ex, parts):
    """One recording with every worker on it: the pairs are cut into contiguous chunks, so
    the rows come back in exactly the order a single process writes them."""
    t0 = time.time()
    pairs, meta = select(name, max_pairs)
    n = len(pairs)
    chunks = [pairs[i * n // parts:(i + 1) * n // parts] for i in range(parts)]
    rows, ev = [], []
    for r, e in ex.map(work, [name] * parts, chunks):
        rows += r
        ev += e
    write(name, rows, ev, meta)
    return name, n, len(rows), time.time() - t0


def write(name, rows, ev, meta):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(OUT, name + ".jsonl"), "w", encoding="utf-8") as fh:
        for e in ev:
            fh.write(json.dumps(e) + "\n")
    with open(os.path.join(OUT, name + ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)


def work(name, pairs):
    """The margin search for a list of pairs of one recording -> (rows, evidence)."""
    rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
    rows, ev = [], []
    for p in pairs:
        ttc_ok = p["min_ttc"] != ""
        f_star = int(p["ttc_frame"]) if ttc_ok else int(p["gap_frame"])
        t_star = f_star * rec.dt
        lo, hi = t_star - margin.BEFORE - PAD, t_star + margin.AFTER + PAD
        ma = motion(rec, int(p["a_id"]), lo, hi, f_star)
        mb = motion(rec, int(p["b_id"]), lo, hi, f_star)
        if ma is None or mb is None:
            continue
        res, touching, T = margin.pair_margins(ma, mb, t_star)
        best = margin.summary(res)
        row = {k: p[k] for k in ("dataset", "site", "recording", "a_id", "b_id", "a_cls", "b_cls", "min_ttc", "min_gap", "pet", "type")}
        row.update({"t_star": round(t_star, 2), "why_t_star": "minimum TTC" if ttc_ok else "closest gap",
                    "touching_in_recording": int(touching), "replayed_frames": int(round((T[-1] - T[0]) / rec.dt)) + 1,
                    "rec_min_gap": round(margin.recorded_min_gap(ma, mb, T), 3),
                    "track_reverses": int(track_reverses(rec, int(p["a_id"]), f_star, T[0], T[-1])
                                          or track_reverses(rec, int(p["b_id"]), f_star, T[0], T[-1])),
                    "short_track": int(short_track(rec, int(p["a_id"]), f_star) or short_track(rec, int(p["b_id"]), f_star))})
        for fam, keys in (("shift", ("shift_s", "shift_who")), ("speed", ("speed_kmh", "speed_who")), ("brake", ("brake_s", "brake_who"))):
            if fam in best:
                val, r = best[fam]
                row[keys[0]] = round(val, 3)
                who = p["a_id"] if r["who"] == "A" else p["b_id"]
                if fam == "shift":
                    row[keys[1]] = "%s %s" % (p["a_id"], "later" if r["sign"] > 0 else "earlier")
                elif fam == "speed":
                    row[keys[1]] = "%s %s" % (who, "faster" if r["sign"] > 0 else "slower")
                    row["speed_pct"] = round(100 * r["margin"], 1)
                else:
                    row[keys[1]] = who
            else:
                row[keys[0]] = ""
                row[keys[1]] = ""
        row.setdefault("speed_pct", "")
        rows.append(row)
        ev.append({"pair": [int(p["a_id"]), int(p["b_id"])], "classes": [p["a_cls"], p["b_cls"]],
                   "recording": name, "replay_s": [round(float(T[0]), 2), round(float(T[-1]), 2)],
                   "t_star": round(t_star, 2), "why_t_star": row["why_t_star"], "touching_in_recording": bool(touching),
                   "baseline": {"min_ttc": num(p["min_ttc"]) if ttc_ok else None, "min_gap": num(p["min_gap"]) if p["min_gap"] else None,
                                "pet": num(p["pet"]) if p["pet"] else None},
                   "changes": [dict(r, assumption=margin.ASSUME[r["family"]],
                                    road_user=int(p["a_id"]) if r["who"] == "A" else int(p["b_id"])) for r in res]})
    return rows, ev


def main(argv):
    max_pairs = 0
    if "--max-pairs" in argv:
        k = argv.index("--max-pairs")
        max_pairs = int(argv[k + 1])
        argv = argv[:k] + argv[k + 2:]
    done = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(CONF, "*.csv")))
    names = argv or done
    names.sort(key=lambda n: -os.path.getsize(os.path.join(CONF, n + ".csv")))
    with ProcessPoolExecutor(max_workers=min(tracks.workers(), len(names))) as ex:
        for name, n_in, n_out, sec in ex.map(run, names, [max_pairs] * len(names)):
            print("%-26s %6d candidate pairs  %6d with margins  %6.0f s  (%.2f s per pair)" % (name, n_in, n_out, sec, sec / max(1, n_in)), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
