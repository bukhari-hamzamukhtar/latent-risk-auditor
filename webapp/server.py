"""
webapp/server.py  -  the Latent Risk Auditor web app, running on this computer.

    python -E -P -X utf8 webapp/server.py                 # then open http://127.0.0.1:8050
    python -E -P -X utf8 webapp/server.py --port 9000
    python -E -P -X utf8 webapp/server.py --public        # leave out data that may not be passed on (inD)
    APP_PASSWORD=... python -E -P -X utf8 webapp/server.py --team --host 0.0.0.0   # the team's shared copy

--team is the copy the whole team works in at once (deploy/README.md): inD is left out (its licence),
everything else works as on the laptop, and with APP_PASSWORD set every page asks for the password
first. /api/changes tells open pages when a teammate has changed something.

Or double-click run_webapp.bat. Set GROQ_API_KEY first and plain-English what-ifs are read by a
language model; without it a rule-based reader handles the common phrasings.

The pages are in webapp/static (plain HTML, CSS and JavaScript, no build step). This file only
answers their questions, from the audit's own results (results/margins, results/scene) and the
tracks (data/tracks); webapp/build.py cuts those into the small files the overview pages read.
Reviews (real near miss / tracking error / unsure) are kept in results/webapp/reviews.json and
can be written into results/review_sheet.csv, the hand-review sheet the paper reports.

API documentation, generated from this file: http://127.0.0.1:8050/api/docs
"""
import argparse, csv, glob, hashlib, hmac, io, json, os, re, sys, threading, time, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from fastapi import Body, FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import build  # noqa: E402
import engine  # noqa: E402
import jobs  # noqa: E402

UPLOADS = os.path.join(ROOT, "data", "uploads")
CAMERAS = os.path.join(ROOT, "data", "cameras")
NAME_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")

WEB = os.path.join(ROOT, "results", "webapp")
STATIC = os.path.join(HERE, "static")
REVIEWS = os.path.join(WEB, "reviews.json")
SHEET = os.path.join(ROOT, "results", "review_sheet.csv")
PUBLIC_MODE = False
TEAM_MODE = False                                  # the shared copy: inD left out, everything else on
APP_PASSWORD = os.environ.get("APP_PASSWORD", "")  # set: every page asks for it first

app = FastAPI(title="Latent Risk Auditor", version="1.0", docs_url="/api/docs", redoc_url=None,
              description="Near-miss audit of recorded traffic: sites, near misses, replays and what-ifs.")
_state = {"sites": None, "built": None, "building": False, "error": None}
_rlock = threading.Lock()


def fail(code, msg):
    raise HTTPException(status_code=code, detail=msg)


# ---------------------------------------------------------------- results

def load_sites(force=False):
    """The site list, re-read whenever sites.json changes (an audit or run_all.bat may rebuild it
    while the server runs, and the pages should show the new results without a restart)."""
    p = os.path.join(WEB, "sites.json")
    if not os.path.exists(p):
        return []
    mt = os.path.getmtime(p)
    if _state["sites"] is None or force or mt != _state.get("mtime"):
        d = json.load(open(p, encoding="utf-8"))
        sites = d["sites"]
        if PUBLIC_MODE:
            sites = [s for s in sites if s["public"]]
        elif TEAM_MODE:
            sites = [s for s in sites if s["ds"] != "inD"]       # inD's licence: not passed on, even to the team
        _state.update(sites=sites, built=d.get("built"), mtime=mt)
        engine.margin_rows.cache_clear()
        engine.recording.cache_clear()
    return _state["sites"]


def site_of(key):
    for s in load_sites():
        if s["key"] == key:
            return s
    fail(404, "no site %s" % key)


def recording_of(file):
    for s in load_sites():
        for r in s["recordings"]:
            if r["file"] == file:
                return s, r
    fail(404, "no audited recording %s" % file)


