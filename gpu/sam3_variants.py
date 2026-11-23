"""
gpu/sam3_variants.py  -  on a Colab GPU: SAM3 on the 176 labelled Pakistani frames in the ways that might
find what it misses, every box saved with where it came from, so src/eval_sam3_variants.py can score
each combination at home.

    full   the whole frame (what SAM3 has always been given)
    tile   four overlapping quarters (each 60% of the width and height), so a vehicle 15 px across in a
           1920 x 1080 frame is not shrunk to 8 px by SAM3's fixed input size; boxes moved back to frame pixels
Each view is asked the fifteen names of gpu/sam3_propose.py plus ten more (EXTRA): other words for the
same road users, and "vehicle" for whatever none of the names fits.

Output: <OUT>/variants.jsonl, one line per frame: {"img", "w", "h", "dets": [[view, name, score, x1, y1, x2, y2], ...]}
(every box with score 0.25 or more), with progress.json; a run that dies resumes. FRAMES picks a share
of the frames (e.g. "0/2" = every other frame from the first) so two GPUs can split the work.
"""

import glob
import json
import os
import subprocess
import sys
import time
import zipfile

T0 = time.time()
OUT = os.environ.get("OUT", "/content/out_s3v")
DATA = "/content/sam3data"
os.makedirs(OUT, exist_ok=True)
PROMPTS = ["car", "van", "pickup truck", "truck", "bus", "motorcycle", "bicycle", "auto rickshaw",
           "motorcycle rickshaw", "loader rickshaw", "cycle rickshaw", "donkey cart", "tractor", "handcart", "person"]
EXTRA = ["motorbike", "scooter", "rickshaw", "tuk tuk", "minibus", "SUV", "jeep", "lorry", "three-wheeler", "vehicle"]
ALL = PROMPTS + EXTRA
CHUNK = 5
PART, OF = [int(x) for x in os.environ.get("FRAMES", "0/1").split("/")]


def log(*a):
    print("[%6.0f s]" % (time.time() - T0), *a, flush=True)


def progress(stage, **kw):
    json.dump(dict(stage=stage, seconds=round(time.time() - T0), **kw), open(os.path.join(OUT, "progress.json"), "w"))


progress("installing")
subprocess.run([sys.executable, "-m", "pip", "-q", "install", "-U", "transformers", "accelerate"], check=False)
import torch  # noqa: E402
from PIL import Image  # noqa: E402
from transformers import Sam3Model, Sam3Processor  # noqa: E402

tok = os.environ["HF_TOKEN"]
progress("loading SAM3")
model = Sam3Model.from_pretrained("facebook/sam3", token=tok).to("cuda").eval()
proc = Sam3Processor.from_pretrained("facebook/sam3", token=tok)
TEXT = [proc(text=ALL[i:i + CHUNK], return_tensors="pt", padding=True).to("cuda") for i in range(0, len(ALL), CHUNK)]
log("SAM3 loaded on", torch.cuda.get_device_name(0))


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
        for i, t in zip(range(0, len(ALL), CHUNK), TEXT):
            names = ALL[i:i + CHUNK]
            o = model(vision_embeds=widen(vis, len(names)), input_ids=t["input_ids"], attention_mask=t["attention_mask"])
            res = proc.post_process_instance_segmentation(o, threshold=0.25, mask_threshold=0.5, target_sizes=size * len(names))
            for name, r in zip(names, res):
                for box, sc in zip(r["boxes"].float().tolist(), r["scores"].float().tolist()):
                    out.append([name, round(float(sc), 4), *[float(v) for v in box]])
    return out


def tiles(w, h, frac=0.6):
    tw, th = int(w * frac), int(h * frac)
    return [(x, y, x + tw, y + th) for y in (0, h - th) for x in (0, w - tw)]


src = os.path.join(DATA, "pk")
if not os.path.isdir(src):
    zipfile.ZipFile(os.path.join(DATA, "frames.zip")).extractall(src)
imgs = sorted(p for p in glob.glob(src + "/**/*", recursive=True) if p.lower().endswith((".jpg", ".jpeg", ".png")))
imgs = imgs[PART::OF]
jl = os.path.join(OUT, "variants.jsonl")
done = set()
if os.path.exists(jl):
    for line in open(jl):
        try:
            done.add(json.loads(line)["img"])
        except ValueError:
            pass
t, n = time.time(), 0
with open(jl, "a") as fh:
    for p in imgs:
        name = os.path.basename(p)
        if name in done:
            continue
        img = Image.open(p).convert("RGB")
        w, h = img.size
        dets = [["full", *d[:2], *[round(v, 1) for v in d[2:]]] for d in sam3(img)]
        for (x1, y1, x2, y2) in tiles(w, h):
            for d in sam3(img.crop((x1, y1, x2, y2))):
                dets.append(["tile", d[0], d[1], round(d[2] + x1, 1), round(d[3] + y1, 1), round(d[4] + x1, 1), round(d[5] + y1, 1),
                             x1, y1, x2, y2])
        fh.write(json.dumps({"img": name, "w": w, "h": h, "dets": dets}) + "\n")
        fh.flush()
        n += 1
        progress("variants", done=len(done) + n, total=len(imgs), s_per_image=round((time.time() - t) / n, 2))
        if n % 20 == 0:
            torch.cuda.empty_cache()
progress("all done", done=len(done) + n, total=len(imgs))
log("done: %d frames, %.1f s each" % (n, (time.time() - t) / max(n, 1)))
