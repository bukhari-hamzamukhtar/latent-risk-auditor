"""
crash_reverse.py  -  from a crash back to no crash: what would have kept two road users apart.

The near-miss margin (margin.py) starts from a pair that did not touch and searches for the
smallest change that makes them touch. Here the search runs the other way. For a pair that
did touch (a possible crash from crash_flags.py, or any pair and moment given by hand), both
road users are taken up to the instant before contact and carried on as they were going
(straight on, at the speed they had), because what a recording shows after a crash is the
crash itself. Then one change at a time is searched for the smallest one that keeps the two
footprints apart, and after that pairs of changes, one for each road user, because two small
changes together can be more ordinary than one large one.

Changes tried, with S = the size of an ordinary change of that kind (the same scales the
what-if sweep weights its changes by):

    timing   one road user arriving earlier or later                    S = 0.5 s
    brake    a road user starting to brake (3.4 m/s^2) earlier           S = 0.5 s
    speed    a road user slower or faster from 3 s before contact        S = 2.5 km/h
    drift    a road user keeping further left or right, eased in over    S = 0.3 m
             1.5 s and never sharper than 3 m/s^2 sideways

The most ordinary way out (the smallest sum of squared z = size / S) names the likely cause,
and the site's own near misses say whether the same pattern is common there.

Limits, stated with every result: the road users are carried on in a straight line from the
instant before contact; the one that is not changed does exactly what it did; and a possible
crash is only a candidate until a person has looked at the footage.

    python -E -P src/crash_reverse.py                          # every case in results/possible_crashes.csv
    python -E -P src/crash_reverse.py FILE A_ID B_ID TIME_S     # one pair at its moment of contact

Writes results/crash_reverse.json.
"""

import csv
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import margin, run_margins, tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results")

PRE = 6.0           # seconds of track used before contact
AFTER = 3.0         # seconds the uncrashed continuation runs past the moment of contact
BEFORE = 4.0        # seconds of the window checked for contact before the moment of contact
T_REF = 3.0         # a speed change starts this long before contact
A_STOP = 3.4        # m/s^2: the comfortable braking used for stopping sight distances
TAU = 1.5           # s: a sideways move is eased in over this long, ending at contact
A_LAT_MAX = 3.0     # m/s^2: no sideways move sharper than this
D_MAX = A_LAT_MAX * TAU ** 2 / 6.0     # the largest drift that respects A_LAT_MAX (1.125 m)
MOVING = 1.0        # m/s: a road user slower than this cannot usefully slow down or brake
S = {"timing": 0.5, "brake": 0.5, "speed": 2.5, "drift": 0.3}
GRID = 41
BISECT = 12
COMBO_GRID = 9

FAMILY_WORDS = {"timing": "arriving earlier or later", "brake": "braking later",
                "speed": "faster or slower", "drift": "drifting sideways"}   # keys of the sweep's by_change
CAUSE = {"timing": "when each arrived: one road user did not leave enough time for the other",
         "brake": "a late reaction: braking began too late",
         "speed": "speed: a little slower and the two would have missed",
         "drift": "position on the road: a little more room side by side"}
NOT_ENOUGH = "no single change within the ordinary range keeps them apart"
LIMITS = ("road users carried on in a straight line from the instant before contact; the one that is not "
          "changed does exactly what it did; a possible crash is a candidate until a person has checked the footage")


# ---------------------------------------------------------------- motion without the crash

def uncrashed(t, x, y, yaw, length, width, t_c, smooth=True):
    """Motion up to just before contact, then carried on straight at the speed it had."""
    t = np.asarray(t, float)
    keep = t < t_c
    if keep.sum() < 3:
        return None
    m = margin.Motion(t[keep], np.asarray(x, float)[keep], np.asarray(y, float)[keep],
                      np.asarray(yaw, float)[keep], length, width, smooth=smooth)
    dt = float(np.median(np.diff(m.t)))
    n = int(np.ceil((t_c + AFTER - m.t[-1]) / dt))
    tt, xx, yy, ww = m.t, m.x, m.y, m.yaw
    if n > 0:
        k = min(3, len(m.t) - 1)
        vx = (m.x[-1] - m.x[-1 - k]) / (m.t[-1] - m.t[-1 - k])
        vy = (m.y[-1] - m.y[-1 - k]) / (m.t[-1] - m.t[-1 - k])
        sp = float(np.hypot(vx, vy))
        hd = float(np.arctan2(vy, vx)) if sp > 0.5 else float(m.yaw[-1])
        te = m.t[-1] + dt * np.arange(1, n + 1)
        tt = np.concatenate([m.t, te])
        xx = np.concatenate([m.x, m.x[-1] + sp * np.cos(hd) * (te - m.t[-1])])
        yy = np.concatenate([m.y, m.y[-1] + sp * np.sin(hd) * (te - m.t[-1])])
        ww = np.concatenate([m.yaw, np.full(n, hd)])
    return margin.Motion(tt, xx, yy, ww, m.L, m.W, smooth=False)