def read_json(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def rebuild(redo=False):
    if _state["building"]:
        return
    _state.update(building=True, error=None)
    try:
        build.build(redo)
        load_sites(force=True)
        engine.margin_rows.cache_clear()
    except BaseException as e:                         # noqa: BLE001  (shown in the app, not raised)
        _state["error"] = str(e)
    finally:
        _state["building"] = False


@app.get("/api/status")
def status():
    return {"built": _state["built"], "building": _state["building"], "error": _state["error"],
            "public": PUBLIC_MODE, "team": TEAM_MODE, "login": bool(APP_PASSWORD),
            "language_model": bool(os.environ.get("GROQ_API_KEY"))}


def _stamp(path):
    """The newest change under a file or folder (its own time and its files'), 0 when it is missing."""
    try:
        t = os.path.getmtime(path)
    except OSError:
        return 0.0
    if os.path.isdir(path):
        for e in os.scandir(path):
            try:
                t = max(t, e.stat().st_mtime)
            except OSError:
                pass
    return t


@app.get("/api/changes")
def api_changes():
    """What has changed since a page last looked: the results (an audit finished), the verdicts, the
    audit queue, the what-ifs and the cameras. Open pages ask every few seconds and refresh what
    a teammate's work has changed."""
    parts = {"results": _stamp(os.path.join(WEB, "sites.json")), "reviews": _stamp(REVIEWS),
             "jobs": _stamp(jobs.JOBS), "scenarios": _stamp(os.path.join(ROOT, "results", "scenario")),
             "cameras": _stamp(CAMERAS)}
    return {"parts": {k: round(v, 3) for k, v in parts.items()}}


@app.post("/api/rebuild")
def api_rebuild():
    threading.Thread(target=rebuild, daemon=True).start()
    return {"started": True}


@app.get("/api/sites")
def api_sites():
    sites = load_sites()
    tot = lambda k: sum((s.get(k) or 0) for s in sites)
    hours = tot("hours")
    return {"built": _state["built"], "sites": sites,
            "totals": {"sites": len(sites), "countries": len({s["country"] for s in sites}),
                       "recordings": sum(len(s["recordings"]) for s in sites), "hours": round(hours, 2),
                       "encounters": tot("encounters"), "examined": tot("examined"), "near": tot("near"),
                       "neither": tot("neither"), "near_per_hour": round(tot("near") / hours, 1) if hours else None}}


@app.get("/api/site/{key}")
def api_site(key: str):
    s = site_of(key)
    return {"site": s, "bg": read_json(os.path.join(WEB, "bg", "%s.json" % s["bg"])) if s.get("bg") else None,
            "heat": read_json(os.path.join(WEB, "heat", key + ".json"), {"cell": 2.0, "cells": []})}


@app.get("/api/site/{key}/events")
def api_events(key: str):
    site_of(key)
    return read_json(os.path.join(WEB, "events", key + ".json"), [])


@app.get("/api/site/{key}/actions")
def api_actions(key: str):
    """What to look at first (src/action_sheet.py): the three biggest problems and police crash records."""
    site_of(key)
    return read_json(os.path.join(ROOT, "results", "actions.json"), {}).get(key)


@app.get("/api/site/{key}/action_sheet")
def api_action_sheet(key: str):
    """The same as a printable one-page sheet."""
    site_of(key)
    p = os.path.join(ROOT, "results", "action_%s.html" % key)
    if not os.path.exists(p):
        fail(404, "no action sheet yet: run src/action_sheet.py")
    page = open(p, encoding="utf-8").read().replace("src='crashes/", "src='/api/crashmap/")
    return Response(page, media_type="text/html")


@app.get("/api/crashmap/{name}")
def api_crashmap(name: str):
    """A crash records map drawn by src/crash_overlay.py."""
    if not re.match(r"^[A-Za-z0-9_]+\.png$", name):
        fail(400, "bad name")
    p = os.path.join(ROOT, "results", "crashes", name)
    if not os.path.exists(p):
        fail(404, "no such map")
    return FileResponse(p, headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/bg/{key}")
def api_bg(key: str):
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", key):
        fail(400, "bad picture name")
    info = read_json(os.path.join(WEB, "bg", key + ".json"))
    if info is None or (PUBLIC_MODE and not info.get("public")) or (TEAM_MODE and key not in shown_pictures()):
        fail(404, "no picture %s" % key)
    return info


def shown_pictures():
    keys = set()
    for s in load_sites():
        keys.add(s.get("bg"))
        keys.update(r.get("bg") for r in s["recordings"])
    return keys - {None}


@app.get("/bg/{name}")
def bg_file(name: str):
    if not re.fullmatch(r"[A-Za-z0-9_\-]+\.(?:jpg|png)", name):
        fail(400, "bad file name")
    p = os.path.join(WEB, "bg", name)
    if not os.path.exists(p):
        fail(404, "no such picture")
    if PUBLIC_MODE:
        info = read_json(os.path.join(WEB, "bg", re.sub(r"(_thumb)?\.(jpg|png)$", "", name) + ".json"), {})
        if not info.get("public"):
            fail(404, "not public")
    elif TEAM_MODE and re.sub(r"(_thumb)?\.(jpg|png)$", "", name) not in shown_pictures():
        fail(404, "not shown")
    return FileResponse(p, headers={"Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------- clips (recordings) and playback

SCEN = os.path.join(ROOT, "results", "scenario")
SCEN_RX = re.compile(r"^[A-Za-z0-9_.\-]{1,160}$")


def scenario_of(tag):
    if not SCEN_RX.match(tag):
        fail(400, "bad scenario name")
    d = read_json(os.path.join(SCEN, tag + ".json"))
    if not d:
        fail(404, "no scenario %s" % tag)
    return d


def scenario_world(file):
    """(scenario, side) when file is one of a scenario's two simulated worlds, else None."""
    for side in ("base", "change"):
        if file.endswith("_" + side):
            tag = file[: -len(side) - 1]
            if SCEN_RX.match(tag) and os.path.exists(os.path.join(SCEN, tag + ".json")):
                return read_json(os.path.join(SCEN, tag + ".json")), side
    return None


_world_events = {}


def world_events(file, sc, side, offset):
    """The near misses of one simulated world, in the same form as a recording's."""
    p = os.path.join(SCEN, "margins", file + ".csv")
    key = (file, os.path.getmtime(p) if os.path.exists(p) else 0)
    if key not in _world_events:
        import analyze_margins as am
        rows = am.load(None, [file], folder=os.path.join(SCEN, "margins"))
        ev = build.recording_events(file, rows, offset)
        status = {(min(i["a"], i["b"]), max(i["a"], i["b"])): i.get("status") for i in sc["worlds"][side]["items"]}
        for e in ev:
            e["status"] = status.get((min(e["a"], e["b"]), max(e["a"], e["b"])), "kept")
        _world_events[key] = ev
    return _world_events[key]


@app.get("/api/clip/{file}")
def api_clip(file: str):
    w = scenario_world(file)
    if w:
        sc, side = w
        s, r = recording_of(sc["file"])
        t0, t1, fps = engine.clip_span(file)
        return {"site": {k: s[k] for k in ("ds", "site", "key", "name", "city", "country", "sensor", "licence", "public")},
                "recording": r, "t0": t0, "t1": t1, "fps": fps, "world": side, "scenario": sc["tag"],
                "bg": read_json(os.path.join(WEB, "bg", "%s.json" % r["bg"])) if r.get("bg") else None,
                "events": sorted(world_events(file, sc, side, r.get("offset", [0.0, 0.0])), key=lambda e: e["t"])}
    s, r = recording_of(file)
    t0, t1, fps = engine.clip_span(file)
    events = [e for e in read_json(os.path.join(WEB, "events", s["key"] + ".json"), []) if e["file"] == file]
    return {"site": {k: s[k] for k in ("ds", "site", "key", "name", "city", "country", "sensor", "licence", "public")},
            "recording": r, "t0": t0, "t1": t1, "fps": fps,
            "bg": read_json(os.path.join(WEB, "bg", "%s.json" % r["bg"])) if r.get("bg") else None,
            "events": sorted(events, key=lambda e: e["t"])}


@app.get("/api/clip/{file}/chunk")
def api_chunk(file: str, t0: float, t1: float, hz: float = 5.0):
    if not scenario_world(file):
        recording_of(file)
    if t1 <= t0 or t1 - t0 > 120:
        fail(400, "ask for at most two minutes at a time")
    return engine.chunk(file, t0, t1, hz)


@app.get("/api/pipeline")
def api_pipeline():
    """Every recording converted to tracks, and how far the audit has got with it."""
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "tracks", "*", "*.npz"))):
        f = os.path.basename(p)[:-4]
        ds_folder = os.path.basename(os.path.dirname(p))
        if ds_folder == "scenario":
            continue                                   # simulated worlds, shown in the scenario lab
        if PUBLIC_MODE and ds_folder in ("ind", "own"):
            continue                                   # not to be passed on, not even by name
        if TEAM_MODE and ds_folder == "ind":
            continue
        marg = os.path.join(ROOT, "results", "margins", f + ".csv")
        scene = os.path.join(ROOT, "results", "scene", f + ".csv")
        conf = os.path.join(ROOT, "results", "conflicts", f + ".csv")
        state = ("audited" if os.path.exists(scene) and os.path.exists(marg) and os.path.getmtime(scene) >= os.path.getmtime(marg)
                 else "replaying" if os.path.exists(marg) else "scanning" if os.path.exists(conf) else "waiting")
        out.append({"file": f, "folder": ds_folder, "state": state, "size_mb": round(os.path.getsize(p) / 1e6, 1)})
    return out


# ---------------------------------------------------------------- one near miss

@app.get("/api/event")
def api_event(file: str, a: int, b: int, t: float):
    s, r = recording_of(file)
    try:
        ev = engine.event(file, a, b, t)
    except KeyError as e:
        fail(404, str(e))
    ev["site"] = {k: s[k] for k in ("ds", "site", "key", "name", "city", "country", "sensor", "licence")}
    ev["recording"] = r
    m, p = verdict_model()
    eid = "%s|%d|%d|%.2f" % (file, a, b, t)
    if m and eid in p:
        ev["model"] = {"p_tracking_error": p[eid], "verdicts": m["examples"]["real"] + m["examples"]["artefact"],
                       "accuracy": m["cv"]["accuracy"], "always_commoner": m["cv"]["always_commoner"]}
    ev["bg"] = read_json(os.path.join(WEB, "bg", "%s.json" % r["bg"])) if r.get("bg") else None
    return JSONResponse(ev)


@app.post("/api/whatif")
def api_whatif(body: dict = Body(...)):
    try:
        recording_of(body["file"])
        return engine.try_change(body["file"], int(body["a"]), int(body["b"]), float(body["t"]), body.get("who", "A"),
                                 body["change"], float(body["amount"]), body["direction"])
    except KeyError as e:
        fail(404, str(e))
    except (TypeError, ValueError) as e:
        fail(400, str(e))


@app.post("/api/ask")
def api_ask(body: dict = Body(...)):
    text = str(body.get("text", "")).strip()
    if not text:
        fail(400, "type a what-if")
    if len(text) > 400:
        fail(400, "keep the question under 400 characters")
    try:
        recording_of(body["file"])
        return engine.ask(body["file"], int(body["a"]), int(body["b"]), float(body["t"]), text, body.get("who", "A"))
    except KeyError as e:
        fail(404, str(e))


# ---------------------------------------------------------------- review

def reviews():
    return read_json(REVIEWS, {})


@app.get("/api/reviews")
def api_reviews():
    return reviews()


@app.post("/api/reviews")
def api_review(request: Request, body: dict = Body(...)):
    eid = str(body.get("id", ""))
    if eid.count("|") != 3:
        fail(400, "bad near-miss id")
    verdict = body.get("verdict")
    if verdict not in (None, "real", "artefact", "unsure"):
        fail(400, "verdict must be real, artefact or unsure")
    with _rlock:
        d = reviews()
        if verdict is None and not body.get("note"):
            d.pop(eid, None)
        else:
            by = str(body.get("by", "")).strip() or request.cookies.get("lra_name", "")
            d[eid] = {"verdict": verdict, "note": str(body.get("note", ""))[:1000],
                      "by": by[:60], "at": time.strftime("%Y-%m-%d %H:%M")}
        os.makedirs(WEB, exist_ok=True)
        tmp = REVIEWS + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), indent=1)
        os.replace(tmp, REVIEWS)
    with _clock:
        _claims.pop(eid, None)                       # judged: off everyone's list
    keep_soon()
    relearn_soon()
    return d.get(eid)


