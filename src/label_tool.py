"""
src/label_tool.py  -  name the road users in Pakistani frames, one key press each.

    python -E -P src/label_tool.py              # opens http://127.0.0.1:8766 in the browser
    python -E -P src/label_tool.py export       # -> data/labels_pk/yolo/: images, YOLO labels, data.yaml

Frames and proposed boxes come from src/label_prepare.py, reference pictures from src/label_refs.py.
The person sees one proposed box at a time, cut out large with its surroundings, and the whole frame
below it with the box marked; beside it, every option with its reference picture, a one-line hint and
the person's own confirmed examples. One key names it (the detector's guess is highlighted and Enter
keeps it), X rejects a box that is not a road user, Backspace undoes. When every box of a frame is
named, the whole frame is shown with all its boxes and the person drags a box around anything missed.

Every decision is appended to data/labels_pk/answers.jsonl the moment it is made, and the newest
decision about a box wins, so nothing is lost if the page or the laptop closes; reopening carries on
where it stopped.
"""

import collections
import io
import json
import os
import sys
import threading
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from label_prepare import HINTS, LAB, OPTIONS  # noqa: E402

ANS = os.path.join(LAB, "answers.jsonl")
REFS = os.path.join(LAB, "refs")
KEYS = [o[0] for o in OPTIONS]
LOCK = threading.Lock()
COLOURS = {"car": "#4f8bd6", "van": "#3aa6b9", "pickup": "#8a6fd1", "truck": "#d18a2c", "bus": "#c0508a",
           "motorcycle": "#59a14f", "bicycle": "#8cc152", "auto_rickshaw": "#e3b505", "qingqi": "#f28e2b",
           "loader_rickshaw": "#b07aa1", "animal_cart": "#9c755f", "tractor": "#e15759", "handcart": "#bab0ac",
           "pedestrian": "#ffffff", "rider": "#cccccc", "other": "#76b7b2", "reject": "#ff3b30"}


def load_props():
    return json.load(open(os.path.join(LAB, "proposals.json"), encoding="utf-8"))


def replay():
    """answers.jsonl -> (box decisions {(frame, box_id): record}, frames checked, new boxes per frame, history)."""
    hist = []
    if os.path.exists(ANS):
        for line in open(ANS, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("undo"):
                if hist:
                    hist.pop()
            else:
                hist.append(r)
    dec, done, new = {}, set(), collections.defaultdict(dict)
    for r in hist:
        if r.get("frame_done"):
            done.add(r["frame"])
        else:
            dec[(r["frame"], str(r["box_id"]))] = r
            if str(r["box_id"]).startswith("n"):
                new[r["frame"]][str(r["box_id"])] = r
    return dec, done, new, hist


def append(rec):
    with LOCK:
        with open(ANS, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(rec, t=round(time.time(), 2))) + "\n")


WHEELS = {"motorcycle", "bicycle", "qingqi", "auto_rickshaw", "loader_rickshaw", "animal_cart"}


def under(box, others):
    """The two- or three-wheeler a person box sits on, if any: at least 30% of the person inside the
    vehicle's box and the person's middle within its width (a rider, or someone standing beside it;
    the person decides, the tool only stops it being missed)."""
    x1, y1, x2, y2 = box
    cx, area = (x1 + x2) / 2, max(1e-6, (x2 - x1) * (y2 - y1))
    best = None
    for o in others:
        if o["label"] not in WHEELS:
            continue
        a1, b1, a2, b2 = o["box"]
        share = max(0, min(x2, a2) - max(x1, a1)) * max(0, min(y2, b2) - max(y1, b1)) / area
        if share >= 0.3 and a1 <= cx <= a2 and (best is None or share > best[0]):
            best = (share, o)
    return best[1] if best else None


