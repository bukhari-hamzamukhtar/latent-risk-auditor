"""
world.py  -  re-run a recorded scene with a change, every road user reacting (Phase 3).

    python -E -P src/world.py FI_20250120_video --t0 300 --minutes 10 --who motorcycle --kmh -5
    python -E -P src/world.py FI_20250120_video --t0 300 --minutes 10 --validate     # no change: how faithful is it
    python -E -P src/scenario.py ...     # both worlds, audited and compared (the usual way in)

The audit's what-ifs change one road user and replay everyone else exactly as recorded. That
answers "how close did this encounter come". It cannot answer "what happens at this junction
if every motorcycle rides 5 km/h slower", because then the others would react: the car behind a
slower motorcycle brakes, and a motorcycle that arrives later meets different traffic. This
module moves a whole scene forward under a change, with every road user reacting.

How it moves road users (a reactive replay, the usual way to make recorded traffic react):
  * Each road user keeps the path it really took: the route is data, not invented.
  * Along that path it keeps to a timetable: unchanged, its recorded one; changed, its recorded
    speed lowered by some km/h, scaled or capped, with tracking glitches cleaned out first
    (clean_speed) and integrated again.
  * A road user with nobody in its way is exactly on its timetable, so with no change the world
    is the recording, to the centimetre.
  * Every half second everyone's footprint is predicted 0.4 to 3.2 s ahead: those on their
    timetable from it, those under physics from their speed, how fast they can speed up and
    where they decided to stop. Overlaps the recording itself had (the same two road users at
    the same places at about the same moment) are data, not a conflict, and are ignored.
  * For each predicted conflict one road user gives way. Same direction, one clearly behind:
    it follows the one in front with the Intelligent Driver Model on the real gap. Otherwise
    (crossing, head on, side by side) whoever reaches ground the other is about to cover first
    goes, and the other stops short of it; a road user standing in the way keeps its place.
  * A road user giving way is moved by physics (IDM, with the time headway and standstill gap
    fitted per city and class by fit_idm.py). When the way is clear it speeds up at its own
    comfortable rate until it moves at the speed its timetable had at that place, and only then
    rejoins the timetable, later by the time it lost. It never jumps and never races to catch up.
  * Two road users each waiting for the other are released, the one held longer first.
  * A road user may also STEER instead of braking (STEER, --no-steer to switch it off): it moves
    sideways off its recorded path by the smallest step (0.4 m at a time, at most 1 to 1.5 m by
    class) that clears every predicted conflict for the whole look-ahead. The move is bounded by
    the kinematic bicycle model (no sideways motion standing still; sideways acceleration at most
    half of v^2 / R_min, the rest kept for the path's own bends; heading at most 20 degrees off
    the path), and it may only use ground some road user of its kind really used in the
    recording, so it never leaves the road. Not at a crossing (there drivers brake), and past one
    in front only two- and three-wheelers squeeze by, by at most 1 m. When its own path is
    clear again it moves back onto it the same way.

Two worlds are compared, never a world with reality: the world with the change and the same
world without it (scenario.py builds both the same way, so the only difference is the change).
Whatever the model gets wrong, it gets wrong in both. --validate reports how far the unchanged
world drifts from what really happened.

Writes data/tracks/scenario/<recording>__<tag>.npz in the common track format, so the audit's
own steps find the near misses of each world. That folder is never part of a dataset audit,
a fit or an overall number.
"""
import argparse, glob, json, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kinematics  # noqa: E402
import ssm  # noqa: E402
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "tracks", "scenario")

# physical limits per class: comfortable acceleration, comfortable braking, hardest braking (m/s^2)
LIMITS = {"car": (2.0, 2.5, 7.0), "bus": (1.2, 2.0, 5.0), "truck": (1.2, 2.0, 5.0), "motorcycle": (2.5, 3.0, 7.0),
          "bicycle": (1.2, 2.0, 4.0), "three_wheeler": (1.5, 2.5, 5.5), "pedestrian": (1.0, 1.5, 3.0), "other": (2.0, 2.5, 6.0)}
DEFAULT_IDM = {"T": 1.0, "s0": 2.0}
VRU_IDM = {"pedestrian": {"T": 0.5, "s0": 0.5}, "bicycle": {"T": 0.8, "s0": 1.0}}


def idm_params(dataset):
    p = os.path.join(ROOT, "results", "idm_params.json")
    fitted = json.load(open(p, encoding="utf-8")).get(dataset, {}) if os.path.exists(p) else {}
    out = {}
    for cls in LIMITS:
        f = fitted.get(cls)
        base = VRU_IDM.get(cls, DEFAULT_IDM)
        out[cls] = {"T": float(np.clip(f["T"], 0.3, 2.0)) if f else base["T"],
                    "s0": float(np.clip(f["s0"], 0.3, 3.0)) if f else base["s0"],
                    "fitted": bool(f)}
    return out


class Path:
    """One road user's recorded route: positions by distance travelled, and its timetable."""

    def __init__(self, t, x, y, L, W, cls, aid, k):
        step = np.hypot(np.diff(x), np.diff(y))
        s = np.concatenate([[0.0], np.cumsum(step)])
        self.t, self.x, self.y, self.s = t, x, y, s
        self.L, self.W, self.cls, self.id, self.k = L, W, cls, aid, k
        self.length = float(s[-1])
        v = np.gradient(s, t) if len(t) > 1 else np.zeros(1)
        self.v = np.clip(v, 0.0, None)

    def xy(self, s):
        s = np.clip(s, 0.0, self.length)
        return np.interp(s, self.s, self.x), np.interp(s, self.s, self.y)

    def pos(self, s, d=None):
        """Where it is at distance s along its path, moved d metres sideways (left of travel positive)."""
        x, y = self.xy(s)
        if d is None:
            return x, y
        a = np.interp(np.clip(s, 0.0, self.length), self.s, self.ang)
        return x - d * np.sin(a), y + d * np.cos(a)

    def heading(self, s):
        ds = 0.8
        x0, y0 = self.xy(s - ds); x1, y1 = self.xy(s + ds)
        return np.arctan2(y1 - y0, x1 - x0)


DEBUG = None          # a list to collect overlaps ignored as 'in the data' (for checking)
PRED = None           # {'ids': set, 'rows': []}: predictions of chosen road users (for checking)
ROOM = 0.0            # metres a road user plans to keep from another, beyond the accepted overlap.
                      # 0.15 was tried: in Delhi vehicles pass within 15 cm all the time, and keeping
                      # that much room jammed the whole road (1,212 contacts in two minutes)
