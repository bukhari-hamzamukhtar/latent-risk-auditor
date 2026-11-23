"""
gpu/track_refine.py  -  on a Colab GPU: do SAM2 masks and CoTracker3 points follow road users
more steadily than the YOLO11 + ByteTrack boxes the pipeline uses now?

    colab new -s fyp --gpu L4
    colab upload -s fyp clip.mp4 /content/clip.mp4
    colab upload -s fyp gpu/track_refine.py /content/track_refine.py
    colab exec -s fyp -f gpu/track_refine.py
    colab download -s fyp /content/out/track_refine.json results/track_refine.json
    colab download -s fyp /content/out/overlay.mp4 results/track_refine_overlay.mp4

For one clip it runs three trackers on the same road users:
  1. YOLO11 + ByteTrack, as the pipeline does today: one box per road user per frame;
     its ground point is the bottom centre of the box
  2. SAM2 video propagation, seeded with each ByteTrack track's first box at its first frame:
     one mask per road user per frame; its ground point is the centre of the mask's lowest band
  3. CoTracker3 (offline): 16 points inside each track's first box, followed through the clip;
     the ground point is the first box's bottom centre moved by the points' median motion

and measures, per road user, how steady its ground point is (the median size of its
frame-to-frame acceleration, as a share of the road user's height, so near and far road users
count alike), how often ByteTrack's identity breaks, and how often SAM2 loses the mask. It
also writes an overlay video for a person to look at. Nothing here needs ground truth, so it
answers "which is steadier", not "which is right"; the position error comes from marked ground
points on our own footage.
"""

import json
import os
import subprocess
import sys
import time

CLIP = os.environ.get("CLIP", "/content/clip.mp4")
OUT = os.environ.get("OUT", "/content/out")
os.makedirs(OUT, exist_ok=True)
T0 = time.time()


def sh(cmd):
    print("$", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)


def log(*a):
    print("[%5.0f s]" % (time.time() - T0), *a, flush=True)


# ---------------------------------------------------------------- installs (once per VM)
try:
    import ultralytics  # noqa: F401
except ImportError:
    sh("pip -q install ultralytics")
try:
    import sam2  # noqa: F401
except ImportError:
    sh("SAM2_BUILD_CUDA=0 pip -q install 'git+https://github.com/facebookresearch/sam2.git'")
CKPT = "/content/sam2.1_hiera_small.pt"
if not os.path.exists(CKPT):
    sh("wget -q -O %s https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_small.pt" % CKPT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from ultralytics import YOLO  # noqa: E402

DEV = "cuda" if torch.cuda.is_available() else "cpu"
log("device", DEV, torch.cuda.get_device_name(0) if DEV == "cuda" else "")

# ---------------------------------------------------------------- read the clip
cap = cv2.VideoCapture(CLIP)
FPS = cap.get(cv2.CAP_PROP_FPS) or 25.0
frames = []
while True:
    ok, f = cap.read()
    if not ok:
        break
    frames.append(f)
cap.release()
MAX_FRAMES = int(os.environ.get("MAX_FRAMES", "600"))
frames = frames[:MAX_FRAMES]
N, H, W = len(frames), frames[0].shape[0], frames[0].shape[1]
log("clip", CLIP, "%dx%d, %d frames at %.1f fps" % (W, H, N, FPS))


# ---------------------------------------------------------------- checkpoints: each stage saved when done
def ck_load(name):
    p = os.path.join(OUT, name + ".json")
    return json.load(open(p)) if os.path.exists(p) else None


def ck_save(name, obj):
    p = os.path.join(OUT, name + ".json")
    json.dump(obj, open(p + ".tmp", "w"))
    os.replace(p + ".tmp", p)


def progress(stage):
    ck_save("progress", {"stage": stage, "seconds": round(time.time() - T0)})


def dump_ids(d):
    return {str(k): {str(f): list(v) for f, v in sub.items()} for k, sub in d.items()}


def load_ids(d):
    return {int(k): {int(f): tuple(v) for f, v in sub.items()} for k, sub in d.items()}


# ---------------------------------------------------------------- 1. YOLO11 + ByteTrack
VEH = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
ck = ck_load("bytetrack")
if ck:
    tracks = load_ids(ck["tracks"])
    log("ByteTrack: loaded from the checkpoint")
else:
    progress("bytetrack")
    yolo = YOLO("yolo11m.pt")
    tracks = {}                               # id -> {frame: (x1, y1, x2, y2, cls)}
    for i, f in enumerate(frames):
        r = yolo.track(f, persist=True, tracker="bytetrack.yaml", classes=list(VEH), conf=0.25, verbose=False)[0]
        if r.boxes is None or r.boxes.id is None:
            continue
        for (x1, y1, x2, y2), tid, c in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.id.cpu().numpy().astype(int),
                                            r.boxes.cls.cpu().numpy().astype(int)):
            tracks.setdefault(int(tid), {})[i] = (float(x1), float(y1), float(x2), float(y2), VEH[int(c)])
    ck_save("bytetrack", {"tracks": dump_ids(tracks)})
