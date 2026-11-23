"""
src/sam3_merge.py  -  SAM3's finds in the Pakistani labelling frames become extra proposals in
src/label_tool.py, so a person names them with a key instead of drawing them.

    python -E -P src/sam3_merge.py            # reads results/sam3/partial/sam3_pk.jsonl

Only what the detector missed is added: a SAM3 box is kept when it overlaps no proposal and no box
the person drew (IoU below 0.5), scores at least MIN_SCORE, and is the strongest of SAM3's own boxes
on that object (SAM3 is asked fifteen names, and "car" and "van" can both fire on one vehicle).
Frames the person has already finished are left alone: their missed boxes were drawn by hand.
proposals.json is backed up once to proposals_before_sam3.json; the tool must be restarted after.
"""

import json
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import label_tool as L  # noqa: E402

ROOT = os.path.dirname(HERE)
MIN_SCORE = 0.4
TO_OPTION = {"car": "car", "van": "van", "pickup truck": "pickup", "truck": "truck", "bus": "bus",
             "motorcycle": "motorcycle", "bicycle": "bicycle", "auto rickshaw": "auto_rickshaw",
             "motorcycle rickshaw": "qingqi", "loader rickshaw": "loader_rickshaw", "cycle rickshaw": "other",
             "donkey cart": "animal_cart", "tractor": "tractor", "handcart": "handcart", "person": "pedestrian"}


def iou(a, b):
    b = np.asarray(b, float).reshape(-1, 4)
    if not len(b):
        return np.zeros(0)
    x1, y1 = np.maximum(a[0], b[:, 0]), np.maximum(a[1], b[:, 1])
    x2, y2 = np.minimum(a[2], b[:, 2]), np.minimum(a[3], b[:, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - inter + 1e-9)


def strongest(dets, same=0.6):
    """One box per object across SAM3's fifteen names: the highest score wins (class-agnostic NMS)."""
    keep = []
    for d in sorted(dets, key=lambda d: -d[1]):
        if not keep or iou(np.array(d[2:6], float), [k[2:6] for k in keep]).max() < same:
            keep.append(d)
    return keep


def plausible(box):
    """Not a sliver: SAM3 sometimes boxes a thin strip along the frame edge, or a timestamp overlay."""
    w, h = box[2] - box[0], box[3] - box[1]
    return min(w, h) >= 8 and 1 / 5 <= w / max(h, 1e-6) <= 5


def main():
    src = os.path.join(ROOT, "results", "sam3", "partial", "sam3_pk.jsonl")
    sam = {}
    for line in open(src, encoding="utf-8"):
        try:
            r = json.loads(line)
            sam[r["img"]] = r["dets"]
        except ValueError:
            pass
    pp = os.path.join(L.LAB, "proposals.json")
    backup = os.path.join(L.LAB, "proposals_before_sam3.json")
    if not os.path.exists(backup):
        shutil.copy(pp, backup)
    props = json.load(open(pp, encoding="utf-8"))
    dec, done, new, hist = L.replay()
    added, frames = 0, 0
    for name, fr in props.items():
        if name in done or name not in sam:
            continue
        have = [b["box"] for b in fr["boxes"]] + [r["box"] for r in new[name].values()]
        nxt = max([b["id"] for b in fr["boxes"]] + [-1]) + 1
        got = 0
        for d in strongest([d for d in sam[name] if d[1] >= MIN_SCORE and plausible(d[2:6])]):
            if any(b.get("source") == "sam3" and b["box"] == [round(v, 1) for v in d[2:6]] for b in fr["boxes"]):
                continue
            if have and iou(np.array(d[2:6], float), have).max() >= 0.5:
                continue
            fr["boxes"].append({"id": nxt, "box": [round(float(v), 1) for v in d[2:6]], "conf": d[1],
                                "guess": TO_OPTION.get(d[0], "other"), "source": "sam3"})
            have.append(d[2:6])
            nxt += 1
            got += 1
        added += got
        frames += got > 0
    json.dump(props, open(pp, "w", encoding="utf-8"))
    print("SAM3 added %d boxes the detector missed, in %d unfinished frames (of %d SAM3 has seen)" % (added, frames, len(sam)))


if __name__ == "__main__":
    main()
