"""
ssm.py  -  surrogate safety measures, the baselines the risk margin is compared against.

Every road user is an oriented rectangle (centre, yaw, length, width), never a point or a
circle: a moped beside a bus is a near miss only if the rectangles get close, and a circle
around a 12 m bus would invent conflicts that never happened.

    ttc2d          time until two rectangles touch if both keep their current velocity
                   (two-dimensional TTC as in Jiao et al. 2023, which FLUID also uses)
    overlap        do two rectangles intersect right now (separating axis theorem)
    gap            shortest distance between two rectangles, 0 when they overlap
    occupancy      which ground cells a road user covers, and when it enters and leaves each
    pet_dgt        post-encroachment time and FLUID's dynamic gap time, from the occupancy
    conflict_type  rear end / sideswipe / angle / head on, FLUID's angle rule

All functions work on arrays of pairs at once, so a whole frame is one call.
"""

import numpy as np

INF = np.inf


def wrap(a):
    """Angle to (-pi, pi]."""
    return (a + np.pi) % (2 * np.pi) - np.pi


def corners(x, y, yaw, length, width):
    """[..., 4, 2] corners, counter-clockwise: front-left, rear-left, rear-right, front-right."""
    x, y, yaw, length, width = np.broadcast_arrays(*(np.asarray(v, np.float64) for v in (x, y, yaw, length, width)))
    c, s = np.cos(yaw)[..., None], np.sin(yaw)[..., None]
    lx = (length / 2)[..., None] * np.array([1.0, -1.0, -1.0, 1.0])
    ly = (width / 2)[..., None] * np.array([1.0, 1.0, -1.0, -1.0])
    return np.stack([x[..., None] + c * lx - s * ly, y[..., None] + s * lx + c * ly], -1)


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def overlap(ca, cb):
    """[P] bool: do rectangles ca[P,4,2] and cb[P,4,2] intersect (touching counts)."""
    axes = np.concatenate([ca[:, 1:3] - ca[:, 0:2], cb[:, 1:3] - cb[:, 0:2]], 1)    # [P,4,2] edge directions
    ax, ay = -axes[:, None, :, 1], axes[:, None, :, 0]                            # their normals [P,1,4]
    pa = ca[:, :, None, 0] * ax + ca[:, :, None, 1] * ay                          # [P, corner, axis]
    pb = cb[:, :, None, 0] * ax + cb[:, :, None, 1] * ay
    separated = (pa.max(1) < pb.min(1)) | (pb.max(1) < pa.min(1))
    return ~separated.any(1)