# ---------------------------------------------------------------- the shared review queue
# Several reviewers at once: each asks for the next case of the sheet that has no verdict and that nobody
# else has open. Opening a case holds it for its reviewer for CLAIM_S seconds (the page renews the hold
# while it stays open), so two people never judge the same case by accident; a verdict ends the hold
# and takes the case off everyone's list.
CLAIM_S = 600
_claims = {}                                     # near-miss id -> (reviewer, held until)
_clock = threading.Lock()


def who_am_i(request, given=""):
    return (str(given or "").strip() or request.cookies.get("lra_name", "") or "someone")[:60]


def _live_claims():
    now = time.time()
    for k in [k for k, (_, until) in _claims.items() if until < now]:
        _claims.pop(k, None)
    return _claims


_scores = {"mtime": None, "p": {}}


def verdict_model():
    """The verdict model's summary and its chance of a tracking error for every near miss (src/learn_verdicts.py),
    or (None, {}) while it has too few verdicts to be any use."""
    m = read_json(os.path.join(WEB, "verdict_model.json"), {}) or {}
    p = os.path.join(WEB, "verdict_scores.csv")
    if not m.get("usable") or not os.path.exists(p):
        return None, {}
    if _scores["mtime"] != os.path.getmtime(p):
        with open(p, newline="", encoding="utf-8") as fh:
            _scores.update(p={r["id"]: float(r["p_tracking_error"]) for r in csv.DictReader(fh)}, mtime=os.path.getmtime(p))
    return m, _scores["p"]


