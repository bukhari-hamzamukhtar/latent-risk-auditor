"""
eval_detector.py  -  how well each detector finds and names South Asian road users.

Test set: the 600 validation images of Dhaka-AI (Shihavuddin and Rashid 2020,
doi:10.7910/DVN/POREXF), Dhaka street photos labelled with 21 local vehicle classes. Neither
detector saw them in training: the COCO model was trained on COCO, the UVH-26 model on Bengaluru
CCTV frames.

For every labelled road user we ask two things, at the confidence the pipeline uses (0.25):
  found       some detection overlaps its box with IoU >= 0.5
  named right that detection's class maps to the same common class (car, bus, truck,
              motorcycle, bicycle, three_wheeler), so the audit gets the right footprint

    python -E -P src/eval_detector.py                # both detectors, all 600 images
    python -E -P src/eval_detector.py --limit 100    # a quick check
"""
import argparse, collections, glob, json, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "dhaka_ai", "yolov5_formetted_dataset")

# Dhaka-AI's 21 classes -> the common classes of the audit (None: not scored by name)
DHAKA = ["ambulance", "auto rickshaw", "bicycle", "bus", "car", "garbagevan", "human hauler", "minibus",
         "minivan", "motorbike", "pickup", "army vehicle", "policecar", "rickshaw", "scooter", "suv", "taxi",
         "three wheelers (CNG)", "truck", "van", "wheelbarrow"]
DHAKA_MAP = {"ambulance": "car", "auto rickshaw": "three_wheeler", "bicycle": "bicycle", "bus": "bus",
             "car": "car", "garbagevan": "truck", "human hauler": None, "minibus": "bus", "minivan": "car",
             "motorbike": "motorcycle", "pickup": "truck", "army vehicle": "truck", "policecar": "car",
             "rickshaw": "three_wheeler", "scooter": "motorcycle", "suv": "car", "taxi": "car",
             "three wheelers (CNG)": "three_wheeler", "truck": "truck", "van": "car", "wheelbarrow": None}
# the groups reported, in this order (rickshaw = pedal rickshaw, CNG = motor three-wheeler)
GROUPS = [("CNG (motor three-wheeler)", {"three wheelers (CNG)"}), ("auto rickshaw", {"auto rickshaw"}),
          ("pedal rickshaw", {"rickshaw"}), ("motorbike / scooter", {"motorbike", "scooter"}),
          ("bicycle", {"bicycle"}), ("car / van / SUV / taxi", {"car", "suv", "taxi", "van", "minivan", "policecar", "ambulance"}),
          ("bus / minibus", {"bus", "minibus"}), ("truck / pickup", {"truck", "pickup", "garbagevan", "army vehicle"})]


