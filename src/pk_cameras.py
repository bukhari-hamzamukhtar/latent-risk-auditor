"""
src/pk_cameras.py  -  ground calibration of the two Pakistani CCTV clips (data/pk_clips, made by pk_clips.py).

    python -E -P src/pk_cameras.py      # writes data/cameras/<clip>.json and <clip>.jpg, prints the errors

Nobody can walk these sites with a tape measure, so the ground points come from road markings whose size
is standard, and the error is measured at markings that were left out of the fit:

  lahore_safecity  two dashed lane lines. Lanes 3.65 m wide and dashes 3.0 m long are taken as given; the
                   gap between dashes and where the dashes of the second line start are fitted. The fitted
                   gap/dash ratio can be checked without any size at all, because the cross-ratio of four
                   dash ends on one line does not change under perspective.
                   Two parallel lines are not enough for a free homography: a shear along the road fits the
                   dash ends exactly as well wherever the second line's dashes are put, so the angle between
                   "along" and "across" is left to chance (a free fit put them 20 m along and tilted the
                   horizon by 17 degrees). The picture settles it with a camera model: the fence posts at the
                   top are vertical and parallel to within half a degree, so the camera is level (no tilt, no
                   roll), and its pixels are square. What is left is where the phone post cut the picture
                   out of the camera's frame, which moves the principal point sideways; it is taken as close
                   to the middle of the picture as the dash ends allow. The file then carries the camera's
                   own homography ("H"), which perception.py uses instead of fitting one.
  wah_junction     one zebra crossing across a dual carriageway (split by the median) and two lane dashes.
                   Zebra stripes are 0.5 m wide with 0.5 m gaps, so their centres are 1.0 m apart; that
                   gives metres across the road. The dashes (3.0 m) give metres along it. Stripe length,
                   where the second half of the crossing starts and where the dashes are, are fitted.

The fit moves the homography and those few unknown lengths together, minimising the error in pixels.
Then each marking is left out in turn, everything is fitted again without it, and the distance in metres
between where the marking is and where the fit says it should be is its error. For Wah the two dashes
are also checked against each other: with one left out, the other sets the scale along the road, and the
left-out dash is measured on that map.

The pixel positions were read off a traffic-free picture of each camera (the median of many frames, so
moving vehicles vanish), by thresholding the white paint and taking the two ends of each painted piece;
the far dashes of the Lahore camera and the ends of the faint Wah dashes were read off magnified frames.
"""
import json
import os
import sys

import cv2
import numpy as np
from scipy.optimize import least_squares

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
CLIPS = os.path.join(ROOT, "data", "pk_clips")
OUT = os.path.join(ROOT, "data", "cameras")

LANE, DASH, STRIPE_PITCH = 3.65, 3.0, 1.0

# ---- Lahore: dash ends (near end, far end) along each lane line, in order away from the camera ----
LHR_LINE1 = [((53.9, 381.5), (194.2, 296.7)), ((353.3, 205.0), (416.0, 172.7)), ((490.0, 129.3), (523.3, 115.0))]
LHR_LINE2 = [((264.5, 423.1), (372.9, 329.6)), ((492.7, 228.3), (540.7, 190.7))]

# ---- Wah: zebra stripes (index across the road -> near end, far end); None where the end is hidden ----
WAH_LEFT = {0: ((146.8, 256.8), (142.7, 245.7)), 1: ((163.2, 254.9), (158.3, 244.8)), 3: ((197.5, 253.4), (189.0, 241.3)),
            4: ((214.0, 252.0), (204.4, 240.7)), 5: ((230.4, 251.6), (219.3, 239.8)), 6: ((245.9, 250.2), (233.5, 238.5)),
            7: ((261.0, 249.2), (246.6, 237.3)), 8: ((277.1, 248.2), (260.6, 236.2)), 9: ((290.6, 246.6), (274.6, 235.2)),
            10: ((304.6, 245.5), (289.5, 234.4))}
WAH_RIGHT = {0: ((395.7, 243.5), (377.8, 233.4)), 1: ((407.7, 242.6), (389.0, 233.1)), 2: (None, (400.2, 232.5)),
             3: ((431.3, 241.4), (412.3, 232.4)), 5: ((458.8, 242.4), (435.1, 231.8)), 6: ((470.8, 241.6), None),
             7: ((481.2, 240.6), (458.2, 231.5)), 8: ((492.8, 240.5), (470.2, 231.5)), 9: ((504.1, 239.8), (480.1, 230.9)),
             10: ((514.8, 239.4), (492.0, 230.9)), 11: ((526.9, 239.2), (502.8, 230.5)), 12: ((540.9, 239.4), (512.1, 229.8))}