def braked_earlier(me, T, deltas, t_c):
    """me starts braking at A_STOP, delta seconds before contact, and never goes faster than it did."""
    dl = np.asarray(deltas, float)[:, None]
    tb = t_c - dl
    vb = np.interp(tb, me.t, me.v)
    db = me.dist_at(tb)
    TT = np.broadcast_to(T[None, :], (len(dl), len(T)))
    tau = np.minimum(np.clip(TT - tb, 0.0, None), vb / A_STOP)
    d_brake = db + vb * tau - 0.5 * A_STOP * tau ** 2
    d = np.where(TT < tb, me.dist_at(TT), np.minimum(d_brake, me.dist_at(TT)))
    x, y, yaw = me.along(d)
    return x, y, yaw, me.on_path(TT, d)


def drifted(me, T, offsets, t_c):
    """me keeps offset metres to its left (negative: right), eased in over TAU before contact."""
    x, y, yaw, present = me.at(T)
    u = np.clip((T - (t_c - TAU)) / TAU, 0.0, 1.0)
    s = 3 * u ** 2 - 2 * u ** 3
    D = np.asarray(offsets, float)[:, None]
    G = len(D)
    return (x[None, :] - D * s[None, :] * np.sin(yaw)[None, :], y[None, :] + D * s[None, :] * np.cos(yaw)[None, :],
            np.broadcast_to(yaw[None, :], (G, len(T))), np.broadcast_to(present[None, :], (G, len(T))))


# ---------------------------------------------------------------- the searches

def options(me, who, T, t_c):
    """The changes worth trying for one road user: (family, sign, cap, make, to_size)."""
    t_ref = max(me.t0, t_c - T_REF)
    v_ref = float(np.interp(t_ref, me.t, me.v))
    v_c = float(np.interp(t_c, me.t, me.v))
    opts = []
    if who == "A":            # A later by d is B earlier by d: relative timing is searched once
        opts += [("timing", +1, 3.0, lambda g: me.shifted(T, g), lambda g: g),
                 ("timing", -1, 3.0, lambda g: me.shifted(T, -g), lambda g: g)]
    if v_ref >= MOVING:
        opts += [("speed", -1, 0.5, lambda g: me.sped(T, -g, t_ref), lambda g: g * v_ref * 3.6),
                 ("speed", +1, 0.5, lambda g: me.sped(T, g, t_ref), lambda g: g * v_ref * 3.6)]
    if v_c >= MOVING:
        opts += [("brake", -1, 3.0, lambda g: braked_earlier(me, T, g, t_c), lambda g: g)]
    if v_c >= 2.0 or me.L < 1.0:       # vehicles need speed to move sideways; a person can side-step
        opts += [("drift", +1, D_MAX, lambda g: drifted(me, T, g, t_c), lambda g: g),
                 ("drift", -1, D_MAX, lambda g: drifted(me, T, -g, t_c), lambda g: g)]
    return opts


def avoid(make, other, L, W, oL, oW, hi, h):
    """Smallest magnitude in [0, hi] after which the two no longer touch, or None."""
    grid = np.linspace(0.0, hi, GRID)
    first = margin.contact(*make(grid), other, L, W, oL, oW, h)
    free = np.nonzero(first < 0)[0]
    if not len(free):
        return None
    i = int(free[0])
    if i == 0:
        return 0.0
    lo, up = grid[i - 1], grid[i]
    for _ in range(BISECT):
        mid = 0.5 * (lo + up)
        if margin.contact(*make(np.array([mid])), other, L, W, oL, oW, h)[0] < 0:
            up = mid
        else:
            lo = mid
    return float(up)


def describe(who, fam, sign, size, names):
    me, other = names[who], names["B" if who == "A" else "A"]
    if fam == "timing":
        late = sign > 0
        return "%s arriving %.2f s %s (or %s %.2f s %s)" % (me, size, "later" if late else "earlier",
                                                           other, size, "earlier" if late else "later")
    if fam == "brake":
        return "%s braking %.2f s earlier" % (me, size)
    if fam == "speed":
        return "%s going %.1f km/h %s from %.0f s before" % (me, size, "slower" if sign < 0 else "faster", T_REF)
    return "%s keeping %.2f m further to its %s" % (me, size, "left" if sign > 0 else "right")


