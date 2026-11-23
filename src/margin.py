"""
margin.py  -  the risk margin (BO-4): the smallest change that turns a near miss into a collision.

For one pair of road users, A and B, one of them is replayed under a small change while the
other does exactly what it did in the recording, and the change is shrunk until the two
rectangles stop touching. What survives is the risk margin, in units an engineer can act on.

Change families (the scope's "arriving half a second later, moving a few km/h faster,
absence of braking"):

    shift   A follows its recorded path and speed profile, delta seconds later or earlier
    speed   from T_REF seconds before the riskiest moment, A covers its recorded path a
            fraction faster or slower at every instant (a stopped road user stays stopped);
            reported in km/h at the speed A had when the change starts
    brake   A starts the braking it really did, delta seconds later (only where A brakes)

Each family is searched in both directions and for both road users where that makes sense.
The search is a grid followed by bisection, so contact intervals narrower than the grid
step could in principle be missed; the grid step is 0.15 s / 2.5% (a contact between road
users several metres long lasts far longer than that in either unit) and the bisection
refines to well under a millisecond.

Assumptions, written into every result so a reader can judge it:
    * the changed road user keeps its recorded path; only its timing along the path changes
    * the other road user does not react to the change (rigid replay)
    * road users are rectangles of their median detected length and width
    * motion is the Kalman-smoothed track (kinematics.py), so a jump in the detector's
      output cannot create a collision that never could have happened

Contact is two rectangles overlapping at any instant, checked at SUB times the frame rate.
"""

import numpy as np

import kinematics
import ssm

SUB = 5            # contact checked at 5x the frame rate (50 Hz on 10 fps data)
BEFORE = 4.0       # seconds of the pair's history replayed before the riskiest moment
AFTER = 3.0        # and after it
T_REF = 3.0        # the speed change starts this long before the riskiest moment
SHIFT_MAX = 3.0    # seconds
SPEED_MAX = 0.5    # fraction: up to 50% faster or slower
BRAKE_MAX = 3.0    # seconds of later braking
A_BRAKE = 1.5      # m/s^2: deceleration that counts as braking
V_BRAKE = 1.5      # m/s: braking only counts from at least this speed
GRID = 21          # coarse grid points per family and direction
REACH_SLACK = 0.6  # metres; see contact()
BISECT = 10        # bisection steps after the grid

ASSUME = {
    "shift": "follows its recorded path and speed profile, shifted in time; the other road user does what it did",
    "speed": "covers its recorded path faster or slower at every instant from the start of the change; the other does what it did",
    "brake": "starts the braking it really did, later; the other does what it did",
}