STEER = True          # road users may also move sideways, within the bicycle model's limits (False: brake only)
# sideways limits per class: largest offset from the recorded path (m), comfortable lateral acceleration (m/s^2)
LATERAL = {"car": (1.5, 2.0), "bus": (1.0, 1.0), "truck": (1.0, 1.0), "motorcycle": (1.5, 2.5),
           "bicycle": (1.0, 1.0), "three_wheeler": (1.2, 1.5), "pedestrian": (1.0, 1.0), "other": (1.0, 1.5)}
MAX_SLIP = np.radians(20.0)   # how far its heading may turn off the path while it moves sideways
SQUEEZE = 1.0                 # a two- or three-wheeler squeezes past one in front by at most this much
FILTERING = {"motorcycle", "bicycle", "three_wheeler"}
DRIVE_CELL = 0.5              # metres: grid of the ground some road user really used (no road map needed)


def lateral_caps(cls, v):
    """Sideways acceleration and speed a road user can use at speed v. The bicycle model: a vehicle
    cannot move sideways standing still, and half its turning capacity (v^2 / R_min) is kept for
    the bends of its own path. A pedestrian can always side-step, at walking pace."""
    a_c = LATERAL.get(cls, LATERAL["other"])[1]
    if cls == "pedestrian":
        return a_c, 1.0
    r = kinematics.R_MIN.get(cls, 5.0)
    return min(a_c, 0.5 * v * v / r), v * np.tan(MAX_SLIP)


def lateral_step(d, vd, goal, a, vmax, h):
    """One step of the sideways controller: towards the goal as fast as the limits allow, slowing
    the sideways motion in time to stop there."""
    e = goal - d
    v_des = np.sign(e) * np.minimum(vmax, np.sqrt(2.0 * a * np.abs(e)))
    vd = np.clip(vd + np.clip(v_des - vd, -a * h, a * h), -vmax, vmax)
    return d + vd * h, vd


def lateral_profile(d, vd, goal, a, vmax, horizons, h=0.1):
    """Sideways offsets (and speeds) the controller reaches at each look-ahead horizon."""
    d, vd = np.array(d, float), np.array(vd, float)
    goal, a, vmax = (np.broadcast_to(np.asarray(q, float), d.shape) for q in (goal, a, vmax))
    D = np.empty(d.shape + (len(horizons),)); VD = np.empty_like(D)
    k = 0
    for j, st in enumerate(np.rint(np.asarray(horizons) / h).astype(int)):
        while k < st:
            d, vd = lateral_step(d, vd, goal, a, vmax, h)
            k += 1
        D[..., j], VD[..., j] = d, vd
    return D, VD


def drivable(rec, pedestrians):
    """Sorted keys of the DRIVE_CELL grid cells where some road user's centre really was in the
    whole recording, with one cell of slack: a road user may steer only onto ground traffic of
    its kind really used. Vehicles use the cells of vehicles; a pedestrian those of anyone."""
    rows = rec.rows
    keep = np.ones(len(rows["x"]), bool) if pedestrians else (rec.agents["cls"][rows["agent"]] != "pedestrian")
    cx = np.floor(rows["x"][keep] / DRIVE_CELL).astype(np.int64)
    cy = np.floor(rows["y"][keep] / DRIVE_CELL).astype(np.int64)
    base = np.unique(cx * (1 << 32) + (cy + (1 << 31)))
    bx, by = base >> 32, (base & 0xFFFFFFFF) - (1 << 31)
    keys = [(bx + ox) * (1 << 32) + (by + oy + (1 << 31)) for ox in (-1, 0, 1) for oy in (-1, 0, 1)]
    return np.unique(np.concatenate(keys))


def on_ground(x, y, grid):
    k = np.floor(np.asarray(x) / DRIVE_CELL).astype(np.int64) * (1 << 32) + \
        (np.floor(np.asarray(y) / DRIVE_CELL).astype(np.int64) + (1 << 31))
    j = np.clip(np.searchsorted(grid, k), 0, len(grid) - 1)
    return bool(np.all(grid[j] == k))


def clean_speed(s, t, window_s=2.0):
    """A tracking glitch (a box that jumps a few metres in a frame or two) shows up as a speed no
    road user can ride: on FLUID motorcycles the fastest moment of a track has a median of
    97 km/h. A changed timetable is built on a cleaned speed. The distance travelled is smoothed
    over two seconds, not the speed: a jump becomes a short burst, and every metre the road user
    really covered is kept (cleaning the speed itself lost 9% of the distance, so the road user
    fell behind where it really was and everyone else queued behind it)."""
    if len(s) < 5:
        return np.clip(np.gradient(s, t) if len(s) > 1 else np.zeros(len(s)), 0.0, None)
    dt = float(np.median(np.diff(t)))
    h = max(1, int(round(window_s / dt / 2)))
    # odd reflection at both ends continues the slope, so the ends are not slowed down
    head = 2 * s[0] - s[1:h + 1][::-1]
    tail = 2 * s[-1] - s[-h - 1:-1][::-1]
    if len(head) < h or len(tail) < h:
        return np.clip(np.gradient(s, t), 0.0, None)
    ext = np.concatenate([head, s, tail])
    c = np.cumsum(np.concatenate([[0.0], ext]))
    sm = (c[2 * h + 1:] - c[:-2 * h - 1]) / (2 * h + 1)
    return np.clip(np.gradient(sm, t), 0.0, None)