def iou(a, b):
    x1, y1 = np.maximum(a[0], b[:, 0]), np.maximum(a[1], b[:, 1])
    x2, y2 = np.minimum(a[2], b[:, 2]), np.minimum(a[3], b[:, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - inter + 1e-9)


def labels(img_path, w, h):
    txt = img_path.replace(os.sep + "images" + os.sep, os.sep + "labels" + os.sep).rsplit(".", 1)[0] + ".txt"
    out = []
    if os.path.exists(txt):
        for line in open(txt, encoding="utf-8"):
            p = line.split()
            if len(p) == 5:
                c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
                out.append((DHAKA[c],
                            [(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h]))
    return out


def evaluate(name, det_fn, images):
    """det_fn(img) -> list of (common class, conf, [x1, y1, x2, y2])"""
    import cv2
    found = collections.Counter(); named = collections.Counter(); total = collections.Counter()
    as_what = collections.defaultdict(collections.Counter)
    t0 = time.time()
    for p in images:
        img = cv2.imread(p)
        if img is None:
            continue
        h, w = img.shape[:2]
        gt = labels(p, w, h)
        dets = det_fn(img, p) if getattr(det_fn, "wants_path", False) else det_fn(img)
        boxes = np.array([d[2] for d in dets], float).reshape(-1, 4)
        used = np.zeros(len(dets), bool)
        # larger objects first, so a small one cannot steal the match of a big one it sits inside
        for raw, box in sorted(gt, key=lambda g: -(g[1][2] - g[1][0]) * (g[1][3] - g[1][1])):
            total[raw] += 1
            if not len(dets):
                as_what[raw]["missed"] += 1
                continue
            ov = iou(np.array(box), boxes); ov[used] = 0
            k = int(np.argmax(ov))
            if ov[k] < 0.5:
                as_what[raw]["missed"] += 1
                continue
            used[k] = True
            found[raw] += 1
            as_what[raw][dets[k][0]] += 1
            if DHAKA_MAP.get(raw) and dets[k][0] == DHAKA_MAP[raw]:
                named[raw] += 1
    dt = (time.time() - t0) / max(len(images), 1)
    rows = []
    for g, members in GROUPS:
        n = sum(total[m] for m in members)
        f = sum(found[m] for m in members); r = sum(named[m] for m in members)
        top = collections.Counter()
        for m in members:
            top.update(as_what[m])
        rows.append({"group": g, "n": n, "found": f, "named_right": r,
                     "found_pct": 100.0 * f / max(n, 1), "named_pct": 100.0 * r / max(n, 1),
                     "taken_as": dict(top.most_common(4))})
    return {"detector": name, "images": len(images), "seconds_per_image": dt, "groups": rows}


def coco_detector():
    from ultralytics import YOLO
    import perception
    m = YOLO(perception.weights("yolo11n.pt"))
    coco = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

    def run(img):
        b = m.predict(img, conf=0.25, imgsz=640, classes=list(coco), verbose=False)[0].boxes
        return [(coco[int(c)], float(p), xy) for c, p, xy in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]
    return run


def uvh_detector():
    from ultralytics import YOLO
    import perception
    m = YOLO(perception.weights(perception.UVH_MODEL))

    def run(img):
        b = m.predict(img, conf=0.25, imgsz=640, verbose=False)[0].boxes
        return [(perception.UVH[int(c)][1], float(p), xy) for c, p, xy in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]
    return run


def fused_detector():
    """Both models on the image, boxes merged by perception.fuse (the pipeline's --detector uvh)."""
    from ultralytics import YOLO
    import perception
    mu, mc = YOLO(perception.weights(perception.UVH_MODEL)), YOLO(perception.weights("yolo11n.pt"))

    def run(img):
        bu = mu.predict(img, conf=0.25, imgsz=640, verbose=False)[0].boxes
        bc = mc.predict(img, conf=0.25, imgsz=640, classes=list(perception.COCO), verbose=False)[0].boxes
        f = perception.fuse(bu.xyxy.cpu().numpy(), bu.conf.cpu().numpy(), bu.cls.cpu().numpy(),
                            bc.xyxy.cpu().numpy(), bc.conf.cpu().numpy(), bc.cls.cpu().numpy())
        return [(perception.RAW[perception.FUSED[int(r[5])]][0], float(r[4]), r[:4].tolist())
                for r in f if perception.FUSED[int(r[5])] != "pedestrian"]
    return run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    images = sorted(glob.glob(os.path.join(DATA, "images", "val", "*")))
    if a.limit:
        images = images[:a.limit]
    res = [evaluate("COCO YOLO11n (current)", coco_detector(), images),
           evaluate("UVH-26 YOLO11s (South Asian classes)", uvh_detector(), images),
           evaluate("Combined (UVH-26 + COCO where UVH-26 found nothing)", fused_detector(), images)]
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    out = os.path.join(ROOT, "results", "detector_eval.json")
    json.dump(res, open(out, "w", encoding="utf-8"), indent=1)
    print("Dhaka-AI validation, %d images, IoU >= 0.5, confidence >= 0.25" % len(images))
    print("%-28s %6s | %-19s | %-19s | %-19s" % ("road user", "n", "COCO found/named", "UVH-26 found/named", "combined found/named"))
    for g0, g1, g2 in zip(res[0]["groups"], res[1]["groups"], res[2]["groups"]):
        print("%-28s %6d | %5.1f%% / %5.1f%%     | %5.1f%% / %5.1f%%     | %5.1f%% / %5.1f%%" % (
            g0["group"], g0["n"], g0["found_pct"], g0["named_pct"], g1["found_pct"], g1["named_pct"], g2["found_pct"], g2["named_pct"]))
    for r in res:
        n = sum(g["n"] for g in r["groups"])
        print("%s: all road users found %.1f%%, named right %.1f%%" % (
            r["detector"], 100.0 * sum(g["found"] for g in r["groups"]) / n, 100.0 * sum(g["named_right"] for g in r["groups"]) / n))
    for r in res:
        print("%s: %.2f s per image" % (r["detector"], r["seconds_per_image"]))
    for g in res[1]["groups"][:3]:
        print("UVH-26 takes %s as %s" % (g["group"], g["taken_as"]))
    for g in res[0]["groups"][:3]:
        print("COCO takes %s as %s" % (g["group"], g["taken_as"]))
    print("->", out)


if __name__ == "__main__":
    main()
