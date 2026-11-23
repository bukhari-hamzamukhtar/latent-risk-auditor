"""
gpu/detect_remote.py  -  on a borrowed GPU (Colab or Kaggle): the road users in one video, for
src/remote_detect.py, which starts it and brings the boxes home.

Every STRIDE-th frame is read. SAM3 is asked the fifteen road-user names of gpu/sam3_propose.py (each
frame encoded once and shared by every name, half precision: about 1.8 s a frame on a T4). When a
fine-tuned YOLO is given (MODEL), it runs on the same frame. The boxes go home raw, one JSON line per frame:
    {"frame": k, "sam3": [[name, score, x1, y1, x2, y2], ...], "yolo": [[class, conf, x1, y1, x2, y2], ...]}
in <OUT>/detections.jsonl; the laptop fuses them, tracks them and turns them into metres. A run that
dies resumes after the last frame written; <OUT>/progress.json says where it is.

Settings (environment, or constants a builder puts above this text on Kaggle):
    VIDEO   the video's file name, found in /content/ftdata or under /kaggle/input
    MODEL   a YOLO .pt beside it (optional)        STRIDE  every n-th frame (default 5)
    OUT     where the results go                   HF_TOKEN  SAM3 is gated on Hugging Face
"""

import glob
import json
import os
import subprocess
import sys
import time

T0 = time.time()
VIDEO = globals().get("VIDEO", os.environ.get("VIDEO", ""))
MODEL = globals().get("MODEL", os.environ.get("MODEL", ""))
STRIDE = int(globals().get("STRIDE", os.environ.get("STRIDE", 5)))
OUT = globals().get("OUT", os.environ.get("OUT", "/kaggle/working"))
TOKEN = globals().get("HF_TOKEN", os.environ.get("HF_TOKEN", ""))
os.makedirs(OUT, exist_ok=True)
PROMPTS = ["car", "van", "pickup truck", "truck", "bus", "motorcycle", "bicycle", "auto rickshaw",
           "motorcycle rickshaw", "loader rickshaw", "cycle rickshaw", "donkey cart", "tractor", "handcart", "person"]
CHUNK = 5


def log(*a):
    print("[%6.0f s]" % (time.time() - T0), *a, flush=True)


def progress(stage, **kw):
    json.dump(dict(stage=stage, seconds=round(time.time() - T0), **kw), open(os.path.join(OUT, "progress.json"), "w"))


def find(name):
    for p in ["/content/ftdata/" + name] + glob.glob("/kaggle/input/**/" + name, recursive=True):
        if os.path.exists(p):
            return p
    raise SystemExit("not found: " + name)


progress("installing")
subprocess.run([sys.executable, "-m", "pip", "-q", "install", "-U", "transformers", "accelerate"], check=False)
if MODEL:
    try:
        import ultralytics  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "-q", "install", "ultralytics"], check=True)
import cv2  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402
from transformers import Sam3Model, Sam3Processor  # noqa: E402

video = find(VIDEO)
log("GPU:", torch.cuda.get_device_name(0), "video:", video)
progress("loading SAM3")
model = Sam3Model.from_pretrained("facebook/sam3", token=TOKEN).to("cuda").eval()
proc = Sam3Processor.from_pretrained("facebook/sam3", token=TOKEN)
TEXT = [proc(text=PROMPTS[i:i + CHUNK], return_tensors="pt", padding=True).to("cuda") for i in range(0, len(PROMPTS), CHUNK)]
yolo = None
if MODEL:
    from ultralytics import YOLO
    yolo = YOLO(find(MODEL))


def widen(vis, k):
    out = {}
    for key, v in vis.items():
        if torch.is_tensor(v):
            out[key] = v.expand(k, *v.shape[1:])
        elif isinstance(v, (tuple, list)):
            out[key] = tuple(t.expand(k, *t.shape[1:]) if torch.is_tensor(t) else t for t in v)
        else:
            out[key] = v
    return type(vis)(**out)


def sam3(img):
    out = []
    im = proc(images=img, return_tensors="pt").to("cuda")
    size = im["original_sizes"].tolist()
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        vis = model.get_vision_features(pixel_values=im["pixel_values"])
        for i, t in zip(range(0, len(PROMPTS), CHUNK), TEXT):
            names = PROMPTS[i:i + CHUNK]
            o = model(vision_embeds=widen(vis, len(names)), input_ids=t["input_ids"], attention_mask=t["attention_mask"])
            res = proc.post_process_instance_segmentation(o, threshold=0.25, mask_threshold=0.5, target_sizes=size * len(names))
            for name, r in zip(names, res):
                for box, sc in zip(r["boxes"].float().tolist(), r["scores"].float().tolist()):
                    out.append([name, round(float(sc), 4), *[round(float(v), 1) for v in box]])
    return out


jl = os.path.join(OUT, "detections.jsonl")
done = set()
if os.path.exists(jl):
    for line in open(jl):
        try:
            done.add(json.loads(line)["frame"])
        except ValueError:
            pass
cap = cv2.VideoCapture(video)
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
want = (total + STRIDE - 1) // STRIDE if total else None
log("frames %d, every %d-th: %s to do, %d already done" % (total, STRIDE, want, len(done)))
k, n, t = 0, 0, time.time()
with open(jl, "a") as fh:
    while True:
        if k % STRIDE or k in done:
            if not cap.grab():
                break
            k += 1
            continue
        ok, bgr = cap.read()
        if not ok:
            break
        rec = {"frame": k, "w": bgr.shape[1], "h": bgr.shape[0],
               "sam3": sam3(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))}
        if yolo is not None:
            b = yolo.predict(bgr, conf=0.05, imgsz=1024, verbose=False, device=0)[0].boxes
            rec["yolo"] = [[yolo.names[int(c)], round(float(s), 4), *[round(float(v), 1) for v in xy]]
                           for c, s, xy in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]
        fh.write(json.dumps(rec) + "\n")
        fh.flush()
        n += 1
        k += 1
        if n % 5 == 0:
            progress("detecting", done=len(done) + n, total=want, s_per_frame=round((time.time() - t) / n, 2))
        if n % 50 == 0:
            torch.cuda.empty_cache()
log("%d frames in %.0f s" % (n, time.time() - t))
progress("all done", done=len(done) + n, total=want)
log("done")