def timetable(p, change, t_from=None):
    """When this road user wants to be how far along its path: (times, distances, speeds).
    Unchanged, it is the recording itself. Changed, its recorded speed is lowered, scaled or capped
    and integrated; a slower road user then needs longer than it was on screen, so its timetable
    runs on, at its last speed, until it reaches the end of its path."""
    if not change:
        return p.t, p.s, p.v
    v = clean_speed(p.s, p.t)
    # the change starts when the window starts: before that the road user is where it really was
    k0 = 0 if t_from is None else int(np.clip(np.searchsorted(p.t, t_from), 0, len(p.t) - 1))
    if change.get("kmh") is not None:
        if change["kmh"] < 0:        # slower, but a crawl is never stopped dead: at most half its speed is taken
            v = np.maximum(v + change["kmh"] / 3.6, 0.5 * v)
        else:                        # faster; standing still stays standing still
            v = v + change["kmh"] / 3.6 * (v > 0.3)
    if change.get("factor") is not None:
        v = v * change["factor"]
    if change.get("cap_kmh") is not None:
        v = np.minimum(v, change["cap_kmh"] / 3.6)
    v[:k0] = p.v[:k0]
    s = np.concatenate([[0.0], np.cumsum(0.5 * (v[1:] + v[:-1]) * np.diff(p.t))])
    s[:k0 + 1] = p.s[:k0 + 1]
    s[k0 + 1:] = p.s[k0] + (s[k0 + 1:] - s[k0])
    t = p.t
    if s[-1] < p.length - 0.01:
        moving = v[v > 0.3]
        v_end = float(moving[-10:].mean()) if len(moving) else 1.0
        dt = float(np.median(np.diff(p.t))) if len(p.t) > 1 else 0.1
        k = int(np.ceil((p.length - s[-1]) / max(v_end, 0.3) / dt))
        t = np.concatenate([t, t[-1] + dt * np.arange(1, k + 1)])
        s = np.concatenate([s, np.minimum(s[-1] + max(v_end, 0.3) * dt * np.arange(1, k + 1), p.length)])
        v = np.concatenate([v, np.full(k, v_end)])
    return t, np.minimum(s, p.length), v


def accepted_overlap(rec, t0, t1, q=90, cap=0.3):
    """How far the recording itself lets two road users' boxes overlap, in metres off every side.
    Boxes are drawn larger than the bodies inside them and dense traffic squeezes past: on FLUID
    15 to 45% of close passes have overlapping boxes, mostly by less than 0.25 m. Measured as the
    q-th percentile depth of every recorded overlap in the window between two moving road users
    (sampled each second; a parked box, or a box standing in a queue, is left out). The world model calls only a deeper
    overlap a conflict, and counts only a deeper one as a contact."""
    ag, rows = rec.agents, rec.rows
    L = np.where(np.isfinite(ag["length"]), ag["length"], 4.5).astype(float)
    W = np.where(np.isfinite(ag["width"]), ag["width"], 1.8).astype(float)
    step = max(1, int(round(1.0 / rec.dt)))
    want = np.arange(int(np.floor(t0 / rec.dt)), int(np.ceil(t1 / rec.dt)) + 1, step)
    fr = rows["frame"]
    keep = np.isin(fr, want)
    idx = np.nonzero(keep)[0]
    order = np.argsort(fr[idx], kind="stable")
    idx = idx[order]
    bounds = np.nonzero(np.diff(fr[idx]))[0] + 1
    depths = []
    for k in np.split(idx, bounds):
        if len(k) < 2:
            continue
        a = rows["agent"][k]
        X, Y, A = rows["x"][k].astype(float), rows["y"][k].astype(float), rows["yaw"][k].astype(float)
        V = np.hypot(rows["vx"][k], rows["vy"][k]).astype(float)
        Ls, Ws = L[a], W[a]
        reach = (Ls[:, None] + Ls[None]) / 2
        ii, jj = np.nonzero(np.triu((np.abs(X[None] - X[:, None]) < reach) & (np.abs(Y[None] - Y[:, None]) < reach), 1))
        if not len(ii):
            continue
        moving = (V[ii] > 0.5) & (V[jj] > 0.5)
        ii, jj = ii[moving], jj[moving]
        if not len(ii):
            continue
        g = ssm.gap(ssm.corners(X[ii], Y[ii], A[ii], Ls[ii], Ws[ii]), ssm.corners(X[jj], Y[jj], A[jj], Ls[jj], Ws[jj]))
        ii, jj = ii[g <= 0], jj[g <= 0]
        if not len(ii):
            continue
        lo = np.zeros(len(ii)); hi = 0.5 * np.minimum(np.minimum(Ws[ii], Ws[jj]), np.minimum(Ls[ii], Ls[jj]))
        for _ in range(10):
            m = 0.5 * (lo + hi)
            gm = ssm.gap(ssm.corners(X[ii], Y[ii], A[ii], Ls[ii] - 2 * m, Ws[ii] - 2 * m),
                         ssm.corners(X[jj], Y[jj], A[jj], Ls[jj] - 2 * m, Ws[jj] - 2 * m))
            lo, hi = np.where(gm <= 0, m, lo), np.where(gm <= 0, hi, m)
        depths.append(lo)
    if not depths:
        return 0.0
    return float(min(cap, np.percentile(np.concatenate(depths), q)))


