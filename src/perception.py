"""
perception.py  -  BO-1: video (recorded or live) -> road users in metres -> the common track format.

    # 1. once per camera: fit the homography from points marked on one frame
    python -E -P src/perception.py calibrate cam.json
    # 2. a recorded video, or a live stream (webcam index, or the camera's rtsp:// address)
    python -E -P src/perception.py run junction.mp4 cam.json --name GIKI_gate_1
    python -E -P src/perception.py run rtsp://user:pass@cam/stream cam.json --name live --minutes 10

Then the rest of the pipeline runs unchanged on data/tracks/own/<name>.npz (scan_conflicts,
run_margins, analyze_margins, make_report, make_replay).

Camera file (JSON), metres in any fixed ground frame (a tape measure and four or more road
markings are enough):
    {"fps": 25, "image": [[u, v], ...], "world": [[x, y], ...],
     "check_image": [[u, v], ...], "check_world": [[x, y], ...]}
The "check" points are NOT used for fitting; their error in metres is the position error BO-1
asks for. With no check points, a leave-one-out error over the fitting points is reported.

Pipeline per frame: a pretrained YOLO detector (no custom training, as the scope says) finds
cars, buses, trucks, motorcycles, bicycles and people; ByteTrack links them across frames; the
bottom centre of each box, the point where the road user meets the road, goes through the
homography to metres. Per track, the same steps as the Dhaka CCTV converter follow: Kalman and
RTS smoothing, heading within the bicycle model's turning limit, a nominal footprint per class,
and the reference point moved from the box bottom to the footprint centre along the line of
sight. Only tracks are kept: frames, faces and number plates are never written anywhere.

Live input is the same code: frames arrive from the stream instead of a file. Each --minutes
chunk is saved as its own recording as soon as it closes, so the audit of one chunk can run
while the next is being recorded. Detection on a laptop CPU runs at a few frames a second, so
--stride analyses every n-th frame; a GPU removes the need.

Two detectors (--detector):
  coco  the pretrained COCO YOLO11n. Fast (about 7 frames a second here), but COCO has no
        rickshaw or CNG class, so those come out as car or motorcycle.
  uvh   South Asian vehicles: the UVH-26 YOLO11s released by AIM@IISc (Apache-2.0), trained on
        26,646 Bengaluru Safe City CCTV frames with 14 Indian vehicle classes, among them
        three-wheeler (auto rickshaw, CNG, qingqi type), two-wheeler, hatchback, sedan, SUV, LCV,
        tempo-traveller and mini-bus. UVH-26 has no person class, so people still come from the
        COCO model, run on the same frames. Slower (two models, about 2.5 frames a second here).
        The finer classes also give finer footprints: a hatchback is not the size of an SUV.
  yw    YOLO-World (open vocabulary: it reads the road-user names, so it needs no training on
        them) with the names auto rickshaw, cycle rickshaw, motorcycle rickshaw, loader rickshaw,
        donkey cart, tractor trolley and the usual vehicles baked into its weights, plus the uvh
        pair where YOLO-World found nothing, and the uvh name wherever uvh says three-wheeler or
        two-wheeler (YOLO-World calls an enclosed CNG a car and many motorbikes bicycles). On 600 Dhaka-AI photos it finds 57% of road
        users against 45% for uvh and 38% for coco, with the same share of real boxes as uvh.
        Slowest: three models. YOLO-World large on a GPU, medium on a CPU (yw_weights), or the
        file named by YW_MODEL; the weights, with the names baked in, are made by
        src/yoloworld_cpu.py or gpu/yoloworld_sizes.py and kept in data/samples/.
src/eval_detector.py measures both on Dhaka street images neither model was trained on;
src/detector_precision.py and src/detector_heldout.py measure all three, false boxes included.
"""
import argparse, json, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import kinematics, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)

