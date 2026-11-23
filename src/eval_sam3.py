"""
src/eval_sam3.py  -  SAM3, asked fifteen road-user names, scored zero-shot on the 600 held-out Dhaka-AI
photos exactly as the detectors were (src/detector_precision.score), at a threshold fixed in advance.

    python -E -P src/eval_sam3.py

SAM3 never saw these photos and nothing is tuned on them: the reported row uses score >= 0.5, the
default in SAM3's own examples. Rows at other thresholds are shown for information only. Before
scoring, one box is kept per object across the fifteen names (the strongest), as a detector would.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import detector_heldout as dh  # noqa: E402
import detector_precision as dp  # noqa: E402
import eval_detector as ed  # noqa: E402
from sam3_merge import strongest  # noqa: E402

TO_COMMON = {"car": "car", "van": "car", "pickup truck": "truck", "truck": "truck", "tractor": "truck", "bus": "bus",
             "motorcycle": "motorcycle", "bicycle": "bicycle", "auto rickshaw": "three_wheeler",
             "motorcycle rickshaw": "three_wheeler", "loader rickshaw": "three_wheeler", "cycle rickshaw": "three_wheeler",
             "donkey cart": "other", "handcart": "other", "person": "pedestrian"}
FIXED = 0.5


def main():
    from PIL import Image
    src = os.path.join(ed.ROOT, "results", "sam3", "partial", "sam3_held.jsonl")
    raw = {}
    for line in open(src, encoding="utf-8"):
        try:
            r = json.loads(line)
            raw[r["img"]] = r["dets"]
        except ValueError:
            pass
    imgs = [p for p in dh.photos() if os.path.basename(p) in raw]
    gts = {os.path.basename(p): ed.labels(p, *Image.open(p).size) for p in imgs}
    print("SAM3 zero-shot on %d of the 600 held-out Dhaka-AI photos" % len(imgs))
    rows = []
    for thr in (FIXED, 0.3, 0.4, 0.6, 0.7):
        dets = {k: [[TO_COMMON[n], s, *b] for n, s, *b in strongest([d for d in v if d[1] >= thr])] for k, v in raw.items()}
        s = dp.score(dets, imgs, gts)
        s["detector"] = "SAM3, score >= %.2f%s" % (thr, " (fixed in advance)" if thr == FIXED else " (information only)")
        rows.append(s)
        print("%-44s found %5.1f%%  named %5.1f%%  real %5.1f%%  F1 %.3f" % (s["detector"], s["found_pct"], s["named_pct"],
                                                                         s["precision_pct"], s["f1"]))
    print("%-44s" % "found / named right, fixed threshold" + "".join("%15s" % g[:14] for g, _ in ed.GROUPS))
    print("%-44s" % "SAM3" + "".join("%15s" % ("%.0f/%.0f" % (g["found_pct"], g["named_pct"])) for g in rows[0]["groups"].values()))
    json.dump(rows, open(os.path.join(ed.ROOT, "results", "sam3", "scores.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