def next_item(props):
    dec, done, new, hist = replay()
    names = list(props)
    total = sum(len(f["boxes"]) for f in props.values())
    named = sum(1 for (fr, b) in dec if not b.startswith("n"))
    base = {"boxes_done": named, "boxes_total": total, "frames_done": len(done), "frames_total": len(names),
            "added": sum(len(v) for v in new.values()), "can_undo": bool(hist)}
    for i, name in enumerate(names):
        fr = props[name]
        for b in fr["boxes"]:
            if (name, str(b["id"])) not in dec:
                k = sum(1 for q in fr["boxes"] if (name, str(q["id"])) in dec)
                # every other box of the frame, named or still a guess, drawn faintly for context
                others = [{"box": q["box"], "label": dec[(name, str(q["id"]))]["label"] if (name, str(q["id"])) in dec else q["guess"],
                           "named": (name, str(q["id"])) in dec} for q in fr["boxes"] if q["id"] != b["id"]]
                others += [{"box": r["box"], "label": r["label"], "named": True} for r in new[name].values()]
                guess, near = b["guess"], None
                if b["guess"] in ("pedestrian", "rider"):
                    v = under(b["box"], [o for o in others if o["label"] != "reject"])
                    if v:
                        guess, near = "rider", {"box": v["box"], "label": v["label"]}
                return dict(base, kind="box", frame=name, box_id=b["id"], box=b["box"], guess=guess, conf=b["conf"],
                            w=fr["w"], h=fr["h"], frame_index=i, in_frame=[k + 1, len(fr["boxes"])], video=fr["video"],
                            others=others, near=near, time_s=fr.get("time_s", 0), source=b.get("source", "detector"))
        if name not in done:
            boxes = [{"box": b["box"], "label": dec[(name, str(b["id"]))]["label"]} for b in fr["boxes"]]
            boxes += [{"box": r["box"], "label": r["label"]} for r in new[name].values()]
            return dict(base, kind="frame", frame=name, w=fr["w"], h=fr["h"], frame_index=i, boxes=boxes, video=fr["video"],
                        time_s=fr.get("time_s", 0))
    return dict(base, kind="done")


def examples(dec, key, n=3):
    """The newest confirmed boxes of one class, for the option's example strip."""
    got = [r for r in sorted(dec.values(), key=lambda r: -r["t"]) if r["label"] == key]
    return got[:n]


def crop(frame, box, width=420, outline=True, ctx=None):
    """The box cut out with its surroundings; with ctx (a vehicle a person stands on or rides), the cut
    takes in that box too and draws it green, so the person can see what is underneath."""
    from PIL import Image, ImageDraw
    img = Image.open(os.path.join(LAB, "frames", frame)).convert("RGB")
    x1, y1, x2, y2 = box
    if ctx:
        u1, v1, u2, v2 = min(x1, ctx[0]), min(y1, ctx[1]), max(x2, ctx[2]), max(y2, ctx[3])
    else:
        u1, v1, u2, v2 = x1, y1, x2, y2
    bw, bh = u2 - u1, v2 - v1
    m = max(bw, bh) * 0.35 + 12
    l, t, r, b = max(0, u1 - m), max(0, v1 - m), min(img.width, u2 + m), min(img.height, v2 + m)
    c = img.crop((int(l), int(t), int(r), int(b)))
    s = width / max(c.width, c.height) if max(c.width, c.height) > 0 else 1
    s = min(s, 4.0)
    c = c.resize((max(1, int(c.width * s)), max(1, int(c.height * s))))
    if outline:
        d = ImageDraw.Draw(c)
        if ctx:
            d.rectangle(((ctx[0] - l) * s, (ctx[1] - t) * s, (ctx[2] - l) * s, (ctx[3] - t) * s), outline=(60, 220, 90), width=2)
        d.rectangle(((x1 - l) * s, (y1 - t) * s, (x2 - l) * s, (y2 - t) * s), outline=(255, 214, 0), width=3)
    buf = io.BytesIO()
    c.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def make_app():
    from fastapi import Body, FastAPI, HTTPException
    from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
    props = load_props()
    app = FastAPI()

    @app.get("/")
    def page():
        return HTMLResponse(open(os.path.join(HERE, "label_tool.html"), encoding="utf-8").read())

    @app.get("/api/options")
    def options():
        dec = replay()[0]
        refs = json.load(open(os.path.join(REFS, "refs.json"), encoding="utf-8")) if os.path.exists(os.path.join(REFS, "refs.json")) else {}
        out = []
        for key, name, k, common in OPTIONS:
            ex = examples(dec, key) if key != "reject" else []
            out.append({"key": key, "name": name, "shortcut": k, "hint": HINTS.get(key, ""), "colour": COLOURS.get(key, "#888"),
                        "ref": ("/img/ref/%s?v=%d" % (key, int(os.path.getmtime(os.path.join(REFS, key + ".jpg")))))
                        if os.path.exists(os.path.join(REFS, key + ".jpg")) else None,
                        "ref_source": (refs.get(key) or {}).get("source"),
                        "examples": ["/img/crop?frame=%s&box=%s&w=120&outline=0" % (r["frame"], ",".join("%.0f" % v for v in r["box"])) for r in ex],
                        "count": sum(1 for r in dec.values() if r["label"] == key)})
        return JSONResponse(out)

    @app.get("/api/next")
    def nxt():
        return JSONResponse(next_item(props))

    @app.post("/api/answer")
    def answer(body: dict = Body(...)):
        if body.get("label") not in KEYS or body.get("frame") not in props:
            raise HTTPException(400, "unknown label or frame")
        box_id = body.get("box_id")
        if box_id in (None, "new"):
            new = replay()[2][body["frame"]]
            box_id = "n%d" % len(new)
            while box_id in new:
                box_id = "n%d" % (int(box_id[1:]) + 1)
        append({"frame": body["frame"], "box_id": box_id, "box": [round(float(v), 1) for v in body["box"]], "label": body["label"]})
        return JSONResponse(next_item(props))

    @app.post("/api/frame_done")
    def frame_done(body: dict = Body(...)):
        append({"frame": body["frame"], "frame_done": True})
        return JSONResponse(next_item(props))

    @app.post("/api/undo")
    def undo():
        if replay()[3]:
            append({"undo": True})
        return JSONResponse(next_item(props))

    @app.post("/api/pin")
    def pin(body: dict = Body(...)):
        """Make a confirmed crop the reference picture of its class."""
        key = body.get("label")
        if key not in KEYS:
            raise HTTPException(400, "unknown label")
        open(os.path.join(REFS, key + ".jpg"), "wb").write(crop(body["frame"], body["box"], 360, outline=False))
        rp = os.path.join(REFS, "refs.json")
        refs = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
        refs[key] = {"source": "pinned from " + body["frame"]}
        json.dump(refs, open(rp, "w", encoding="utf-8"), indent=1)
        return JSONResponse({"ok": True})

    @app.get("/img/frame/{name}")
    def frame(name: str):
        p = os.path.join(LAB, "frames", os.path.basename(name))
        if not os.path.exists(p):
            raise HTTPException(404)
        return FileResponse(p, media_type="image/jpeg")

    @app.get("/video/{name}")
    def video(name: str):
        """The video a frame was taken from, so the person can watch what happens around it."""
        if name not in props:
            raise HTTPException(404)
        p = os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(LAB)), props[name]["video"]))
        if not os.path.exists(p):
            raise HTTPException(404)
        return FileResponse(p, media_type="video/mp4")

    @app.get("/img/ref/{key}")
    def ref(key: str):
        p = os.path.join(REFS, os.path.basename(key) + ".jpg")
        if not os.path.exists(p):
            raise HTTPException(404)
        return FileResponse(p, media_type="image/jpeg")

    @app.get("/img/crop")
    def crop_img(frame: str, box: str, w: int = 420, outline: int = 1, ctx: str = ""):
        if frame not in props:
            raise HTTPException(404)
        c = [float(v) for v in ctx.split(",")] if ctx else None
        return Response(crop(frame, [float(v) for v in box.split(",")], w, bool(outline), c), media_type="image/jpeg")

    return app


