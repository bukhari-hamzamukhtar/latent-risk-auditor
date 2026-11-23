"""
gpu/open_vocab.py  -  on a Colab GPU: can a detector that reads vehicle names find South Asian
road users it was never trained on?

Open-vocabulary detectors take the class names as text ("auto rickshaw", "donkey cart") and
need no training on them. Two are tried, both with open weights:
    YOLO-World v2 (large), through Ultralytics
    Grounding DINO (base), through Hugging Face transformers

Inputs, uploaded next to this file:
    /content/dhaka_val.zip   the 600 Dhaka-AI validation photos (scored at home by
                             src/eval_open_vocab.py against their labels)
    /content/pk_frames.zip   frames from Pakistani videos, drawn with both detectors' boxes for a
                             person to look at (no labels exist for them)

CHECKPOINTS: every photo's detections are appended to /content/out_ov/<detector>.jsonl the moment
they exist, and every drawn Pakistani frame is saved as it is made; a run that dies resumes where
it stopped (the runner copies the checkpoints home every 90 s and puts them back on a new VM).
/content/out_ov/progress.json always says what stage it is at.
"""

import glob
import json
import os
import subprocess
import time
import zipfile

T0 = time.time()
OUT = "/content/out_ov"
os.makedirs(os.path.join(OUT, "pk"), exist_ok=True)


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

for z in ("dhaka_val", "pk_frames"):
    if not os.path.isdir("/content/" + z):
        zipfile.ZipFile("/content/%s.zip" % z).extractall("/content/" + z)
if os.path.exists(os.path.join(OUT, "pk.zip")) and not os.listdir(os.path.join(OUT, "pk")):
    zipfile.ZipFile(os.path.join(OUT, "pk.zip")).extractall(OUT)          # resume: frames already drawn
IMG = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
dhaka = sorted(p for p in glob.glob("/content/dhaka_val/**/*", recursive=True) if p.lower().endswith(IMG))
pk = sorted(p for p in glob.glob("/content/pk_frames/**/*", recursive=True) if p.lower().endswith(IMG))
log("%d Dhaka photos, %d Pakistani frames" % (len(dhaka), len(pk)))

# the names given to the detectors, and the audit's common class each one stands for
PROMPTS = {"car": "car", "bus": "bus", "truck": "truck", "pickup truck": "truck", "van": "car",
           "motorcycle": "motorcycle", "scooter": "motorcycle", "bicycle": "bicycle",
           "auto rickshaw": "three_wheeler", "cycle rickshaw": "three_wheeler",
           "motorcycle rickshaw": "three_wheeler", "three-wheeler": "three_wheeler",
           "loader rickshaw": "three_wheeler", "donkey cart": "other", "tractor trolley": "truck",
           "person": "pedestrian"}
NAMES = list(PROMPTS)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

# ---------------------------------------------------------------- YOLO-World
from ultralytics import YOLOWorld  # noqa: E402
yw = YOLOWorld("yolov8l-worldv2.pt")
yw.set_classes(NAMES)


def run_yw(path):
    r = yw.predict(path, conf=0.05, imgsz=640, verbose=False)[0].boxes
    return [[NAMES[int(c)], round(float(p), 4), *[round(float(v), 1) for v in xy]]
            for c, p, xy in zip(r.cls.tolist(), r.conf.tolist(), r.xyxy.tolist())]


# ---------------------------------------------------------------- Grounding DINO
from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor  # noqa: E402
from PIL import Image  # noqa: E402
gid = "IDEA-Research/grounding-dino-base"
proc = AutoProcessor.from_pretrained(gid)
gd = AutoModelForZeroShotObjectDetection.from_pretrained(gid).to("cuda").eval()
TEXT = ". ".join(NAMES) + "."
N_GD = [0]


