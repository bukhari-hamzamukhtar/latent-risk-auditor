"""
gpu/yoloworld_sizes.py  -  on a Colab GPU: do the smaller YOLO-World models keep the gain, and can
the vocabulary be baked in so the pipeline's CPU can run it without a text model?

YOLO-World v2 large found more South Asian road users on Dhaka-AI than the pipeline's current
detector. The laptop that runs the pipeline has no GPU, so the size that matters may be small or
medium. For each size this runs the 600 Dhaka photos with the same 16 road-user names, writes the
detections (scored at home by src/detector_precision.py), and saves the model with the names baked
in (yolow_pk_<size>.pt): loading that file needs no CLIP text model, so it runs anywhere Ultralytics
runs.

CHECKPOINTS: one line per photo in /content/out_yws/yw_<size>.jsonl, written the moment it exists;
/content/out_yws/progress.json says where the run is. A run that dies resumes where it stopped.
"""

import glob
import json
import os
import subprocess
import time
import zipfile

T0 = time.time()
OUT = os.environ.get("OUT", "/content/out_yws")
PHOTOS = os.environ.get("PHOTOS", "/content/dhaka_val.zip")       # a zip of photos
SIZES = os.environ.get("SIZES", "s,m,l").split(",")
os.makedirs(OUT, exist_ok=True)


def log(*a):
    print("[%5.0f s]" % (time.time() - T0), *a, flush=True)


def progress(stage, done, total):
    json.dump({"stage": stage, "done": done, "total": total, "seconds": round(time.time() - T0)},
              open(os.path.join(OUT, "progress.json"), "w"))


try:
    import ultralytics  # noqa: F401
except ImportError:
    subprocess.run("pip -q install ultralytics", shell=True, check=True)
subprocess.run("pip -q install 'git+https://github.com/ultralytics/CLIP.git'", shell=True, check=False)
SRC = PHOTOS[:-4]
if not os.path.isdir(SRC):
    zipfile.ZipFile(PHOTOS).extractall(SRC)
IMG = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
dhaka = sorted(p for p in glob.glob(SRC + "/**/*", recursive=True) if p.lower().endswith(IMG))
log("%d Dhaka photos" % len(dhaka))

# the same names as gpu/open_vocab.py, in the same order
NAMES = ["car", "bus", "truck", "pickup truck", "van", "motorcycle", "scooter", "bicycle", "auto rickshaw",
         "cycle rickshaw", "motorcycle rickshaw", "three-wheeler", "loader rickshaw", "donkey cart",
         "tractor trolley", "person"]

from ultralytics import YOLOWorld  # noqa: E402

timing = {}
tp = os.path.join(OUT, "timing.json")
if os.path.exists(tp):
    timing = json.load(open(tp))
for size in SIZES:
    m = YOLOWorld("yolov8%s-worldv2.pt" % size)
    m.set_classes(NAMES)
    jl = os.path.join(OUT, "yw_%s.jsonl" % size)
    done = set()
    if os.path.exists(jl):
        for line in open(jl):
            try:
                done.add(json.loads(line)["img"])
            except ValueError:
                pass
    t, n = time.time(), 0
    with open(jl, "a") as fh:
        for i, p in enumerate(dhaka):
            name = os.path.basename(p)
            if name in done:
                continue
            r = m.predict(p, conf=0.05, imgsz=640, verbose=False)[0].boxes
            dets = [[NAMES[int(c)], round(float(s), 4), *[round(float(v), 1) for v in xy]]
                    for c, s, xy in zip(r.cls.tolist(), r.conf.tolist(), r.xyxy.tolist())]
            fh.write(json.dumps({"img": name, "dets": dets}) + "\n")
            fh.flush()
            n += 1
            if i % 50 == 0:
                progress("yolo-world " + size, i, len(dhaka))
    if n:
        timing[size] = round((time.time() - t) / n, 4)
        json.dump(timing, open(tp, "w"))
    # the vocabulary baked into the weights: no text model needed to run it later
    m.save(os.path.join(OUT, "yolow_pk_%s.pt" % size))
    log("size %s: %d new photos, %.4f s per photo on the GPU" % (size, n, timing.get(size, 0)))
    progress("yolo-world %s done" % size, len(dhaka), len(dhaka))

# check the baked file really runs without set_classes and gives the same boxes
from ultralytics import YOLO  # noqa: E402
b = YOLO(os.path.join(OUT, "yolow_pk_%s.pt" % SIZES[0]))
r = b.predict(dhaka[0], conf=0.05, imgsz=640, verbose=False)[0].boxes
run = {}
for line in open(os.path.join(OUT, "yw_%s.jsonl" % SIZES[0])):
    d = json.loads(line)
    run[d["img"]] = d["dets"]
log("baked check: %d boxes from the baked file, %d in the run, names %s" % (
    len(r), len(run[os.path.basename(dhaka[0])]), sorted(set(b.names.values()))))
progress("all done", len(dhaka), len(dhaka))
log("done")
