"""
kinematics.py  -  kinematic state from noisy positions (BO-2).

A camera-based tracker gives one ground point per frame, and that point jitters: the box
edge wanders by a few pixels, which on a CCTV view is tens of centimetres. Differentiating
it directly gives speeds that jump by several m/s from one frame to the next. This module
smooths each track with a constant-velocity Kalman filter followed by a Rauch-Tung-Striebel
backward pass, which uses the whole track (past and future frames) and so has no lag.

    smooth_track(t, x, y)  ->  x, y, vx, vy on every frame from first to last detection,
                               with frames the detector missed filled by the model
    heading(vx, vy)        ->  yaw from the direction of travel, held while nearly stopped

Model, per axis, state (position, velocity):
    x_k+1 = F x_k + w,  F = [[1, dt], [0, 1]],  w ~ N(0, q * [[dt^3/3, dt^2/2], [dt^2/2, dt]])
    z_k   = position + v,  v ~ N(0, r^2)
q (m^2/s^3) says how hard road users can change speed, r (m) how much the detector jitters.
The x and y axes share every matrix, so the covariance is computed once and applied to both.
"""

import numpy as np


def smooth_track(t, x, y, q=2.0, r=0.3, dt=None):
    """Kalman + RTS smoothing of one track.

    t  : times of the detections, seconds, increasing (gaps allowed)
    x,y: positions in metres at those times
    dt : the frame period; frames between detections are filled. Default: median spacing.
    Returns (times, x, y, vx, vy, measured) on a regular grid from the first detection to
    the last; `measured` marks the frames that had a detection.
    """
    t = np.asarray(t, float)
    if dt is None:
        dt = float(np.median(np.diff(t))) if len(t) > 1 else 0.1
    k = np.rint((t - t[0]) / dt).astype(int)
    n = int(k[-1]) + 1
    zx = np.full(n, np.nan)
    zy = np.full(n, np.nan)
    zx[k], zy[k] = x, y
    measured = ~np.isnan(zx)

    q11, q12, q22 = q * dt ** 3 / 3, q * dt ** 2 / 2, q * dt
    rr = r * r
    # forward filter; covariance p = [[a, b], [b, c]] is shared by both axes
    fx = np.empty((n, 2)); fy = np.empty((n, 2))
    pa = np.empty(n); pb = np.empty(n); pc = np.empty(n)
    ppa = np.empty(n); ppb = np.empty(n); ppc = np.empty(n)      # predicted covariance
    sx = np.array([zx[0], 0.0]); sy = np.array([zy[0], 0.0])
    if n > 1 and measured[1]:                                     # a better first velocity guess
        sx[1] = (zx[1] - zx[0]) / dt; sy[1] = (zy[1] - zy[0]) / dt
    a, b, c = rr, 0.0, 25.0                                       # start: speed unknown to ~5 m/s
    for i in range(n):
        if i:
            sx = np.array([sx[0] + dt * sx[1], sx[1]])
            sy = np.array([sy[0] + dt * sy[1], sy[1]])
            a, b, c = a + 2 * dt * b + dt * dt * c + q11, b + dt * c + q12, c + q22
        ppa[i], ppb[i], ppc[i] = a, b, c
        if measured[i]:
            s = a + rr
            ka, kb = a / s, b / s
            ix, iy = zx[i] - sx[0], zy[i] - sy[0]
            sx = np.array([sx[0] + ka * ix, sx[1] + kb * ix])
            sy = np.array([sy[0] + ka * iy, sy[1] + kb * iy])
            a, b, c = (1 - ka) * a, (1 - ka) * b, c - kb * b
        fx[i], fy[i] = sx, sy
        pa[i], pb[i], pc[i] = a, b, c

    # backward pass: x_s[i] = x_f[i] + C_i (x_s[i+1] - F x_f[i]),  C = P_f F^T P_pred^-1
    ox, oy = fx.copy(), fy.copy()
    for i in range(n - 2, -1, -1):
        a, b, c = pa[i], pb[i], pc[i]
        # P_f F^T
        m11, m12, m21, m22 = a + dt * b, b, b + dt * c, c
        A, B, C = ppa[i + 1], ppb[i + 1], ppc[i + 1]
        det = A * C - B * B
        i11, i12, i22 = C / det, -B / det, A / det
        g11, g12 = m11 * i11 + m12 * i12, m11 * i12 + m12 * i22
        g21, g22 = m21 * i11 + m22 * i12, m21 * i12 + m22 * i22
        for o, f in ((ox, fx), (oy, fy)):
            d0 = o[i + 1, 0] - (f[i, 0] + dt * f[i, 1])
            d1 = o[i + 1, 1] - f[i, 1]
            o[i, 0] = f[i, 0] + g11 * d0 + g12 * d1
            o[i, 1] = f[i, 1] + g21 * d0 + g22 * d1
    times = t[0] + np.arange(n) * dt
    return times, ox[:, 0], oy[:, 0], ox[:, 1], oy[:, 1], measured


def heading(vx, vy, still=0.7, fallback=0.0):
    """Yaw from the direction of travel. While slower than `still` m/s the direction of travel
    is noise, so the last reliable heading is held (and the first one used before it)."""
    vx, vy = np.asarray(vx, float), np.asarray(vy, float)
    yaw = np.arctan2(vy, vx)
    ok = np.hypot(vx, vy) >= still
    if not ok.any():
        return np.full(len(vx), fallback)
    idx = np.where(ok, np.arange(len(vx)), -1)
    np.maximum.accumulate(idx, out=idx)
    first = int(np.argmax(ok))
    idx[idx < 0] = first
    return yaw[idx]


# tightest turning radius per class, metres: a vehicle at full lock (kinematic bicycle model)
R_MIN = {"car": 5.0, "bus": 9.0, "truck": 8.0, "motorcycle": 2.5, "bicycle": 2.0,
         "three_wheeler": 3.0, "other": 5.0, "pedestrian": 0.0}


def heading_limited(vx, vy, dt, r_min, still=0.7):
    """Yaw from the direction of travel, turning no faster than the vehicle can.

    A vehicle whose tightest turn has radius r_min cannot change heading faster than v / r_min
    (the kinematic bicycle model at full lock). Yaw taken straight from the direction of travel
    breaks that whenever the tracked point jumps: on DhaTraX a stopping bus's point ran back and
    sideways, its yaw swung 60 degrees in a second, and the turned 9 m box swept into the next
    lane. Here the yaw follows the direction of travel only as fast as v / r_min allows. It
    follows it as an axis, so a road user that rolls backwards keeps its orientation (a
    rectangle turned by 180 degrees is the same rectangle); the whole track is then turned
    round once if it ended up facing against its motion. r_min = 0 means no limit.
    """
    vx, vy = np.asarray(vx, float), np.asarray(vy, float)
    target = heading(vx, vy, still)
    if r_min <= 0 or len(target) < 2:
        return target
    v = np.hypot(vx, vy)
    step = v * dt / r_min
    yaw = np.empty(len(target))
    yaw[0] = target[0]
    for i in range(1, len(target)):
        d = (target[i] - yaw[i - 1] + np.pi / 2) % np.pi - np.pi / 2      # shortest turn to the axis
        yaw[i] = yaw[i - 1] + min(step[i], max(-step[i], d))
    moving = v >= still
    if moving.any() and np.mean(np.cos(yaw[moving] - np.arctan2(vy[moving], vx[moving]))) < 0:
        yaw = yaw + np.pi
    return np.arctan2(np.sin(yaw), np.cos(yaw))