def run_gd(path):
    im = Image.open(path).convert("RGB")
    W0, H0 = im.size
    s = min(1.0, 1024.0 / max(W0, H0))          # cap the size: the model's memory grows with the picture
    if s < 1.0:
        im = im.resize((int(W0 * s), int(H0 * s)))
    inp = proc(images=im, text=TEXT, return_tensors="pt").to("cuda")
    with torch.inference_mode():
        out = gd(**inp)
    res = proc.post_process_grounded_object_detection(out, inp.input_ids, threshold=0.15, text_threshold=0.15,
                                                      target_sizes=[(H0, W0)])[0]
    del inp, out
    N_GD[0] += 1
    if N_GD[0] % 25 == 0:
        torch.cuda.empty_cache()
    labels = res.get("text_labels", res.get("labels"))
    dets = []
    for lab, sc, box in zip(labels, res["scores"].tolist(), res["boxes"].tolist()):
        lab = str(lab).strip()
        # the phrase can come back partial ("rickshaw"): keep the longest prompt it belongs to
        name = max((n for n in NAMES if lab and (lab in n or n in lab)), key=len, default=None)
        if name:
            dets.append([name, round(float(sc), 4), *[round(float(v), 1) for v in box]])
    return dets


# ---------------------------------------------------------------- the Dhaka photos, one line each
for tag, fn in (("yoloworld", run_yw), ("gdino", run_gd)):
    jl = os.path.join(OUT, tag + ".jsonl")
    done = {}
    if os.path.exists(jl):
        for line in open(jl):
            try:
                d = json.loads(line)
                done[d["img"]] = d["dets"]
            except ValueError:
                pass                                       # a line cut off when the VM died
    t = time.time()
    with open(jl, "a") as fh:
        for i, p in enumerate(dhaka):
            name = os.path.basename(p)
            if name in done:
                continue
            done[name] = fn(p)
            fh.write(json.dumps({"img": name, "dets": done[name]}) + "\n")
            fh.flush()
            if i % 25 == 0:
                progress(tag, len(done), len(dhaka))
    json.dump(done, open(os.path.join(OUT, tag + ".json"), "w"))
    progress(tag + " done", len(done), len(dhaka))
    log("%s: %d photos, %.3f s per photo this run" % (tag, len(done), (time.time() - t) / max(len(dhaka), 1)))

# ---------------------------------------------------------------- Pakistani frames, drawn one by one
COL = {"car": (255, 157, 91), "bus": (250, 139, 167), "truck": (238, 211, 34), "motorcycle": (153, 211, 52),
       "bicycle": (128, 222, 74), "three_wheeler": (36, 191, 251), "pedestrian": (240, 240, 240), "other": (184, 163, 148)}
for i, p in enumerate(pk):
    dst = os.path.join(OUT, "pk", os.path.basename(p))
    if os.path.exists(dst):
        continue
    img = cv2.imread(p)
    panels = []
    for tag, fn, thr in (("YOLO-World", run_yw, 0.25), ("Grounding DINO", run_gd, 0.30)):
        g = img.copy()
        for name, sc, x1, y1, x2, y2 in fn(p):
            if sc < thr:
                continue
            c = COL[PROMPTS[name]]
            cv2.rectangle(g, (int(x1), int(y1)), (int(x2), int(y2)), c, 2)
            cv2.putText(g, "%s %.2f" % (name, sc), (int(x1), max(12, int(y1) - 4)), 0, 0.45, c, 1)
        cv2.putText(g, tag, (8, 22), 0, 0.7, (255, 255, 255), 2)
        panels.append(g)
    cv2.imwrite(dst, np.hstack(panels), [cv2.IMWRITE_JPEG_QUALITY, 82])
    if i % 10 == 9 or i == len(pk) - 1:
        progress("pakistani frames", i + 1, len(pk))
        subprocess.run("cd %s && zip -q -r pk_new.zip pk && mv pk_new.zip pk.zip" % OUT, shell=True, check=False)
progress("all done", len(pk), len(pk))
log("done")