def review_order(ids):
    """The cases to hand out: the ones the verdict model is least sure about first, once it is any use
    (each verdict teaches it most there); otherwise the sheet's own order."""
    m, p = verdict_model()
    if m:
        return sorted(ids, key=lambda i: abs(p.get(i, 0.5) - 0.5))
    return list(ids)


_relearn = {"timer": None}


def relearn_soon(delay=120):
    """Teach the verdict model again a couple of minutes after the verdicts last changed (one run for a burst)."""
    if _relearn["timer"]:
        _relearn["timer"].cancel()

    def run():
        import subprocess
        subprocess.run([sys.executable, "-E", "-P", "-X", "utf8", os.path.join(ROOT, "src", "learn_verdicts.py")],
                       capture_output=True, timeout=900)
    _relearn["timer"] = threading.Timer(delay, run)
    _relearn["timer"].daemon = True
    _relearn["timer"].start()


@app.get("/api/me")
def api_me(request: Request):
    return {"name": request.cookies.get("lra_name", ""), "team": TEAM_MODE}


@app.post("/api/review/next")
def api_review_next(request: Request, body: dict = Body(...)):
    me = who_am_i(request, body.get("by", ""))
    after = str(body.get("after", ""))
    cases, _ = sheet_cases()
    done = reviews()
    with _clock:
        claims = _live_claims()
        if after in claims and claims[after][0] == me:
            claims.pop(after, None)                  # leaving it: free for the others again
        todo = [c["id"] for c in cases if c["id"] and not (done.get(c["id"]) or {}).get("verdict")]
        free = [i for i in todo if i != after and (i not in claims or claims[i][0] == me)]
        nxt = (review_order(free) or [None])[0]
        if nxt:
            claims[nxt] = (me, time.time() + CLAIM_S)
    return {"id": nxt, "left": len(todo), "open_by_others": sum(1 for i in todo if i in claims and claims[i][0] != me)}


@app.post("/api/review/claim")
def api_review_claim(request: Request, body: dict = Body(...)):
    me = who_am_i(request, body.get("by", ""))
    eid = str(body.get("id", ""))
    if eid.count("|") != 3:
        fail(400, "bad near-miss id")
    with _clock:
        claims = _live_claims()
        other = claims.get(eid)
        if other and other[0] != me:
            return {"held_by": other[0], "mine": False}
        if body.get("release"):
            claims.pop(eid, None)
            return {"held_by": None, "mine": False}
        claims[eid] = (me, time.time() + CLAIM_S)
    return {"held_by": me, "mine": True}


@app.get("/api/review/model")
def api_review_model():
    """What the verdict model has learnt so far (src/learn_verdicts.py)."""
    return read_json(os.path.join(WEB, "verdict_model.json"), {}) or {}


@app.get("/api/review/claims")
def api_review_claims():
    with _clock:
        return {k: v[0] for k, v in _live_claims().items()}


def keep_soon():
    """In the shared copy, save the team's work to its store within a minute (deploy/persist.py)."""
    try:
        import persist
        persist.poke()
    except ImportError:
        pass


def walkers_only(road_users):
    """True for a pair of two pedestrians, which the audit leaves out (analyze_margins.on_foot). The
    review sheet was drawn before that rule existed, so such a pair is skipped here too."""
    return len(re.findall(r"pedestrian #\d+", road_users or "")) == 2


def sheet_cases():
    """The hand-review sheet (results/review_sheet.csv), each case matched to its near miss."""
    if not os.path.exists(SHEET):
        return [], []
    with open(SHEET, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        rows, head = list(rd), rd.fieldnames
    out = []
    for row in rows:
        if walkers_only(row.get("road_users")):
            continue
        ids = [int(v) for v in re.findall(r"#(\d+)", row.get("road_users", ""))]
        eid = None
        if len(ids) == 2:
            try:
                r = engine.find_row(row["file"], ids[0], ids[1], float(row["time_s"]))
                eid = "%s|%d|%d|%.2f" % (row["file"], int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
            except KeyError:
                eid = None
        out.append({"case": row.get("case"), "id": eid, "file": row["file"], "t": float(row["time_s"]),
                    "ds": row.get("dataset"), "site": row.get("site"), "road_users": row.get("road_users"),
                    "change": row.get("change_that_collides"), "gap": row.get("closest_gap_m"),
                    "flagged_by": row.get("flagged_by"), "verdict": row.get("verdict (real / artefact / unsure)", ""),
                    "notes": row.get("notes", ""), "prereview": row.get("claude_prereview (from the drawing)", "")})
    return out, head


@app.get("/api/handreview")
def api_handreview():
    return sheet_cases()[0]


@app.post("/api/handreview/write")
def api_handreview_write():
    """Copy the app's verdicts into results/review_sheet.csv (verdict and notes columns)."""
    cases, head = sheet_cases()
    if not cases:
        fail(404, "no results/review_sheet.csv")
    d = reviews()
    with open(SHEET, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    vcol = next((h for h in head if h.startswith("verdict")), None)
    by_case = {c["case"]: c for c in cases}
    n = 0
    for row in rows:
        c = by_case.get(row.get("case"))
        if c is None:
            continue
        v = d.get(c["id"]) if c["id"] else None
        if v and v.get("verdict"):
            row[vcol] = v["verdict"]
            note = v.get("note", "")
            row["notes"] = ("%s (%s)" % (note, v.get("by")) if v.get("by") and note else note or ("by %s" % v.get("by") if v.get("by") else ""))
            n += 1
    tmp = SHEET + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=head)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, SHEET)
    return {"written": n, "of": len(rows), "path": os.path.relpath(SHEET, ROOT)}


@app.get("/api/reviews.csv")
def api_reviews_csv():
    d = reviews()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["recording", "road_user_a", "road_user_b", "time_s", "verdict", "note", "reviewer", "when"])
    for eid, v in sorted(d.items()):
        f, a, b, t = eid.split("|")
        w.writerow([f, a, b, t, v.get("verdict") or "", v.get("note", ""), v.get("by", ""), v.get("at", "")])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=near_miss_reviews.csv"})