min_len = int(FPS * 1.0)
keep = {k: v for k, v in tracks.items() if len(v) >= min_len}
log("ByteTrack: %d tracks, %d of them at least 1 s long" % (len(tracks), len(keep)))
progress("bytetrack done")

# ---------------------------------------------------------------- 2. SAM2 seeded by ByteTrack
# SAM2's cost grows with every road user it follows (54 at once ran at 14.6 s a frame on a T4), so it
# follows only the SAM2_OBJECTS longest tracks; all three trackers are compared on those same ones
n_sam = int(os.environ.get("SAM2_OBJECTS", "8"))
sam_ids = sorted(keep, key=lambda k: -len(keep[k]))[:n_sam]
masks = {k: {} for k in keep}                # id -> {frame: (ground_x, ground_y, area)}
ck = ck_load("sam2")
if ck:
    masks.update(load_ids(ck["masks"]))
    t_sam, sam_ids = ck["seconds"], ck["ids"]
    log("SAM2: loaded from the checkpoint")
else:
    progress("sam2")
    from sam2.build_sam import build_sam2_video_predictor
    frame_dir = os.path.join(OUT, "frames")
    os.makedirs(frame_dir, exist_ok=True)
    for i, f in enumerate(frames):
        cv2.imwrite(os.path.join(frame_dir, "%05d.jpg" % i), f, [cv2.IMWRITE_JPEG_QUALITY, 95])
    pred = build_sam2_video_predictor("configs/sam2.1/sam2.1_hiera_s.yaml", CKPT, device=DEV)
    HALF = torch.bfloat16 if DEV == "cuda" and torch.cuda.is_bf16_supported() else torch.float16   # a T4 has no bf16
    t_sam = time.time()
    with torch.inference_mode(), torch.autocast(DEV, dtype=HALF, enabled=DEV == "cuda"):
        state = pred.init_state(video_path=frame_dir, offload_video_to_cpu=True, offload_state_to_cpu=False)
        for k in sam_ids:
            tr = keep[k]
            f0 = min(tr)
            x1, y1, x2, y2, _ = tr[f0]
            pred.add_new_points_or_box(state, frame_idx=f0, obj_id=int(k), box=np.array([x1, y1, x2, y2], np.float32))
        for fi, obj_ids, logits in pred.propagate_in_video(state):
            m = (logits[:, 0] > 0).cpu().numpy()
            for oid, mk in zip(obj_ids, m):
                ys, xs = np.nonzero(mk)
                if len(ys) < 20:
                    continue
                band = ys >= np.percentile(ys, 95)       # the lowest 5% of the mask: where it meets the road
                masks[int(oid)][int(fi)] = (float(xs[band].mean()), float(ys[band].max()), int(len(ys)))
            if fi % 30 == 0:
                progress("sam2 frame %d of %d" % (fi, N))
    t_sam = time.time() - t_sam
    ck_save("sam2", {"masks": dump_ids({k: v for k, v in masks.items() if v}), "seconds": t_sam, "ids": [int(k) for k in sam_ids]})
    del pred, state
    torch.cuda.empty_cache()
log("SAM2: masks for %d road users in %.0f s (%.3f s per road user per frame)" % (
    sum(1 for v in masks.values() if v), t_sam, t_sam / max(1, len(sam_ids) * N)))
progress("sam2 done")

# ---------------------------------------------------------------- 3. CoTracker3 points
pts = {k: {} for k in keep}
ck = ck_load("cotracker")
if ck:
    pts.update(load_ids(ck["pts"]))
    t_cot, n_pts = ck["seconds"], ck["points"]
    log("CoTracker3: loaded from the checkpoint")
else:
    progress("cotracker")
    t_cot = time.time()
    cot = torch.hub.load("facebookresearch/co-tracker", "cotracker3_offline").to(DEV)
    queries, owner = [], []
    for k, tr in keep.items():
        f0 = min(tr)
        x1, y1, x2, y2, _ = tr[f0]
        for gx in np.linspace(0.25, 0.75, 4):
            for gy in np.linspace(0.3, 0.8, 4):
                queries.append([f0, x1 + gx * (x2 - x1), y1 + gy * (y2 - y1)])
                owner.append(k)
    if queries:
        video = torch.from_numpy(np.stack([cv2.cvtColor(f, cv2.COLOR_BGR2RGB) for f in frames])).permute(0, 3, 1, 2)[None].float().to(DEV)
        q = torch.tensor(queries, dtype=torch.float32, device=DEV)[None]
        with torch.inference_mode():
            tr_xy, vis = cot(video, queries=q)
        tr_xy, vis = tr_xy[0].cpu().numpy(), vis[0].cpu().numpy() > 0.5      # [T, Q, 2], [T, Q]
        del video
        owner = np.array(owner)
        for k, tr in keep.items():
            f0 = min(tr)
            x1, y1, x2, y2, _ = tr[f0]
            idx = np.nonzero(owner == k)[0]
            start = tr_xy[f0, idx]
            for fi in range(f0, N):
                v = vis[fi, idx]
                if v.sum() < 4:
                    continue
                d = np.median(tr_xy[fi, idx[v]] - start[v], axis=0)
                pts[k][fi] = ((x1 + x2) / 2 + float(d[0]), y2 + float(d[1]))
    t_cot, n_pts = time.time() - t_cot, len(queries)
    ck_save("cotracker", {"pts": dump_ids({k: v for k, v in pts.items() if v}), "seconds": t_cot, "points": n_pts})