def simulate(rec, t0, t1, who=None, change=None, react=True, params=None, log=None, trace=None):
    """Move every road user on screen between t0 and t1 forward together. who: a class name,
    "all", or None; change: {"kmh": -5} | {"factor": 0.9} | {"cap_kmh": 30}.

    A road user with nobody in its way keeps exactly to its timetable (no error at all, so with
    no change the world is the recording). Only one that has to give way switches to physics:
    it brakes with the Intelligent Driver Model behind the place it must stop short of, and
    when the way is clear it carries on with its own recorded speed profile, later by the delay
    it picked up (it does not race to catch up). Returns (paths, frames, S): S[i, frame] is how
    far along its path road user i is, NaN when it is not on screen."""
    dt = rec.dt
    F0, F1 = int(np.floor(t0 / dt)), int(np.ceil(t1 / dt))
    ag = rec.agents
    idx = np.nonzero((ag["f0"] <= F1) & (ag["f1"] >= F0))[0]
    params = params or idm_params(rec.meta.get("dataset", ""))
    paths, plans = [], []
    for k in idx:
        tr = rec.track(int(k))
        t = tr["frame"].astype(float) * dt
        cls = str(ag["cls"][k])
        L = float(ag["length"][k]) if np.isfinite(ag["length"][k]) else 4.5
        W = float(ag["width"][k]) if np.isfinite(ag["width"][k]) else 1.8
        p = Path(t, tr["x"].astype(float), tr["y"].astype(float), L, W, cls, int(ag["agent_id"][k]), int(k))
        mine = change if (who == "all" or who == cls) else None
        p.plan_t, p.plan_s, p.plan_v = timetable(p, mine, t0)
        p.changed = mine is not None
        paths.append(p)
    for p in paths:
        # the track's own heading (smoothed, within the turning limit): a heading taken from one
        # point to the next swings wildly while a vehicle crawls or stands, and a car turned
        # sideways in the look-ahead "hits" the car beside it
        p.ang = np.unwrap(rec.track(p.k)["yaw"].astype(float))
    n = len(paths)
    frames = np.arange(F0, F1 + 1)
    nf = len(frames)
    tgrid = frames * dt
    S = np.full((n, nf), np.nan)
    V = np.zeros(n); s_now = np.zeros(n)
    delay = np.zeros(n)                              # seconds behind its own timetable
    dyn = np.zeros(n, bool)                          # giving way: moved by physics, not by its timetable
    alive = np.zeros(n, bool); done = np.zeros(n, bool)
    obstacle = np.full(n, np.inf)                    # along-path place it must stop short of
    blocker = np.full(n, -1)                         # who it is giving way to
    obstacle_v = np.zeros(n)                         # how fast that place moves on (a leader's speed)
    leader = np.full(n, -1)                          # the one it follows, read again every step
    held = np.zeros(n)
    lim = np.array([LIMITS.get(p.cls, LIMITS["other"]) for p in paths])
    T_h = np.array([params.get(p.cls, DEFAULT_IDM)["T"] for p in paths])
    s0 = np.array([params.get(p.cls, DEFAULT_IDM)["s0"] for p in paths])
    Ls, Ws = np.array([p.L for p in paths]), np.array([p.W for p in paths])
    inset = accepted_overlap(rec, t0, t1)            # overlap the recording itself treats as normal
    Lc, Wc = np.maximum(Ls - 2 * inset, 0.3), np.maximum(Ws - 2 * inset, 0.2)   # boxes for conflicts
    enter_t = np.array([p.t[0] for p in paths])
    plan_every = max(1, int(round(0.5 / dt)))
    horizons = np.concatenate([[0.2], np.arange(1, 9) * 0.4])   # look 0.2 to 3.2 s ahead
    # sideways: offset from its recorded path (left positive), sideways speed, and where it is heading
    dlat, vlat, goal = np.zeros(n), np.zeros(n), np.zeros(n)
    D = np.zeros((n, nf))
    dmax = np.array([LATERAL.get(p.cls, LATERAL["other"])[0] for p in paths])
    walker = np.array([p.cls == "pedestrian" for p in paths], bool)
    steer = STEER and react
    if steer:
        grid_veh, grid_all = drivable(rec, False), drivable(rec, True)

    def plan_at(i, tt):
        p = paths[i]
        return float(np.interp(tt, p.plan_t, p.plan_s, left=0.0, right=p.length)), float(np.interp(tt, p.plan_t, p.plan_v, left=p.plan_v[0], right=0.0))

    def when(i, s_q, tol=0.3):
        """The moments the recording had road user i within tol metres of place s_q on its path."""
        p = paths[i]
        if s_q < p.s[0] - tol or s_q > p.s[-1] + tol:
            return None
        a = int(np.searchsorted(p.s, s_q - tol, side="left"))
        b = int(np.searchsorted(p.s, s_q + tol, side="right")) - 1
        a, b = min(a, len(p.t) - 1), max(b, 0)
        if a > b:                                    # passed through between two samples
            tq = float(p.t[b] + (p.t[a] - p.t[b]) * 0.5)
            return tq, tq
        return float(p.t[a]), float(p.t[b])

    def matched(i):
        """The latest moment its timetable had it where it is now (between two samples, exactly)."""
        p = paths[i]
        j = int(np.searchsorted(p.plan_s, s_now[i], side="right")) - 1
        j = min(max(j, 0), len(p.plan_t) - 1)
        tm = p.plan_t[j]
        if j + 1 < len(p.plan_t) and p.plan_s[j + 1] > p.plan_s[j]:
            tm += (s_now[i] - p.plan_s[j]) / (p.plan_s[j + 1] - p.plan_s[j]) * (p.plan_t[j + 1] - p.plan_t[j])
        return tm

    def wanted(i, tm):
        """The speed its timetable had at this place (or soon after, so a planned stop is not forever)."""
        p = paths[i]
        v_here = float(np.interp(tm, p.plan_t, p.plan_v, left=p.plan_v[0], right=0.0))
        s_ahead = float(np.interp(tm + 1.0, p.plan_t, p.plan_s, left=0.0, right=p.length))
        return v_here, max(v_here, s_ahead - s_now[i])

    for fi in range(nf):
        t = tgrid[fi]
        for i in np.nonzero(~alive & ~done & (enter_t <= t + 1e-9))[0]:
            if t > paths[i].plan_t[-1] + 1e-9:
                done[i] = True
                continue
            alive[i] = True
            s_now[i], V[i] = plan_at(i, t)
        a_idx = np.nonzero(alive)[0]
        if not len(a_idx):
            continue
        # on the timetable: exactly where it planned to be (later by its delay, if it gave way before)
        on = a_idx[~dyn[a_idx]]
        for i in on:
            s_now[i], V[i] = plan_at(i, t - delay[i])
        if react and fi % plan_every == 0 and len(a_idx) > 1:
            m = len(a_idx)
            free = {}                                # row -> a follower's look-ahead if it were let go
            fut = np.empty((m, len(horizons)))
            X = np.empty_like(fut); Y = np.empty_like(fut); A = np.empty_like(fut)
            for r, i in enumerate(a_idx):
                p = paths[i]
                base = np.interp(t - delay[i], p.plan_t, p.plan_s, left=0.0, right=p.length)
                tt = t - delay[i] + horizons
                ss = np.clip(s_now[i] + np.interp(tt, p.plan_t, p.plan_s, left=0.0, right=p.length) - base, 0.0, p.length)
                if dyn[i]:
                    # under physics: it cannot speed up faster than it comfortably can, and one that
                    # is giving way stays short of where it decided to stop, so those around it plan
                    # around where it will really be
                    ss = np.minimum(ss, s_now[i] + V[i] * horizons + 0.5 * lim[i, 0] * horizons ** 2)
                    if leader[i] >= 0:
                        free[r] = (np.interp(ss, p.s, p.x), np.interp(ss, p.s, p.y), np.interp(ss, p.s, p.ang))
                    if np.isfinite(obstacle[i]):
                        ss = np.minimum(ss, np.maximum(s_now[i], obstacle[i] + obstacle_v[i] * horizons))
                fut[r] = ss
                X[r] = np.interp(ss, p.s, p.x); Y[r] = np.interp(ss, p.s, p.y); A[r] = np.interp(ss, p.s, p.ang)
                gone = (tt > p.plan_t[-1]) | (ss >= p.length - 1e-6)   # off the scene by then: no ghost at its exit
                X[r, gone] = np.nan; Y[r, gone] = np.nan
            Xb, Yb, Ab = X.copy(), Y.copy(), A.copy()        # on the recorded paths, for trying sideways moves
            if steer:
                lr = np.nonzero((dlat[a_idx] != 0) | (goal[a_idx] != 0) | (vlat[a_idx] != 0))[0]
                if len(lr):
                    gl_ = a_idx[lr]
                    caps = np.array([lateral_caps(paths[i].cls, V[i]) for i in gl_])
                    Dp, Vp = lateral_profile(dlat[gl_], vlat[gl_], goal[gl_], caps[:, 0], caps[:, 1], horizons)
                    X[lr] -= Dp * np.sin(Ab[lr]); Y[lr] += Dp * np.cos(Ab[lr])
                    A[lr] += np.arctan2(Vp, np.maximum(V[gl_], 0.5)[:, None])
            steered = set()

            def clear(xs, ys, as_, r):
                """Is footprint r, at these places over the look-ahead, clear of everyone's predicted footprints?"""
                g = a_idx[r]
                for c in range(len(horizons)):
                    if not np.isfinite(xs[c]):
                        continue
                    reach = (Ls[g] + Ls[a_idx]) / 2 + 0.5
                    near = np.isfinite(X[:, c]) & (np.abs(X[:, c] - xs[c]) < reach) & (np.abs(Y[:, c] - ys[c]) < reach)
                    near[r] = False
                    o = np.nonzero(near)[0]
                    if not len(o):
                        continue
                    k = len(o); go = a_idx[o]
                    gp = ssm.gap(ssm.corners(np.full(k, xs[c]), np.full(k, ys[c]), np.full(k, as_[c]), np.full(k, Lc[g]), np.full(k, Wc[g])),
                                 ssm.corners(X[o, c], Y[o, c], A[o, c], Lc[go], Wc[go]))
                    if (gp <= ROOM).any():
                        return False
                return True

            def sideways(r, q_goal):
                g = a_idx[r]
                a_g, vm_g = lateral_caps(paths[g].cls, V[g])
                Dp, Vp = lateral_profile(np.array([dlat[g]]), np.array([vlat[g]]), q_goal, a_g, vm_g, horizons)
                Dp, Vp = Dp[0], Vp[0]
                return Xb[r] - Dp * np.sin(Ab[r]), Yb[r] + Dp * np.cos(Ab[r]), Ab[r] + np.arctan2(Vp, max(V[g], 0.5))

            def steer_around(r, kind):
                """Clear the predicted conflicts by moving sideways instead of braking: the smallest move,
                within its class's limits and the bicycle model's turning limit, onto ground traffic of
                its kind really used, that keeps its footprint clear of everyone's for the whole look-ahead.
                Not at a crossing (there drivers brake). Past one straight in front only two- and
                three-wheelers squeeze by, by at most SQUEEZE; any road user may hold off a weave
                that would now cut in close (kind "merge")."""
                g = a_idx[r]
                if g in steered or kind == "cross" or (kind == "follow" and paths[g].cls not in FILTERING):
                    return False
                a_g, vm_g = lateral_caps(paths[g].cls, V[g])
                if a_g < 0.05 or vm_g < 0.05:
                    return False
                reach = SQUEEZE if kind == "follow" else dmax[g]
                options = sorted({float(np.clip(round(float(dlat[g]) + sg * k, 2), -dmax[g], dmax[g]))
                                  for k in (0.4, 0.8, 1.2, 1.6) if k <= reach + 1e-9 for sg in (-1.0, 1.0)}
                                 - {round(float(goal[g]), 2)}, key=lambda q: (abs(q - dlat[g]), abs(q)))
                grid = grid_all if walker[g] else grid_veh
                for q_goal in options:
                    xs, ys, as_ = sideways(r, q_goal)
                    ok = np.isfinite(xs)
                    if not ok.any():
                        return False
                    if on_ground(xs[ok], ys[ok], grid) and clear(xs, ys, as_, r):
                        goal[g] = q_goal
                        steered.add(g)
                        return True
                return False
            if PRED is not None:
                for r, i in enumerate(a_idx):
                    if paths[i].id in PRED["ids"]:
                        PRED["rows"].append((round(float(t), 1), paths[i].id, fut[r].copy(), X[r].copy(), Y[r].copy(), A[r].copy(), bool(dyn[i])))
            prev_leader = leader.copy()
            obstacle[a_idx] = np.inf                 # decided afresh from these predictions
            blocker[a_idx] = -1
            leader[a_idx] = -1
            first_hit = {}
            for c in range(len(horizons)):
                dx = X[None, :, c] - X[:, None, c]; dy = Y[None, :, c] - Y[:, None, c]
                reach = (Ls[a_idx][:, None] + Ls[a_idx][None, :]) / 2 + 0.3
                ii, jj = np.nonzero(np.triu((np.abs(dx) < reach) & (np.abs(dy) < reach), 1))
                if not len(ii):
                    continue
                hit = ssm.gap(ssm.corners(X[ii, c], Y[ii, c], A[ii, c], Lc[a_idx][ii], Wc[a_idx][ii]),
                              ssm.corners(X[jj, c], Y[jj, c], A[jj, c], Lc[a_idx][jj], Wc[a_idx][jj])) <= ROOM
                if hit.any():
                    # an overlap the recording itself has is in the data, not caused by any change
                    # (two boxes of one queue, a tracking artefact): nobody reacts to it. It is the
                    # same overlap only if the recording had both road users at these places at
                    # about the same moment, and they are there now at about that moment too. A
                    # pair that a change has made late (a car held up behind a slowed motorcycle)
                    # can sit in the same places as in the footage, but it is closing in at a
                    # different speed, so its overlap is a conflict, not data
                    tf = t + horizons[c]
                    for h_i in np.nonzero(hit)[0]:
                        u, w = ii[h_i], jj[h_i]
                        iu, iw = when(a_idx[u], fut[u, c]), when(a_idx[w], fut[w, c])
                        if iu is not None and iw is not None and iu[0] <= iw[1] + 0.3 and iw[0] <= iu[1] + 0.3 \
                                and iu[0] - 1.0 <= tf <= iu[1] + 1.0 and iw[0] - 1.0 <= tf <= iw[1] + 1.0:
                            hit[h_i] = False
                            if DEBUG is not None:
                                DEBUG.append((round(float(t), 1), paths[a_idx[u]].id, paths[a_idx[w]].id, c, iu, iw))
                for u, w in zip(ii[hit], jj[hit]):
                    first_hit.setdefault((u, w), c)
            if first_hit:
                # where everyone is now, for deciding who gives way
                cxy = np.array([paths[i].pos(s_now[i], dlat[i]) for i in a_idx], float)
                cx, cy = cxy[:, 0], cxy[:, 1]
                ch = np.array([np.interp(s_now[i], paths[i].s, paths[i].ang) for i in a_idx])
            for (u, w), c in first_hit.items():
                gu, gw = a_idx[u], a_idx[w]
                dang = abs((ch[u] - ch[w] + np.pi) % (2 * np.pi) - np.pi)
                lon = (cx[w] - cx[u]) * np.cos(ch[u]) + (cy[w] - cy[u]) * np.sin(ch[u])
                du_, dw_ = fut[u, c] - s_now[gu], fut[w, c] - s_now[gw]
                fo, le = (u, w) if lon >= 0 else (w, u)
                still_behind = (du_ if fo == u else dw_) < 0.5 <= (dw_ if fo == u else du_)
                if dang < np.radians(45) and abs(lon) >= 0.5 * (Ls[gu] + Ls[gw]) / 2 and not still_behind:
                    # same direction, one clearly behind: it follows the one in front, on the real gap
                    # (unless the one behind is standing and the one in front drifts into it)
                    gf, gl = a_idx[fo], a_idx[le]
                    ahead = abs(lon) - (Ls[gf] + Ls[gl]) / 2
                    pos, vlead = s_now[gf] + max(ahead, 0.05), max(0.0, V[gl] * np.cos(dang))
                    who = [(fo, pos, vlead, gl, True)]
                    lat = -(cx[w] - cx[u]) * np.sin(ch[u]) + (cy[w] - cy[u]) * np.cos(ch[u])
                    # straight behind it, or still beside it and closing in sideways (a weave that would
                    # now cut in front of a road user it used to pass behind)
                    kind = "follow" if abs(lat) < 0.5 else "merge"
                else:
                    kind = "side" if dang < np.radians(45) else ("headon" if dang > np.radians(135) else "cross")
                    # crossing, head on, or side by side: when would each first reach ground the
                    # other is about to cover (its place now included)? The one that gets there
                    # first goes; the other stops short of that ground. When both are already in
                    # each other's way, both hold and the deadlock rule below sorts it out
                    su = np.concatenate([[s_now[gu]], fut[u]]); sw = np.concatenate([[s_now[gw]], fut[w]])
                    pu, pw = paths[gu], paths[gw]
                    cu = ssm.corners(np.interp(su, pu.s, pu.x), np.interp(su, pu.s, pu.y), np.interp(su, pu.s, pu.ang), Lc[gu], Wc[gu])
                    cw = ssm.corners(np.interp(sw, pw.s, pw.x), np.interp(sw, pw.s, pw.y), np.interp(sw, pw.s, pw.ang), Lc[gw], Wc[gw])
                    k = len(su)
                    G = ssm.gap(np.repeat(cu, k, axis=0), np.tile(cw, (k, 1, 1))).reshape(k, k) <= ROOM
                    Tu, Tw = int(np.argmax(G.any(axis=1))), int(np.argmax(G.any(axis=0)))
                    if Tu < Tw:
                        ys = [w]
                    elif Tw < Tu:
                        ys = [u]
                    elif Tu == 0:
                        ys = [u, w]
                    else:
                        ys = [u if V[gu] <= V[gw] else w]
                    who = []
                    for y in ys:
                        gy, Ty, sy = a_idx[y], (Tu if y == u else Tw), (su if y == u else sw)
                        stop = s_now[gy] if Ty == 0 else sy[Ty - 1] - 0.3
                        who.append((y, max(s_now[gy], stop), 0.0, a_idx[w if y == u else u], False))
                for y, pos, vlead, other, follows in who:
                    gi = a_idx[y]
                    if steer and steer_around(y, kind):
                        continue                         # it moves aside and keeps its speed
                    if log is not None:
                        log.append((round(float(t), 1), paths[gu].id, paths[gw].id, int(c), paths[gi].id, round(float(pos - s_now[gi]), 1)))
                    if pos < obstacle[gi]:
                        obstacle[gi], obstacle_v[gi], blocker[gi] = pos, vlead, other
                        leader[gi] = other if follows else -1
            # A follower is let go only when it would no longer meet its leader. Its own look-ahead is
            # capped behind the leader, so a fresh look alone never finds that conflict: it was let go
            # every other half second, sped up, was caught again, and crept into the leader (Delhi,
            # cars behind slowed motorcycles). Its free run (no cap) is checked against the leader.
            row_of = {int(g): r for r, g in enumerate(a_idx)}
            for r, (fx, fy, fa) in free.items():
                i = a_idx[r]
                l = prev_leader[i]
                if leader[i] >= 0 or np.isfinite(obstacle[i]) or l < 0 or l not in row_of:
                    continue
                rl = row_of[l]
                ok = np.isfinite(fx) & np.isfinite(X[rl])
                if not ok.any():
                    continue
                k = int(ok.sum())
                g_ = ssm.gap(ssm.corners(fx[ok], fy[ok], fa[ok], np.full(k, Lc[i]), np.full(k, Wc[i])),
                             ssm.corners(X[rl, ok], Y[rl, ok], A[rl, ok], np.full(k, Lc[l]), np.full(k, Wc[l])))
                if (g_ <= ROOM).any():
                    pi, pl = paths[i], paths[l]
                    hi, hl = np.interp(s_now[i], pi.s, pi.ang), np.interp(s_now[l], pl.s, pl.ang)
                    (xi, yi), (xl, yl) = pi.pos(s_now[i], dlat[i]), pl.pos(s_now[l], dlat[l])
                    lon = (xl - xi) * np.cos(hi) + (yl - yi) * np.sin(hi)
                    obstacle[i] = s_now[i] + max(lon - (Ls[i] + Ls[l]) / 2, 0.05)
                    obstacle_v[i], blocker[i], leader[i] = max(0.0, V[l] * np.cos(hi - hl)), l, l
            if steer:
                for r, g in enumerate(a_idx):
                    if g in steered or goal[g] == 0.0:
                        continue
                    xs, ys, as_ = sideways(r, 0.0)
                    if clear(xs, ys, as_, r):
                        goal[g] = 0.0                  # its own path is clear again: back onto it
            for i in a_idx:
                if np.isfinite(obstacle[i]) and not dyn[i]:
                    dyn[i] = True                      # from here it is moved by physics
        mv = a_idx[dyn[a_idx]]
        for i in mv:
            # following: the real gap to the leader and its real speed, every step
            l = leader[i]
            if l < 0 or not np.isfinite(obstacle[i]):
                continue
            if not alive[l]:
                leader[i] = -1                       # it has left; the next look decides afresh
                continue
            pi, pl = paths[i], paths[l]
            hi = np.interp(s_now[i], pi.s, pi.ang)
            hl = np.interp(s_now[l], pl.s, pl.ang)
            lon = (np.interp(s_now[l], pl.s, pl.x) - np.interp(s_now[i], pi.s, pi.x)) * np.cos(hi) + \
                  (np.interp(s_now[l], pl.s, pl.y) - np.interp(s_now[i], pi.s, pi.y)) * np.sin(hi)
            obstacle[i] = s_now[i] + max(lon - (Ls[i] + Ls[l]) / 2, 0.05)
            obstacle_v[i] = max(0.0, V[l] * np.cos(hi - hl))
        if len(mv):
            want_v = np.array([wanted(i, matched(i))[1] for i in mv])
            a = np.clip(1.5 * (want_v - V[mv]), -lim[mv, 2], lim[mv, 0])
            gap = np.maximum(obstacle[mv] - s_now[mv], 0.05)
            vv = V[mv]
            sstar = s0[mv] + vv * T_h[mv] + vv * (vv - obstacle_v[mv]) / (2 * np.sqrt(lim[mv, 0] * lim[mv, 1]))
            sstar = np.maximum(sstar, s0[mv])
            a_idm = np.where(np.isfinite(obstacle[mv]), np.maximum(lim[mv, 0] * (1 - (sstar / gap) ** 2), -lim[mv, 2]), np.inf)
            a = np.minimum(a, a_idm)
            held[mv] = np.where(vv < 0.2, held[mv] + dt, 0.0)
            for q, g in enumerate(mv):
                # a queue is not a deadlock: only two road users each waiting for the other are
                # released, the one held longer first
                b = blocker[g]
                if held[g] > 6.0 and b >= 0 and dyn[b] and held[b] > 3.0 and blocker[b] == g and held[g] >= held[b]:
                    obstacle[g] = np.inf; held[g] = 0.0; a[q] = lim[g, 0]
            V[mv] = np.clip(V[mv] + a * dt, 0.0, None)
            s_now[mv] = s_now[mv] + V[mv] * dt
            moving_on = leader[mv] < 0                                 # a fixed stop point, or a leader not tracked
            obstacle[mv] = obstacle[mv] + np.where(moving_on, obstacle_v[mv], 0.0) * dt
            for i in mv:
                tm = matched(i)
                delay[i] = t - tm                    # how far behind its timetable it is, here
                if not np.isfinite(obstacle[i]) and abs(V[i] - wanted(i, tm)[0]) <= 0.3:
                    dyn[i] = False                   # back at its own speed: the timetable again
        if steer:
            for i in a_idx[(dlat[a_idx] != 0) | (goal[a_idx] != 0) | (vlat[a_idx] != 0)]:
                a_i, vm_i = lateral_caps(paths[i].cls, V[i])
                dlat[i], vlat[i] = lateral_step(dlat[i], vlat[i], goal[i], a_i, vm_i, dt)
                if abs(dlat[i]) > dmax[i]:              # never past its class's largest offset
                    dlat[i], vlat[i] = float(np.clip(dlat[i], -dmax[i], dmax[i])), 0.0
                if goal[i] == 0.0 and abs(dlat[i]) < 1e-3 and abs(vlat[i]) < 1e-3:
                    dlat[i] = vlat[i] = 0.0
            D[a_idx, fi] = dlat[a_idx]
        lengths = np.array([paths[i].length for i in a_idx])
        # one whose timetable (or physics) has taken it past the end of its path has left the
        # view this frame: it is not drawn frozen at the edge, where the one behind would 'hit' it
        past = np.array([(not dyn[i]) and (t - delay[i] > paths[i].plan_t[-1] + 1e-9) for i in a_idx], bool)
        leaving = past | (s_now[a_idx] > lengths + 1e-6)
        out = (s_now[a_idx] >= lengths - 1e-6) | past
        s_now[a_idx[out]] = lengths[out]
        S[a_idx, fi] = np.where(leaving, np.nan, s_now[a_idx])
        if trace is not None:
            for i in a_idx:
                if paths[i].id in trace:
                    trace[paths[i].id].append((round(float(t), 1), round(float(s_now[i]), 2), round(float(V[i]) * 3.6, 1), bool(dyn[i]),
                                               round(float(obstacle[i]), 2) if np.isfinite(obstacle[i]) else None,
                                               paths[blocker[i]].id if blocker[i] >= 0 else None, round(float(delay[i]), 1)))
        alive[a_idx[out]] = False
        done[a_idx[out]] = True
    for i, p in enumerate(paths):
        # sideways offset per frame, and the heading it adds while moving sideways
        p.D = D[i]
        v_along = np.maximum(np.abs(np.gradient(np.nan_to_num(S[i]), dt)), 0.5) if nf > 1 else np.full(nf, 0.5)
        p.slip = np.arctan2(np.gradient(D[i], dt), v_along) if nf > 1 else np.zeros(nf)
    return paths, frames, S