# ---------------------------------------------------------------- adding footage: uploads, cameras, jobs
# Local use only: a hosted copy (--public) does not take uploads or run audits.

def local_only():
    if PUBLIC_MODE:
        fail(403, "adding footage is available on the local version of the app")


def safe_file(name):
    base = re.sub(r"[^A-Za-z0-9._\-]+", "_", os.path.basename(str(name)))[-120:].lstrip(".")
    return base or "upload.bin"


@app.post("/api/uploads")
def api_upload_start(body: dict = Body(...)):
    """Start an upload: {filename, size}. The file then arrives in pieces (PUT), so a video of any
    length can be sent from the browser without holding it in memory."""
    local_only()
    size = int(body.get("size", 0))
    if size <= 0:
        fail(400, "empty file")
    uid = time.strftime("%Y%m%d-%H%M%S-") + os.urandom(3).hex()
    folder = os.path.join(UPLOADS, uid)
    os.makedirs(folder, exist_ok=True)
    name = safe_file(body.get("filename", "upload.bin"))
    meta = {"id": uid, "file": name, "size": size, "received": 0, "created": time.time()}
    json.dump(meta, open(os.path.join(folder, "upload.json"), "w", encoding="utf-8"))
    open(os.path.join(folder, name), "wb").close()
    return meta


def upload_meta(uid):
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", uid or ""):
        fail(400, "bad upload id")
    p = os.path.join(UPLOADS, uid, "upload.json")
    if not os.path.exists(p):
        fail(404, "no such upload")
    m = json.load(open(p, encoding="utf-8"))
    m["path"] = os.path.join(UPLOADS, uid, m["file"])
    return m


@app.put("/api/uploads/{uid}")
async def api_upload_piece(uid: str, offset: int, request: Request):
    local_only()
    m = upload_meta(uid)
    if offset != os.path.getsize(m["path"]):
        return {"received": os.path.getsize(m["path"]), "resend_from": os.path.getsize(m["path"])}
    with open(m["path"], "ab") as fh:
        async for chunk in request.stream():
            fh.write(chunk)
    got = os.path.getsize(m["path"])
    m.update(received=got)
    json.dump({k: v for k, v in m.items() if k != "path"}, open(os.path.join(UPLOADS, uid, "upload.json"), "w", encoding="utf-8"))
    return {"received": got, "done": got >= m["size"]}


@app.get("/api/uploads/{uid}")
def api_upload_status(uid: str):
    m = upload_meta(uid)
    info = {k: v for k, v in m.items() if k != "path"}
    if m["received"] >= m["size"] and m["file"].lower().endswith((".mp4", ".avi", ".mov", ".mkv", ".mts", ".m4v", ".webm", ".dav")):
        import cv2
        cap = cv2.VideoCapture(m["path"])
        info.update(fps=cap.get(cv2.CAP_PROP_FPS) or None, frames=int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0),
                    width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0), height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0))
        cap.release()
        if info.get("fps") and info.get("frames"):
            info["minutes"] = round(info["frames"] / info["fps"] / 60.0, 1)
    return info


@app.get("/api/frame")
def api_frame(upload: str = "", url: str = "", t: float = 0.0):
    """One frame as JPEG, for marking ground points: from an uploaded video, or from a camera stream."""
    local_only()
    import cv2
    src = upload_meta(upload)["path"] if upload else url
    if not src:
        fail(400, "give an upload or a stream address")
    cap = cv2.VideoCapture(int(src) if str(src).isdigit() else src)
    if upload and t > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
    ok, frame = cap.read()
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    if not ok:
        fail(422, "could not read a frame from that source")
    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return Response(jpg.tobytes(), media_type="image/jpeg", headers={"X-Fps": str(fps or 0), "Cache-Control": "no-store"})


@app.get("/api/cameras")
def api_cameras():
    out = []
    if os.path.isdir(CAMERAS):
        for p in sorted(glob.glob(os.path.join(CAMERAS, "*.json"))):
            c = read_json(p, {})
            out.append({"name": os.path.basename(p)[:-5], "points": len(c.get("image", [])), "fps": c.get("fps"),
                        "error_m": c.get("error_m"), "place": c.get("place"), "created": c.get("created")})
    return out


