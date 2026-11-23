"""
webapp/engine.py  -  what the web app asks of the audit engine, in one place.

Everything physical is done by the same modules the audit uses (margin, run_margins, scene_audit,
whatif, make_replay), so a what-if tried in the browser is replayed exactly as the audit replays
it: same smoothing, same continuous-time contact check, same turning limit for a sideways drift.
Nothing is re-implemented here; this file only cuts the results into what a page draws.
"""
import functools, glob, json, os, re, sys, threading

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))
import analyze_margins as am  # noqa: E402
import kinematics, make_replay, margin, plot_case, run_margins, scene_audit, ssm, tracks, whatif  # noqa: E402

HZ = make_replay.HZ                      # 10 samples a second in every event view
_LOCK = threading.Lock()

WORDS = {"car": ("car", "taxi", "van", "suv", "jeep", "vehicle"), "bus": ("bus", "minibus", "coach"),
         "truck": ("truck", "lorry", "trailer", "pickup"),
         "motorcycle": ("motorcycle", "motorbike", "motor bike", "bike", "moped", "scooter", "rider", "biker"),
         "bicycle": ("bicycle", "cyclist", "cycle", "bicyclist"),
         "three_wheeler": ("rickshaw", "three wheeler", "three-wheeler", "cng", "tuk", "tricycle", "auto"),
         "pedestrian": ("pedestrian", "person", "walker", "man", "woman", "child", "people", "someone on foot")}


def track_path(file):
    found = glob.glob(os.path.join(ROOT, "data", "tracks", "*", file + ".npz"))
    if not found:
        raise KeyError("no tracks for %s" % file)
    return found[0]


@functools.lru_cache(maxsize=8)
def recording(file):
    return tracks.load(track_path(file))


@functools.lru_cache(maxsize=16)
def margin_rows(file):
    return am.load(None, [file])


def find_row(file, a, b, t):
    rows = [r for r in margin_rows(file) if {int(r["a_id"]), int(r["b_id"])} == {int(a), int(b)}]
    if not rows:
        raise KeyError("road users %d and %d never meet in %s" % (a, b, file))
    return min(rows, key=lambda r: abs(float(r["t_star"]) - float(t)))


def jnum(v, nd=2):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return round(v, nd) if np.isfinite(v) else None


def series(v, nd=2):
    """A list for JSON: NaN and infinity become null."""
    a = np.asarray(v, float)
    return [None if not np.isfinite(x) else round(float(x), nd) for x in a]


# ---------------------------------------------------------------- one recording, in chunks

def chunk(file, t0, t1, hz=5.0):
    """Every road user on screen between t0 and t1 (seconds), sampled on a grid shared by all
    chunks of the recording, so consecutive chunks join without a seam. Centimetres and
    milliradians, as integers, keep a 30 s chunk of a busy junction under 100 kB."""
    rec = recording(file)
    dt = rec.dt
    step = max(1, int(round((1.0 / max(hz, 0.5)) / dt)))
    F0 = int(np.floor(t0 / dt)) // step * step
    F1 = int(np.ceil(t1 / dt))
    G = np.arange(F0, F1 + 1, step)
    ag = rec.agents
    idx = np.nonzero((ag["f0"] <= F1) & (ag["f1"] >= F0))[0]
    out = []
    for k in idx:
        f0k, f1k = int(ag["f0"][k]), int(ag["f1"][k])
        sel = np.nonzero((G >= f0k) & (G <= f1k))[0]
        if not len(sel):
            continue
        rows = int(ag["row0"][k]) + (G[sel] - f0k)
        L, W = float(ag["length"][k]), float(ag["width"][k])
        out.append({"k": int(k), "id": int(ag["agent_id"][k]), "c": str(ag["cls"][k]),
                    "L": round(L if np.isfinite(L) else 4.5, 2), "W": round(W if np.isfinite(W) else 1.8, 2),
                    "s": int(sel[0]),
                    "x": np.round(rec.rows["x"][rows] * 100).astype(int).tolist(),
                    "y": np.round(rec.rows["y"][rows] * 100).astype(int).tolist(),
                    "h": np.round(rec.rows["yaw"][rows] * 1000).astype(int).tolist()})
    return {"f0": int(F0), "step": step, "dt": dt, "n": int(len(G)), "agents": out}


