"""
src/eval_sam3_variants.py  -  which way of asking SAM3 finds the most of the vehicles a person labelled on
176 Pakistani frames (gpu/sam3_variants.py), each scored with a threshold chosen on the OTHER half of
the videos (cross-fitted, as in src/eval_folds.py), so no frame helps choose the threshold it is scored with.

    python -E -P src/eval_sam3_variants.py        # -> results/pk_folds/sam3_variants.json

Variants: the whole frame with the fifteen names SAM3 has always had; with ten more names (other words
for the same road users); with "vehicle" for what no name fits; and each of those with four overlapping
quarter tiles added (small vehicles seen larger). Tile boxes that touch a cut edge of their tile are
dropped (a vehicle cut in half), then one box per object is kept, the highest score winning.
"""

import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_pk as E  # noqa: E402
import label_tool as L  # noqa: E402
from pk_mixed_data import half  # noqa: E402

ROOT = os.path.dirname(HERE)
BASE15 = {"car": "car", "van": "car", "pickup truck": "truck", "truck": "truck", "bus": "bus", "motorcycle": "motorcycle",
          "bicycle": "bicycle", "auto rickshaw": "three_wheeler", "motorcycle rickshaw": "three_wheeler",
          "loader rickshaw": "three_wheeler", "cycle rickshaw": "three_wheeler", "donkey cart": "other", "tractor": "truck",
          "handcart": "other", "person": "pedestrian"}
EXTRA = {"motorbike": "motorcycle", "scooter": "motorcycle", "rickshaw": "three_wheeler", "tuk tuk": "three_wheeler",
         "minibus": "bus", "SUV": "car", "jeep": "car", "lorry": "truck", "three-wheeler": "three_wheeler"}
TS = [0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65]


def iou(a, b):
    return E.dp.ed.iou(np.asarray(a, float), np.asarray(b, float).reshape(-1, 4))


def ios(a, b):
    """Intersection over the smaller box: one box inside another (a tile's view of part of a vehicle)."""
    a, b = np.asarray(a, float), np.asarray(b, float).reshape(-1, 4)
    x1, y1 = np.maximum(a[0], b[:, 0]), np.maximum(a[1], b[:, 1])
    x2, y2 = np.minimum(a[2], b[:, 2]), np.minimum(a[3], b[:, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    small = np.minimum((a[2] - a[0]) * (a[3] - a[1]), (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]))
    return inter / np.maximum(small, 1e-9)


def load():
    recs = {}
    for p in glob.glob(os.path.join(ROOT, "results", "sam3", "variants_*", "partial", "variants.jsonl")):
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
                recs[r["img"]] = r
            except ValueError:
                pass
    return recs


def build(rec, names, tiles, vehicle):
    """One frame's boxes for one variant: [common class, score, x1, y1, x2, y2], one per object."""
    w, h = rec["w"], rec["h"]
    cand = []
    for d in rec["dets"]:
        view, name, sc, box = d[0], d[1], d[2], d[3:7]
        if view == "tile":
            if not tiles:
                continue
            tx1, ty1, tx2, ty2 = d[7:11]
            cut = ((box[0] <= tx1 + 2 and tx1 > 0) or (box[1] <= ty1 + 2 and ty1 > 0)
                   or (box[2] >= tx2 - 2 and tx2 < w) or (box[3] >= ty2 - 2 and ty2 < h))
            if cut:
                continue
        if name in names:
            cand.append([names[name], sc, *box, view])
        elif vehicle and name == "vehicle":
            cand.append(["vehicle", sc, *box, view])
    keep = []
    for c in sorted(cand, key=lambda d: -d[1]):
        same = [k for k in keep if (k[0] == "pedestrian") == (c[0] == "pedestrian")]   # people never suppress vehicles
        if same:
            kb = [k[2:6] for k in same]
            if (iou(c[2:6], kb) >= 0.6).any() or (c[-1] == "tile" and (ios(c[2:6], kb) >= 0.85).any()):
                continue
        keep.append(c)
    # "vehicle" only where no name fired; it is scored as a car (the commonest road user)
    return [["car" if k[0] == "vehicle" else k[0], *k[1:6]] for k in keep]


def main():
    frames = E.truth()
    recs = load()
    missing = [n for n in frames if n not in recs]
    if missing:
        print("%d frames not yet run; scoring the %d that are" % (len(missing), len(frames) - len(missing)))
        frames = {n: g for n, g in frames.items() if n in recs}
    props = L.load_props()
    halves = {n: half(props[n]["video"]) for n in frames}
    part = {h: {n: g for n, g in frames.items() if halves[n] == h} for h in "AB"}
    variants = [("whole frame, 15 names (as before)", BASE15, False, False),
                ("whole frame, 24 names", {**BASE15, **EXTRA}, False, False),
                ("whole frame, 24 names + 'vehicle'", {**BASE15, **EXTRA}, False, True),
                ("whole frame + tiles, 15 names", BASE15, True, False),
                ("whole frame + tiles, 24 names", {**BASE15, **EXTRA}, True, False),
                ("whole frame + tiles, 24 names + 'vehicle'", {**BASE15, **EXTRA}, True, True)]
    out = []
    print("%-44s %6s %6s %6s %6s   %s" % ("SAM3 asked (threshold from the other half)", "found", "named", "real", "F1", "thresholds A/B"))
    for label, names, tiles, vehicle in variants:
        dets = {n: build(recs[n], names, tiles, vehicle) for n in frames}
        curve = {h: {t: E.score({n: [d for d in dets[n] if d[1] >= t] for n in part[h]}, part[h])["f1"] for t in TS} for h in "AB"}
        thr = {"A": max(TS, key=lambda t: curve["B"][t]), "B": max(TS, key=lambda t: curve["A"][t])}
        s = E.score({n: [d for d in dets[n] if d[1] >= thr[halves[n]]] for n in frames}, frames)
        s40 = E.score({n: [d for d in dets[n] if d[1] >= 0.4] for n in frames}, frames)
        print("%-44s %5.1f%% %5.1f%% %5.1f%% %6.3f   %.2f/%.2f   at 0.40: %.1f/%.1f/%.1f" % (
            label, s["found_pct"], s["named_pct"], s["precision_pct"], s["f1"], thr["A"], thr["B"],
            s40["found_pct"], s40["named_pct"], s40["precision_pct"]))
        out.append(dict(s, variant=label, thresholds=thr, at_040=s40))
    json.dump({"frames": len(frames), "rows": out}, open(os.path.join(ROOT, "results", "pk_folds", "sam3_variants.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