@app.post("/api/cameras")
def api_camera_save(body: dict = Body(...)):
    """Save a camera: ground points clicked on a frame and their positions in metres. Returns the
    position error the homography makes at points it was not fitted on."""
    local_only()
    name = str(body.get("name", ""))
    if not NAME_RX.match(name):
        fail(400, "name the camera with letters, digits, - or _ (up to 64)")
    img, wld = body.get("image") or [], body.get("world") or []
    if len(img) < 4 or len(img) != len(wld):
        fail(400, "mark at least four ground points, each with its position in metres")
    cam = {"fps": float(body.get("fps") or 25.0), "image": [[float(u), float(v)] for u, v in img],
           "world": [[float(x), float(y)] for x, y in wld], "created": time.strftime("%Y-%m-%d %H:%M"),
           "place": {k: str(v)[:80] for k, v in (body.get("place") or {}).items()}}
    if body.get("check_image") and body.get("check_world"):
        cam["check_image"], cam["check_world"] = body["check_image"], body["check_world"]
    import numpy as np
    import perception
    try:
        H, err, how = perception.position_error(cam)
    except Exception as e:                                # noqa: BLE001  degenerate points
        fail(400, "those points do not fix a ground plane (%s); spread them over the road" % e)
    cam["error_m"] = None if not len(err) else {"median": round(float(np.median(err)), 3), "worst": round(float(np.max(err)), 3), "how": how}
    os.makedirs(CAMERAS, exist_ok=True)
    # keep the frame the points were marked on: the app draws road users on it later
    if body.get("upload") or body.get("url"):
        import cv2
        src = upload_meta(body["upload"])["path"] if body.get("upload") else body["url"]
        cap = cv2.VideoCapture(int(src) if str(src).isdigit() else src)
        if body.get("upload") and float(body.get("t", 0)) > 0:
            cap.set(cv2.CAP_PROP_POS_MSEC, float(body["t"]) * 1000.0)
        ok, frame = cap.read()
        cap.release()
        if ok:
            cv2.imwrite(os.path.join(CAMERAS, name + ".jpg"), frame)
            cam["frame_image"] = name + ".jpg"
    json.dump(cam, open(os.path.join(CAMERAS, name + ".json"), "w", encoding="utf-8"), indent=1)
    return {"name": name, "error_m": cam["error_m"], "how": how}


@app.get("/api/jobs")
def api_jobs():
    return jobs.all_jobs()


@app.get("/api/jobs/{jid}")
def api_job(jid: str):
    j = jobs.load(jid)
    if not j:
        fail(404, "no such job")
    return jobs.status(j)


@app.post("/api/jobs")
def api_job_start(body: dict = Body(...)):
    """Start an audit: {kind: video | live | tracks, ...}. Runs in its own process, one at a time."""
    local_only()
    kind = body.get("kind")
    name, site = str(body.get("name", "")), str(body.get("site", ""))
    if not NAME_RX.match(name) or not NAME_RX.match(site):
        fail(400, "the site and recording names may use letters, digits, - and _ only")
    if glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz")) and not body.get("replace"):
        fail(409, "a recording called %s already exists; choose another name" % name)
    p = {"name": name, "site": site, "max_pairs": int(body.get("max_pairs", 4000))}
    place = {k: str(body.get(k, ""))[:80] for k in ("city", "country", "sensor", "place_name")}
    if kind == "video":
        p.update(file=upload_meta(body.get("upload"))["path"], stride=max(1, int(body.get("stride", 1))),
                 keep_video=bool(body.get("keep_video", False)), upload=str(body.get("upload")))
    elif kind == "live":
        url = str(body.get("url", "")).strip()
        if not url:
            fail(400, "give the camera's stream address")
        p.update(url=url, minutes=max(1.0, float(body.get("minutes", 10))))
    elif kind == "tracks":
        p.update(file=upload_meta(body.get("upload"))["path"], fps=float(body.get("fps") or 0) or None, **place)
    else:
        fail(400, "kind must be video, live or tracks")
    if kind in ("video", "live"):
        cam = str(body.get("camera", ""))
        cp = os.path.join(CAMERAS, cam + ".json")
        if not NAME_RX.match(cam) or not os.path.exists(cp):
            fail(400, "mark the camera's ground points first")
        if any(place.values()):                      # the place goes into the camera file, then the tracks
            c = read_json(cp, {})
            c["place"] = dict(c.get("place") or {}, **{k: v for k, v in place.items() if v})
            json.dump(c, open(cp, "w", encoding="utf-8"), indent=1)
        p["camera"] = cp
        p["detector"] = body.get("detector") if body.get("detector") in ("uvh", "yw", "pk", "gpu") else "coco"
    return jobs.create(kind, p)


@app.post("/api/jobs/{jid}/cancel")
def api_job_cancel(jid: str):
    local_only()
    j = jobs.cancel(jid)
    if not j:
        fail(404, "no such job")
    return j


# ---------------------------------------------------------------- scenarios: a what-if for a whole scene

SCEN_CLASSES = ("car", "motorcycle", "bus", "truck", "bicycle", "three_wheeler", "pedestrian", "all")


@app.get("/api/scenarios")
def api_scenarios():
    """Every finished scenario, newest first, with its headline numbers."""
    out = []
    for p in glob.glob(os.path.join(SCEN, "*.json")):
        d = read_json(p)
        if not d or "worlds" not in d:
            continue
        try:
            s, r = recording_of(d["file"])
        except HTTPException:
            continue                                   # its recording is not shown (public mode)
        b, c = d["worlds"]["base"], d["worlds"]["change"]
        out.append({"tag": d["tag"], "label": d["label"], "file": d["file"], "site": s["key"], "site_name": s["name"],
                    "city": s["city"], "recording": r["name"], "t0": d["t0"], "t1": d["t1"],
                    "base": b["near_misses"], "change": c["near_misses"], "new": d["compare"]["new"], "gone": d["compare"]["gone"],
                    "p": d["compare"]["sign_test_p"], "made": os.path.getmtime(p)})
    return sorted(out, key=lambda x: -x["made"])


