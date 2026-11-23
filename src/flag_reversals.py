"""
flag_reversals.py  -  add the data-quality flags to margin files written before run_margins.py
recorded them, without redoing the margin search.

    python -E -P src/flag_reversals.py            # every results/margins/*.csv missing a flag

    track_reverses   either road user's recorded direction of travel flips during the replay
                     (run_margins.track_reverses); the replay window comes from the pair's own
                     evidence line, so the check covers exactly the stretch that was replayed
    short_track      either road user's piece of track lasts under run_margins.SHORT_S seconds
                     (run_margins.short_track), a fragment the tracker lost and found again
"""

import csv
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_margins  # noqa: E402
import tracks       # noqa: E402

ROOT = os.path.dirname(HERE)
FLAGS = ("track_reverses", "short_track")


def fill(path):
    name = os.path.basename(path)[:-4]
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    todo = [f for f in FLAGS if rows and f not in rows[0]]
    if not todo:
        return name, 0, {}
    with open(path[:-4] + ".jsonl", encoding="utf-8") as fh:
        ev = [json.loads(line) for line in fh]
    assert len(ev) == len(rows), "%s: %d rows but %d evidence lines" % (name, len(rows), len(ev))
    rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
    count = dict.fromkeys(todo, 0)
    for r, e in zip(rows, ev):
        assert sorted(e["pair"]) == sorted([int(r["a_id"]), int(r["b_id"])]) and abs(e["t_star"] - float(r["t_star"])) < 0.011, name
        f = int(round(e["t_star"] / rec.dt))
        ids = (int(r["a_id"]), int(r["b_id"]))
        if "track_reverses" in todo:
            lo, hi = e["replay_s"]
            r["track_reverses"] = int(any(run_margins.track_reverses(rec, i, f, lo, hi) for i in ids))
        if "short_track" in todo:
            r["short_track"] = int(any(run_margins.short_track(rec, i, f) for i in ids))
        for k in todo:
            count[k] += int(r[k])
    fields = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return name, len(rows), count


def main():
    paths = sorted(glob.glob(os.path.join(ROOT, "results", "margins", "*.csv")))
    with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
        for name, n, count in ex.map(fill, paths):
            print("%-26s %s" % (name, "%6d pairs: " % n + ", ".join("%s %d" % kv for kv in count.items()) if n else "has every flag"), flush=True)


if __name__ == "__main__":
    main()
