"""
src/pk_clips.py  -  two public Pakistani CCTV clips, made ready for perception.py.

The clips are from the QUEST road-anomaly set (Zenodo 13832363, CC BY 4.0), kept in
data/pak_road_anomaly/videos. Each one needs a small fix before it can be tracked:

  wah_junction     Accident (14), the "Ordnance PTZ" junction camera in Wah Cantt. Someone filmed the
                   control-room monitor with a phone, so the picture shakes by 5 to 15 pixels. Every frame
                   is put back onto one reference frame (ORB points on the scene, a homography with RANSAC).
                   The clock on the picture runs at the video's 20 frames a second, so time is real.
  lahore_safecity  Accident (11), a Safe City Lahore camera, reposted as a tall phone video. The picture
                   area is cut out of the frame; the black bands and the caption go. The post ends with
                   zoomed replays, so only frames 0-516 are kept: those all match the reference view
                   (ORB matching to frame 30 moves no corner by more than 2.7 px). Inside them the post
                   also freezes the picture twice to circle the crash. join() takes those holds out again
                   and writes the real-time stretches back to back as lahore_safecity_rt.mp4 (JOIN).

    python -E -P src/pk_clips.py           # writes data/pk_clips/<name>.mp4 and <name>_ref.jpg
    python -E -P src/pk_clips.py join      # Lahore in real time, with the boxes the GPU already found

A stretch runs in real time when the 25 frames a second of the original appear in the 30-frame video
with every sixth frame repeated; a frozen stretch repeats one picture for seconds. The ground points are
marked on a traffic-free picture of each camera (src/pk_cameras.py -> data/cameras/<name>.json).
"""
import json
import os
import shutil
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "data", "pak_road_anomaly", "videos")
OUT = os.path.join(ROOT, "data", "pk_clips")
REMOTE = os.path.join(ROOT, "results", "remote")

CLIPS = {
    "wah_junction": {"file": "Accident__Road_Accident_(14).mp4", "fix": "register", "ref": 20},
    "lahore_safecity": {"file": "Accident__Road_Accident_(11).mp4", "fix": "crop", "box": (0, 130, 608, 960), "ref": 30,
                        "frames": (0, 517)},
}
# The real-time stretches of lahore_safecity.mp4: (first frame, last frame, frames the post skipped before
# it). Frames 59-169 and 255-363 hold one picture with circles drawn on it (each differs from the frame
# before by under 2 grey levels, against 8 to 11 while the picture moves). Where each stretch resumes was
# measured on the boxes the GPU found: the white car moves exactly one 3-frame step from frame 57 to 171,
# so nothing is missing at the first hold; from frame 252 to 366 the road users still moving cover 2.6
# steps (median of 8), where 5 frames would be 1.7, so about 3 frames are missing at the second. Those 3
# are kept as a hold on frame 254, so frame numbers in the joined video are real time throughout.
JOIN = {"lahore_safecity": {"stride": 3, "out": "lahore_safecity_rt", "parts": [(0, 58, 0), (170, 254, 0), (364, 443, 3)]}}


def read(path):
    """The frames of a video one at a time, and its frame rate (a 1080p clip does not fit in memory whole)."""
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)

    def gen():
        while True:
            ok, f = cap.read()
            if not ok:
                break
            yield f
        cap.release()
    return gen(), fps


def frame_at(path, k):
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, k)
    ok, f = cap.read()
    cap.release()
    return f


class Register:
    """Maps a frame onto the reference frame by a homography fitted to ORB matches on the scene. The LiveLeak
    logo is drawn on the video, not on the monitor, so it is left out of the matching (it would pull every
    frame towards no motion at all)."""

    def __init__(self, ref):
        h, w = ref.shape[:2]
        self.size = (w, h)
        self.mask = np.full((h, w), 255, np.uint8)
        self.mask[:40, :120] = 0
        self.orb = cv2.ORB_create(5000)
        self.bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        self.k0, self.d0 = self.orb.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), self.mask)
        self.last, self.report = np.eye(3), []

    def __call__(self, f):
        w, h = self.size
        k1, d1 = self.orb.detectAndCompute(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), self.mask)
        H, n_in, err = self.last, 0, float("nan")
        if d1 is not None and len(k1) > 50:
            m = [a for a, b in (p for p in self.bf.knnMatch(d1, self.d0, k=2) if len(p) == 2) if a.distance < 0.75 * b.distance]
            if len(m) >= 40:
                p1 = np.float32([k1[a.queryIdx].pt for a in m]); p0 = np.float32([self.k0[a.trainIdx].pt for a in m])
                Hc, inl = cv2.findHomography(p1, p0, cv2.RANSAC, 2.5)
                if Hc is not None and inl.sum() >= 40:
                    H, n_in = Hc, int(inl.sum())
                    ok = inl.ravel() == 1
                    q = cv2.perspectiveTransform(p1[ok][None], H)[0]
                    err = float(np.median(np.linalg.norm(q - p0[ok], axis=1)))
        self.last = H
        moved = cv2.perspectiveTransform(np.float32([[[w / 2, h / 2]]]), H)[0, 0] - [w / 2, h / 2]
        self.report.append((n_in, err, float(np.hypot(*moved))))
        return cv2.warpPerspective(f, H, (w, h), borderMode=cv2.BORDER_REPLICATE)