class Motion:
    """One road user's smoothed motion over a window, with ways to replay it changed."""

    def __init__(self, t, x, y, yaw, length, width, smooth=True, q=2.0, r=0.1):
        t = np.asarray(t, float)
        if smooth and len(t) >= 3:
            T, x, y, vx, vy, _ = kinematics.smooth_track(t, x, y, q=q, r=r, dt=float(np.median(np.diff(t))))
            yaw = np.interp(T, t, np.unwrap(yaw))
            t = T
        else:
            x, y = np.asarray(x, float), np.asarray(y, float)
            vx, vy = np.gradient(x, t), np.gradient(y, t)
            yaw = np.unwrap(np.asarray(yaw, float))
        self.t, self.x, self.y, self.yaw = t, x, y, yaw
        self.v = np.hypot(vx, vy)
        ds = np.hypot(np.diff(x), np.diff(y))
        self.s = np.concatenate([[0.0], np.cumsum(ds)])          # distance travelled
        self.L, self.W = float(length), float(width)
        self.t0, self.t1 = t[0], t[-1]
        # the path as a function of distance: keep samples where the distance grows
        keep = np.concatenate([[True], np.diff(self.s) > 1e-4])
        self.ps, self.px, self.py = self.s[keep], x[keep], y[keep]
        self.pc, self.pn = np.cos(yaw[keep]), np.sin(yaw[keep])
        self.end_yaw = yaw[-1]
        self.v_end = self.v[-1]

    # -- recorded state at given times (times may be any shape) --
    def at(self, T):
        T = np.asarray(T, float)
        present = (T >= self.t0) & (T <= self.t1)
        c = np.interp(T, self.t, np.cos(self.yaw))
        s = np.interp(T, self.t, np.sin(self.yaw))
        return np.interp(T, self.t, self.x), np.interp(T, self.t, self.y), np.arctan2(s, c), present

    def dist_at(self, T):
        """Distance travelled by time T, continued at the final speed after the track ends."""
        T = np.asarray(T, float)
        d = np.interp(T, self.t, self.s)
        return np.where(T > self.t1, self.s[-1] + self.v_end * (T - self.t1), d)

    def along(self, d):
        """Position and heading after travelling distance d along the recorded path; beyond the
        last point the path continues straight along the final heading."""
        d = np.asarray(d, float)
        x = np.interp(d, self.ps, self.px)
        y = np.interp(d, self.ps, self.py)
        over = np.maximum(d - self.ps[-1], 0.0)
        x = x + over * np.cos(self.end_yaw)
        y = y + over * np.sin(self.end_yaw)
        c = np.interp(d, self.ps, self.pc)
        s = np.interp(d, self.ps, self.pn)
        return x, y, np.arctan2(s, c)

    def on_path(self, T, d):
        """Is the changed road user in the scene, at time T with distance d travelled?

        During the time the recording shows it, yes, and it may run past the point where it
        stopped (exactly the rear-end case). After its track ends, only if it is running late
        and is still short of the end of its recorded path. With no change at all this is
        exactly the recording's own presence, so a zero change can never cause a contact the
        recording does not have. An earlier version kept it present after its track ended,
        gliding on at its last speed, and found "collisions at zero change" for pairs whose
        rectangles were metres apart.
        """
        T = np.asarray(T, float)
        return (T >= self.t0) & ((T <= self.t1) | (d < self.s[-1] - 0.5))

    # -- the three changes, each for a whole grid of magnitudes at once: arrays [G, nT] --
    def shifted(self, T, deltas):
        TT = T[None, :] - np.asarray(deltas, float)[:, None]
        x, y, yaw, present = self.at(TT)
        return x, y, yaw, present

    def sped(self, T, fracs, t_ref):
        fr = np.asarray(fracs, float)[:, None]
        d_ref = float(self.dist_at(t_ref))
        d = self.dist_at(T)[None, :]
        d = np.where(T[None, :] >= t_ref, d_ref + (1.0 + fr) * (d - d_ref), d)
        x, y, yaw = self.along(d)
        present = self.on_path(np.broadcast_to(T[None, :], d.shape), d)
        return x, y, yaw, present

    def braked_later(self, T, deltas, t_b):
        dl = np.asarray(deltas, float)[:, None]
        v_b = float(np.interp(t_b, self.t, self.v))
        d_b = float(self.dist_at(t_b))
        TT = np.broadcast_to(T[None, :], (len(deltas), len(T)))
        coast = d_b + v_b * (TT - t_b)                                   # still at the old speed
        after = d_b + v_b * dl + (self.dist_at(TT - dl) - d_b)           # the same braking, later
        d = np.where(TT < t_b, self.dist_at(TT), np.where(TT < t_b + dl, coast, after))
        x, y, yaw = self.along(d)
        present = self.on_path(TT, d)
        return x, y, yaw, present

    def braking_onset(self, t_star):
        """Start of the last braking episode around the riskiest moment, or None."""
        if len(self.t) < 3:
            return None
        dt = float(np.median(np.diff(self.t)))
        # 1 s moving average, but never longer than the track: on a road user seen for under a
        # second the window outgrew the track and crashed the search (the last Athens file)
        k = min(max(1, int(round(1.0 / dt))), len(self.v))
        w = np.ones(k)                                                   # normalised at the ends so the
        v = np.convolve(self.v, w, mode="same") / np.convolve(np.ones_like(self.v), w, mode="same")  # edges do not sag
        a = np.gradient(v, self.t)
        win = (self.t >= t_star - 4.0) & (self.t <= t_star + 1.0)
        hard = np.nonzero(win & (a <= -A_BRAKE))[0]
        if not len(hard):
            return None
        i = hard[0]
        while i > 0 and a[i - 1] < -0.3:                                 # walk back to where it began
            i -= 1
        if v[i] < V_BRAKE:
            return None
        return float(self.t[i])


