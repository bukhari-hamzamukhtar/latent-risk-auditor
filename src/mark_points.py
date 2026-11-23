"""
mark_points.py  -  click ground points on a video frame, for the camera file perception.py needs.

    python -E -P src/mark_points.py junction.mp4 cam.json                # fitting points
    python -E -P src/mark_points.py junction.mp4 cam.json --check        # held-out check points
    python -E -P src/mark_points.py junction.mp4 cam.json --frame 300    # another frame

Click each point where it touches the road (a lane-marking corner, a kerb corner, a manhole
centre), in the same order you measured them on the ground. Keys: u undo, s save and quit,
q quit without saving. The pixel positions go into cam.json ("image", or "check_image" with
--check). Then type the measured ground positions, in metres, in the same order into "world"
(or "check_world"). Six or more fitting points and four or more check points, spread over the
whole area where road users drive, give a position error worth quoting.
"""
import argparse, json, os

import cv2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("camera")
    ap.add_argument("--frame", type=int, default=0); ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, a.frame)
    ok, frame = cap.read()
    if not ok:
        raise SystemExit("could not read frame %d of %s" % (a.frame, a.video))
    cam = json.load(open(a.camera, encoding="utf-8")) if os.path.exists(a.camera) else {"fps": fps, "image": [], "world": []}
    key = "check_image" if a.check else "image"
    pts = []

    def redraw():
        img = frame.copy()
        for i, (u, v) in enumerate(pts):
            cv2.circle(img, (int(u), int(v)), 6, (0, 0, 255), 2)
            cv2.putText(img, str(i + 1), (int(u) + 8, int(v) - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.putText(img, "%s: click points, u undo, s save, q quit" % key, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.imshow("mark points", img)

    def click(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN:
            pts.append([float(x), float(y)]); redraw()

    cv2.namedWindow("mark points", cv2.WINDOW_NORMAL)
    cv2.setMouseCallback("mark points", click)
    redraw()
    while True:
        k = cv2.waitKey(50) & 0xFF
        if k == ord("u") and pts:
            pts.pop(); redraw()
        elif k == ord("q"):
            return
        elif k == ord("s"):
            break
    cv2.destroyAllWindows()
    cam[key] = pts
    wkey = "check_world" if a.check else "world"
    if len(cam.get(wkey, [])) != len(pts):
        cam[wkey] = [[None, None] for _ in pts]          # to be filled in with the measured metres
    cam.setdefault("fps", fps)
    json.dump(cam, open(a.camera, "w", encoding="utf-8"), indent=1)
    print("saved %d points to %s[%s]; now type the measured metres into %s, in the same order" % (len(pts), a.camera, key, wkey))


if __name__ == "__main__":
    main()