COCO = {0: "pedestrian", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
SIZES = {"car": (4.4, 1.8), "bus": (10.0, 2.5), "truck": (7.0, 2.4), "motorcycle": (2.0, 0.8),
         "bicycle": (1.8, 0.6), "pedestrian": (0.5, 0.5), "three_wheeler": (2.7, 1.4), "other": (3.0, 1.5)}
# UVH-26 class index -> (raw type, common class, nominal footprint length x width in metres).
# Footprints are those of a typical model of each class sold in South Asia (Suzuki Swift /
# Mehran-size hatchback, Honda City sedan, Toyota Fortuner-size SUV, Innova-size MUV, Suzuki
# Bolan/Every van, Tata Ace / Suzuki Ravi-size LCV, Force Traveller / Toyota Hiace, Coaster
# mini-bus, a city bus, a two-axle truck, a Bajaj RE / Sazgar-size three-wheeler).
UVH_MODEL = "uvh26_yolo11s.pt"
UVH = {0: ("hatchback", "car", (3.8, 1.7)), 1: ("sedan", "car", (4.5, 1.75)), 2: ("suv", "car", (4.7, 1.85)),
       3: ("muv", "car", (4.6, 1.8)), 4: ("bus", "bus", (11.5, 2.55)), 5: ("truck", "truck", (8.0, 2.5)),
       6: ("three_wheeler", "three_wheeler", (2.7, 1.4)), 7: ("two_wheeler", "motorcycle", (2.0, 0.8)),
       8: ("lcv", "truck", (4.2, 1.7)), 9: ("mini_bus", "bus", (7.0, 2.1)), 10: ("tempo_traveller", "bus", (5.4, 1.9)),
       11: ("bicycle", "bicycle", (1.8, 0.6)), 12: ("van", "car", (4.0, 1.6)), 13: ("others", "other", (3.0, 1.5))}
# raw type -> (common class, footprint); the COCO names are their own raw type
RAW = {c: (c, SIZES[c]) for c in COCO.values()}
RAW.update({raw: (cls, size) for raw, cls, size in UVH.values()})
# YOLO-World's names, in the order they were baked into its weights -> (raw type, common class,
# footprint). "person" has no entry: people come from the COCO model, as with uvh.
YW_MODEL = os.environ.get("YW_MODEL", "")       # empty: large on a GPU, medium on a CPU (yw_weights)
YW_NAMES = ["car", "bus", "truck", "pickup truck", "van", "motorcycle", "scooter", "bicycle", "auto rickshaw",
            "cycle rickshaw", "motorcycle rickshaw", "three-wheeler", "loader rickshaw", "donkey cart",
            "tractor trolley", "person"]
YW = {0: ("car", "car", SIZES["car"]), 1: ("bus", "bus", SIZES["bus"]), 2: ("truck", "truck", SIZES["truck"]),
      3: ("pickup", "truck", (5.0, 1.8)), 4: ("van", "car", (4.0, 1.6)), 5: ("motorcycle", "motorcycle", SIZES["motorcycle"]),
      6: ("scooter", "motorcycle", (1.8, 0.7)), 7: ("bicycle", "bicycle", SIZES["bicycle"]),
      8: ("auto_rickshaw", "three_wheeler", (2.7, 1.4)), 9: ("cycle_rickshaw", "three_wheeler", (2.4, 1.2)),
      10: ("qingqi", "three_wheeler", (2.8, 1.3)), 11: ("three_wheeler", "three_wheeler", (2.7, 1.4)),
      12: ("loader_rickshaw", "three_wheeler", (3.0, 1.4)), 13: ("donkey_cart", "other", (3.0, 1.4)),
      14: ("tractor_trolley", "truck", (7.0, 2.3))}
# raw type -> (common class, footprint); the COCO names are their own raw type
RAW = {c: (c, SIZES[c]) for c in COCO.values()}
RAW.update({raw: (cls, size) for raw, cls, size in UVH.values()})
RAW.update({raw: (cls, size) for raw, cls, size in YW.values() if raw not in RAW})
# one label space for the combined detector: UVH-26 classes keep their index, COCO's get 100 + index,
# YOLO-World's 200 + index
FUSED = {k: v[0] for k, v in UVH.items()}
FUSED.update({100 + k: v for k, v in COCO.items()})
FUSED.update({200 + k: v[0] for k, v in YW.items()})
# The YOLO fine-tuned on Pakistani road video (src/pk_folds.py, gpu/finetune_pk.py), in Dhaka-AI's ten
# classes -> raw type. Its "cng" is the enclosed auto rickshaw, its "auto_rickshaw" the open qingqi or loader.
PK_MODEL = os.environ.get("PK_MODEL", "pk_yolo11m.pt")
PK_CONF = float(os.environ.get("PK_CONF", 0.25))
PK = {0: "car", 1: "bus", 2: "truck", 3: "motorcycle", 4: "bicycle", 5: "auto_rickshaw", 6: "qingqi",
      7: "cycle_rickshaw", 8: "three_wheeler", 9: "donkey_cart"}
PK_NAMES = ["car", "bus", "truck", "motorcycle", "bicycle", "cng", "auto_rickshaw", "rickshaw", "human_hauler", "cart"]
# SAM3's fifteen names (gpu/detect_remote.py) -> raw type; "person" is a pedestrian
SAM3_NAMES = ["car", "van", "pickup truck", "truck", "bus", "motorcycle", "bicycle", "auto rickshaw",
              "motorcycle rickshaw", "loader rickshaw", "cycle rickshaw", "donkey cart", "tractor", "handcart", "person"]
SAM3_RAW = ["car", "van", "pickup", "truck", "bus", "motorcycle", "bicycle", "auto_rickshaw", "qingqi",
            "loader_rickshaw", "cycle_rickshaw", "donkey_cart", "tractor_trolley", "donkey_cart", "pedestrian"]
SAM3_CONF = float(os.environ.get("SAM3_CONF", 0.40))
FUSED.update({300 + k: v for k, v in PK.items()})
FUSED.update({400 + k: v for k, v in enumerate(SAM3_RAW)})
# where the uvh pair says three-wheeler or two-wheeler, its name beats YOLO-World's: YOLO-World calls
# an enclosed CNG a car and many motorbikes bicycles (UVH-26 three_wheeler, two_wheeler; COCO motorcycle)
NAME_FROM_UVH = (6, 7, 103)


def fuse(uvh_xyxy, uvh_conf, uvh_cls, coco_xyxy, coco_conf, coco_cls, drop_iou=0.3):
    """Both detectors' boxes on one frame -> one list [x1, y1, x2, y2, conf, label] in FUSED labels.
    Every UVH-26 box is kept (its finer class names three-wheelers and two-wheelers right). A COCO
    vehicle box is kept only where UVH-26 found nothing (overlap below drop_iou): UVH-26, trained on
    Bengaluru CCTV, misses more buses and trucks than COCO does. People always come from COCO."""
    u = np.column_stack([np.asarray(uvh_xyxy, float).reshape(-1, 4), np.asarray(uvh_conf, float), np.asarray(uvh_cls, float)])
    c = np.column_stack([np.asarray(coco_xyxy, float).reshape(-1, 4), np.asarray(coco_conf, float), 100 + np.asarray(coco_cls, float)])
    if len(c) and len(u):
        x1 = np.maximum(c[:, None, 0], u[None, :, 0]); y1 = np.maximum(c[:, None, 1], u[None, :, 1])
        x2 = np.minimum(c[:, None, 2], u[None, :, 2]); y2 = np.minimum(c[:, None, 3], u[None, :, 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        area = lambda b: (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
        ov = inter / (area(c)[:, None] + area(u)[None, :] - inter + 1e-9)
        person = c[:, 5] == 100
        c = c[person | (ov.max(axis=1) < drop_iou)]
    out = np.concatenate([u, c]) if len(c) else u
    return out[np.isin(out[:, 5], list(FUSED))]


def yw_weights():
    """YOLO-World's weights for --detector yw. Measured on 600 held-out Dhaka-AI photos with the merge
    rule below: large finds 58% of road users and names 46% right, medium 56% and 44%, small 51% and
    39% (UVH-26 + COCO alone: 44% and 34%). Large takes 1.6 s a photo on this laptop's CPU and 0.05 s
    on a T4; medium 0.8 s on the CPU. So large where there is a GPU, medium where there is not."""
    if YW_MODEL:
        return YW_MODEL
    import torch
    return "yolow_pk_l.pt" if torch.cuda.is_available() else "yolow_pk_m.pt"


def fuse_yw(yw_xyxy, yw_conf, yw_cls, cur, keep_iou=0.3, name_iou=0.5):
    """YOLO-World's boxes merged with the uvh pair's (cur, from fuse()): every YOLO-World box is
    kept; a uvh box is kept where YOLO-World found nothing (overlap below keep_iou), and people
    always; a YOLO-World box takes the uvh name where a uvh three- or two-wheeler box covers the
    same object (overlap name_iou or more). Measured by src/detector_precision.py and, on photos
    the rule was not chosen on, src/detector_heldout.py."""
    y = np.column_stack([np.asarray(yw_xyxy, float).reshape(-1, 4), np.asarray(yw_conf, float),
                         200 + np.asarray(yw_cls, float)])
    y = y[np.isin(y[:, 5], list(FUSED))]                  # drops "person": people come from COCO
    if not len(y):
        return cur
    if not len(cur):
        return y

    def overlap(a, b):
        x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
        x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        area = lambda q: (q[:, 2] - q[:, 0]) * (q[:, 3] - q[:, 1])
        return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)
    ov = overlap(cur, y)                                  # [uvh boxes, YOLO-World boxes]
    wheel = np.nonzero(np.isin(cur[:, 5], NAME_FROM_UVH))[0]
    if len(wheel):
        best = ov[wheel].argmax(axis=0)                   # the best-covering uvh wheeler per YOLO-World box
        hit = ov[wheel].max(axis=0) >= name_iou
        y[hit, 5] = cur[wheel[best[hit]], 5]
    person = cur[:, 5] == 100
    return np.concatenate([y, cur[person | (ov.max(axis=1) < keep_iou)]])


def _iou(a, b):
    a, b = np.asarray(a, float).reshape(-1, 4), np.asarray(b, float).reshape(-1, 4)
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = lambda q: (q[:, 2] - q[:, 0]) * (q[:, 3] - q[:, 1])
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def fuse_pk(pk_xyxy, pk_conf, pk_cls, coco_xyxy, coco_conf, coco_cls):
    """The fine-tuned model's vehicles and the COCO model's people, one list in FUSED labels."""
    v = np.column_stack([np.asarray(pk_xyxy, float).reshape(-1, 4), np.asarray(pk_conf, float), 300 + np.asarray(pk_cls, float)])
    c = np.column_stack([np.asarray(coco_xyxy, float).reshape(-1, 4), np.asarray(coco_conf, float), 100 + np.asarray(coco_cls, float)])
    return np.concatenate([v, c[c[:, 5] == 100]])


def fuse_remote(rec, sam3_conf=None, pk_conf=None, add_iou=0.3, same=0.6):
    """One frame from gpu/detect_remote.py -> [x1, y1, x2, y2, conf, label] in FUSED labels. SAM3 is asked
    fifteen names and two can fire on one object ("car" and "van"), so its strongest box per object is kept
    (overlap `same`), people apart from vehicles. The fine-tuned model's boxes, when it ran, are added where
    SAM3 found no vehicle (overlap below add_iou)."""
    sam3_conf = SAM3_CONF if sam3_conf is None else sam3_conf
    pk_conf = PK_CONF if pk_conf is None else pk_conf
    keep = []
    for person in (False, True):
        d = sorted([x for x in rec.get("sam3", []) if x[1] >= sam3_conf and x[0] in SAM3_NAMES and (x[0] == "person") == person],
                   key=lambda x: -x[1])
        mine = []
        for x in d:
            if not mine or _iou(x[2:6], [m[2:6] for m in mine]).max() < same:
                mine.append(x)
        keep += [[*x[2:6], x[1], 400 + SAM3_NAMES.index(x[0])] for x in mine]
    out = np.array(keep, float).reshape(-1, 6)
    veh = out[out[:, 5] != 400 + SAM3_NAMES.index("person")]
    add = [[*x[2:6], x[1], 300 + PK_NAMES.index(x[0])] for x in rec.get("yolo", []) if x[1] >= pk_conf and x[0] in PK_NAMES
           and (not len(veh) or _iou(x[2:6], veh[:, :4]).max() < add_iou)]
    return np.concatenate([out, np.array(add, float).reshape(-1, 6)])


PERSON_ID_OFFSET = 10 ** 7          # people come from a second tracker: keep their ids apart
MAX_GAP_S, MIN_LEN_S = 1.0, 1.0


# ---------- the homography ----------
def fit_h(img, world):
    import cv2
    H, _ = cv2.findHomography(np.asarray(img, float), np.asarray(world, float), 0)
    return H


def to_world(H, u, v):
    p = H @ np.vstack([np.asarray(u, float), np.asarray(v, float), np.ones(np.size(u))])
    return p[0] / p[2], p[1] / p[2]


def camera_h(cam):
    """The image-to-ground homography of a camera file. A file can carry its own ("H"), made from a camera model
    when the marked points alone leave the map undecided (src/pk_cameras.py, Lahore); otherwise it is fitted
    to the points."""
    if cam.get("H"):
        H = np.asarray(cam["H"], float)
        return H / H[2, 2]
    return fit_h(np.asarray(cam["image"], float), np.asarray(cam["world"], float))


def position_error(cam):
    """Error in metres at points not used for fitting; leave-one-out when there are none. A camera file that
    carries its own homography also carries the errors measured with its own model, left out the same way."""
    img, wld = np.asarray(cam["image"], float), np.asarray(cam["world"], float)
    H = camera_h(cam)
    if cam.get("H") and cam.get("left_out_error_m") and not cam.get("check_image"):
        return H, np.asarray(cam["left_out_error_m"], float), cam.get("left_out_how", "leave-one-out, camera model")
    if cam.get("check_image"):
        ci, cw = np.asarray(cam["check_image"], float), np.asarray(cam["check_world"], float)
        x, y = to_world(H, ci[:, 0], ci[:, 1])
        return H, np.hypot(x - cw[:, 0], y - cw[:, 1]), "held-out check points"
    if len(img) < 5:
        return H, np.array([]), "need 5 or more points (or check points) to measure the error"
    err = []
    for i in range(len(img)):
        keep = np.arange(len(img)) != i
        Hi = fit_h(img[keep], wld[keep])
        x, y = to_world(Hi, img[i:i + 1, 0], img[i:i + 1, 1])
        err.append(float(np.hypot(x[0] - wld[i, 0], y[0] - wld[i, 1])))
    return H, np.array(err), "leave-one-out over the fitting points"


# ---------- detection and tracking ----------
def weights(model):
    """The detector's weights file. A bare name is looked up in data/samples/ first, where the
    project keeps its copy: Ultralytics would otherwise download it into whatever folder the
    command runs from, and that fails with no internet (an evaluation room, a field site)."""
    if os.path.exists(model):
        return model
    kept = os.path.join(ROOT, "data", "samples", os.path.basename(model))
    return kept if os.path.exists(kept) else model


def _boxes(res, names, id_offset=0):
    """One tracker result -> rows without the frame number."""
    b = res.boxes
    if b is None or b.id is None:
        return []
    xyxy = b.xyxy.cpu().numpy(); ids = b.id.cpu().numpy().astype(int)
    cls = b.cls.cpu().numpy().astype(int); cf = b.conf.cpu().numpy()
    return [(int(i) + id_offset, names[int(c)], float(p), (x1 + x2) / 2, float(y2), x2 - x1, y2 - y1)
            for (x1, y1, x2, y2), i, c, p in zip(xyxy, ids, cls, cf) if int(c) in names]


def frames(src, stride):
    """Every stride-th frame of a file, a stream or a webcam, with its frame number."""
    import cv2
    cap = cv2.VideoCapture(src)
    k = 0
    while True:
        if k % stride:
            if not cap.grab():                  # skipped frames are not decoded
                break
        else:
            ok, img = cap.read()
            if not ok:
                break
            yield k, img
        k += 1
    cap.release()


def fused_tracker():
    """One ByteTrack, the same settings Ultralytics uses, fed the merged boxes of both detectors."""
    from ultralytics.trackers.byte_tracker import BYTETracker
    from ultralytics.utils import IterableSimpleNamespace, YAML
    from ultralytics.utils.checks import check_yaml
    return BYTETracker(IterableSimpleNamespace(**YAML.load(check_yaml("bytetrack.yaml"))))


def detect(source, fps, stride=1, minutes=0.0, model="yolo11n.pt", conf=0.25, detector="coco"):
    """Yields one list of rows per chunk: (track id, frame, raw type, confidence, u, v, box w, box h).
    detector "coco": the COCO model and its ByteTrack. "uvh": UVH-26 and the COCO model on the
    same frame, boxes merged by fuse(), then one ByteTrack over the merged boxes."""
    from ultralytics import YOLO
    src = int(source) if str(source).isdigit() else source
    coco = YOLO(weights(model))
    yw = pkm = None
    if detector == "gpu":
        import remote_detect                    # SAM3 (+ the fine-tuned model) on a borrowed Colab or Kaggle GPU
        pkw = weights(PK_MODEL)
        recs = remote_detect.boxes(source, stride, pkw if os.path.exists(pkw) else "") if isinstance(src, str) else None
        if recs is not None:
            yield from _remote_rows(recs, minutes, fps)
            return
        detector = "pk" if os.path.exists(weights(PK_MODEL)) else "yw"
        print("perception: no GPU answered; using the laptop's '%s' detector instead" % detector, flush=True)
    if detector == "pk":
        from ultralytics.engine.results import Boxes
        pkm = YOLO(weights(PK_MODEL))
        tracker = fused_tracker()
        uvh = None
    elif detector in ("uvh", "yw"):
        from ultralytics.engine.results import Boxes
        uvh = YOLO(weights(UVH_MODEL))
        tracker = fused_tracker()
        if detector == "yw":
            yw = YOLO(weights(yw_weights()))
            if list(yw.names.values()) != YW_NAMES:
                raise SystemExit("%s does not carry the baked road-user names %s" % (yw_weights(), YW_NAMES))
    else:
        uvh = None
    rows, frame, chunk_start = [], 0, 0
    per_chunk = int(minutes * 60 * fps) if minutes else 0
    total = 0                                   # frames in a file (0 for a live stream): for the progress line
    if isinstance(src, str) and os.path.exists(src):
        import cv2
        cap = cv2.VideoCapture(src)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        cap.release()
    t0, said = time.time(), 0.0
    for frame, img in frames(src, stride):
        if pkm is not None:
            bp = pkm.predict(img, conf=PK_CONF, imgsz=1024, verbose=False)[0].boxes
            bc = coco.predict(img, conf=conf, classes=[0], verbose=False)[0].boxes
            f = fuse_pk(bp.xyxy.cpu().numpy(), bp.conf.cpu().numpy(), bp.cls.cpu().numpy(),
                        bc.xyxy.cpu().numpy(), bc.conf.cpu().numpy(), bc.cls.cpu().numpy())
            out = tracker.update(Boxes(f.astype(np.float32), img.shape[:2]), img) if len(f) else np.zeros((0, 8))
            found = [(int(o[4]), FUSED[int(o[6])], float(o[5]), (o[0] + o[2]) / 2, float(o[3]), o[2] - o[0], o[3] - o[1])
                     for o in out if int(o[6]) in FUSED]
        elif uvh is None:
            found = _boxes(coco.track(img, persist=True, tracker="bytetrack.yaml", classes=list(COCO), conf=conf,
                                      verbose=False)[0], COCO)
        else:
            bu = uvh.predict(img, conf=conf, verbose=False)[0].boxes
            bc = coco.predict(img, conf=conf, classes=list(COCO), verbose=False)[0].boxes
            f = fuse(bu.xyxy.cpu().numpy(), bu.conf.cpu().numpy(), bu.cls.cpu().numpy(),
                     bc.xyxy.cpu().numpy(), bc.conf.cpu().numpy(), bc.cls.cpu().numpy())
            if yw is not None:
                by = yw.predict(img, conf=conf, verbose=False)[0].boxes
                f = fuse_yw(by.xyxy.cpu().numpy(), by.conf.cpu().numpy(), by.cls.cpu().numpy(), f)
            out = tracker.update(Boxes(f.astype(np.float32), img.shape[:2]), img) if len(f) else np.zeros((0, 8))
            found = [(int(o[4]), FUSED[int(o[6])], float(o[5]), (o[0] + o[2]) / 2, float(o[3]), o[2] - o[0], o[3] - o[1])
                     for o in out if int(o[6]) in FUSED]
        rows += [(r[0], frame) + r[1:] for r in found]
        frame += stride
        if time.time() - said >= 10:            # a progress line every 10 s, read by the web app
            said = time.time()
            rate = frame / max(said - t0, 1e-6)
            print("perception: frame %d%s, %.1f frames a second" % (
                frame, (" of %d (%.0f%%)" % (total, 100.0 * frame / total)) if total else "", rate), flush=True)
        if per_chunk and frame - chunk_start >= per_chunk:
            yield rows, chunk_start
            rows, chunk_start = [], frame
    if rows:
        yield rows, chunk_start


def _remote_rows(recs, minutes, fps):
    """detect()'s rows from the boxes a GPU sent home (remote_detect.boxes), through the same ByteTrack."""
    from ultralytics.engine.results import Boxes
    tracker = fused_tracker()
    per_chunk = int(minutes * 60 * fps) if minutes else 0
    rows, chunk_start = [], 0
    for rec in recs:
        frame = rec["frame"]
        f = fuse_remote(rec)
        out = tracker.update(Boxes(f.astype(np.float32), (rec["h"], rec["w"])), None) if len(f) else np.zeros((0, 8))
        rows += [(int(o[4]), frame, FUSED[int(o[6])], float(o[5]), (o[0] + o[2]) / 2, float(o[3]), o[2] - o[0], o[3] - o[1])
                 for o in out if int(o[6]) in FUSED]
        if per_chunk and frame - chunk_start >= per_chunk:
            yield rows, chunk_start
            rows, chunk_start = [], frame
    if rows:
        yield rows, chunk_start


# A person on a motorbike, bicycle or rickshaw is boxed as a person of its own, so without this rule a
# "pedestrian" rides along with every two-wheeler at its speed and the audit reports near misses between
# riders and their own vehicles (the first Lahore audit reported one: a "pedestrian" at 20 km/h a metre
# and a half behind a motorbike). See riders().
RIDEABLE = ("motorcycle", "bicycle", "three_wheeler")
RIDER_M, RIDER_DV, MOVING_MS, RIDER_SHARE, RIDER_MIN_S = 4.0, 1.5, 2.0, 0.5, 1.0
ON_FOOT_MAX_MS = 4.0


def place(g, fps):
    """A segment's heading (within its class's turning limit) and its footprint centre: a vehicle's box-bottom
    point moved half its footprint away from the camera along the line of sight; a person stays on the point."""
    yaw = kinematics.heading_limited(g["vx"], g["vy"], 1.0 / fps, kinematics.R_MIN[g["cls"]])
    x, y = g["x0"], g["y0"]
    if g["cls"] != "pedestrian":
        depth = 0.5 * g["L"] * np.abs(np.cos(yaw - g["phi"])) + 0.5 * g["W"] * np.abs(np.sin(yaw - g["phi"]))
        x, y = x + depth * np.cos(g["phi"]), y + depth * np.sin(g["phi"])
    return dict(g, yaw=yaw, x=x, y=y)


def riders(segs, fps):
    """The people who ride a vehicle, from the tracks alone. A person who stays within RIDER_M of a two- or
    three-wheeler, at a velocity within RIDER_DV m/s of its own, while both go faster than walking (MOVING_MS),
    for at least RIDER_SHARE of the time both are tracked (and RIDER_MIN_S or more) is its rider: the track
    is dropped, the vehicle already stands for them. A person who still goes faster than anyone walks on a
    road (median speed above ON_FOOT_MAX_MS) rides a vehicle the detector missed: kept, as a motorcycle.
    Returns (segments kept, riders dropped, people kept as motorcycles)."""
    veh = [g for g in segs if g["cls"] in RIDEABLE]
    keep, dropped, moved = [], 0, 0
    for g in segs:
        if g["cls"] != "pedestrian":
            keep.append(g)
            continue
        rider = False
        for v in veh:
            both, ip, iv = np.intersect1d(g["fr"], v["fr"], return_indices=True)
            if len(both) < RIDER_MIN_S * fps:
                continue
            d = np.hypot(g["x"][ip] - v["x"][iv], g["y"][ip] - v["y"][iv])
            dv = np.hypot(g["vx"][ip] - v["vx"][iv], g["vy"][ip] - v["vy"][iv])
            moving = (np.hypot(g["vx"][ip], g["vy"][ip]) > MOVING_MS) & (np.hypot(v["vx"][iv], v["vy"][iv]) > MOVING_MS)
            if ((d < RIDER_M) & (dv < RIDER_DV) & moving).sum() >= RIDER_SHARE * len(both):
                rider = True
                break
        if rider:
            dropped += 1
            continue
        if np.median(np.hypot(g["vx"], g["vy"])) > ON_FOOT_MAX_MS:
            g = dict(g, cls="motorcycle", raw="motorcycle", L=SIZES["motorcycle"][0], W=SIZES["motorcycle"][1])
            moved += 1
        keep.append(g)
    return keep, dropped, moved


def to_tracks(rows, H, fps, name, site, source, extra=None, detector="coco"):
    """Detections -> the common track format, the same steps as convert_dhatrax.py."""
    import collections
    by = collections.defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    segs = []
    for tid, rs in sorted(by.items()):
        rs.sort(key=lambda r: r[1])
        f = np.array([r[1] for r in rs]); t = f / fps
        raw = collections.Counter(r[2] for r in rs).most_common(1)[0][0]
        cls, (L, W) = RAW.get(raw, ("other", SIZES["other"]))
        u = np.array([r[4] for r in rs]); v = np.array([r[5] for r in rs])
        x, y = to_world(H, u, v)
        cut = np.nonzero(np.diff(t) > MAX_GAP_S)[0] + 1
        for seg in np.split(np.arange(len(t)), cut):
            ts = t[seg]
            if len(seg) < 4 or ts[-1] - ts[0] < MIN_LEN_S:
                continue
            T, sx, sy, vx, vy, measured = kinematics.smooth_track(ts, x[seg], y[seg], q=0.5, r=0.5, dt=1.0 / fps)
            # the line of sight at every frame, to move the box-bottom point to the footprint centre
            k = np.rint((ts - ts[0]) * fps).astype(int)
            x0, y0 = to_world(H, u[seg], v[seg]); x1, y1 = to_world(H, u[seg], v[seg] - 5.0)
            phi_m = np.arctan2(y1 - y0, x1 - x0)
            n = len(T)
            phi = np.arctan2(np.interp(np.arange(n), k, np.sin(phi_m)), np.interp(np.arange(n), k, np.cos(phi_m)))
            g = {"tid": int(tid), "cls": cls, "raw": raw, "L": L, "W": W, "x0": sx, "y0": sy, "vx": vx, "vy": vy,
                 "phi": phi, "measured": measured, "fr": int(round(T[0] * fps)) + np.arange(n, dtype=np.int64)}
            segs.append(place(g, fps))
    segs, dropped, moved = riders(segs, fps)
    if dropped or moved:
        print("perception: %d person tracks rode a two- or three-wheeler (dropped), %d more went faster than walking "
              "(kept as motorcycles)" % (dropped, moved), flush=True)
    out_rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    row = 0
    for g in segs:
        g = place(g, fps)                                   # again: a person kept as a motorcycle changes footprint
        n, fr = len(g["fr"]), g["fr"]
        a = len(agents["agent_id"])
        out_rows["frame"].append(fr.astype(np.int32)); out_rows["agent"].append(np.full(n, a, np.int32))
        for key in ("x", "y", "vx", "vy", "yaw"):
            out_rows[key].append(g[key].astype(np.float32))
        out_rows["real"].append(g["measured"])
        agents["agent_id"].append(g["tid"]); agents["cls"].append(g["cls"]); agents["raw_type"].append(g["raw"])
        agents["length"].append(g["L"]); agents["width"].append(g["W"])
        agents["row0"].append(row); agents["nrow"].append(n); agents["f0"].append(int(fr[0])); agents["f1"].append(int(fr[-1]))
        row += n
    if not agents["agent_id"]:
        return None
    out_rows = {k: np.concatenate(v) for k, v in out_rows.items()}
    agents = {"agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
              "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
              "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
              "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
              "f1": np.array(agents["f1"], np.int32)}
    meta = {"dataset": "OWN", "site": site, "recording": name, "fps": fps,
            "frame": "metres, the camera file's ground frame", "source": str(source),
            "licence": "team footage", "detector": detector,
            "sizes": "nominal per raw type: %s" % json.dumps({k: v[1] for k, v in RAW.items()})}
    meta.update({k: v for k, v in (extra or {}).items() if v})     # the camera file and the place, if known
    path = os.path.join(ROOT, "data", "tracks", "own", name + ".npz")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tracks.save(path, out_rows, agents, meta)
    return path


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate"); c.add_argument("camera")
    r = sub.add_parser("run"); r.add_argument("source"); r.add_argument("camera")
    r.add_argument("--name", required=True); r.add_argument("--site", default="own")
    r.add_argument("--stride", type=int, default=1); r.add_argument("--minutes", type=float, default=0)
    r.add_argument("--model", default="yolo11n.pt")
    r.add_argument("--detector", choices=["coco", "uvh", "yw", "pk", "gpu"], default="coco",
                   help="uvh: South Asian vehicle classes (three-wheeler, LCV, ...), slower; "
                        "yw: YOLO-World with rickshaw and cart names added to uvh, best and slowest")
    a = ap.parse_args()
    cam = json.load(open(a.camera, encoding="utf-8"))
    H, err, how = position_error(cam)
    if len(err):
        print("homography position error (%s): median %.2f m, worst %.2f m over %d points"
              % (how, np.median(err), err.max(), len(err)))
    else:
        print(how)
    if a.cmd == "calibrate":
        return
    t0 = time.time()
    for k, (rows, start) in enumerate(detect(a.source, cam["fps"], a.stride, a.minutes, a.model, detector=a.detector)):
        name = a.name if not a.minutes else "%s_%03d" % (a.name, k)
        path = to_tracks(rows, H, cam["fps"], name, a.site, a.source, detector=a.detector)
        print("%s: %d detections -> %s  (%.0f s so far)" % (name, len(rows), path, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