def to_recording(rec, paths, frames, S, meta_extra):
    """The simulated world in the common track format (headings within the turning limit)."""
    dt = rec.dt
    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    row = 0
    for p, srow in zip(paths, S):
        ok = np.isfinite(srow)
        if ok.sum() < 4:
            continue
        idx = np.nonzero(ok)[0]
        brk = np.nonzero(np.diff(idx) != 1)[0]
        idx = idx[:brk[0] + 1] if len(brk) else idx                 # one contiguous run
        x, y = p.pos(srow[idx], p.D[idx] if getattr(p, "D", None) is not None else None)
        vx, vy = np.gradient(x, dt), np.gradient(y, dt)
        yaw = kinematics.heading_limited(vx, vy, dt, kinematics.R_MIN.get(p.cls, 5.0))
        f = frames[idx]
        a, nn = len(agents["agent_id"]), len(idx)
        rows["frame"].append(f.astype(np.int32)); rows["agent"].append(np.full(nn, a, np.int32))
        for key, val in (("x", x), ("y", y), ("vx", vx), ("vy", vy), ("yaw", yaw)):
            rows[key].append(np.asarray(val, np.float32))
        rows["real"].append(np.ones(nn, bool))
        agents["agent_id"].append(p.id); agents["cls"].append(p.cls); agents["raw_type"].append(str(rec.agents["raw_type"][p.k]))
        agents["length"].append(p.L); agents["width"].append(p.W)
        agents["row0"].append(row); agents["nrow"].append(nn); agents["f0"].append(int(f[0])); agents["f1"].append(int(f[-1]))
        row += nn
    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {"agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
              "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
              "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
              "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
              "f1": np.array(agents["f1"], np.int32)}
    meta = dict(rec.meta)
    meta.update(meta_extra)
    return rows, agents, meta


