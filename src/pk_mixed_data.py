"""
src/pk_mixed_data.py  -  the Pakistani frames a person finished in src/label_tool.py, from the videos of
half A only, as YOLO training data in the Dhaka-AI model's 10 classes -> <scratchpad>/pk_train.zip.

    python -E -P src/pk_mixed_data.py

The videos are split once, by a hash of their file name (half() below), never by frame: frames of one
video look alike, so a test frame from a training video would flatter the model. Half A trains (with
the Dhaka-AI photos, gpu/finetune_dhaka.py), half B is only ever scored (src/eval_pk.py --half B).
Pakistani names go to the nearest Dhaka-AI class: an enclosed auto rickshaw to cng, a qingqi or a
loader rickshaw to the open auto_rickshaw, donkey carts and handcarts to cart; people, riders and
'other' are not trained on (the model has no person class; COCO finds people).
"""

import hashlib
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import label_tool as L  # noqa: E402

SP = os.environ.get("SCRATCH", r"C:\Users\HAMZAB~1\AppData\Local\Temp\claude\4fb57ee76a7c4619\4e8f521a-502d-4b2c-995c-61638169d05d\scratchpad")
TO_DHAKA10 = {"car": 0, "van": 0, "bus": 1, "pickup": 2, "truck": 2, "tractor": 2, "motorcycle": 3, "bicycle": 4,
              "auto_rickshaw": 5, "qingqi": 6, "loader_rickshaw": 6, "animal_cart": 9, "handcart": 9}


def half(video):
    return "A" if int(hashlib.md5(video.encode()).hexdigest(), 16) % 2 == 0 else "B"


def main():
    props = L.load_props()
    dec, done, new, hist = L.replay()
    z = os.path.join(SP, "pk_train.zip")
    frames = boxes = 0
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
        for name, fr in props.items():
            if half(fr["video"]) != "A" or name not in done or not all((name, str(b["id"])) in dec for b in fr["boxes"]):
                continue
            rows = []
            for (fn, b), r in dec.items():
                if fn != name or r["label"] not in TO_DHAKA10:
                    continue
                x1, y1, x2, y2 = r["box"]
                rows.append("%d %.6f %.6f %.6f %.6f" % (TO_DHAKA10[r["label"]], (x1 + x2) / 2 / fr["w"], (y1 + y2) / 2 / fr["h"],
                                                        (x2 - x1) / fr["w"], (y2 - y1) / fr["h"]))
            f.write(os.path.join(L.LAB, "frames", name), "images/" + name)
            f.writestr("labels/" + name.rsplit(".", 1)[0] + ".txt", "\n".join(rows) + ("\n" if rows else ""))
            frames += 1
            boxes += len(rows)
    print("half A: %d finished frames, %d boxes -> %s" % (frames, boxes, z))


if __name__ == "__main__":
    main()
