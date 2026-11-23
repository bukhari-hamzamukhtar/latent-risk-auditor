"""
gpu/sam3_propose.py  -  on a Colab GPU: SAM3 (facebook/sam3, gated; needs HF_TOKEN in the environment)
finds every road user it can name, in two sets of pictures.

SAM3 takes a short text ("auto rickshaw") and returns a box and an outline for every matching object.
Fifteen names are asked per picture (PROMPTS). Two sets, in this order:
    pk     the Pakistani labelling frames (/content/sam3data/frames.zip): boxes the detector missed
           become new proposals in src/label_tool.py, so the person draws fewer by hand
    held   the 600 held-out Dhaka-AI photos (/content/sam3data/dhaka_train600.zip): scored at home
           by src/eval_sam3.py at a fixed threshold, against the zero-shot and fine-tuned detectors
Every box with score 0.25 or more is kept: [name, score, x1, y1, x2, y2] in pixels.

CHECKPOINTS: one JSON line per picture in /content/out_sam3/sam3_<set>.jsonl, written as it is made;
/content/out_sam3/progress.json says where the run is. A run that dies resumes where it stopped.
"""

import glob
import json
import os
import subprocess
import sys
import time
import zipfile

T0 = time.time()
OUT = os.environ.get("OUT", "/content/out_sam3")
DATA = "/content/sam3data"
os.makedirs(OUT, exist_ok=True)
PROMPTS = ["car", "van", "pickup truck", "truck", "bus", "motorcycle", "bicycle", "auto rickshaw",
           "motorcycle rickshaw", "loader rickshaw", "cycle rickshaw", "donkey cart", "tractor", "handcart", "person"]
CHUNK = int(os.environ.get("CHUNK", 5))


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
log("GPU:", torch.cuda.get_device_name(0))
progress("loading SAM3")
model = Sam3Model.from_pretrained("facebook/sam3", token=tok).to("cuda").eval()
proc = Sam3Processor.from_pretrained("facebook/sam3", token=tok)
log("SAM3 loaded")


# The image encoder is most of SAM3's cost, and the first version ran it once per name (15 times a
# picture: 32 s a picture on a T4). Now each picture is encoded once and that one encoding is shared
# by every name (the model takes vision_embeds), under half precision unless FP32 is set.
TEXT = [proc(text=PROMPTS[i:i + CHUNK], return_tensors="pt", padding=True).to("cuda") for i in range(0, len(PROMPTS), CHUNK)]
HALF = not os.environ.get("FP32")


def widen(vis, k):
    """One image's encoder output, repeated (a view, no copy) for k names at once."""
    out = {}
    for key, v in vis.items():
        if torch.is_tensor(v):
            out[key] = v.expand(k, *v.shape[1:])
        elif isinstance(v, (tuple, list)):
            out[key] = tuple(t.expand(k, *t.shape[1:]) if torch.is_tensor(t) else t for t in v)
        else:
            out[key] = v
    return type(vis)(**out)


def detect(img):
    out = []
    im = proc(images=img, return_tensors="pt").to("cuda")
    size = im["original_sizes"].tolist()
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16, enabled=HALF):
        vis = model.get_vision_features(pixel_values=im["pixel_values"])
        for i, t in zip(range(0, len(PROMPTS), CHUNK), TEXT):
            names = PROMPTS[i:i + CHUNK]
            o = model(vision_embeds=widen(vis, len(names)), input_ids=t["input_ids"], attention_mask=t["attention_mask"])
            res = proc.post_process_instance_segmentation(o, threshold=0.25, mask_threshold=0.5, target_sizes=size * len(names))
            for name, r in zip(names, res):
                for box, sc in zip(r["boxes"].float().tolist(), r["scores"].float().tolist()):
                    out.append([name, round(float(sc), 4), *[round(float(v), 1) for v in box]])
    return out


IMG = (".jpg", ".jpeg", ".png")
# SETS="tag:archive.zip,..." picks the picture sets; the default is the labelling frames and the held-out photos
SETS = [x.split(":") for x in os.environ.get("SETS", "pk:frames.zip,held:dhaka_train600.zip").split(",")]
for tag, z in SETS:
    src = os.path.join(DATA, tag)
    if not os.path.isdir(src):
        zipfile.ZipFile(os.path.join(DATA, z)).extractall(src)
    imgs = sorted(p for p in glob.glob(src + "/**/*", recursive=True) if p.lower().endswith(IMG))
    jl = os.path.join(OUT, "sam3_%s.jsonl" % tag)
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
            fh.write(json.dumps({"img": name, "dets": detect(Image.open(p).convert("RGB"))}) + "\n")
            fh.flush()
            n += 1
            if n % 5 == 0:
                progress(tag, done=len(done) + n, total=len(imgs), s_per_image=round((time.time() - t) / n, 2))
            if n % 50 == 0:
                torch.cuda.empty_cache()
    log("%s: %d pictures, %.2f s each" % (tag, len(imgs), (time.time() - t) / max(n, 1)))
progress("all done")
log("done")
