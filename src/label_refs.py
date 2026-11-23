"""
src/label_refs.py  -  one reference picture per label option, for src/label_tool.py to show beside each
choice, cut from footage like the footage being labelled.

    python -E -P src/label_refs.py candidates          # -> data/labels_pk/refs/candidates/ and sheet.jpg
    python -E -P src/label_refs.py pick car=d2 qingqi=p0 ...   # keep those -> refs/<key>.jpg, refs.json

Candidates come from two places. d<N>: Dhaka-AI photos, cut around boxes a person labelled (car,
van, pickup, truck, bus, motorcycle, bicycle, CNG-type auto rickshaw, handcart), the largest ones
that do not touch the photo's edge. p<N>: the Pakistani frames of data/labels_pk/proposals.json, cut
around boxes the detector named (qingqi, loader rickshaw, donkey cart, tractor, person on foot and
the rest), the most confident first; these are checked by eye before being kept. A picture from an
image search was the first idea, but Wikimedia Commons is unreachable from this network and search
results are mostly copyrighted; these also show road users from the camera angles being labelled.
The tool adds the person's own confirmed crops beside each reference as labelling goes on.
"""

import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_detector as ed  # noqa: E402

ROOT = os.path.dirname(HERE)
LAB = os.path.join(ROOT, "data", "labels_pk")
REFS = os.path.join(LAB, "refs")
CAND = os.path.join(REFS, "candidates")
FROM_DHAKA = {"car": {"car", "suv", "taxi"}, "van": {"van", "minivan"}, "pickup": {"pickup"}, "truck": {"truck"},
              "bus": {"bus", "minibus"}, "motorcycle": {"motorbike"}, "bicycle": {"bicycle"},
              "auto_rickshaw": {"three wheelers (CNG)"}, "handcart": {"wheelbarrow"}}
FROM_PK = ["car", "van", "pickup", "truck", "bus", "motorcycle", "bicycle", "auto_rickshaw", "qingqi",
           "loader_rickshaw", "animal_cart", "tractor", "handcart", "pedestrian"]
PER = 4


def cut(img, box, margin=0.15, width=360):
    x1, y1, x2, y2 = box
    mx, my = (x2 - x1) * margin, (y2 - y1) * margin
    c = img.crop((max(0, x1 - mx), max(0, y1 - my), min(img.width, x2 + mx), min(img.height, y2 + my)))
    if c.width > width:
        c = c.resize((width, int(c.height * width / c.width)))
    return c.convert("RGB")


def candidates():
    from PIL import Image, ImageDraw
    os.makedirs(CAND, exist_ok=True)
    meta = {}
    # Dhaka-AI: the largest labelled boxes clear of the edge
    pool = {k: [] for k in FROM_DHAKA}
    for p in sorted(glob.glob(os.path.join(ed.DATA, "images", "*", "*"))):
        w = h = 1024
        for raw, (x1, y1, x2, y2) in ed.labels(p, w, h):
            for key, raws in FROM_DHAKA.items():
                if raw in raws and x1 > 8 and y1 > 8 and x2 < w - 8 and y2 < h - 8:
                    pool[key].append(((x2 - x1) * (y2 - y1), p, [x1, y1, x2, y2]))
    for key, items in pool.items():
        items.sort(key=lambda t: -t[0])
        seen = set()
        for area, p, box in items:
            if len([m for m in meta.get(key, []) if m["from"] == "d"]) >= PER:
                break
            if p in seen:
                continue
            seen.add(p)
            n = len([m for m in meta.get(key, []) if m["from"] == "d"])
            cut(Image.open(p), box).save(os.path.join(CAND, "%s_d%d.jpg" % (key, n)), quality=90)
            meta.setdefault(key, []).append({"id": "d%d" % n, "from": "d", "source": "Dhaka-AI " + os.path.basename(p), "box": box})
    # the Pakistani frames: what the detector named, most confident first
    props = json.load(open(os.path.join(LAB, "proposals.json"), encoding="utf-8"))
    pk = {k: [] for k in FROM_PK}
    for name, fr in props.items():
        for b in fr["boxes"]:
            x1, y1, x2, y2 = b["box"]
            if b["guess"] in pk and (x2 - x1) > 40 and (y2 - y1) > 40:
                pk[b["guess"]].append((b["conf"], name, b["box"]))
    for key, items in pk.items():
        items.sort(key=lambda t: -t[0])
        seen = set()
        n = 0
        for conf, name, box in items:
            if n >= PER:
                break
            if name in seen:
                continue
            seen.add(name)
            cut(Image.open(os.path.join(LAB, "frames", name)), box).save(os.path.join(CAND, "%s_p%d.jpg" % (key, n)), quality=90)
            meta.setdefault(key, []).append({"id": "p%d" % n, "from": "p", "source": name, "box": box})
            n += 1
    json.dump(meta, open(os.path.join(CAND, "candidates.json"), "w", encoding="utf-8"), indent=1)
    # one sheet: a row per option, Dhaka candidates then Pakistani ones
    W, H, cols = 170, 125, 2 * PER
    keys = [k for k in FROM_PK if k in meta]
    sheet = Image.new("RGB", (120 + cols * (W + 4), len(keys) * (H + 4)), "white")
    d = ImageDraw.Draw(sheet)
    for r, key in enumerate(keys):
        d.text((4, r * (H + 4) + H // 2), key, fill="black")
        for c, m in enumerate(meta[key][:cols]):
            im = Image.open(os.path.join(CAND, "%s_%s.jpg" % (key, m["id"])))
            im.thumbnail((W, H))
            x, y = 120 + c * (W + 4), r * (H + 4)
            sheet.paste(im, (x, y))
            d.rectangle((x, y, x + 22, y + 13), fill="black")
            d.text((x + 2, y + 1), m["id"], fill="yellow")
    sheet.save(os.path.join(CAND, "sheet.jpg"), quality=85)
    print("->", os.path.join(CAND, "sheet.jpg"), {k: len(v) for k, v in meta.items()})


def pick(choices):
    import shutil
    meta = json.load(open(os.path.join(CAND, "candidates.json"), encoding="utf-8"))
    refs = {}
    for c in choices:
        key, cid = c.split("=")
        m = next(x for x in meta[key] if x["id"] == cid)
        shutil.copy(os.path.join(CAND, "%s_%s.jpg" % (key, cid)), os.path.join(REFS, key + ".jpg"))
        refs[key] = {"source": m["source"]}
    json.dump(refs, open(os.path.join(REFS, "refs.json"), "w", encoding="utf-8"), indent=1)
    print("kept", len(refs), "reference pictures:", ", ".join(refs))


if __name__ == "__main__":
    candidates() if sys.argv[1] == "candidates" else pick(sys.argv[2:])