@app.get("/api/scenario/{tag}")
def api_scenario(tag: str):
    d = scenario_of(tag)
    s, r = recording_of(d["file"])
    d = dict(d, site={k: s[k] for k in ("key", "name", "city", "country", "sensor")}, recording_name=r["name"])
    return d


@app.post("/api/scenarios")
def api_scenario_start(body: dict = Body(...)):
    """Start a what-if for a whole scene: {file, t0, minutes, who, kmh | cap_kmh | factor}."""
    local_only()
    file = str(body.get("file", ""))
    s, r = recording_of(file)
    who = str(body.get("who", ""))
    if who not in SCEN_CLASSES:
        fail(400, "who must be one of " + ", ".join(SCEN_CLASSES))
    t0, minutes = float(body.get("t0", 0)), float(body.get("minutes", 5))
    if not (1 <= minutes <= 15):
        fail(400, "a window of 1 to 15 minutes")
    c0, c1, _ = engine.clip_span(file)
    if t0 < c0 - 1e-6 or t0 > c1 - 30:
        fail(400, "the window must start inside the recording (%.0f to %.0f s)" % (c0, c1 - 30))
    change = {}
    if body.get("kmh") is not None:
        k = float(body["kmh"])
        if not (-30 <= k <= -1):
            fail(400, "slower by 1 to 30 km/h (a faster road user cannot overtake on the path it really took)")
        change["kmh"] = k
    elif body.get("cap_kmh") is not None:
        k = float(body["cap_kmh"])
        if not (5 <= k <= 100):
            fail(400, "a speed limit of 5 to 100 km/h")
        change["cap_kmh"] = k
    elif body.get("factor") is not None:
        k = float(body["factor"])
        if not (0.3 <= k <= 0.95):
            fail(400, "30% to 95% of their own speed")
        change["factor"] = k
    else:
        fail(400, "give a change: kmh, cap_kmh or factor")
    import scenario as scen
    tag = scen.tag_for(file, t0, minutes, who, change)
    if os.path.exists(os.path.join(SCEN, tag + ".json")) and not body.get("redo"):
        return {"done": True, "tag": tag}
    for j in jobs.all_jobs():                          # the same what-if already on its way
        if j["kind"] == "scenario" and j["params"].get("tag") == tag and j["state"] in ("queued", "running"):
            return dict(j, tag=tag)
    return dict(jobs.create("scenario", dict(file=file, t0=t0, minutes=minutes, who=who, tag=tag, **change)), tag=tag)


# ---------------------------------------------------------------- finding and exporting near misses

def all_events():
    out = []
    for s in load_sites():
        for e in read_json(os.path.join(WEB, "events", s["key"] + ".json"), []):
            e = dict(e)
            e.update(site_key=s["key"], site_name=s["name"], city=s["city"], country=s["country"], ds=s["ds"])
            out.append(e)
    return out


def search(sites="", cls="", sev=0, seen="", q="", vru=False):
    want = set(filter(None, sites.split(",")))
    classes = set(filter(None, cls.split(",")))
    q = q.strip().lower()
    out = []
    for e in all_events():
        if want and e["site_key"] not in want:
            continue
        if classes and not ({e["ac"], e["bc"]} & classes):
            continue
        if sev and e["sev"] < int(sev):
            continue
        if seen and e["seen"] != seen:
            continue
        if vru and not ({e["ac"], e["bc"]} & {"pedestrian", "bicycle"}):
            continue
        if q and q not in ("%s %s %s %d %d %s %s" % (e["file"], e["ac"], e["bc"], e["a"], e["b"], e["type"], e["site_name"])).lower():
            continue
        out.append(e)
    out.sort(key=lambda e: (e["timing"], e["speed"] if e["speed"] is not None else 99))
    return out


@app.get("/api/search")
def api_search(sites: str = "", cls: str = "", sev: int = 0, seen: str = "", q: str = "", vru: bool = False, limit: int = 300):
    found = search(sites, cls, sev, seen, q, vru)
    return {"total": len(found), "events": found[:max(1, min(limit, 2000))]}


EXPORT_COLS = ["site_name", "city", "country", "file", "t", "a", "ac", "b", "bc", "type", "timing", "by", "shift", "shift_who",
               "brake", "brake_who", "speed", "speed_who", "ttc", "pet", "gap", "seen", "x", "y", "va", "vb"]
EXPORT_HEAD = ["site", "city", "country", "recording", "time_s", "road_user_a", "class_a", "road_user_b", "class_b", "type",
               "smallest_change_s", "change_kind", "timing_change_s", "timing_who", "braking_change_s", "braking_who",
               "speed_change_kmh", "speed_who", "min_ttc_s", "pet_s", "closest_gap_m", "flagged_by", "x_m", "y_m",
               "speed_a_kmh", "speed_b_kmh"]


def csv_of(events, filename):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_HEAD)
    for e in events:
        w.writerow(["" if e.get(k) is None else e.get(k) for k in EXPORT_COLS])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=%s" % filename})


@app.get("/api/search.csv")
def api_search_csv(sites: str = "", cls: str = "", sev: int = 0, seen: str = "", q: str = "", vru: bool = False):
    return csv_of(search(sites, cls, sev, seen, q, vru), "near_misses_search.csv")


@app.get("/api/site/{key}/near_misses.csv")
def api_site_csv(key: str):
    s = site_of(key)
    ev = read_json(os.path.join(WEB, "events", key + ".json"), [])
    for e in ev:
        e.update(site_name=s["name"], city=s["city"], country=s["country"])
    return csv_of(ev, "near_misses_%s.csv" % key)


