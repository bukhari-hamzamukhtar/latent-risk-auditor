"""
fix_classes.py  -  recompute the common class of every road user from its source label.

    python -E -P src/fix_classes.py dhatrax

The first DhaTraX conversion ran before tracks.CLASS_MAP knew Dhaka's own labels
(Car_Micro, Motor_Cycle, Bus_Minibus, Pickup_Truck, Ambulance), so cars, motorcycles and
buses were written as "other". Every file keeps the source label verbatim (raw_type), so the
class can be recomputed from it without converting again. Safe to run more than once.
"""

import glob
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)


def main(folders):
    for folder in folders:
        for p in sorted(glob.glob(os.path.join(ROOT, "data", "tracks", folder, "*.npz"))):
            rec = tracks.load(p)
            new = np.array([tracks.common_class(r) for r in rec.agents["raw_type"]])
            changed = int((new != rec.agents["cls"]).sum())
            if changed:
                rec.agents["cls"] = new
                tracks.save(p, rec.rows, rec.agents, rec.meta)
            vals, counts = np.unique(new, return_counts=True)
            print("%-28s %5d relabelled   %s" % (os.path.basename(p), changed, dict(zip(vals.tolist(), counts.tolist()))))


if __name__ == "__main__":
    main(sys.argv[1:] or ["dhatrax"])
