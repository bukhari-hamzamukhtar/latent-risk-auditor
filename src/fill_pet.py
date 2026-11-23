"""
fill_pet.py  -  PET for the near misses the scan never computed it for, so the comparison
with the second baseline is complete.

    python -E -P src/fill_pet.py               # every results/margins/*.csv

The scan computes PET only for pairs whose TTC fell to 4 s (scan_conflicts.py), to save
time. For those pairs an empty PET already means something: the two footprints never covered
the same ground within WINDOW seconds, so PET cannot flag them. A pair kept only for its
small gap never got a PET at all, and for it "TTC cannot see this near miss" could not be
checked against PET. This script computes PET for exactly those pairs, and only where it
matters: pairs that are near misses on the loosest line analyze_margins.py reports (timing
1 s, braking 1 s, 10 km/h). It uses the scan's own method: the recorded tracks, WINDOW
seconds either side of the riskiest frame, the same footprints and the same grid.

Writes a column pet_filled into each margins file ("inf" when the footprints never share
ground). The pet column stays what the scan wrote.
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
import run_margins    # noqa: E402
import scan_conflicts  # noqa: E402
import ssm            # noqa: E402
import tracks         # noqa: E402

ROOT = os.path.dirname(HERE)
LOOSE = {"shift_s": 1.0, "brake_s": 1.0, "speed_kmh": 10.0}   # analyze_margins.py's loosest line


def wanted(r):
    if r["min_ttc"] != "" or r["touching_in_recording"] == "1":
        return False
    return any(r[k] != "" and float(r[k]) <= v for k, v in LOOSE.items())


def fill(path):
    t0 = time.time()
    name = os.path.basename(path)[:-4]
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        return name, 0, 0, 0.0
    todo = [r for r in rows if wanted(r) and r.get("pet_filled", "") == ""]
    if not todo and "pet_filled" in rows[0]:
        # nothing to add: leave the file untouched, because a newer margin file tells every
        # later step (the what-if sweep, the probabilities) that its results are out of date
        return name, 0, 0, time.time() - t0
    if todo:
        rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
        L, W = scan_conflicts.sizes(rec.agents)
        half = scan_conflicts.WINDOW / rec.dt
        for r in todo:
            f = int(round(float(r["t_star"]) / rec.dt))
            occ = []
            for aid in (int(r["a_id"]), int(r["b_id"])):
                k = run_margins.segment(rec, aid, f)
                tr = rec.track(k)
                m = (tr["frame"] >= f - half) & (tr["frame"] <= f + half)
                occ.append(ssm.occupancy(tr["x"][m], tr["y"][m], tr["yaw"][m], L[k], W[k], tr["frame"][m] * rec.dt))
            pet = ssm.pet_dgt(occ[0], occ[1])[0]
            r["pet_filled"] = round(float(pet), 3) if np.isfinite(pet) else "inf"
    for r in rows:
        r.setdefault("pet_filled", "")
    fields = list(rows[0].keys())
    if "pet_filled" not in fields:
        fields.append("pet_filled")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    seen = sum(1 for r in todo if r["pet_filled"] != "inf")
    return name, len(todo), seen, time.time() - t0


def main(names):
    paths = sorted(glob.glob(os.path.join(ROOT, "results", "margins", "*.csv")))
    if names:
        paths = [p for p in paths if os.path.basename(p)[:-4] in names]
    with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
        for name, n, seen, sec in ex.map(fill, paths):
            print("%-26s %5d near misses had no PET; filled, %5d of them share ground  %5.0f s" % (name, n, seen, sec), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