def analyse(ma, mb, t_c, names):
    """Every way out for one pair. ma, mb: uncrashed Motions; t_c: moment of contact."""
    dt = float(np.median(np.diff(ma.t)))
    h = dt / margin.SUB
    T = np.arange(max(min(ma.t0, mb.t0), t_c - BEFORE), min(ma.t1, mb.t1) + 1e-9, h)
    rec_a, rec_b = ma.at(T), mb.at(T)
    base = margin.contact(rec_a[0][None], rec_a[1][None], rec_a[2][None], rec_a[3][None], rec_b,
                          ma.L, ma.W, mb.L, mb.W, h)[0]
    out = {"contact_without_change": bool(base >= 0), "single": [], "best_single": None, "best_pair": None}
    if base < 0:
        return out                    # carried on straight they would have missed: nothing to undo
    opts = {"A": options(ma, "A", T, t_c), "B": options(mb, "B", T, t_c)}
    mot = {"A": (ma, rec_b, mb), "B": (mb, rec_a, ma)}
    for who in ("A", "B"):
        me, rec_other, other = mot[who]
        for fam, sign, cap, make, to_size in opts[who]:
            g = avoid(make, rec_other, me.L, me.W, other.L, other.W, cap, h)
            if g is None:
                continue
            size = float(to_size(g))
            z = size / S[fam]
            out["single"].append({"who": who, "family": fam, "sign": sign, "magnitude": round(g, 4),
                                  "size": round(size, 3), "z": round(z, 3),
                                  "text": describe(who, fam, sign, size, names)})
    out["single"].sort(key=lambda r: r["z"])
    if out["single"]:
        out["best_single"] = out["single"][0]
    # pairs of changes, one for each road user: each smaller, together enough
    best_cost = out["best_single"]["z"] ** 2 if out["best_single"] else np.inf
    single_g = {(r["who"], r["family"], r["sign"]): r["magnitude"] for r in out["single"]}
    pair = None
    for fa, sa, capa, makea, sizea in opts["A"]:
        hia = single_g.get(("A", fa, sa), capa)
        ga = np.linspace(0.0, hia, COMBO_GRID)[1:]
        pos_a = makea(ga)
        for fb, sb, capb, makeb, sizeb in opts["B"]:
            hib = single_g.get(("B", fb, sb), capb)
            for gb in np.linspace(0.0, hib, COMBO_GRID)[1:]:
                xb, yb, wb, pb = makeb(np.array([gb]))
                first = margin.contact(*pos_a, (xb[0], yb[0], wb[0], pb[0]), ma.L, ma.W, mb.L, mb.W, h)
                for i in np.nonzero(first < 0)[0]:
                    za, zb = float(sizea(ga[i])) / S[fa], float(sizeb(gb)) / S[fb]
                    cost = za ** 2 + zb ** 2
                    if cost < best_cost:
                        best_cost = cost
                        pair = {"cost": round(cost, 3),
                                "A": {"family": fa, "sign": sa, "size": round(float(sizea(ga[i])), 3), "z": round(za, 3),
                                      "text": describe("A", fa, sa, float(sizea(ga[i])), names)},
                                "B": {"family": fb, "sign": sb, "size": round(float(sizeb(gb)), 3), "z": round(zb, 3),
                                      "text": describe("B", fb, sb, float(sizeb(gb)), names)}}
    out["best_pair"] = pair
    return out


# ---------------------------------------------------------------- the site's own near misses

def site_context(dataset, site, ac, bc, family):
    """How common the crash's pattern is among the site's near misses."""
    key = "%s__%s" % (dataset, site)
    ctx = {}
    ev_path = os.path.join(OUT, "webapp", "events", key + ".json")
    if os.path.exists(ev_path):
        ev = json.load(open(ev_path, encoding="utf-8"))
        same = [e for e in ev if sorted((e["ac"], e["bc"])) == sorted((ac, bc))]
        ctx.update(near_misses=len(ev), same_road_users=len(same),
                   same_road_users_pct=round(100.0 * len(same) / len(ev), 1) if ev else None)
    sm = os.path.join(OUT, "scene", "summary_%s_%s.json" % (dataset, site))
    if os.path.exists(sm):
        bc_ = json.load(open(sm, encoding="utf-8")).get("by_change", {})
        tot = sum(v["risk_score"] for v in bc_.values()) or 1.0
        share = {k: round(100.0 * v["risk_score"] / tot, 1) for k, v in bc_.items()}
        ctx["risk_share_pct"] = share
        mine = FAMILY_WORDS.get(family)
        if mine in share:
            ctx["family_share_pct"] = share[mine]
            ctx["family_is_top"] = share[mine] >= max(share.values())
    return ctx


