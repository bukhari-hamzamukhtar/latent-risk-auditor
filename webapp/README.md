# The Latent Risk Auditor web app

The audit's results as an application a traffic inspector can work in. It runs on this computer.

    run_webapp.bat                                   # double-click; opens http://127.0.0.1:8050
    python -E -P -X utf8 webapp/server.py            # the same from a terminal
    python -E -P -X utf8 webapp/server.py --public   # leaves out inD, for a copy others can reach

It needs `pip install fastapi uvicorn pillow` (already in `requirements.txt`). On start it reads the
latest results (`webapp/build.py`, a few seconds). After an audit finishes while it runs, press the
refresh button at the top. Set `GROQ_API_KEY` before starting and plain-English what-ifs are read by
a language model; without it a rule-based reader handles the common phrasings. Either way the
physics answers, through the same code the audit uses.

## Pages

| page | what an inspector does there |
|---|---|
| Overview | every site ranked by near misses per hour, with its picture and what drives its risk |
| Site | the risk map and every near miss on the real picture of the place (aerial photo, or the CCTV camera's own view), the closest calls, between whom, when, every recording |
| Control room | every camera of a city replayed at once as live feeds; an alert the moment a near miss happens |
| Clip | one recording as the camera saw it, near misses on the timeline, play at 1x to 16x |
| Near miss | what happened beside the smallest change that makes it a crash, the distance between the two over time, every change that collides, a what-if lab (who, timing, braking, speed or drift, how much) that replays any change, and a verdict |
| Review | the team's hand review: the 60-case sheet, progress, keyboard review (1 real, 2 tracking error, 3 unsure, N next), and writing the verdicts into `results/review_sheet.csv` |
| Clips | every recording received and how far the audit has got with it; follows a running audit live |
| Find | every near miss of every site in one table, filtered by place, road users, how close and what would have caused it; exported as CSV |
| Compare | up to four sites side by side |
| Incident report | one near miss as a printable page: three pictures, the numbers, and what would have made it a crash |
| What if | a whole stretch of a place run again by the world model with part of its traffic slowed down (slower by some km/h, a speed limit, or a share of their own speed), every other road user reacting; both worlds play side by side on one clock, and their near misses are compared pair by pair: which are new, which are gone, and how likely a difference that size is by chance |
| Add footage | a four-step wizard: video files of any length (uploaded in pieces), a live camera, or tracks in a CSV; mark ground points on a frame so pixels become metres; the audit then runs in the background |
| Audits running | every audit and what-if started from the app, live: the stage it is at, frames a second, cancel |
| Method | what the auditor does, in plain words |

Road users are drawn from their tracks, never from video, so no face or number plate appears
anywhere. Pictures: FLUID's georeferenced aerial photos, the DhaTraX cameras' own frames drawn
through their published calibration, inD's aerial photos, and for pNEUMA a map drawn from where
road users drove.

## Files

| file | what it does |
|---|---|
| `server.py` | the web server (FastAPI) and its API; documentation at `/api/docs` |
| `engine.py` | what the pages ask of the audit engine: a near miss's scene, any what-if, plain English, chunks of a recording |
| `jobs.py`, `run_job.py` | audits and what-ifs started from the app: a queue, one at a time (each uses every core), each in its own process so it survives closing the page |
| `build.py` | cuts the audit's results into the small files the pages read (`results/webapp/`) |
| `static/` | the pages: plain HTML, CSS and JavaScript modules, no build step |

## Hosting later

The pages are static files and can sit on any host; the what-if lab and the playback need the
Python server. Two rules for a hosted copy:

1. Run with `--public`. inD's licence allows research use but not passing the data on, so its
   tracks and photos stay on this computer. FLUID, pNEUMA, DhaTraX, Delhi NCR and Songdo are
   CC BY 4.0 and may be shown with their credit, which every page carries. Adding footage and
   running what-ifs are switched off in a public copy, because each runs for minutes on the server.
2. The server needs `results/` (margins, sweep and the `webapp` folder) and `data/tracks/` for the
   datasets it shows, about 600 MB without inD.