def export():
    """The confirmed labels as a YOLO dataset: one class per option except reject, in OPTIONS order."""
    import shutil
    props = load_props()
    dec, done, new, hist = replay()
    classes = [o[0] for o in OPTIONS if o[0] != "reject"]
    out = os.path.join(LAB, "yolo")
    for d in ("images", "labels"):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    count, frames = collections.Counter(), 0
    for name, fr in props.items():
        rows = [(r["label"], r["box"]) for (f, b), r in dec.items() if f == name]
        all_named = all((name, str(b["id"])) in dec for b in fr["boxes"])
        if not (all_named and name in done):            # only frames a person finished, missed boxes included
            continue
        frames += 1
        shutil.copy(os.path.join(LAB, "frames", name), os.path.join(out, "images", name))
        lines = []
        for label, (x1, y1, x2, y2) in rows:
            if label == "reject":
                continue
            count[label] += 1
            lines.append("%d %.6f %.6f %.6f %.6f" % (classes.index(label), (x1 + x2) / 2 / fr["w"], (y1 + y2) / 2 / fr["h"],
                                                     (x2 - x1) / fr["w"], (y2 - y1) / fr["h"]))
        open(os.path.join(out, "labels", name.rsplit(".", 1)[0] + ".txt"), "w").write("\n".join(lines) + ("\n" if lines else ""))
    open(os.path.join(out, "data.yaml"), "w").write("path: %s\ntrain: images\nval: images\nnames:\n%s" % (
        out.replace(os.sep, "/"), "".join("  %d: %s\n" % (i, c) for i, c in enumerate(classes))))
    print("%d finished frames, %d boxes -> %s" % (frames, sum(count.values()), out))
    for k in classes:
        if count[k]:
            print("  %-16s %d" % (k, count[k]))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "export":
        return export()
    import uvicorn
    port = int(os.environ.get("PORT", 8766))
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:%d" % port)).start()
    print("labelling at http://127.0.0.1:%d  (answers saved to %s)" % (port, ANS), flush=True)
    uvicorn.run(make_app(), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