def cause_text(res, ctx, names):
    b = res["best_single"]
    if not res["contact_without_change"]:
        return "Carried on straight from the instant before contact, the two would have missed; this case cannot be undone by the search."
    if b is None:
        return "No single ordinary change keeps them apart" + (
            "; together, %s and %s would have." % (res["best_pair"]["A"]["text"], res["best_pair"]["B"]["text"]) if res["best_pair"] else ".")
    txt = "Most likely cause: %s. The smallest way out: %s." % (CAUSE[b["family"]], b["text"])
    p = res["best_pair"]
    if p:
        txt += " Together, %s and %s would also have kept them apart, each smaller." % (p["A"]["text"], p["B"]["text"])
    if ctx.get("near_misses"):
        txt += " At this site %d of %d near misses (%.0f%%) are between the same kinds of road user." % (
            ctx["same_road_users"], ctx["near_misses"], ctx["same_road_users_pct"])
    if "family_share_pct" in ctx:
        if ctx["family_is_top"]:
            txt += " Changes of this kind (%s) carry the largest share of the site's risk (%.0f%%): the likely leading cause of crashes here." % (
                FAMILY_WORDS[b["family"]], ctx["family_share_pct"])
        else:
            top = max(ctx["risk_share_pct"], key=ctx["risk_share_pct"].get)
            txt += " At this site the risk is led by %s (%.0f%%), and this kind of change carries %.0f%%." % (
                top, ctx["risk_share_pct"][top], ctx["family_share_pct"])
    return txt


# ---------------------------------------------------------------- from the data

def track_file(file):
    tp = [p for p in glob.glob(os.path.join(ROOT, "data", "tracks", "*", file + ".npz"))
          if os.sep + "scenario" + os.sep not in p]
    return tp[0] if tp else None


def one_case(file, a_id, b_id, t_c, dataset=None, site=None, ac=None, bc=None):
    tp = track_file(file)
    if not tp:
        return None
    rec = tracks.load(tp)
    f_c = int(round(t_c / rec.dt))
    mo = {}
    for who, aid in (("A", a_id), ("B", b_id)):
        k = run_margins.segment(rec, aid, f_c)
        tr = rec.track(k)
        t = tr["frame"] * rec.dt
        m = (t >= t_c - PRE) & (t <= t_c + AFTER)
        L = float(rec.agents["length"][k]) if np.isfinite(rec.agents["length"][k]) else 4.5
        W = float(rec.agents["width"][k]) if np.isfinite(rec.agents["width"][k]) else 1.8
        mo[who] = uncrashed(t[m], tr["x"][m], tr["y"][m], tr["yaw"][m], L, W, t_c)
        if mo[who] is None:
            return None
    ac = ac or str(rec.agents["cls"][run_margins.segment(rec, a_id, f_c)])
    bc = bc or str(rec.agents["cls"][run_margins.segment(rec, b_id, f_c)])
    names = {"A": "%s #%d" % (ac.replace("_", " "), a_id), "B": "%s #%d" % (bc.replace("_", " "), b_id)}
    res = analyse(mo["A"], mo["B"], t_c, names)
    dataset, site = dataset or rec.meta["dataset"], site or rec.meta["site"]
    fam = res["best_single"]["family"] if res["best_single"] else None
    ctx = site_context(dataset, site, ac, bc, fam) if fam else {}
    return {"dataset": dataset, "site": site, "file": file, "a_id": a_id, "b_id": b_id, "a_cls": ac, "b_cls": bc,
            "time_s": t_c, **res, "site_context": ctx, "cause": cause_text(res, ctx, names), "limits": LIMITS}


def main(argv):
    cases = []
    if len(argv) >= 4:
        cases.append(one_case(argv[0], int(argv[1]), int(argv[2]), float(argv[3])))
    else:
        p = os.path.join(OUT, "possible_crashes.csv")
        if not os.path.exists(p):
            print("no possible crashes yet: run crash_flags.py first")
            return
        for r in csv.DictReader(open(p, encoding="utf-8")):
            cases.append(one_case(r["file"], int(r["a_id"]), int(r["b_id"]), float(r["time_s"]),
                                  r["dataset"], r["site"], r["a_cls"], r["b_cls"]))
    cases = [c for c in cases if c]
    for c in cases:
        print("%s %s %s: %s and %s at %.1f s" % (c["dataset"], c["site"], c["file"], c["a_cls"], c["b_cls"], c["time_s"]))
        for s in c["single"][:6]:
            print("    z %5.2f  %s" % (s["z"], s["text"]))
        print("   ", c["cause"])
    if len(argv) < 4:
        with open(os.path.join(OUT, "crash_reverse.json"), "w", encoding="utf-8") as fh:
            json.dump(cases, fh, indent=1)
        print("wrote results/crash_reverse.json (%d cases)" % len(cases))


if __name__ == "__main__":
    main(sys.argv[1:])
