"""
eval_open_vocab.py  -  score the open-vocabulary detectors (gpu/open_vocab.py) on Dhaka-AI.

The detections were made on a Colab GPU and brought home as JSON; this scores them exactly the
way eval_detector.py scores COCO, UVH-26 and their merge (same 600 photos, IoU >= 0.5), at a
few confidence lines, and prints them beside the merged detector the pipeline uses today.

    python -E -P src/eval_open_vocab.py
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_detector as ed  # noqa: E402

ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results", "open_vocab")
# must match gpu/open_vocab.py: the prompt and the audit's common class it stands for
PROMPTS = {"car": "car", "bus": "bus", "truck": "truck", "pickup truck": "truck", "van": "car",
           "motorcycle": "motorcycle", "scooter": "motorcycle", "bicycle": "bicycle",
           "auto rickshaw": "three_wheeler", "cycle rickshaw": "three_wheeler",
           "motorcycle rickshaw": "three_wheeler", "three-wheeler": "three_wheeler",
           "loader rickshaw": "three_wheeler", "donkey cart": "other", "tractor trolley": "truck",
           "person": "pedestrian"}


def evaluate_stored(name, tag, thr, images):
    dets = json.load(open(os.path.join(RES, tag + ".json"), encoding="utf-8"))

    def run(img, path):
        d = dets.get(os.path.basename(path), [])
        return [(PROMPTS[n], s, [x1, y1, x2, y2]) for n, s, x1, y1, x2, y2 in d
                if s >= thr and PROMPTS.get(n) not in ("pedestrian", "other")]
    run.wants_path = True                  # evaluate() then passes each image's path as well
    return ed.evaluate(name, run, images)


def main():
    images = sorted(glob.glob(os.path.join(ed.DATA, "images", "val", "*")))
    res = []
    for tag, label, lines in (("yoloworld", "YOLO-World v2 L", (0.15, 0.25, 0.35)),
                              ("gdino", "Grounding DINO B", (0.25, 0.30, 0.35))):
        if not os.path.exists(os.path.join(RES, tag + ".json")):
            print("no", tag, "results yet")
            continue
        for thr in lines:
            res.append(evaluate_stored("%s, conf >= %.2f" % (label, thr), tag, thr, images))
    old = os.path.join(ROOT, "results", "detector_eval.json")
    if os.path.exists(old):
        res = [r for r in json.load(open(old, encoding="utf-8")) if r["detector"].startswith("Combined")] + res
    json.dump(res, open(os.path.join(RES, "scores.json"), "w", encoding="utf-8"), indent=1)
    head = "%-44s" % "detector" + "".join("%15s" % g["group"][:14] for g in res[0]["groups"]) + "%10s" % "all"
    print("Dhaka-AI validation, %d photos, IoU >= 0.5: found / named right (%%)" % len(images))
    print(head)
    for r in res:
        n = sum(g["n"] for g in r["groups"])
        cells = "".join("%15s" % ("%.0f/%.0f" % (g["found_pct"], g["named_pct"])) for g in r["groups"])
        tot = "%.0f/%.0f" % (100.0 * sum(g["found"] for g in r["groups"]) / n, 100.0 * sum(g["named_right"] for g in r["groups"]) / n)
        print("%-44s%s%10s" % (r["detector"][:44], cells, tot))
    print("->", os.path.join(RES, "scores.json"))


if __name__ == "__main__":
    main()