def _point_seg_dist(pts, p, q):
    """pts [P,4,2] to segments p->q [P,4,2]: [P,4,4] distances."""
    d = (q - p)[:, None]                                   # [P,1,4,2]
    w = pts[:, :, None] - p[:, None]                       # [P,4,4,2]
    t = np.clip((w * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0.0, 1.0)
    return np.linalg.norm(w - t[..., None] * d, axis=-1)


def gap(ca, cb):
    """[P] shortest distance between rectangles, 0 where they overlap."""
    pa, pb = np.roll(ca, -1, 1), np.roll(cb, -1, 1)
    g = np.minimum(_point_seg_dist(ca, cb, pb).min((1, 2)), _point_seg_dist(cb, ca, pa).min((1, 2)))
    return np.where(overlap(ca, cb), 0.0, g)


def _ray_hits(pts, u, poly):
    """Earliest time s >= 0 at which a point pts + s*u meets an edge of poly. [P]"""
    p = poly
    d = np.roll(poly, -1, 1) - p                           # edges [P,4,2]
    w = p[:, None] - pts[:, :, None]                       # [P,4 corners,4 edges,2]
    uu = u[:, None, None, :]
    den = _cross(uu, d[:, None])                           # [P,1,4]
    with np.errstate(divide="ignore", invalid="ignore"):
        s = _cross(w, d[:, None]) / den
        t = _cross(w, uu) / den
    ok = (np.abs(den) > 1e-12) & (s >= 0) & (t >= -1e-9) & (t <= 1 + 1e-9)
    return np.where(ok, s, INF).min((1, 2))


def ttc2d(ca, cb, va, vb, check_overlap=True):
    """[P] two-dimensional time to collision of rectangles moving at constant velocity.

    The first contact of two convex shapes is always a corner of one meeting an edge of the
    other, so it is enough to send a ray from every corner of A along the relative velocity
    and from every corner of B against it, and take the earliest hit.
    0 where the rectangles already overlap, inf where they never meet. A caller that has
    just checked overlap itself can pass check_overlap=False to skip doing it twice.
    """
    u = np.asarray(va, np.float64) - np.asarray(vb, np.float64)
    t = np.minimum(_ray_hits(ca, u, cb), _ray_hits(cb, -u, ca))
    return np.where(overlap(ca, cb), 0.0, t) if check_overlap else t


# ---------------------------------------------------------------- occupancy, PET and DGT

def upsample(t, x, y, yaw, sub):
    """Linear interpolation to `sub` times the frame rate; heading through its unit vector."""
    if sub <= 1 or len(t) < 2:
        return t, x, y, yaw
    tt = np.linspace(t[0], t[-1], (len(t) - 1) * sub + 1)
    c = np.interp(tt, t, np.cos(yaw))
    s = np.interp(tt, t, np.sin(yaw))
    return tt, np.interp(tt, t, x), np.interp(tt, t, y), np.arctan2(s, c)


def occupancy(x, y, yaw, length, width, times, cell=0.25, sub=5):
    """Ground cells a rectangle covers over a stretch of time, and when.

    Returns (keys, first_time, last_time), one entry per cell covered, a cell counting as
    covered at an instant when its centre lies inside the rectangle. At 10 frames a second a
    car at 36 km/h moves a whole metre between frames, so the track is first interpolated to
    `sub` times the frame rate; without that, entry and exit times are off by up to a frame
    each and PET by up to two (measured: 0.6 s against a true 0.4 s in test_ssm.py).
    """
    t, x, y, yaw = upsample(np.asarray(times, float), np.asarray(x, float), np.asarray(y, float),
                            np.asarray(yaw, float), sub)
    hl, hw = length / 2.0, width / 2.0
    k = int(np.ceil(np.hypot(hl, hw) / cell)) + 1
    off = np.arange(-k, k + 1)
    keys, tm = [], []
    for xi, yi, ai, ti in zip(x, y, yaw, t):
        ix0, iy0 = int(np.floor(xi / cell)), int(np.floor(yi / cell))
        gx, gy = np.meshgrid(ix0 + off, iy0 + off, indexing="ij")
        cx, cy = (gx + 0.5) * cell - xi, (gy + 0.5) * cell - yi
        c, s = np.cos(ai), np.sin(ai)
        inside = (np.abs(c * cx + s * cy) <= hl) & (np.abs(-s * cx + c * cy) <= hw)
        kk = (gx[inside].astype(np.int64) << 32) + (gy[inside].astype(np.int64) & 0xFFFFFFFF)
        keys.append(kk)
        tm.append(np.full(len(kk), ti))
    if not keys:
        return np.zeros(0, np.int64), np.zeros(0), np.zeros(0)
    keys, tm = np.concatenate(keys), np.concatenate(tm)
    u, inv = np.unique(keys, return_inverse=True)
    first = np.full(len(u), np.inf)
    last = np.full(len(u), -np.inf)
    np.minimum.at(first, inv, tm)
    np.maximum.at(last, inv, tm)
    return u, first, last


def pet_dgt(occ_a, occ_b):
    """Post-encroachment time and dynamic gap time from two occupancies, in seconds.

    PET: over every cell both road users covered, the time between the first one leaving
    and the second one arriving; 0 if they were ever in the same cell at the same instant.
    DGT (FLUID): the gap between the moments each road user first enters the shared area.
    Both are inf when the two never cover a common cell. Also returns the shared cell count.
    """
    ka, fa, la = occ_a
    kb, fb, lb = occ_b
    common, ia, ib = np.intersect1d(ka, kb, assume_unique=True, return_indices=True)
    if not len(common):
        return INF, INF, 0
    fa, la, fb, lb = fa[ia], la[ia], fb[ib], lb[ib]
    gaps = np.where(fa < fb, fb - la, fa - lb)
    return max(0.0, float(gaps.min())), abs(float(fa.min() - fb.min())), len(common)


# ---------------------------------------------------------------- conflict type

def conflict_type(xa, ya, yawa, xb, yb, yawb):
    """FLUID's rule (their Fig. 12) from the two yaws and the line joining the two centres.

    d = angle between the yaws (0..180). theta_i = angle between road user i's yaw and the
    line joining the centres, folded to 0..90.  d < 30: rear end if both thetas < 30, else
    sideswipe;  30 <= d <= 120: angle;  d > 120: head on.
    """
    d = np.degrees(np.abs(wrap(np.asarray(yawa) - np.asarray(yawb))))
    b = np.arctan2(np.asarray(yb) - ya, np.asarray(xb) - xa)
    def fold(a):
        a = np.degrees(np.abs(wrap(a)))
        return np.minimum(a, 180.0 - a)
    th = np.maximum(fold(yawa - b), fold(yawb - b))
    return np.where(d > 120, "head on", np.where(d >= 30, "angle", np.where(th < 30, "rear end", "sideswipe")))
