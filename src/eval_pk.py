"""
src/eval_pk.py  -  every detector on the Pakistani frames a person has finished labelling in
src/label_tool.py: the test that says how they do on Pakistani roads, not Dhaka's.

    python -E -P src/eval_pk.py

Ground truth is the person's answers (data/labels_pk/answers.jsonl), on frames where every proposal
was named and the person also drew what was missed. Classes are compared at the audit's common
level (car, bus, truck, motorcycle, bicycle, three_wheeler); people and riders are left out, as in
the Dhaka scores. Scoring is detector_precision.score: found (IoU 0.5), named right, and the share
of boxes that are real.

One bias, stated: the proposals the person corrected came from the YOLO-World merge, and its boxes
were usually accepted as drawn, so that detector's boxes fit the truth more tightly than another's
would. IoU 0.5 is loose enough that this matters little, but it favours the merge, not the others.
"""

import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import detector_precision as dp  # noqa: E402
import label_tool as L  # noqa: E402
import perception as P  # noqa: E402

ROOT = os.path.dirname(HERE)
TO_COMMON = {"car": "car", "van": "car", "pickup": "truck", "truck": "truck", "tractor": "truck", "bus": "bus",
             "motorcycle": "motorcycle", "bicycle": "bicycle", "auto_rickshaw": "three_wheeler", "qingqi": "three_wheeler",
             "loader_rickshaw": "three_wheeler"}
GROUP = {"car": "car / van / SUV / taxi", "truck": "truck / pickup", "bus": "bus / minibus", "motorcycle": "motorbike / scooter",
         "bicycle": "bicycle", "three_wheeler": "three-wheelers (all kinds)"}
FT_COMMON = {"car": "car", "bus": "bus", "truck": "truck", "motorcycle": "motorcycle", "bicycle": "bicycle", "cng": "three_wheeler",
             "auto_rickshaw": "three_wheeler", "rickshaw": "three_wheeler", "human_hauler": "other", "cart": "other"}


DUP_IOU = 0.7


def dedup(gt):
    """One box per object. The proposals sometimes put two boxes on one vehicle (the YOLO-World box and
    the UVH-26 or SAM3 box) and the person named both; 97 such pairs overlap 0.7 or more (93 of them
    0.9 or more), against 12 pairs at 0.5-0.7 that are mostly two real objects one behind the other. A
    detector draws one box per object, so every duplicate counted as a miss for every detector. Of a pair
    in the same common class (people and riders with their own kind) overlapping DUP_IOU or more, the
    first is kept. The rule reads the labels alone, never a detector's output."""
    kind = lambda lab: TO_COMMON.get(lab, lab)
    keep = []
    for lab, box in gt:
        b = np.array(box, float)
        if any(kind(l2) == kind(lab) and dp.ed.iou(b, np.array(b2, float).reshape(1, 4))[0] >= DUP_IOU for l2, b2 in keep):
            continue
        keep.append((lab, box))
    return keep


def truth(raw=False):
    """The finished frames: frame -> [(label, box)], duplicates merged (dedup) unless raw."""
    props = L.load_props()
    dec, done, new, hist = L.replay()
    frames = {}
    for name, fr in props.items():
        if name not in done or not all((name, str(b["id"])) in dec for b in fr["boxes"]):
            continue
        gt = [(r["label"], r["box"]) for (f, b), r in sorted(dec.items(), key=lambda x: str(x[0][1]))
              if f == name and r["label"] != "reject"]
        frames[name] = gt if raw else dedup(gt)
    return frames


def score(dets, frames):
    """dets: frame -> [[common class, conf, x1, y1, x2, y2]]; the same rules as on Dhaka-AI."""
    n_gt = found = named = n_det = real = 0
    per = {g: [0, 0, 0] for g in GROUP}
    for name, gt in frames.items():
        dd = [d for d in dets.get(name, []) if d[0] in GROUP]
        boxes = np.array([d[2:6] for d in dd], float).reshape(-1, 4)
        used = np.zeros(len(dd), bool)
        for lab, box in sorted(gt, key=lambda g: -(g[1][2] - g[1][0]) * (g[1][3] - g[1][1])):
            c = TO_COMMON.get(lab)
            if c:
                n_gt += 1
                per[c][0] += 1
            if not len(dd):
                continue
            ov = dp.ed.iou(np.array(box, float), boxes)
            ov[used] = 0
            k = int(np.argmax(ov))
            if ov[k] < 0.5:
                continue
            used[k] = True                              # a box on any real road user (person included) is real
            if c:
                found += 1
                per[c][1] += 1
                named += dd[k][0] == c
                per[c][2] += dd[k][0] == c
        n_det += len(dd)
        real += int(used.sum())
    p, r = real / max(n_det, 1), found / max(n_gt, 1)
    return {"found_pct": 100 * r, "named_pct": 100 * named / max(n_gt, 1), "precision_pct": 100 * p,
            "f1": 2 * p * r / max(p + r, 1e-9), "n": n_gt, "boxes": n_det,
            "groups": {GROUP[g]: {"n": v[0], "found_pct": 100 * v[1] / max(v[0], 1), "named_pct": 100 * v[2] / max(v[0], 1)} for g, v in per.items()}}