log("CoTracker3: %d points on %d road users in %.0f s" % (n_pts, len(keep), t_cot))
progress("cotracker done")


# ---------------------------------------------------------------- steadiness
def jitter(series, size):
    """Median |second difference| of a ground-point path, per frame^2, as a share of the road user's height."""
    fr = sorted(series)
    if len(fr) < 5:
        return None
    p = np.array([series[f][:2] for f in fr], float)
    cont = np.diff(fr) == 1
    acc = []
    for i in range(1, len(fr) - 1):
        if cont[i - 1] and cont[i]:
            acc.append(np.hypot(*(p[i + 1] - 2 * p[i] + p[i - 1])))
    return float(np.median(acc)) / max(size, 1.0) if acc else None


rows = []
for k, tr in keep.items():
    hts = [b[3] - b[1] for b in tr.values()]
    size = float(np.median(hts))
    box_pts = {f: ((b[0] + b[2]) / 2, b[3]) for f, b in tr.items()}
    life = max(tr) - min(tr) + 1
    rows.append({"id": int(k), "cls": next(iter(tr.values()))[4], "frames": len(tr), "life": life,
                 "byte_gaps": life - len(tr), "size_px": round(size, 1),
                 "jit_box": jitter(box_pts, size), "jit_sam2": jitter(masks[k], size), "jit_cotracker": jitter(pts[k], size),
                 "sam2_frames": len(masks[k]), "cot_frames": len(pts[k])})


def med(key, only=None):
    v = [r[key] for r in rows if r[key] is not None and (only is None or r["id"] in only)]
    return round(float(np.median(v)), 5) if v else None


same = set(int(k) for k in sam_ids)          # the road users all three trackers followed
summary = {"clip": os.path.basename(CLIP), "frames": N, "fps": FPS, "size": [W, H],
           "bytetrack_tracks": len(tracks), "bytetrack_tracks_1s": len(keep),
           "bytetrack_fragments_under_1s": len(tracks) - len(keep),
           "bytetrack_missing_frames_inside_tracks": int(sum(r["byte_gaps"] for r in rows)),
           "compared_road_users": len(same),
           "median_jitter_box": med("jit_box", same), "median_jitter_sam2": med("jit_sam2", same),
           "median_jitter_cotracker": med("jit_cotracker", same),
           "median_jitter_box_all": med("jit_box"), "median_jitter_cotracker_all": med("jit_cotracker"),
           "gpu": torch.cuda.get_device_name(0) if DEV == "cuda" else "cpu",
           "sam2_seconds": round(t_sam, 1), "sam2_s_per_user_frame": round(t_sam / max(1, len(sam_ids) * N), 4),
           "cotracker_seconds": round(t_cot, 1), "cotracker_points": n_pts,
           "seconds": round(time.time() - T0, 1), "per_road_user": rows}
json.dump(summary, open(os.path.join(OUT, "track_refine.json"), "w"), indent=1)
log("jitter (share of height per frame^2): box %s, SAM2 %s, CoTracker3 %s" % (
    summary["median_jitter_box"], summary["median_jitter_sam2"], summary["median_jitter_cotracker"]))

# ---------------------------------------------------------------- overlay for a person to look at
rng = np.random.default_rng(1)
col = {k: tuple(int(c) for c in rng.integers(60, 255, 3)) for k in keep}
vw = cv2.VideoWriter(os.path.join(OUT, "overlay.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
for i, f in enumerate(frames):
    g = f.copy()
    for k, tr in keep.items():
        c = col[k]
        if i in tr:
            x1, y1, x2, y2, _ = tr[i]
            cv2.rectangle(g, (int(x1), int(y1)), (int(x2), int(y2)), c, 1)
            cv2.circle(g, (int((x1 + x2) / 2), int(y2)), 3, (255, 255, 255), -1)        # box ground point
        if i in masks[k]:
            cv2.circle(g, (int(masks[k][i][0]), int(masks[k][i][1])), 4, c, -1)          # SAM2 ground point
        if i in pts[k]:
            cv2.drawMarker(g, (int(pts[k][i][0]), int(pts[k][i][1])), c, cv2.MARKER_CROSS, 8, 2)  # CoTracker3
    cv2.putText(g, "box: white dot   SAM2: coloured dot   CoTracker3: cross", (8, H - 10), 0, 0.5, (255, 255, 255), 1)
    vw.write(g)
vw.release()
progress("all done")
log("done", OUT)
