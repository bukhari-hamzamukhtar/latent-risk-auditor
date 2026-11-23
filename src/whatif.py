"""
whatif.py  -  the plain-English what-if path (BO-5).

    python -E -P src/whatif.py FI_20250121_video-1 "what if motorcycle 1600 had braked half a second later?"
    python -E -P src/whatif.py INT_20260419080000 "car 2472 arrives 0.3 s later around 217 s"
    python -E -P src/whatif.py FI_20250121_video-1 "what if car 3165 had drifted half a metre to the left around 1654 s?"
    GROQ_API_KEY=...  python -E -P src/whatif.py ...      # a language model reads the sentence

A language model, when a key is set (Groq's free tier), only translates the sentence into a
formal change:
    {"road_user": 1600, "other": null, "change": "brake" | "shift" | "speed" | "steer",
     "amount": 0.5, "direction": "later" | "earlier" | "faster" | "slower" | "left" | "right", "time_s": null}
Without a key a small rule-based reader does the same for the common phrasings, so the path
works offline. Either way the physics decides the answer: the change is applied to that road
user in every encounter it has in the margin files (or the one asked about), the replay is
checked for contact in continuous time, and the answer says whether they would have touched,
when, and what the smallest change that touches would have been. Nothing the model writes
reaches the answer except the parsed change, which is printed so it can be checked.
"""
import glob, json, os, re, sys, urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, kinematics, margin, plot_case, run_margins, scene_audit, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)

SYSTEM = (
    "You translate a question about a recorded traffic encounter into one formal change. "
    "Reply with ONE JSON object and nothing else: "
    '{"road_user": int, "other": int or null, "change": "shift"|"brake"|"speed"|"steer", "amount": number, '
    '"direction": "later"|"earlier"|"faster"|"slower"|"left"|"right", "time_s": number or null}. '
    "shift = arriving earlier or later (amount in seconds); brake = starting its braking later (seconds, direction later); "
    "speed = moving faster or slower (amount in km/h); steer = drifting sideways, to the left or right of its own "
    "direction of travel (amount in metres). road_user is the one that changes; other is the one it might hit, if named. "
    "time_s is a time in the recording if the question gives one. Words: 'half a second' = 0.5, 'a second' = 1, "
    "'half a metre' = 0.5, 'a metre' = 1."
)
ASSUME_STEER = ("keeps its recorded timing and moves sideways, eased in over 2 s from 3 s before the riskiest moment and "
                "never turning tighter than it can at its speed; the other does what it did")
WORDNUM = {"half a": 0.5, "a half": 0.5, "quarter of a": 0.25, "a quarter": 0.25, "one": 1, "a": 1, "two": 2, "three": 3}


def rule_parse(q):
    """Common phrasings without a language model. Returns the change dict or raises ValueError."""
    s = q.lower()
    # whole numbers that are not part of a decimal and carry no unit are road-user numbers
    ids = [int(x) for x in re.findall(r"(?<![\d.])(\d{1,6})(?![\d.])(?!\s*(?:s\b|sec|second|km|kmh|km/h|m\b|metre|meter))", s)]
    t = re.search(r"(?:around|at|near)\s+(\d+(?:\.\d+)?)\s*s", s)
    rest = s[:t.start()] + " " + s[t.end():] if t else s       # a time in the recording is never the amount

    def amount_in(units, words):
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%s)\b" % units, rest)
        if m:
            return float(m.group(1))
        for w, v in WORDNUM.items():
            if re.search(r"\b%s\s+(?:%s)" % (w, words), rest):
                return v
        return None

    seconds = ("s|sec|secs|second|seconds", "second|sec")
    metres = amount_in("m|metre|metres|meter|meters", "metre|meter")
    sideways = re.search(r"\b(?:drift\w*|swerv\w*|sideways|steer\w*|veer\w*)", s)
    if "brak" in s:
        change, direction, amount = "brake", "later", amount_in(*seconds)
    elif metres is not None or sideways:
        change, direction, amount = "steer", "right" if re.search(r"\bright\b", s) else "left", metres
    elif "faster" in s or "slower" in s or "km" in s:
        change, direction, amount = "speed", "faster" if "faster" in s else "slower", amount_in("km/h|kmh|km", "km")
    else:
        change, direction, amount = "shift", "earlier" if "earlier" in s else "later", amount_in(*seconds)
    if amount is None or not ids:
        raise ValueError("could not read the road user or the amount; name the road user's number and the size of the change")
    ids = [i for i in ids if not (t and abs(i - float(t.group(1))) < 1e-9)]
    return {"road_user": ids[0], "other": ids[1] if len(ids) > 1 else None, "change": change, "amount": amount,
            "direction": direction, "time_s": float(t.group(1)) if t else None}