WAH_DASHES = {"dash_a": ((530.0, 291.0), (480.0, 266.0)), "dash_b": ((604.0, 284.0), (551.0, 263.0))}

PLACES = {
    "lahore_safecity": {"name": "Lahore Safe City camera", "city": "Lahore", "country": "Pakistan",
                        "sensor": "Safe City CCTV", "public": True,
                        "licence": "QUEST road-anomaly set (Natha et al. 2024), Zenodo 13832363, CC BY 4.0"},
    "wah_junction": {"name": "Wah Cantt junction", "city": "Wah Cantt", "country": "Pakistan",
                     "sensor": "junction PTZ camera", "public": True,
                     "licence": "QUEST road-anomaly set (Natha et al. 2024), Zenodo 13832363, CC BY 4.0"},
}
FPS = {"lahore_safecity": 30.0, "wah_junction": 20.0}


# ---------- the markings as (pixel, feature, end) and their ground positions for given unknowns ----------
def lahore_points():
    pts = []
    for line, dashes in ((1, LHR_LINE1), (2, LHR_LINE2)):
        for k, (a, b) in enumerate(dashes):
            pts += [(a, (line, k), 0), (b, (line, k), 1)]
    return pts


def lahore_world(pts, q):
    """q = (offset of line 2's dashes along the road, gap between dashes)."""
    off, gap = q
    out = []
    for _, (line, k), e in pts:
        y = k * (DASH + gap) + e * DASH + (off if line == 2 else 0.0)
        out.append((0.0 if line == 1 else LANE, y))
    return np.array(out)


def wah_points():
    pts = []
    for part, table in (("left", WAH_LEFT), ("right", WAH_RIGHT)):
        for k, ends in table.items():
            pts += [(p, (part, k), e) for e, p in enumerate(ends) if p]
    for n, (a, b) in WAH_DASHES.items():
        pts += [(a, (n, 0), 0), (b, (n, 0), 1)]
    return pts


def wah_world(pts, q):
    """q = (stripe length left, right half's first stripe across, its near edge along, stripe length right,
    dash_a across, along, dash_b across, along)."""
    ls_l, x_r, y_r, ls_r, xa, ya, xb, yb = q
    out = []
    for _, (f, k), e in pts:
        if f == "left":
            out.append((k * STRIPE_PITCH, e * ls_l))
        elif f == "right":
            out.append((x_r + k * STRIPE_PITCH, y_r + e * ls_r))
        elif f == "dash_a":
            out.append((xa, ya + e * DASH))
        else:
            out.append((xb, yb + e * DASH))
    return np.array(out)


def fit(pts, world, q0, H0):
    """The ground-to-image homography and the unknown lengths, least squares in pixels.
    Returns the image-to-ground homography, the unknowns and the pixel rms."""
    img = np.array([p[0] for p in pts], float)
    G0 = np.linalg.inv(H0)

    def res(z):
        G = np.append(z[:8], 1.0).reshape(3, 3)
        W = world(pts, z[8:])
        p = G @ np.c_[W, np.ones(len(W))].T
        return ((p[:2] / p[2]).T - img).ravel()
    r = least_squares(res, np.r_[(G0 / G0[2, 2]).ravel()[:8], q0], method="lm", max_nfev=200000)
    G = np.append(r.x[:8], 1.0).reshape(3, 3)
    H = np.linalg.inv(G)
    return H / H[2, 2], r.x[8:], float(np.sqrt(np.mean(r.fun ** 2)))


def level_camera(z):
    """Ground -> image for a level camera with square pixels; z = (f, cx, cy, pan, x, y, height)."""
    f, cx, cy, pan, x, y, h = z
    R = np.array([[np.sin(pan), -np.cos(pan), 0.0], [0.0, 0.0, -1.0], [np.cos(pan), np.sin(pan), 0.0]])
    G = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.0]]) @ np.c_[R[:, 0], R[:, 1], -R @ np.array([x, y, h])]
    return G / G[2, 2]