def run_detectors(frames, ft_weights):
    import cv2
    from ultralytics import YOLO
    uvh, coco = YOLO(P.weights(P.UVH_MODEL)), YOLO(P.weights("yolo11n.pt"))
    yw = YOLO(P.weights(P.yw_weights()))
    ft = YOLO(ft_weights) if ft_weights and os.path.exists(ft_weights) else None
    out = {"current (UVH-26 + COCO)": {}, "YOLO-World merge (%s)" % P.yw_weights().replace("yolow_pk_", "").replace(".pt", ""): {}}
    if ft:
        out["fine-tuned YOLO11s (Dhaka-AI)"] = {}
    secs = {k: 0.0 for k in out}
    for name in frames:
        img = cv2.imread(os.path.join(L.LAB, "frames", name))
        t = time.time()
        bu = uvh.predict(img, conf=0.25, verbose=False)[0].boxes
        bc = coco.predict(img, conf=0.25, classes=list(P.COCO), verbose=False)[0].boxes
        cur = P.fuse(bu.xyxy.numpy(), bu.conf.numpy(), bu.cls.numpy(), bc.xyxy.numpy(), bc.conf.numpy(), bc.cls.numpy())
        secs["current (UVH-26 + COCO)"] += time.time() - t
        to = lambda f: [[P.RAW[P.FUSED[int(r[5])]][0], float(r[4]), *map(float, r[:4])] for r in f]
        out["current (UVH-26 + COCO)"][name] = to(cur)
        t = time.time()
        by = yw.predict(img, conf=0.25, verbose=False)[0].boxes
        key = [k for k in out if k.startswith("YOLO-World")][0]
        out[key][name] = to(P.fuse_yw(by.xyxy.numpy(), by.conf.numpy(), by.cls.numpy(), cur))
        secs[key] += time.time() - t
        if ft:
            t = time.time()
            b = ft.predict(img, conf=0.30, imgsz=1024, verbose=False)[0].boxes
            out["fine-tuned YOLO11s (Dhaka-AI)"][name] = [[FT_COMMON[ft.names[int(c)]], float(s), *map(float, xy)]
                                                         for c, s, xy in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]
            secs["fine-tuned YOLO11s (Dhaka-AI)"] += time.time() - t
    return out, {k: v / max(len(frames), 1) for k, v in secs.items()}


def sam3_dets(frames):
    from eval_sam3 import TO_COMMON as S3
    from sam3_merge import strongest
    p = os.path.join(ROOT, "results", "sam3", "partial", "sam3_pk.jsonl")
    if not os.path.exists(p):
        return None
    raw = {}
    for line in open(p, encoding="utf-8"):
        try:
            r = json.loads(line)
            raw[r["img"]] = r["dets"]
        except ValueError:
            pass
    if not all(f in raw for f in frames):
        return None
    return {f: [[S3[n], s, *b] for n, s, *b in strongest([d for d in raw[f] if d[1] >= 0.5])] for f in frames}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--half", choices=["A", "B"], help="only the videos of one half (src/pk_mixed_data.half); B = never trained on")
    a = ap.parse_args()
    frames = truth()
    if a.half:
        from pk_mixed_data import half
        props = L.load_props()
        frames = {k: v for k, v in frames.items() if half(props[k]["video"]) == a.half}
        print("half %s only" % a.half)
    n = sum(1 for v in frames.values() for lab, _ in v if TO_COMMON.get(lab))
    print("%d finished Pakistani frames, %d labelled vehicles (people and riders left out)" % (len(frames), n))
    dets, secs = run_detectors(frames, os.path.join(ROOT, "data", "samples", "ft_dhaka_s.pt"))
    mix = os.path.join(ROOT, "data", "samples", "ft_mixed_s.pt")
    if os.path.exists(mix):                                # the model trained on Dhaka-AI plus half A
        d2, s2 = run_detectors(frames, mix)
        dets["fine-tuned YOLO11s (Dhaka-AI + Pakistani half A)"] = d2["fine-tuned YOLO11s (Dhaka-AI)"]
        secs["fine-tuned YOLO11s (Dhaka-AI + Pakistani half A)"] = s2["fine-tuned YOLO11s (Dhaka-AI)"]
    s3 = sam3_dets(frames)
    if s3:
        dets["SAM3, score >= 0.5 (zero-shot)"] = s3
    rows = []
    print("%-36s %6s %6s %6s %6s  %s" % ("detector", "found", "named", "real", "F1", "CPU s/frame"))
    for k, d in dets.items():
        s = score(d, frames)
        s["detector"], s["cpu_s"] = k, secs.get(k)
        rows.append(s)
        print("%-36s %5.1f%% %5.1f%% %5.1f%% %6.3f  %s" % (k, s["found_pct"], s["named_pct"], s["precision_pct"], s["f1"],
                                                       "%.2f" % secs[k] if k in secs else "GPU"))
    print()
    print("%-36s" % "found / named right" + "".join("%17s" % g[:16] for g in GROUP.values()))
    print("%-36s" % "(vehicles labelled)" + "".join("%17d" % v["n"] for v in rows[0]["groups"].values()))
    for s in rows:
        print("%-36s" % s["detector"][:36] + "".join("%17s" % ("%.0f/%.0f" % (v["found_pct"], v["named_pct"])) for v in s["groups"].values()))
    json.dump({"frames": len(frames), "vehicles": n, "half": a.half, "rows": rows},
              open(os.path.join(ROOT, "results", "pk_eval%s.json" % ("_" + a.half if a.half else "")), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