def collisions(paths, frames, S, dt, apart_m=0.3, inset=0.0):
    """Contacts as events: two road users at least apart_m apart in this world that then touch.
    Overlaps carried in from the data never start apart, so they are not counted: two boxes of
    a packed queue, or a group that walks or rides into view already overlapping. A pair first
    seen touching counts only if both were already on screen a frame before (then they were out
    of reach, so apart, and met within one frame). Returns {(id_a, id_b): (time_s, class_a,
    class_b)}, first contact only."""
    apart, hits = {}, {}
    prev = set()
    for fi in range(len(frames)):
        sf = S[:, fi]
        ok = np.nonzero(np.isfinite(sf))[0]
        here = set(int(i) for i in ok)
        if len(ok) >= 2:
            P = [paths[i].pos(sf[i], paths[i].D[fi] if getattr(paths[i], "D", None) is not None else None) for i in ok]
            X = np.array([q[0] for q in P], float); Y = np.array([q[1] for q in P], float)
            A = np.array([np.interp(sf[i], paths[i].s, paths[i].ang) + (paths[i].slip[fi] if getattr(paths[i], "slip", None) is not None else 0.0)
                          for i in ok])
            L = np.array([max(paths[i].L - 2 * inset, 0.3) for i in ok]); W = np.array([max(paths[i].W - 2 * inset, 0.2) for i in ok])
            reach = (L[:, None] + L[None]) / 2 + 2 * apart_m
            ii, jj = np.nonzero(np.triu((np.abs(X[None] - X[:, None]) < reach) & (np.abs(Y[None] - Y[:, None]) < reach), 1))
            near = set()
            if len(ii):
                g = ssm.gap(ssm.corners(X[ii], Y[ii], A[ii], L[ii], W[ii]), ssm.corners(X[jj], Y[jj], A[jj], L[jj], W[jj]))
                for u, w, gg in zip(ii, jj, g):
                    key = tuple(sorted((paths[ok[u]].id, paths[ok[w]].id)))
                    near.add(key)
                    was_apart = apart.get(key, int(ok[u]) in prev and int(ok[w]) in prev)
                    if gg <= 0.0 and was_apart and key not in hits:
                        hits[key] = (round(float(frames[fi] * dt), 1), paths[ok[u]].cls, paths[ok[w]].cls)
                    apart[key] = gg >= apart_m if gg > 0.0 else False
            for key in [k for k in apart if k not in near]:     # out of reach this frame: apart
                apart[key] = True
        prev = here
    return hits


