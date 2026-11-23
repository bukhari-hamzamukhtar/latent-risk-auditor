"""
src/pk_folds.py  -  the training archives for the two-fold test on Pakistani video, and for the
final model, from the frames a person finished in src/label_tool.py.

    python -E -P src/pk_folds.py

Writes to the scratchpad:
    pk_A.zip     every finished frame of the half-A videos (trains fold A, which is scored on half B)
    pk_B.zip     the same for half B (trains fold B, scored on half A)
    pk_all.zip   both halves (the final model; scored by nobody, the folds already measured it)
    replay.zip   900 Dhaka-AI training photos (not one of the held-out 600), seed 0, so a model
                 fine-tuned on Pakistani frames keeps what Dhaka-AI taught it
Labels are YOLO text in the Dhaka-AI model's 10 classes (gpu/finetune_dhaka.py CLASSES). The
halves are split by video, never by frame (pk_mixed_data.half): frames of one video look alike,
so a test frame from a training video would flatter the model. People, riders and 'other' are
not trained on: the model has no person class, COCO finds people.
"""

import os
import random
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import label_tool as L  # noqa: E402
from pk_mixed_data import SP, TO_DHAKA10, half  # noqa: E402

DHAKA = ["ambulance", "auto rickshaw", "bicycle", "bus", "car", "garbagevan", "human hauler", "minibus",
         "minivan", "motorbike", "pickup", "army vehicle", "policecar", "rickshaw", "scooter", "suv", "taxi",
         "three wheelers (CNG)", "truck", "van", "wheelbarrow"]
TO = {"ambulance": 0, "auto rickshaw": 6, "bicycle": 4, "bus": 1, "car": 0, "garbagevan": 2, "human hauler": 8,
      "minibus": 1, "minivan": 0, "motorbike": 3, "pickup": 2, "army vehicle": 2, "policecar": 0, "rickshaw": 7,
      "scooter": 3, "suv": 0, "taxi": 0, "three wheelers (CNG)": 5, "truck": 2, "van": 0, "wheelbarrow": 9}
REPLAY = 900


def finished():
    """frame -> (half, YOLO rows), from eval_pk.truth(): the same de-duplicated labels the scores use."""
    import eval_pk as E
    props = L.load_props()
    out = {}
    for name, gt in E.truth().items():
        fr = props[name]
        rows = []
        for label, box in gt:
            if label not in TO_DHAKA10:
                continue
            x1, y1, x2, y2 = box
            rows.append("%d %.6f %.6f %.6f %.6f" % (TO_DHAKA10[label], (x1 + x2) / 2 / fr["w"], (y1 + y2) / 2 / fr["h"],
                                                    (x2 - x1) / fr["w"], (y2 - y1) / fr["h"]))
        out[name] = (half(fr["video"]), rows)
    return out


def write(path, items):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as f:
        for name, rows in items:
            f.write(os.path.join(L.LAB, "frames", name), "images/" + name)
            f.writestr("labels/" + name.rsplit(".", 1)[0] + ".txt", "\n".join(rows) + ("\n" if rows else ""))


def replay():
    """900 Dhaka-AI training photos outside the held-out 600, labels moved to the 10 classes."""
    src = os.path.join(SP, "kaggle_dataset", "dhaka.zip")
    held = set(n for n in open(os.path.join(SP, "kaggle_dataset", "heldout_photos.txt"), encoding="utf-8").read().splitlines() if n.strip())
    z = zipfile.ZipFile(src)
    names = z.namelist()
    pics = sorted(n for n in names if "images/train/" in n and not n.endswith("/") and os.path.basename(n) not in held)
    labs = {os.path.basename(n).rsplit(".", 1)[0]: n for n in names if "labels/train/" in n and n.endswith(".txt")}
    pick = random.Random(0).sample(pics, REPLAY)
    out = os.path.join(SP, "replay.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as f:
        for n in pick:
            base = os.path.basename(n)
            f.writestr("images/" + base, z.read(n))
            rows = []
            lab = labs.get(base.rsplit(".", 1)[0])
            if lab:
                for line in z.read(lab).decode("utf-8").splitlines():
                    q = line.split()
                    if len(q) == 5:
                        rows.append("%d %s" % (TO[DHAKA[int(q[0])]], " ".join(q[1:])))
            f.writestr("labels/" + base.rsplit(".", 1)[0] + ".txt", "\n".join(rows) + ("\n" if rows else ""))
    return out, len(pick)


def main():
    fr = finished()
    for tag, keep in (("A", lambda h: h == "A"), ("B", lambda h: h == "B"), ("all", lambda h: True)):
        items = [(n, rows) for n, (h, rows) in sorted(fr.items()) if keep(h)]
        write(os.path.join(SP, "pk_%s.zip" % tag), items)
        print("pk_%s.zip: %d frames, %d vehicle boxes" % (tag, len(items), sum(len(r) for _, r in items)))
    if not os.path.exists(os.path.join(SP, "replay.zip")):
        p, n = replay()
        print("replay.zip: %d Dhaka-AI photos, %.0f MB" % (n, os.path.getsize(p) / 1e6))


if __name__ == "__main__":
    main()