def contact(x, y, yaw, present, other, L, W, oL, oW, h=None):
    """First contact time index per grid row, -1 if none. x.. are [G, nT]; other = (x, y, yaw, present) [nT].

    Contact is checked in continuous time: at every sample the rectangles are tested for
    overlap, and between one sample and the next an exact two-dimensional TTC over the step
    (each rectangle moving straight at its step velocity) catches a touch shorter than the
    step. Sampling alone misses a grazing contact that lasts less than one step, which
    showed up in test_margin.py as an 18.4% speed margin where the true one is 17.4%.
    """
    G, n = x.shape
    if n == 0:
        return np.full(G, -1)
    ox, oy, oyaw, opres = other
    both = present & opres[None, :]
    # The exact tests only run where the centres are close enough for the rectangles to
    # touch within one step: half of each diagonal plus REACH_SLACK, which covers a relative
    # speed of 30 m/s over a 0.02 s step. Far apart, nothing can touch, and that is almost
    # every instant of almost every replay.
    reach = 0.5 * np.hypot(L, W) + 0.5 * np.hypot(oL, oW) + REACH_SLACK
    near = both & (np.hypot(x - ox[None, :], y - oy[None, :]) <= reach)
    hit = np.zeros((G, n), bool)
    if near.any():
        gi, ki = np.nonzero(near)
        ca = ssm.corners(x[gi, ki], y[gi, ki], yaw[gi, ki], L, W)
        cb = ssm.corners(ox[ki], oy[ki], oyaw[ki], oL, oW)
        hit[gi, ki] = ssm.overlap(ca, cb)
        if h is not None and n > 1:
            # between sample k and k+1 (both present at both), each box moves at its step velocity
            k1 = np.minimum(ki + 1, n - 1)
            ok = (ki < n - 1) & both[gi, k1] & ~hit[gi, ki]
            if ok.any():
                g2, k2 = gi[ok], ki[ok]
                va = np.stack([(x[g2, k2 + 1] - x[g2, k2]) / h, (y[g2, k2 + 1] - y[g2, k2]) / h], 1)
                vb = np.stack([(ox[k2 + 1] - ox[k2]) / h, (oy[k2 + 1] - oy[k2]) / h], 1)
                hit[g2, k2] |= ssm.ttc2d(ca[ok], cb[ok], va, vb, check_overlap=False) <= h
    first = np.where(hit.any(1), hit.argmax(1), -1)
    return first


def search(make, other, L, W, oL, oW, hi, h=None):
    """Smallest magnitude in [0, hi] that gives contact. make(values) -> (x, y, yaw, present).
    Returns (margin, contact index) or (None, -1) if there is none up to hi."""
    grid = np.linspace(0.0, hi, GRID)
    first = contact(*make(grid), other, L, W, oL, oW, h)
    hit = np.nonzero(first >= 0)[0]
    if not len(hit):
        return None, -1
    i = int(hit[0])
    if i == 0:
        return 0.0, int(first[0])
    lo, up, idx = grid[i - 1], grid[i], int(first[i])
    for _ in range(BISECT):
        mid = 0.5 * (lo + up)
        f = contact(*make(np.array([mid])), other, L, W, oL, oW, h)[0]
        if f >= 0:
            up, idx = mid, int(f)
        else:
            lo = mid
    return float(up), idx