def lm_parse(q):
    """Groq (OpenAI-compatible); None if no key is set or the call fails."""
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return None
    base = "https://api.groq.com/openai/v1"
    head = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    try:
        req = urllib.request.Request(base + "/models", headers=head)
        served = [m["id"] for m in json.load(urllib.request.urlopen(req, timeout=30))["data"]]
        model = next((m for m in ("openai/gpt-oss-120b", "llama-3.3-70b-versatile") if m in served), served[0])
        body = json.dumps({"model": model, "temperature": 0, "messages": [
            {"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]}).encode()
        req = urllib.request.Request(base + "/chat/completions", data=body, headers=head)
        text = json.load(urllib.request.urlopen(req, timeout=60))["choices"][0]["message"]["content"]
        out = json.loads(text[text.index("{"): text.rindex("}") + 1])
        out["road_user"] = int(out["road_user"])
        out["other"] = None if out.get("other") in (None, "", "null") else int(out["other"])
        out["amount"] = float(out["amount"])
        return out
    except Exception as e:                                   # the rule reader takes over
        print("language model unavailable (%s); using the rule-based reader" % e, file=sys.stderr)
        return None


def apply(rec, e, ch, cls="other"):
    """Replay one encounter under the asked change. -> (touches, contact time, why nothing happens or None)."""
    a_id, b_id = e["pair"]
    ts = e["t_star"]
    f = int(round(ts / rec.dt))
    lo, hi = ts - margin.BEFORE - run_margins.PAD, ts + margin.AFTER + run_margins.PAD
    ma, mb = run_margins.motion(rec, a_id, lo, hi, f), run_margins.motion(rec, b_id, lo, hi, f)
    me, other = (ma, mb) if ch["road_user"] == a_id else (mb, ma)
    h = float(np.median(np.diff(ma.t))) / margin.SUB
    T = np.arange(max(min(ma.t0, mb.t0), ts - margin.BEFORE), min(max(ma.t1, mb.t1), ts + margin.AFTER) + 1e-9, h)
    if ch["change"] == "shift":
        make = me.shifted(T, [ch["amount"] if ch["direction"] == "later" else -ch["amount"]])
    elif ch["change"] == "brake":
        tb = me.braking_onset(ts)
        if tb is None:
            return None, None, "this road user does not brake in this encounter, so braking later changes nothing"
        make = me.braked_later(T, [ch["amount"]], tb)
    elif ch["change"] == "steer":
        t_ref = max(me.t0, ts - margin.T_REF)
        make = scene_audit.drift(me, T, [ch["amount"] if ch["direction"] == "left" else -ch["amount"]], t_ref,
                                 r_min=kinematics.R_MIN.get(cls, 5.0))
        if not make[3].any():
            return None, None, "it cannot move that far sideways in 2 s at its speed without turning tighter than it can"
    else:
        t_ref = max(me.t0, ts - margin.T_REF)
        v_ref = float(np.interp(t_ref, me.t, me.v))
        frac = (ch["amount"] / 3.6) / max(v_ref, 0.5) * (1 if ch["direction"] == "faster" else -1)
        make = me.sped(T, [frac], t_ref)
    idx = margin.contact(*make, other.at(T), me.L, me.W, other.L, other.W, h)[0]
    return idx >= 0, (float(T[idx] - ts) if idx >= 0 else None), None


def smallest_drift(rec, e, ch, cls):
    """The smallest drift to the asked side, on the sweep's 0.1 m grid up to 1 m, that touches; or None."""
    for d in np.round(np.arange(1, 11) * 0.1, 2):
        hit = apply(rec, e, dict(ch, amount=float(d)), cls)[0]
        if hit:
            return float(d)
    return None


def answer(name, question):
    ch = lm_parse(question) or rule_parse(question)
    rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
    rows = [r for r in am.load(None, [name]) if ch["road_user"] in (int(r["a_id"]), int(r["b_id"]))]
    if ch["other"] is not None:
        rows = [r for r in rows if ch["other"] in (int(r["a_id"]), int(r["b_id"]))]
    if ch["time_s"] is not None:
        rows = sorted(rows, key=lambda r: abs(float(r["t_star"]) - ch["time_s"]))[:3]
    lines = ["Read as: road user %d, %s, %g %s %s%s." % (
        ch["road_user"], {"shift": "arriving", "brake": "braking", "speed": "moving", "steer": "drifting"}[ch["change"]],
        ch["amount"], {"speed": "km/h", "steer": "m"}.get(ch["change"], "s"), ch["direction"],
        "" if ch["other"] is None else ", against road user %d" % ch["other"])]
    if not rows:
        return lines + ["Road user %d has no close encounter in %s's margin files, so this change cannot cause a "
                        "collision there." % (ch["road_user"], name)]
    quiet = {"no brake": 0, "clear": 0, "too tight": 0}
    for r in rows:
        e = plot_case.evidence(name, int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
        other_id = int(r["b_id"]) if int(r["a_id"]) == ch["road_user"] else int(r["a_id"])
        cls = r["a_cls"] if int(r["a_id"]) == ch["road_user"] else r["b_cls"]
        hit, tc, why = apply(rec, e, ch, cls)
        if ch["change"] == "steer":
            d = None if why else smallest_drift(rec, e, ch, cls)
            m = d if d is not None else float("inf")
            smallest = "the smallest drift to the %s that touches is %s" % (
                ch["direction"], "more than 1 m" if d is None else "about %.1f m" % d)
        else:
            m = {"shift": r["shift_s"], "brake": r["brake_s"], "speed": r["speed_kmh"]}[ch["change"]]
            smallest = "the smallest %s change that touches is %s" % ({"shift": "timing", "brake": "braking", "speed": "speed"}[ch["change"]], "beyond the search range" if not np.isfinite(m)
                                                                      else "%.2f %s" % (m, "km/h" if ch["change"] == "speed" else "s"))
        if why:
            quiet["too tight" if ch["change"] == "steer" else "no brake"] += 1
        elif hit:
            lines.append("At %.1f s with #%d: YES, they would have touched, %.1f s %s the riskiest moment (%s; closest they really came %.2f m)."
                         % (float(r["t_star"]), other_id, abs(tc), "after" if tc >= 0 else "before", smallest, r["rec_min_gap"]))
        elif np.isfinite(m) and m < ch["amount"]:
            lines.append("At %.1f s with #%d: no contact at exactly this change, because it carries road user %d clear past; "
                         "a smaller one does touch (%s)." % (float(r["t_star"]), other_id, ch["road_user"], smallest))
        else:
            quiet["clear"] += 1
    if quiet["clear"]:
        lines.append("%d %sencounter%s: no contact under this change." % (quiet["clear"], "other " if len(lines) > 1 else "",
                                                                          "" if quiet["clear"] == 1 else "s"))
    if quiet["no brake"]:
        lines.append("%d encounter%s where this road user does not brake, so braking later changes nothing there."
                     % (quiet["no brake"], "" if quiet["no brake"] == 1 else "s"))
    if quiet["too tight"]:
        lines.append("%d encounter%s where this road user is too slow to move that far sideways in 2 s without turning "
                     "tighter than it can, so that drift is not possible there." % (quiet["too tight"], "" if quiet["too tight"] == 1 else "s"))
    lines.append("Assumption: the changed road user %s." % (ASSUME_STEER if ch["change"] == "steer" else margin.ASSUME[ch["change"]]))
    return lines


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    print("\n".join(answer(sys.argv[1], " ".join(sys.argv[2:]))))