def fidelity(rec, paths, frames, S):
    """How far the simulated world drifts from what really happened (for the no-change world)."""
    errs, late = [], []
    dt = rec.dt
    for p, srow in zip(paths, S):
        ok = np.isfinite(srow)
        if ok.sum() < 10:
            continue
        t = frames[ok] * dt
        inside = (t >= p.t[0]) & (t <= p.t[-1])
        if inside.sum() < 10:
            continue
        x, y = p.pos(srow[ok][inside], p.D[ok][inside] if getattr(p, "D", None) is not None else None)
        xr, yr = np.interp(t[inside], p.t, p.x), np.interp(t[inside], p.t, p.y)
        errs.append(np.hypot(x - xr, y - yr))
        s_real = np.interp(t[inside], p.t, p.s)
        late.append(float(np.max(s_real - srow[ok][inside])))
    e = np.concatenate(errs) if errs else np.array([np.nan])
    return {"position_error_median_m": round(float(np.nanmedian(e)), 2), "position_error_p90_m": round(float(np.nanpercentile(e, 90)), 2),
            "road_users": len(errs), "behind_plan_over_5m": round(100.0 * float(np.mean(np.array(late) > 5.0)), 1) if late else None}


def run(file, t0, minutes, who=None, change=None, react=True, tag="scenario", write=True):
    path = glob.glob(os.path.join(ROOT, "data", "tracks", "*", file + ".npz"))[0]
    rec = tracks.load(path)
    t1 = t0 + 60.0 * minutes
    tt = time.time()
    paths, frames, S = simulate(rec, t0, t1, who, change, react)
    out = None
    if write:
        rows, agents, meta = to_recording(rec, paths, frames, S, {
            "recording": "%s__%s" % (file, tag), "source_recording": file,
            "scenario": {"who": who, "change": change, "react": react, "t0": t0, "t1": t1}})
        os.makedirs(OUT, exist_ok=True)
        out = os.path.join(OUT, "%s__%s.npz" % (file, tag))
        tracks.save(out, rows, agents, meta)
    return {"file": out, "seconds": round(time.time() - tt, 1), "road_users": len(paths)}, (rec, paths, frames, S)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("file"); ap.add_argument("--t0", type=float, default=0.0); ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--who", default=None); ap.add_argument("--kmh", type=float); ap.add_argument("--factor", type=float)
    ap.add_argument("--cap-kmh", type=float); ap.add_argument("--no-react", action="store_true")
    ap.add_argument("--validate", action="store_true"); ap.add_argument("--tag", default=None)
    ap.add_argument("--no-steer", action="store_true", help="brake only, as before steering was added")
    a = ap.parse_args()
    global STEER
    STEER = not a.no_steer
    if a.validate:
        info, (rec, paths, frames, S) = run(a.file, a.t0, a.minutes, None, None, True, a.tag or "base", write=False)
        print("no-change world against reality:", json.dumps(fidelity(rec, paths, frames, S)), "simulated in %.1f s" % info["seconds"])
        return
    change = {k: v for k, v in (("kmh", a.kmh), ("factor", a.factor), ("cap_kmh", a.cap_kmh)) if v is not None} or None
    info, _ = run(a.file, a.t0, a.minutes, a.who, change, not a.no_react, a.tag or "scenario")
    print(json.dumps(info))


if __name__ == "__main__":
    main()
