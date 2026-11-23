"""
src/detector_heldout.py  -  check the chosen detector rule on photos it was not chosen on.

    python -E -P src/detector_heldout.py prepare   # draw the photos, zip them, run the current detector
    python -E -P gpu/run_gpu.py ywt                # YOLO-World on them, on a Colab GPU
    python -E -P src/detector_heldout.py score

The rule (YOLO-World boxes at conf >= 0.25, the current detector's boxes where YOLO-World found
nothing, and the current detector's name where it says three-wheeler or motorcycle) was picked among
about a dozen variants on the 600 Dhaka-AI validation photos, so its score there flatters it a little.
Dhaka-AI's training photos are new to every detector involved (YOLO-World and COCO never saw Dhaka,
UVH-26 was trained in Bengaluru), so 600 of them, drawn once with seed 0, give a fair second look.
Nothing is tuned here: the rule and its threshold are fixed before these photos are scored.
"""

import glob
import json
import os
import random
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import detector_precision as dp  # noqa: E402
import eval_detector as ed  # noqa: E402

N = 600
LIST = os.path.join(dp.RES, "heldout_photos.txt")
SP = os.environ.get("SCRATCH", r"C:\Users\HAMZAB~1\AppData\Local\Temp\claude\4fb57ee76a7c4619\4e8f521a-502d-4b2c-995c-61638169d05d\scratchpad")
THR = 0.25                                        # fixed on the validation photos
WHEELS = ("three_wheeler", "motorcycle")          # names taken from the current detector, fixed likewise


def photos():
    if os.path.exists(LIST):
        return [os.path.join(ed.DATA, "images", "train", n) for n in open(LIST, encoding="utf-8").read().splitlines() if n.strip()]
    pick = sorted(random.Random(0).sample(sorted(glob.glob(os.path.join(ed.DATA, "images", "train", "*"))), N))
    open(LIST, "w", encoding="utf-8").write("\n".join(os.path.basename(p) for p in pick))
    return pick


def prepare():
    imgs = photos()
    z = os.path.join(SP, "dhaka_train600.zip")
    if not os.path.exists(z):
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
            for p in imgs:
                f.write(p, os.path.basename(p))
    print("photos zipped ->", z, flush=True)
    dp.combined_boxes(imgs, cache="combined_train.json")


def score():
    from PIL import Image
    imgs = photos()
    gts = {os.path.basename(p): ed.labels(p, *Image.open(p).size) for p in imgs}
    cur = dp.combined_boxes(imgs, cache="combined_train.json")
    runs = [("current (UVH-26 + COCO)", cur)]
    for size, label in (("l", "large"), ("m", "medium"), ("s", "small")):
        d = dp.stored_size(size, THR, folder="yoloworld_train", n=len(imgs))
        if d is not None:
            runs += [("YOLO-World %s, conf >= %.2f" % (label, THR), d),
                     ("the rule, with YOLO-World %s" % label, dp.relabel(d, cur, WHEELS))]
    out = []
    print("Dhaka-AI TRAINING photos (held out from the choice), %d photos, IoU >= 0.5" % len(imgs))
    print("%-40s %6s %6s %6s %6s %7s" % ("detector", "found", "named", "prec", "F1", "boxes"))
    for label, d in runs:
        s = dp.score(d, imgs, gts)
        s["detector"] = label
        out.append(s)
        print("%-40s %5.1f%% %5.1f%% %5.1f%% %6.3f %7d" % (label, s["found_pct"], s["named_pct"], s["precision_pct"], s["f1"], s["boxes"]))
    print()
    print("%-40s" % "found / named right" + "".join("%15s" % g[:14] for g, _ in ed.GROUPS))
    for s in out:
        print("%-40s" % s["detector"][:40] + "".join("%15s" % ("%.0f/%.0f" % (v["found_pct"], v["named_pct"])) for v in s["groups"].values()))
    json.dump(out, open(os.path.join(dp.RES, "heldout.json"), "w", encoding="utf-8"), indent=1)
    print("->", os.path.join(dp.RES, "heldout.json"))


if __name__ == "__main__":
    {"prepare": prepare, "score": score}[sys.argv[1]]()