def fit_level(pts, world, q0, cx=None, start=None, starts=12, seed=0):
    """The level camera and the unknown lengths, least squares in pixels. cx=None leaves the principal point
    free sideways. Returns the image-to-ground homography, the unknowns, the pixel rms and the camera."""
    img = np.array([p[0] for p in pts], float)
    free = cx is None

    def cam(z):
        return np.r_[z[0], z[1], z[2:7]] if free else np.r_[z[0], cx, z[1:6]]

    def res(z):
        G = level_camera(cam(z))
        W = world(pts, z[-2:])
        p = G @ np.c_[W, np.ones(len(W))].T
        return ((p[:2] / p[2]).T - img).ravel()
    lo = [50] + ([-3000] if free else []) + [-6000, -2 * np.pi, -300, -300, 0.3, -40, 1.0]
    hi = [20000] + ([4000] if free else []) + [830, 2 * np.pi, 300, 300, 80, 40, 15.0]
    lo, hi = np.array(lo), np.array(hi)
    rng = np.random.default_rng(seed)
    tries = [] if start is None else [np.r_[start[0], start[1:2] if free else [], start[2:7], q0]]
    for _ in range(starts):
        tries.append(np.r_[rng.uniform(200, 2000), [rng.uniform(0, 1200)] if free else [], rng.uniform(-600, 0),
                           rng.uniform(-np.pi, np.pi), rng.uniform(-30, 30), rng.uniform(-40, 10), rng.uniform(3, 15), q0])
    best = None
    for z0 in tries:
        r = least_squares(res, np.clip(z0, lo + 1e-6, hi - 1e-6), method="trf", bounds=(lo, hi), max_nfev=4000)
        if best is None or r.cost < best.cost:
            best = r
    z = cam(best.x)
    H = np.linalg.inv(level_camera(z))
    return H / H[2, 2], best.x[-2:], float(np.sqrt(np.mean(best.fun ** 2))), z


def lahore_camera(pts):
    """The level camera with its principal point as close to the middle of the picture (x = 304) as the dash
    ends allow: the nearest one that fits within 0.01 px of the best fit anywhere."""
    _, q, floor, z = fit_level(pts, lahore_world, np.array([0.0, 5.0]), starts=40)
    mid = 304.0
    if abs(z[1] - mid) < 1:
        return fit_level(pts, lahore_world, q, cx=mid, start=z)
    good, bad = z[1], mid                       # bisect between a principal point that fits and the middle
    for _ in range(12):
        c = (good + bad) / 2
        if fit_level(pts, lahore_world, q, cx=c, start=z)[2] <= floor + 0.01:
            good = c
        else:
            bad = c
    return fit_level(pts, lahore_world, q, cx=good, start=z)


def leave_one_out_level(pts, world, q, z, by_point):
    """As leave_one_out, for the level camera with its principal point kept where it was chosen."""
    errs = []
    groups = [[i] for i in range(len(pts))] if by_point else \
        [[i for i, p in enumerate(pts) if p[1] == f] for f in sorted({p[1] for p in pts}, key=str)]
    for out in groups:
        keep = [p for i, p in enumerate(pts) if i not in out]
        Hk, qk, _, _ = fit_level(keep, world, q, cx=z[1], start=z, starts=4)
        Wk = world(pts, qk)
        errs += [float(np.hypot(*(to_ground(Hk, pts[i][0]) - Wk[i]))) for i in out]
    return np.array(errs)


def to_ground(H, uv):
    p = H @ np.r_[uv, 1.0]
    return p[:2] / p[2]


def leave_one_out(pts, world, q, H, skip=()):
    """Each feature (a dash, a stripe) left out in turn: metres between it and where the refit puts it."""
    errs = []
    for feat in sorted({p[1] for p in pts}, key=str):
        if feat[0] in skip:
            continue
        keep = [p for p in pts if p[1] != feat]
        Hk, qk, _ = fit(keep, world, q, H)
        Wk = world(pts, qk)
        errs += [float(np.hypot(*(to_ground(Hk, p[0]) - Wk[i]))) for i, p in enumerate(pts) if p[1] == feat]
    return np.array(errs)


def initial(pts, world, q0):
    img = np.array([p[0] for p in pts], float)
    H0 = cv2.findHomography(img, world(pts, q0), 0)[0]
    return H0


def median_picture(name, ranges, step):
    cap = cv2.VideoCapture(os.path.join(CLIPS, name + ".mp4"))
    keep, k = [], 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if any(a <= k <= b for a, b in ranges) and k % step == 0:
            keep.append(f)
        k += 1
    return np.median(np.stack(keep), axis=0).astype(np.uint8)


