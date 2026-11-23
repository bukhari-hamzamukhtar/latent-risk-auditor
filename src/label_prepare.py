"""
src/label_prepare.py  -  frames from Pakistani videos, with the detector's boxes as proposals, ready to
be named by a person in src/label_tool.py.

    python -E -P src/label_prepare.py                         # the Pakistani videos in data/pak_road_anomaly/videos
    python -E -P src/label_prepare.py my_junction.mp4 --per-video 40   # your own footage, 40 frames from it

A person does not draw boxes from nothing: the best detector the pipeline has (YOLO-World merged with
UVH-26 and COCO, perception.fuse_yw) proposes them at a low confidence, so few road users are missed;
the person names each one with a key press, rejects the wrong ones, and draws the few it missed.
Frames are spread over each video (never its first or last tenth), and frames with no proposal at
all are left out. Writes data/labels_pk/frames/*.jpg and data/labels_pk/proposals.json; running it
again adds new frames and keeps every frame (and answer) already there.
"""

import argparse
import glob
import json
import os
import re
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import perception as P  # noqa: E402

ROOT = os.path.dirname(HERE)
LAB = os.path.join(ROOT, "data", "labels_pk")
# the options a person picks from (src/label_tool.py shows them), and the pipeline's common class of each
OPTIONS = [("car", "Car", "1", "car"), ("van", "Van / Hiace / Bolan", "2", "car"),
           ("pickup", "Pickup / small loader truck", "3", "truck"), ("truck", "Truck", "4", "truck"),
           ("bus", "Bus / Coaster / wagon", "5", "bus"), ("motorcycle", "Motorcycle / scooter", "6", "motorcycle"),
           ("bicycle", "Bicycle", "7", "bicycle"), ("auto_rickshaw", "Auto rickshaw (enclosed)", "8", "three_wheeler"),
           ("qingqi", "Qingqi (motorcycle rickshaw)", "9", "three_wheeler"),
           ("loader_rickshaw", "Loader rickshaw (cargo)", "0", "three_wheeler"),
           ("animal_cart", "Donkey / horse cart", "q", "other"), ("tractor", "Tractor / tractor trolley", "w", "truck"),
           ("handcart", "Handcart / thela", "e", "other"), ("pedestrian", "Person on foot", "r", "pedestrian"),
           ("rider", "Rider (person on a bike or rickshaw)", "t", None), ("other", "Other road vehicle", "o", "other"),
           ("reject", "Not a road user / bad box", "x", None)]
# one line each, shown under an option (and instead of a picture where there is none yet)
HINTS = {"car": "Hatchback, sedan, SUV, taxi", "van": "Hiace, Bolan, Carry van, ambulance van",
         "pickup": "Suzuki Ravi, Shehzore, Hilux and other pickups", "truck": "Goods truck, tanker, dumper",
         "bus": "City bus, Coaster, wagon or minibus", "motorcycle": "Motorbike or scooter, with or without its rider",
         "bicycle": "Bicycle, with or without its rider", "auto_rickshaw": "Enclosed three-wheeler: CNG rickshaw, Sazgar, Tez Raftar",
         "qingqi": "Motorcycle front joined to an open passenger cart", "loader_rickshaw": "Three-wheeler with an open cargo bed",
         "animal_cart": "Cart pulled by a donkey, horse or bull", "tractor": "Farm tractor, alone or pulling a trolley",
         "handcart": "Cart pushed or pulled by a person", "pedestrian": "Person walking or standing on the road or footpath",
         "rider": "The person on a motorbike, bicycle or rickshaw: part of that vehicle", "other": "Any other road vehicle",
         "reject": "Not a road user, or the box is badly off"}
# the detector's raw type -> the option it most likely is (the person corrects it)
GUESS = {"hatchback": "car", "sedan": "car", "suv": "car", "muv": "car", "bus": "bus", "truck": "truck",
         "three_wheeler": "auto_rickshaw", "two_wheeler": "motorcycle", "lcv": "pickup", "mini_bus": "bus",
         "tempo_traveller": "van", "bicycle": "bicycle", "van": "van", "others": "other", "pedestrian": "pedestrian",
         "car": "car", "motorcycle": "motorcycle", "pickup": "pickup", "scooter": "motorcycle",
         "auto_rickshaw": "auto_rickshaw", "cycle_rickshaw": "other", "qingqi": "qingqi",
         "loader_rickshaw": "loader_rickshaw", "donkey_cart": "animal_cart", "tractor_trolley": "tractor"}


def slug(path):
    return re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(os.path.basename(path))[0]).strip("_")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="*")
    ap.add_argument("--per-video", type=int, default=3)
    ap.add_argument("--conf", type=float, default=0.20)
    a = ap.parse_args()
    import cv2
    from ultralytics import YOLO
    videos = a.videos or sorted(glob.glob(os.path.join(ROOT, "data", "pak_road_anomaly", "videos", "*.mp4")))
    os.makedirs(os.path.join(LAB, "frames"), exist_ok=True)
    pp = os.path.join(LAB, "proposals.json")
    props = json.load(open(pp, encoding="utf-8")) if os.path.exists(pp) else {}
    uvh, coco, yw = YOLO(P.weights(P.UVH_MODEL)), YOLO(P.weights("yolo11n.pt")), YOLO(P.weights(P.yw_weights()))
    t0, made = time.time(), 0
    for v in videos:
        cap = cv2.VideoCapture(v)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        if n < 10:
            continue
        for k in np.linspace(0.1 * n, 0.9 * n, a.per_video).astype(int):
            name = "%s_f%05d.jpg" % (slug(v), k)
            if name in props:
                continue
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(k))
            ok, img = cap.read()
            if not ok:
                continue
            bu = uvh.predict(img, conf=a.conf, verbose=False)[0].boxes
            bc = coco.predict(img, conf=a.conf, classes=list(P.COCO), verbose=False)[0].boxes
            f = P.fuse(bu.xyxy.numpy(), bu.conf.numpy(), bu.cls.numpy(), bc.xyxy.numpy(), bc.conf.numpy(), bc.cls.numpy())
            by = yw.predict(img, conf=a.conf, verbose=False)[0].boxes
            f = P.fuse_yw(by.xyxy.numpy(), by.conf.numpy(), by.cls.numpy(), f)
            boxes = [{"id": i, "box": [round(float(x), 1) for x in r[:4]], "conf": round(float(r[4]), 3),
                      "guess": GUESS.get(P.FUSED[int(r[5])], "other")}
                     for i, r in enumerate(sorted(f.tolist(), key=lambda q: (q[1], q[0])))]
            if not boxes:
                continue
            cv2.imwrite(os.path.join(LAB, "frames", name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            props[name] = {"video": os.path.relpath(v, ROOT).replace(os.sep, "/"), "frame": int(k),
                           "time_s": round(k / fps, 2), "w": img.shape[1], "h": img.shape[0], "boxes": boxes}
            made += 1
            if made % 10 == 0:
                json.dump(props, open(pp, "w", encoding="utf-8"))
                print("%d frames, %d boxes so far (%.0f s)" % (len(props), sum(len(q["boxes"]) for q in props.values()),
                                                                time.time() - t0), flush=True)
        cap.release()
    json.dump(props, open(pp, "w", encoding="utf-8"))
    print("done: %d frames, %d boxes to name -> %s" % (len(props), sum(len(q["boxes"]) for q in props.values()), pp))


if __name__ == "__main__":
    main()