def pair_margins(ma, mb, t_star):
    """All margins for one pair. ma, mb: Motion of road users A and B. t_star: riskiest moment."""
    lo = max(min(ma.t0, mb.t0), t_star - BEFORE)
    hi = min(max(ma.t1, mb.t1), t_star + AFTER)
    dt = float(np.median(np.diff(ma.t)))
    h = dt / SUB
    T = np.arange(lo, hi + 1e-9, h)
    out = []
    rec_a, rec_b = ma.at(T), mb.at(T)
    # already touching in the recording: no change is needed, and that usually means the
    # detector drew boxes that are too big or two boxes on one road user
    touching = contact(rec_a[0][None], rec_a[1][None], rec_a[2][None], rec_a[3][None], rec_b,
                       ma.L, ma.W, mb.L, mb.W, h)[0] >= 0
    for who, me, other, rec_other in (("A", ma, mb, rec_b), ("B", mb, ma, rec_a)):
        jobs = []
        if who == "A":                       # a shift of A by +d is a shift of B by -d: do it once
            jobs += [("shift", +1, SHIFT_MAX, lambda g: me.shifted(T, g)),
                     ("shift", -1, SHIFT_MAX, lambda g: me.shifted(T, -g))]
        t_ref = max(me.t0, t_star - T_REF)
        jobs += [("speed", +1, SPEED_MAX, lambda g, t_ref=t_ref: me.sped(T, g, t_ref)),
                 ("speed", -1, SPEED_MAX, lambda g, t_ref=t_ref: me.sped(T, -g, t_ref))]
        t_b = me.braking_onset(t_star)
        if t_b is not None:
            jobs += [("brake", +1, BRAKE_MAX, lambda g, t_b=t_b: me.braked_later(T, g, t_b))]
        for fam, sign, cap, make in jobs:
            m, idx = search(make, rec_other, me.L, me.W, other.L, other.W, cap, h)
            res = {"family": fam, "who": who, "sign": sign, "margin": m, "contact_t": float(T[idx]) if idx >= 0 else None}
            if fam == "speed":
                v_ref = float(np.interp(t_ref, me.t, me.v))
                res["t_ref"] = t_ref
                res["kmh"] = None if m is None else m * v_ref * 3.6
                res["v_ref_kmh"] = v_ref * 3.6
            if fam == "brake":
                res["t_brake"] = t_b
            out.append(res)
    return out, bool(touching), T


def recorded_min_gap(ma, mb, T):
    """Closest the two rectangles came in the recording over times T (0 if they overlap).

    A margin only means something when it is larger than what the boxes can resolve. Two
    road users whose rectangles came within a few centimetres in the recording show a
    margin of almost zero, but a drone box is only good to perhaps 10 to 20 cm, so such a
    pair is "too close to call" rather than precisely measured.
    """
    xa, ya, wa, pa = ma.at(T)
    xb, yb, wb, pb = mb.at(T)
    both = pa & pb
    if not both.any():
        return float("inf")
    reach = 0.5 * np.hypot(ma.L, ma.W) + 0.5 * np.hypot(mb.L, mb.W) + 3.0
    near = both & (np.hypot(xa - xb, ya - yb) <= reach)
    if not near.any():
        return float("inf")
    ca = ssm.corners(xa[near], ya[near], wa[near], ma.L, ma.W)
    cb = ssm.corners(xb[near], yb[near], wb[near], mb.L, mb.W)
    return float(ssm.gap(ca, cb).min())


def summary(results):
    """The smallest margin per family, as the report shows it."""
    best = {}
    for r in results:
        if r["margin"] is None:
            continue
        key = r["family"]
        val = r["kmh"] if key == "speed" else r["margin"]
        if key not in best or val < best[key][0]:
            best[key] = (val, r)
    return best