def clip_span(file):
    rec = recording(file)
    fr = rec.rows["frame"]
    return float(fr.min()) * rec.dt, float(fr.max()) * rec.dt, 1.0 / rec.dt


# ---------------------------------------------------------------- one encounter

def _motions(rec, e):
    a_id, b_id = e["pair"]
    ts = float(e["t_star"])
    f = int(round(ts / rec.dt))
    lo, hi = ts - margin.BEFORE - run_margins.PAD, ts + margin.AFTER + run_margins.PAD
    return run_margins.motion(rec, a_id, lo, hi, f), run_margins.motion(rec, b_id, lo, hi, f)


def _grid(ts):
    return np.arange(ts - margin.BEFORE, ts + margin.AFTER + 1e-9, 1.0 / HZ)


def _gap(x1, y1, h1, L1, W1, x2, y2, h2, L2, W2):
    x1, y1, h1, x2, y2, h2 = (np.asarray(v, float) for v in (x1, y1, h1, x2, y2, h2))
    ok = np.isfinite(x1) & np.isfinite(y1) & np.isfinite(x2) & np.isfinite(y2)
    g = np.full(len(x1), np.nan)
    if ok.any():
        ca = ssm.corners(x1[ok], y1[ok], np.nan_to_num(h1[ok]), L1, W1)
        cb = ssm.corners(x2[ok], y2[ok], np.nan_to_num(h2[ok]), L2, W2)
        g[ok] = ssm.gap(ca, cb)
    return g


def _changed_path(rec, e, me, other, ch, cls, T):
    """The changed road user on the grid T, built exactly as whatif.apply builds it."""
    ts = float(e["t_star"])
    if ch["change"] == "shift":
        return me.shifted(T, [ch["amount"] if ch["direction"] == "later" else -ch["amount"]]), None
    if ch["change"] == "brake":
        tb = me.braking_onset(ts)
        if tb is None:
            return None, "it does not brake in this encounter, so braking later changes nothing"
        return me.braked_later(T, [ch["amount"]], tb), None
    if ch["change"] == "steer":
        t_ref = max(me.t0, ts - margin.T_REF)
        out = scene_audit.drift(me, T, [ch["amount"] if ch["direction"] == "left" else -ch["amount"]], t_ref,
                                r_min=kinematics.R_MIN.get(cls, 5.0))
        if not out[3].any():
            return None, "it cannot move that far sideways in 2 s at its speed without turning tighter than it can"
        return out, None
    t_ref = max(me.t0, ts - margin.T_REF)
    v_ref = float(np.interp(t_ref, me.t, me.v))
    frac = (ch["amount"] / 3.6) / max(v_ref, 0.5) * (1 if ch["direction"] == "faster" else -1)
    return me.sped(T, [frac], t_ref), None


def changes_of(e):
    """Every change family's smallest colliding size, for both road users, as the audit found them."""
    a_id, b_id = e["pair"]
    best = {}
    for c in e["changes"]:
        if c.get("margin") is None:
            continue
        k = (c["family"], c["who"])
        if k not in best or c["margin"] < best[k]["margin"]:
            best[k] = c
    out = []
    for (fam, who), c in sorted(best.items(), key=lambda kv: kv[1]["margin"] / {"speed": 10.0}.get(kv[0][0], 1.0)):
        if fam == "shift":
            direction = "later" if c["sign"] > 0 else "earlier"
            amount = c["margin"]
        elif fam == "brake":
            direction, amount = "later", c["margin"]
        else:
            direction, amount = ("faster" if c["sign"] > 0 else "slower"), c.get("kmh", c["margin"])
        out.append({"change": fam, "who": who, "road_user": int(a_id if who == "A" else b_id), "amount": jnum(amount, 3),
                    "direction": direction, "contact": jnum(c["contact_t"] - e["t_star"]) if c.get("contact_t") is not None else None})
    return out


