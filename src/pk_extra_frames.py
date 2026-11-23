"""
src/pk_extra_frames.py  -  more frames from the same Pakistani videos, for pseudo-labels: a frame
every STEP seconds, none within 1.5 s of a frame a person labelled, at most CAP per video.

    python -E -P src/pk_extra_frames.py            # -> data/labels_pk/extra/*.jpg + extra.json

Each extra frame keeps its video's half (pk_mixed_data.half), so a pseudo-labelled frame only ever
trains the fold whose videos it came from, and never reaches the half that fold is scored on.
"""

import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import label_tool as L  # noqa: E402
from pk_mixed_data import half  # noqa: E402

ROOT = os.path.dirname(HERE)
STEP, CAP, AWAY = 4.0, 30, 1.5


def main():
    props = L.load_props()
    labelled = {}
    for fr in props.values():
        labelled.setdefault(fr["video"], []).append(fr.get("time_s", 0))
    out_dir = os.path.join(L.LAB, "extra")
    os.makedirs(out_dir, exist_ok=True)
    index = {}
    for video, times in sorted(labelled.items()):
        cap = cv2.VideoCapture(os.path.join(ROOT, video))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
        want = [t for t in np.arange(1.0, max(dur - 0.5, 1.0), STEP) if min(abs(t - s) for s in times) >= AWAY]
        if len(want) > CAP:
            want = [want[i] for i in np.linspace(0, len(want) - 1, CAP).round().astype(int)]
        stem = os.path.splitext(os.path.basename(video))[0].replace(" ", "_")
        for t in want:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
            ok, img = cap.read()
            if not ok:
                continue
            name = "%s__x%05d.jpg" % (stem, int(round(t * fps)))
            cv2.imwrite(os.path.join(out_dir, name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            index[name] = {"video": video, "time_s": round(float(t), 2), "w": img.shape[1], "h": img.shape[0], "half": half(video)}
        cap.release()
    json.dump(index, open(os.path.join(L.LAB, "extra.json"), "w", encoding="utf-8"), indent=0)
    per = {h: sum(1 for v in index.values() if v["half"] == h) for h in "AB"}
    print("%d extra frames from %d videos (half A %d, half B %d) -> %s" % (len(index), len(labelled), per["A"], per["B"], out_dir))


if __name__ == "__main__":
    main()