def write(name, pts, world, q, H, picture, note, extra=None):
    os.makedirs(OUT, exist_ok=True)
    W = world(pts, q)
    cv2.imwrite(os.path.join(OUT, name + ".jpg"), picture, [cv2.IMWRITE_JPEG_QUALITY, 92])
    cam = {"fps": FPS[name], "frame_image": name + ".jpg", "place": PLACES[name], "note": note,
           "image": [[round(float(u), 1), round(float(v), 1)] for (u, v), _, _ in pts],
           "world": [[round(float(x), 3), round(float(y), 3)] for x, y in W]}
    cam.update(extra or {})
    json.dump(cam, open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8"), indent=1)
    import perception
    _, err, how = perception.position_error(cam)
    print("  perception.py's own check (%s): median %.2f m, worst %.2f m over %d points"
          % (how, np.median(err), err.max(), len(err)))


def main():
    # Lahore: a level camera, since a free homography cannot decide the angle between the two directions
    pts = lahore_points()
    H, q, rms, z = lahore_camera(pts)
    e = leave_one_out_level(pts, lahore_world, q, z, by_point=False)
    ep = leave_one_out_level(pts, lahore_world, q, z, by_point=True)
    print("lahore_safecity: level camera f %.0f px, principal point (%.0f, %.0f), %.1f m up; line 2's dashes start "
          "%.2f m along" % (z[0], z[1], z[2], z[6], q[0]))
    print("  error at left-out points: median %.2f m, worst %.2f m over %d points" % (np.median(ep), ep.max(), len(ep)))
    # the cross-ratio of the four ends of two neighbouring dashes on line 2 gives gap/dash with no size assumed
    A, B, C, D = (np.array(p) for p in (LHR_LINE2[0][0], LHR_LINE2[0][1], LHR_LINE2[1][0], LHR_LINE2[1][1]))
    d = lambda P, Q: float(np.hypot(*(P - Q)))                       # noqa: E731
    cr = d(A, C) * d(B, D) / (d(B, C) * d(A, D))
    ratio = 1.0 / np.sqrt(1.0 - 1.0 / cr) - 1.0
    print("lahore_safecity: pixel rms %.2f; gap %.2f m, so gap/dash %.2f (the picture alone says %.2f)"
          % (rms, q[1], q[1] / DASH, ratio))
    print("  error at left-out dash ends: median %.2f m, worst %.2f m over %d points" % (np.median(e), e.max(), len(e)))
    pic = median_picture("lahore_safecity", [(0, 58), (171, 230)], 3)
    write("lahore_safecity", pts, lahore_world, q, H, pic,
          "Ground points from road markings of standard size (lanes 3.65 m, dashes 3.0 m); gap and the second "
          "line's offset fitted with a level camera (src/pk_cameras.py). Left-out dash ends: median %.2f m, "
          "worst %.2f m." % (np.median(e), e.max()),
          {"H": [[round(float(v), 10) for v in row] for row in H], "left_out_error_m": [round(float(v), 3) for v in ep],
           "left_out_how": "each point left out in turn, level camera refitted",
           "camera_model": {"f_px": round(float(z[0]), 1), "principal_point": [round(float(z[1]), 1), round(float(z[2]), 1)],
                            "pan_deg": round(float(np.degrees(z[3])), 2), "position_m": [round(float(v), 2) for v in z[4:7]],
                            "pixel_rms": round(rms, 3)}})

    # Wah
    pts = wah_points()
    q0 = np.array([3.0, 16.0, 0.0, 3.0, 19.0, -8.0, 24.0, -8.0])
    left = [p for p in pts if p[1][0] == "left"]
    H0 = cv2.findHomography(np.array([p[0] for p in left]), np.array([(p[1][1], 3.0 * p[2]) for p in left], float), 0)[0]
    H, q, rms = fit(pts, wah_world, q0, H0)
    e = leave_one_out(pts, wah_world, q, H, skip=("dash_a", "dash_b"))
    print("wah_junction: pixel rms %.2f; stripes %.2f m and %.2f m long; dashes %.2f m apart across the road"
          % (rms, q[0], q[3], abs(q[6] - q[4])))
    print("  error at left-out stripe ends: median %.2f m, worst %.2f m over %d points" % (np.median(e), e.max(), len(e)))
    for dash in ("dash_a", "dash_b"):
        keep = [p for p in pts if p[1][0] != dash]
        Hk, _, _ = fit(keep, wah_world, q, H)
        a, b = (to_ground(Hk, p[0]) for p in pts if p[1][0] == dash)
        print("  %s left out, measured on the map made without it: %.2f m long (painted 3.0 m)" % (dash, float(np.hypot(*(b - a)))))
    pic = median_picture("wah_junction", [(0, 560)], 10)
    write("wah_junction", pts, wah_world, q, H, pic,
          "Ground points from road markings of standard size (zebra stripes 1.0 m centre to centre, dashes 3.0 m); "
          "stripe lengths and positions fitted (src/pk_cameras.py). Left-out stripe ends: median %.2f m, worst %.2f m."
          % (np.median(e), e.max()))


if __name__ == "__main__":
    main()