def main(names):
    os.makedirs(OUT, exist_ok=True)
    for name in names:
        c = CLIPS[name]
        src = os.path.join(SRC, c["file"])
        fr, fps = read(src)
        if c["fix"] == "register":
            fix = Register(frame_at(src, c["ref"]))
        else:
            x0, y0, x1, y1 = c["box"]
            fix = lambda f: f[y0:y1, x0:x1]                      # noqa: E731
        path = os.path.join(OUT, name + ".mp4")
        vw, n = None, 0
        first, stop = c.get("frames", (0, None))
        for k, f in enumerate(fr):
            if k < first:
                continue
            if stop is not None and k >= stop:
                break
            g = np.ascontiguousarray(fix(f))
            if vw is None:
                vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (g.shape[1], g.shape[0]))
            vw.write(g)
            if k == c["ref"]:
                cv2.imwrite(os.path.join(OUT, name + "_ref.jpg"), g, [cv2.IMWRITE_JPEG_QUALITY, 95])
            n += 1
        vw.release()
        print("wrote %s (%d frames, %.1f fps, %dx%d)" % (path, n, fps, g.shape[1], g.shape[0]), flush=True)
        if c["fix"] == "register":
            r = np.array(fix.report, float)
            print("%s registration: inliers median %d (min %d); %d frames kept the last good fit; error median "
                  "%.2f px, p90 %.2f px; the picture moved up to %.1f px (median %.1f)"
                  % (name, np.median(r[:, 0]), r[:, 0].min(), int((r[:, 0] == 0).sum()), np.nanmedian(r[:, 1]),
                     np.nanpercentile(r[:, 1], 90), r[:, 2].max(), np.median(r[:, 2])), flush=True)


def join():
    """The real-time stretches back to back as one video, and the boxes the GPU found on the whole clip
    renumbered to it, so perception.py --detector gpu finds them without asking the GPU again. A box keeps
    its own frame number in the new video, so times stay right where the detection stride (3) is broken
    at a join."""
    for name, spec in JOIN.items():
        stride, out = spec["stride"], spec["out"]
        whole = os.path.join(REMOTE, "%s_s%d" % (name, stride), "partial", "detections.jsonl")
        recs = {r["frame"]: r for r in (json.loads(line) for line in open(whole, encoding="utf-8"))}
        fr, fps = read(os.path.join(OUT, name + ".mp4"))
        frames = list(fr)
        vw = cv2.VideoWriter(os.path.join(OUT, out + ".mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps,
                             (frames[0].shape[1], frames[0].shape[0]))
        mine, n, last = [], 0, None
        for a, b, skipped in spec["parts"]:
            for _ in range(skipped):                   # frames the post left out: hold the last picture
                vw.write(last)
                n += 1
            for g in range(a, b + 1):
                vw.write(frames[g])
                if g in recs:
                    mine.append(dict(recs[g], frame=n, source_frame=g))
                n += 1
            last = frames[b]
        vw.release()
        d = os.path.join(REMOTE, "%s_s%d" % (out, stride), "partial")
        shutil.rmtree(os.path.dirname(d), ignore_errors=True)
        os.makedirs(d)
        with open(os.path.join(d, "detections.jsonl"), "w", encoding="utf-8") as fh:
            for r in mine:
                fh.write(json.dumps(r) + "\n")
        json.dump({"stage": "all done", "done": len(mine), "total": len(mine),
                   "from": "%s, frames %s" % (name, ", ".join("%d-%d" % p[:2] for p in spec["parts"]))},
                  open(os.path.join(d, "progress.json"), "w"))
        print("wrote %s.mp4 (%d frames, %.2f s of real time) with %d frames of boxes" % (out, n, n / fps, len(mine)))


if __name__ == "__main__":
    if sys.argv[1:] == ["join"]:
        join()
    else:
        main(sys.argv[1:] or list(CLIPS))