def event(file, a, b, t):
    """The scene of one near miss: every road user nearby, the smallest change that collides, and
    the distance between the pair over time, in reality and in that changed world."""
    with _LOCK:
        r = find_row(file, a, b, t)
        rec = recording(file)
        e = plot_case.evidence(file, int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
        sc = make_replay.scene(rec, r)
    a_id, b_id = e["pair"]
    ts = float(e["t_star"])
    if sc is None:                                     # no timing or braking change collides: show the pair anyway
        ma, mb = _motions(rec, e)
        T = _grid(ts)
        sc = {"agents": [], "changed": None, "t0": round(float(T[0] - ts), 2), "hz": HZ, "contact": None,
              "change": "no timing or braking change up to the search limit collides", "assume": ""}
        cls = dict(zip(e["pair"], e["classes"]))
        for m, aid, role in ((ma, a_id, "A"), (mb, b_id, "B")):
            if m is None:
                continue
            x, y, yaw, p = m.at(T)
            sc["agents"].append({"id": int(aid), "cls": cls[aid], "role": role, "L": round(m.L, 2), "W": round(m.W, 2),
                                 "x": series(np.where(p, x, np.nan)), "y": series(np.where(p, y, np.nan)), "h": series(yaw, 3)})
    pair = {ag["role"]: ag for ag in sc["agents"] if ag["role"] in ("A", "B")}
    gap_real = gap_changed = None
    if "A" in pair and "B" in pair:
        A, B = pair["A"], pair["B"]
        gap_real = _gap(A["x"], A["y"], A["h"], A["L"], A["W"], B["x"], B["y"], B["h"], B["L"], B["W"])
        if sc.get("changed"):
            me, other = (A, B) if sc["changed"]["role"] == "A" else (B, A)
            ch = sc["changed"]
            gap_changed = _gap(ch["x"], ch["y"], ch["h"], me["L"], me["W"], other["x"], other["y"], other["h"], other["L"], other["W"])
    for ag in sc["agents"]:                             # NaN is not JSON
        for k in ("x", "y", "h"):
            ag[k] = series(ag[k], 3 if k == "h" else 2)
    if sc.get("changed"):
        for k in ("x", "y", "h"):
            sc["changed"][k] = series(sc["changed"][k], 3 if k == "h" else 2)
    braking = {}
    ma, mb = _motions(rec, e)
    for m, role in ((ma, "A"), (mb, "B")):
        tb = m.braking_onset(ts) if m is not None else None
        braking[role] = None if tb is None else round(float(tb - ts), 2)
    sc.update({"file": file, "t_star": ts, "pair": [int(a_id), int(b_id)], "classes": e["classes"],
               "type": r.get("type", ""), "ttc": jnum(r["min_ttc"]), "pet": jnum(r["pet"]), "gap": jnum(r["rec_min_gap"]),
               "seen": am.seen_by(r), "near": bool(r["near"]), "timing": jnum(r["timing"], 3),
               "flags": {"touching": bool(r["touching"]), "reverses": bool(r["reverses"]), "fragment": bool(r["fragment"]),
                         "close_call": bool(r["close_call"])},
               "changes": changes_of(e), "braking_at": braking,
               "gap_real": None if gap_real is None else series(gap_real),
               "gap_changed": None if gap_changed is None else series(gap_changed)})
    return sc


def try_change(file, a, b, t, who, change, amount, direction):
    """Replay one encounter under any change: the changed road user's path for drawing, the
    distance to the other over time, and the audit's own continuous-time contact verdict."""
    with _LOCK:
        r = find_row(file, a, b, t)
        rec = recording(file)
        e = plot_case.evidence(file, int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
    a_id, b_id = e["pair"]
    ts = float(e["t_star"])
    rid = int(a_id if who == "A" else b_id)
    cls = dict(zip(e["pair"], e["classes"]))[rid]
    ma, mb = _motions(rec, e)
    if ma is None or mb is None:
        raise KeyError("this encounter is too short to replay")
    me, other = (ma, mb) if who == "A" else (mb, ma)
    T = _grid(ts)
    amount = float(amount)
    ox, oy, oh, op = other.at(T)
    if amount <= 0:
        x, y, h, p = me.at(T)
        why, hit, tc = None, False, None
    else:
        ch = {"road_user": rid, "other": None, "change": change, "amount": amount, "direction": direction, "time_s": None}
        made, why = _changed_path(rec, e, me, other, ch, cls, T)
        if made is None:
            x, y, h, p = me.at(T)
            hit, tc = False, None
        else:
            x, y, h, p = (v[0] for v in made)
            hit, tc, why2 = whatif.apply(rec, e, ch, cls)
            why = why or why2
    x = np.where(p, x, np.nan)
    y = np.where(p, y, np.nan)
    g = _gap(x, y, h, me.L, me.W, np.where(op, ox, np.nan), np.where(op, oy, np.nan), oh, other.L, other.W)
    finite = g[np.isfinite(g)]
    return {"who": who, "road_user": rid, "change": change, "amount": amount, "direction": direction,
            "hit": bool(hit), "contact": None if tc is None else round(float(tc), 2), "why": why,
            "min_gap": None if not len(finite) else round(float(finite.min()), 2),
            "path": {"x": series(x), "y": series(y), "h": series(h, 3), "role": who}, "gap": series(g)}


# ---------------------------------------------------------------- plain English

def ask(file, a, b, t, text, default_who="A"):
    """Read a sentence about this encounter into one change, then replay it. The road user may be
    named by its number, by what it is ("the cyclist"), or as A or B; the language model (when
    GROQ_API_KEY is set) or the rule reader only translates, the physics answers."""
    with _LOCK:
        r = find_row(file, a, b, t)
        e = plot_case.evidence(file, int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
    a_id, b_id = (int(v) for v in e["pair"])
    ca, cb = e["classes"]
    s = " " + text.lower() + " "
    hits = {role for role, c in (("A", ca), ("B", cb)) if any(re.search(r"\b%s" % re.escape(w), s) for w in WORDS.get(c, (c,)))}
    if re.search(r"\b%d\b" % a_id, s):
        who = "A"
    elif re.search(r"\b%d\b" % b_id, s):
        who = "B"
    elif re.search(r"\b(?:road user|user)\s+a\b", s):
        who = "A"
    elif re.search(r"\b(?:road user|user)\s+b\b", s):
        who = "B"
    elif len(hits) == 1:                                 # "the cyclist" when only one of the two is a cyclist
        who = hits.pop()
    elif re.search(r"(?:^|\s)B(?:\s|$|[.,?!])", text):  # a capital B on its own; a lone "A" is usually the article
        who = "B"
    elif re.search(r"\bfirst\b", s):
        who = "A"
    elif re.search(r"\b(?:other|second one|the second)\b", s):
        who = "B"
    else:
        who = default_who
    rid = a_id if who == "A" else b_id
    # hand the parsers a sentence that names the road user by number, the form both understand
    clean = re.sub(r"\b\d{1,6}\b(?!\s*(?:\.|s\b|sec|second|km|kmh|km/h|m\b|metre|meter|%))", " ", text)
    sentence = "road user %d: %s" % (rid, clean)
    parsed, how = None, "rules"
    try:
        parsed = whatif.lm_parse(sentence)
        if parsed:
            how = "language model"
    except Exception:
        parsed = None
    if not parsed:
        try:
            parsed = whatif.rule_parse(sentence)
        except ValueError as err:
            return {"ok": False, "message": "I could not read a change from that. Try for example: "
                                            "'arrive half a second later', 'brake 0.3 s later', "
                                            "'5 km/h faster', or 'drift half a metre to the left'. (%s)" % err}
    parsed["road_user"] = rid
    out = try_change(file, a, b, t, who, parsed["change"], float(parsed["amount"]), parsed["direction"])
    unit = {"speed": "km/h", "steer": "m"}.get(parsed["change"], "s")
    verb = {"shift": "arriving", "brake": "braking", "speed": "moving", "steer": "drifting"}[parsed["change"]]
    out.update({"ok": True, "read_as": "%s #%d %s %g %s %s" % (dict(zip(("A", "B"), (ca, cb)))[who].replace("_", " "), rid,
                                                               verb, float(parsed["amount"]), unit, parsed["direction"]),
                "parser": how})
    return out