@app.get("/api/evidence/{file}")
def api_evidence(file: str):
    """Every encounter's evidence record of one recording (JSON lines): each change tried, its size,
    the moment of contact, the assumption. For researchers who want to check a result themselves."""
    recording_of(file)
    p = os.path.join(ROOT, "results", "margins", file + ".jsonl")
    if not os.path.exists(p):
        fail(404, "no evidence file")
    return FileResponse(p, media_type="application/x-ndjson", filename=file + "_evidence.jsonl")


# ---------------------------------------------------------------- the password page (team copy)

def _key():
    return hmac.new(APP_PASSWORD.encode(), b"latent-risk-auditor team session", hashlib.sha256).hexdigest()


def _signed_in(request):
    return hmac.compare_digest(request.cookies.get("lra_team", ""), _key())


OPEN_PATHS = ("/login", "/logout", "/static/css/", "/static/img/")


@app.middleware("http")
async def team_login(request: Request, call_next):
    """With APP_PASSWORD set, nothing but the password page answers until the password is given."""
    if not APP_PASSWORD or request.url.path.startswith(OPEN_PATHS) or _signed_in(request):
        return await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path.startswith("/bg/"):
        return JSONResponse({"detail": "sign in first"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


@app.middleware("http")
async def fresh_pages(request: Request, call_next):
    """The page's own scripts and styles are checked against the server on every load (a 304 when
    unchanged), so after an update nobody's browser keeps running an old script beside new ones."""
    response = await call_next(request)
    if request.url.path.startswith("/static/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-cache"
    return response


LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Latent Risk Auditor</title>
<style>
:root{--bg:#101417;--card:#182025;--ink:#e6ebe8;--muted:#93a0a8;--line:#2b353b;--accent:#f0b429;--bad:#ff8a7a}
@media (prefers-color-scheme: light){:root{--bg:#eef2f0;--card:#fff;--ink:#1b2328;--muted:#5d6a72;--line:#d5dcd8;--accent:#b7860b;--bad:#b3261e}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);
font:15px/1.5 "Segoe UI",system-ui,sans-serif;padding:16px}
form{width:100%;max-width:340px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:26px 24px}
h1{font-size:19px;margin:0 0 4px}p{margin:0 0 18px;color:var(--muted);font-size:13.5px}
label{display:block;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin-bottom:6px}
input{width:100%;padding:10px 12px;border-radius:6px;border:1px solid var(--line);background:var(--bg);color:var(--ink);font:inherit}
input:focus{outline:2px solid var(--accent);outline-offset:1px}
button{margin-top:14px;width:100%;padding:10px;border:0;border-radius:6px;background:var(--accent);color:#111;font:600 15px/1 inherit;cursor:pointer}
.err{color:var(--bad);font-size:13.5px;margin:10px 0 0}
</style></head><body>
<form method="post" action="/login">
<h1>Latent Risk Auditor</h1><p>The team's shared copy. Every audit, verdict and what-if here is seen by the whole team.</p>
<label for="nm">Your name</label><input id="nm" name="name" type="text" autocomplete="name" maxlength="40" required autofocus>
<div style="height:12px"></div>
<label for="pw">Password</label><input id="pw" name="password" type="password" autocomplete="current-password" required>
<button type="submit">Open</button>{ERROR}
</form></body></html>"""


@app.get("/login")
def login_page():
    return HTMLResponse(LOGIN_PAGE.replace("{ERROR}", ""))


@app.post("/login")
async def login(request: Request):
    form = (await request.body()).decode("utf-8", "replace")
    from urllib.parse import parse_qs
    q = parse_qs(form)
    given = (q.get("password") or [""])[0]
    name = re.sub(r"[^\w .'-]+", "", (q.get("name") or [""])[0]).strip()[:40]
    if not APP_PASSWORD or not hmac.compare_digest(given.encode(), APP_PASSWORD.encode()):
        return HTMLResponse(LOGIN_PAGE.replace("{ERROR}", '<p class="err">That is not the password.</p>'), status_code=401)
    r = RedirectResponse("/", status_code=303)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    for k, v in (("lra_team", _key()), ("lra_name", name)):
        r.set_cookie(k, v, max_age=30 * 24 * 3600, httponly=True, secure=secure, samesite="none" if secure else "lax")
    return r


@app.get("/logout")
def logout():
    r = RedirectResponse("/login", status_code=303)
    r.delete_cookie("lra_team")
    return r


# ---------------------------------------------------------------- the pages

@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"), headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def main():
    global PUBLIC_MODE, TEAM_MODE
    ap = argparse.ArgumentParser(description="Latent Risk Auditor web app")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8050)))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--public", action="store_true", help="leave out data whose licence forbids passing it on (inD)")
    ap.add_argument("--team", action="store_true", help="the team's shared copy: inD left out, everything else on")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-build", action="store_true", help="skip refreshing the result files on start")
    a = ap.parse_args()
    PUBLIC_MODE = a.public
    TEAM_MODE = a.team or os.environ.get("TEAM_MODE") == "1"
    if not a.no_build:
        rebuild()
        if _state["error"]:
            print("building the result files failed: %s" % _state["error"], file=sys.stderr)
    load_sites(force=True)
    if TEAM_MODE:
        import persist                       # the shared copy keeps the team's work across restarts
        persist.start()
        import atexit                        # a clean stop (uvicorn handles SIGTERM) saves the last changes
        atexit.register(persist.final)
    if not PUBLIC_MODE:
        jobs.kick()                  # a job left running by a closed server is marked interrupted; the queue moves on
    url = "http://%s:%d/" % ("127.0.0.1" if a.host in ("0.0.0.0", "127.0.0.1") else a.host, a.port)
    print("Latent Risk Auditor: %s  (Ctrl+C to stop)" % url, flush=True)
    if not a.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    import uvicorn
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
