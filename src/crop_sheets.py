"""
src/crop_sheets.py  -  contact sheets of numbered crops, so a reviewer can name many boxes from one picture.

    python -E -P src/crop_sheets.py <boxes.json> <out_dir> [--per 40]

boxes.json: [{"id": ..., "img": <path>, "box": [x1, y1, x2, y2], "say": <short text>}, ...]
Each crop is cut with a margin around the box (the box itself drawn in), scaled to a fixed cell,
and numbered; the sheet's index maps the numbers back to the ids (<out_dir>/sheets.json).
"""

import json
import os
import sys

import cv2
import numpy as np

CELL, PER_ROW = 150, 8


def crop(img, box, pad=0.35):
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    m = max(bw, bh) * pad + 6
    X1, Y1, X2, Y2 = int(max(0, x1 - m)), int(max(0, y1 - m)), int(min(w, x2 + m)), int(min(h, y2 + m))
    c = img[Y1:Y2, X1:X2].copy()
    cv2.rectangle(c, (int(x1 - X1), int(y1 - Y1)), (int(x2 - X1), int(y2 - Y1)), (0, 255, 255), 1)
    s = CELL / max(c.shape[:2])
    c = cv2.resize(c, (max(1, int(c.shape[1] * s)), max(1, int(c.shape[0] * s))),
                   interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
    cell = np.full((CELL + 18, CELL, 3), 30, np.uint8)
    cell[18 + (CELL - c.shape[0]) // 2:18 + (CELL - c.shape[0]) // 2 + c.shape[0], (CELL - c.shape[1]) // 2:(CELL - c.shape[1]) // 2 + c.shape[1]] = c
    return cell


def main():
    items = json.load(open(sys.argv[1], encoding="utf-8"))
    out = sys.argv[2]
    per = int(sys.argv[sys.argv.index("--per") + 1]) if "--per" in sys.argv else 40
    os.makedirs(out, exist_ok=True)
    cache, index = {}, []
    for s in range(0, len(items), per):
        chunk = items[s:s + per]
        cells = []
        for k, it in enumerate(chunk):
            if it["img"] not in cache:
                cache = {it["img"]: cv2.imread(it["img"])}
            c = crop(cache[it["img"]], it["box"])
            cv2.putText(c, "%d %s" % (k + 1, it.get("say", ""))[:22], (3, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
            cells.append(c)
        while len(cells) % PER_ROW:
            cells.append(np.full_like(cells[0], 30))
        rows = [np.hstack(cells[i:i + PER_ROW]) for i in range(0, len(cells), PER_ROW)]
        sheet = np.vstack(rows)
        name = "sheet_%03d.jpg" % (s // per + 1)
        cv2.imwrite(os.path.join(out, name), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
        index.append({"sheet": name, "ids": [it["id"] for it in chunk]})
    json.dump(index, open(os.path.join(out, "sheets.json"), "w", encoding="utf-8"), indent=0)
    print("%d crops -> %d sheets in %s" % (len(items), len(index), out))


if __name__ == "__main__":
    main()
