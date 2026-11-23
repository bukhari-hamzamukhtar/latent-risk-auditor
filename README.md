# PID 52: Latent Risk Auditor

Neurosymbolic Counterfactual Kinematics for Automated Latent Risk Auditing.
GIKI Senior Design Project. Supervisor Dr. Khurram Jadoon, co-supervisor Engr. Ahsan Shah.
Team: Syed Hamza Mukhtar Bukhari, Muhammad Hashir Awaiz, Muhammad Moosa, Muhammad Saim.

The scope is `docs/PID_52_Neurosymbolic_Counterfactual_Kinematics_for_Automated_Latent_Risk_Auditing.pdf`
(version 3.0). What has been built and measured so far is in `PROGRESS_REPORT.md`; the paper
draft is in `paper/`.

## Run an audit (one command)

    python -E -P src/audit.py video junction.mp4 --camera cam.json --name PK_junction_1 --site PK1
    python -E -P src/audit.py live rtsp://camera/stream --camera cam.json --name gate --site GATE --minutes 10
    python -E -P src/audit.py tracks TI_20250529_video-3
    python -E -P src/audit.py dataset FLUID

On its own it finds every close encounter, tries every change (timing, braking, speed) in both
directions on both road users, searches each down to the smallest that still collides, then
replays every encounter again under a fixed sweep of up to 120 what-ifs (timing, speed, braking
and drifting sideways within each road user's turning limit) to find where and when
the place came closest to crashes. It ends with the audit report
(`results/report_<dataset>_<site>.html`: the ranked near misses, a map of the riskiest squares
of ground, the riskiest 2-second moments, and which changes and road users produce the risk)
and the replay (`results/replay_<dataset>_<site>.html`). It uses all cores (`FYP_WORKERS`) and
resumes after an interruption when run again. The individual steps below are what it runs.

`results/index.html` ranks every site against the others. `run_all.bat` runs everything for
every dataset, then the analyses, every page and the paper; after a power cut, run it
again and it carries on where it stopped (progress in `results/run_all.log`). The pages open
straight from disk, with no server. `docs/DEMO.md` is a five-minute walk through them.

## The web app

    run_webapp.bat                     # double-click: opens http://127.0.0.1:8050

The results as an application: every site ranked, a risk map on the real picture of each place,
a control room that replays recordings as camera feeds and raises an alert at each near miss, a
review page for every near miss with a what-if lab (try any change and watch it replayed), the
team's hand review with keyboard verdicts, Add footage (upload videos of any length, connect a live
camera, or bring tracks, and the audit runs in the background), and What if: a whole scene run
again with part of its traffic slowed down, every other road user reacting, and the near misses of
the two worlds compared pair by pair. It runs on this computer; `webapp/README.md` has the details
and what hosting it later needs.

## Layout

| folder | what is in it |
|---|---|
| `docs/` | scope document v3.0 (the v2.0 one is kept for reference), Presentation-I, filming guide, team notes, workflow diagram (`make_workflow.py` redraws it), and the SRS for Presentation II in `docs/srs/` (`make_srs_figures.py` draws its diagrams, `build_srs.py` fills the IEEE template, `update_with_word.ps1` adds the contents page and the PDF) |
| `paper/` | the paper draft (`main.tex`); `make_numbers.py` writes every number it quotes from the results, `make_figure.py` draws its map |
| `data/` | datasets as downloaded, plus `data/tracks/`, every dataset converted to one format |
| `src/` | the code (below) |
| `results/` | everything the code measures: conflicts, margins, comparisons, figures, risk reports |

## Datasets

| name | where | what | size |
|---|---|---|---|
| FLUID | Xuancheng, China | drone, 3 junctions, 14 recordings, 305 min, 20,860 road users (47% mopeds), 10 fps, 855 labelled conflicts with TTC and PET | 0.34 GB |
| DhaTraX | Dhaka, Bangladesh | fixed CCTV, 3 roads, about 11 hours each, 12 fps; rickshaws, CNGs, motorcycles, buses; positions only | 1.46 GB |
| pNEUMA | Athens, Greece | drone swarm over the city centre, half a million vehicles, many motorcycles, 25 Hz | 15.8 GB (98 GB unpacked; read straight from the zip) |
| inD | Aachen, Germany | drone, four junctions, 33 recordings, about 10 hours, cars, trucks, cyclists and pedestrians with measured sizes, 25 Hz | 0.5 GB zip |
| Delhi NCR MVT | Delhi and Noida, India | drone, 6 mid-block roads, 5.7 hours of lane-less mixed traffic: cars, two-wheelers, autos, buses, goods vehicles | 0.8 GB |
| Songdo Traffic | Songdo, South Korea | drone swarm; 7 sessions at two intersections, 1.0 hour of footage (the sessions have long breaks), cars, buses, trucks, motorcycles | 3 zips of the 85 |

FLUID, DhaTraX, pNEUMA, Delhi NCR and Songdo are CC BY 4.0 and need no request form or login
(`src/download_data.py` fetches them). In two Songdo sessions the source data's clock stops near
the end, so the last vehicles all carry one timestamp; `src/compare_songdo.py` finds them, and 66%
of the conflicts FLUID's authors labelled in Songdo sit on that frozen instant. `docs/DATASETS.md`
lists every dataset considered and where each stands. inD is free for
non-commercial research but comes through levelXdata's request form and may not be passed on,
so it is not downloaded by the script and the web app shows it only on this computer. Extract it
anywhere under `data/ind/`, then `python -E -P src/convert_ind.py` and
`python -E -P src/audit.py dataset ind --max-pairs 4000`. A Google Drive download of inD comes
in two zip parts; extract both. FLUID's authors also labelled 165 conflicts on
inD, and `src/compare_ind.py` checks the audit against them.

## The code, in pipeline order

| file | scope | what it does |
|---|---|---|
| `download_data.py` | | fetches the datasets, 4 connections per big file, resumes, checks every checksum |
| `tracks.py` | BO-1 | the one track format every dataset is converted into |
| `convert_fluid.py` | BO-1 | FLUID -> tracks, with checks (gaps, velocity against position) |
| `convert_ind.py` | BO-1 | inD -> tracks: measured sizes, 25 Hz halved to 12.5 Hz, stops on any missing column |
| `convert_dhatrax.py` | BO-1, BO-2 | DhaTraX -> tracks: Kalman smoothing, heading, nominal sizes, box-bottom to centre correction |
| `convert_pneuma.py` | BO-1, BO-2 | pNEUMA -> tracks, read from inside the zip, projected to metres, smoothed |
| `fix_classes.py` | | recomputes classes from the source labels (used once for DhaTraX) |
| `kinematics.py` | BO-2 | Kalman filter + Rauch-Tung-Striebel smoother, heading from motion |
| `ssm.py` | BO-6 | rectangle geometry, 2D TTC, gap, PET, FLUID's DGT, conflict type |
| `scan_conflicts.py` | BO-6 | every pair, every frame: minimum TTC and closest gap; the candidate list |
| `compare_fluid.py` | BO-6 | our baseline against FLUID's own 855 labelled conflicts |
| `compare_ind.py` | BO-6 | the audit on inD against the 165 conflicts FLUID's authors labelled there: TTC, type, recall, margin |
| `margin.py` | BO-4 | **the risk margin**: smallest timing, speed or braking change that causes contact |
| `run_margins.py` | BO-4 | the margin for every candidate pair, with a full evidence record per pair |
| `fill_pet.py` | BO-6 | PET for the near misses the scan never computed it for, so the comparison with PET is complete |
| `flag_reversals.py` | | marks pairs whose track runs backwards in the replay, for margin files from before run_margins.py did it (used once) |
| `analyze_margins.py` | BO-4, BO-6 | what the margin finds against TTC and PET, and the ranked report per junction |
| `scene_audit.py` | BO-3, BO-4, BO-5 | the what-if sweep: every encounter under up to 120 changes, including drifting sideways within the bicycle model's turning limit; where, when and between whom the crashes cluster, per site |
| `audit.py` | all | the whole audit in one command, from video, a live stream, tracks or a dataset |
| `plot_case.py` | BO-5 | draws one near miss: what happened, and the change that makes it a collision |
| `make_report.py` | BO-5 | the Latent Risk Report: one web page per site with the worst cases drawn |
| `make_figures.py` | | the two summary charts per dataset (near misses by road-user group, margin against PET) |
| `add_rec_gap.py` | | adds the closest recorded gap to margin files from before it was recorded (used once) |
| `fit_idm.py` | BO-3 | car-following physics (IDM) fitted per class and per city, and how well it transfers |
| `perception.py` | BO-1 | video file or live camera stream -> YOLO + ByteTrack -> homography to metres -> the common track format |
| `mark_points.py` | BO-1 | click ground points on a frame for the camera file; the position error comes from held-out points |
| `make_replay.py`, `replay_template.html` | BO-5 | animated replay page per site: the real scene beside the changed one |
| `whatif.py` | BO-5 | plain-English what-if: a language model (or an offline rule reader) turns the sentence into a change; the physics answers |
| `world.py` | BO-3, BO-5 | the world model: a whole scene run again with a change, every road user keeping its real path and reacting (car-following, giving way at crossings); with no change it is the recording to the centimetre |
| `scenario.py` | BO-5 | two worlds, one difference: the scene with and without the change, both audited, near misses compared pair by pair with a sign test |
| `convert_india.py`, `convert_songdo.py`, `convert_csv.py` | BO-1 | Delhi NCR and Songdo to tracks, and any CSV of tracks in metres (the app's "tracks you already have") |
| `compare_songdo.py` | BO-6 | the audit on Songdo against the conflicts FLUID's authors labelled there, after setting aside the labels on the frozen clock |
| `make_review.py` | BO-6 | a random sample of near misses with a sheet and a replay page for the team's hand review |
| `prob_conflict.py` | BO-6 | probability that each encounter was a conflict, allowing for position error (after Jiao et al. 2024) |
| `camera_range.py` | BO-2, BO-6 | how far down the road a pole camera can be trusted: measurable encounters and near misses by distance from the camera |
| `evt_risk.py` | BO-6 | extreme value theory on the margins (tested; gives no usable crash estimate on this data, see the progress report) |
| `react.py` | BO-3 | lets the follower of each rear-end near miss react through the fitted IDM (tested; IDM cannot decide near-collision outcomes, see the progress report) |
| `test_perception.py` | | known-answer checks for the homography and the detections-to-tracks step |
| `test_ssm.py`, `test_kinematics.py`, `test_margin.py` | | checks against answers known in advance |

## Commands

Run from this folder. `-E -P` keeps your installed packages visible while stopping a file
inside a downloaded dataset from being imported as Python code.

    python -E -P src/download_data.py fluid dhatrax          # about 1.8 GB
    python -E -P src/download_data.py pneuma                 # 15.8 GB, about 1.5 hours
    python -E -P src/convert_fluid.py                        # FLUID -> data/tracks/fluid/
    python -E -P src/convert_dhatrax.py                      # DhaTraX -> data/tracks/dhatrax/ (about 40 min)
    python -E -P src/convert_dhatrax.py BM --only 20260420080006   # or chosen hours
    python -E -P src/convert_pneuma.py 20181024_d1           # one drone's morning of pNEUMA
    python -E -P src/test_ssm.py                             # all three tests must say PASSED
    python -E -P src/test_kinematics.py
    python -E -P src/test_margin.py
    python -E -P src/scan_conflicts.py                       # every converted recording (slow: hours)
    python -E -P src/scan_conflicts.py TI_20250529_video-3   # or just one
    python -E -P src/scan_conflicts.py BM_20260420080006 --split   # one big hour on all four cores
    python -E -P src/compare_fluid.py
    python -E -P src/run_margins.py                          # every recording with a scan
    python -E -P src/run_margins.py INT_20260419080000 --max-pairs 4000   # dense CCTV: the most critical pairs
    python -E -P src/fill_pet.py                             # PET for gap-only near misses
    python -E -P src/scene_audit.py                          # what-if sweep of every recording (resumable)
    python -E -P src/scene_audit.py --summary                # only rebuild the where/when summaries
    python -E -P src/analyze_margins.py                      # -> results/margins_summary.txt
    python -E -P src/camera_range.py                         # -> results/camera_range.txt (pole cameras)
    python -E -P src/make_figures.py                         # -> results/figures/
    python -E -P src/make_report.py                          # -> results/report_<dataset>_<site>.html
    python -E -P src/plot_case.py FI_20250120_video <id> <id>   # the FILE name, not the recording name
    python -E -P src/fit_idm.py                              # -> results/idm_fit.txt
    python -E -P src/make_replay.py                          # -> results/replay_<dataset>_<site>.html
    python -E -P src/whatif.py FI_20250121_video-1 "what if motorcycle 1600 braked half a second later?"
    python -E -P src/whatif.py FI_20250121_video-1 "what if car 3165 had drifted half a metre to the left around 1654 s?"
    python -E -P src/make_review.py                          # -> results/review_sheet.csv, review_replay.html
    python -E -P src/perception.py run junction.mp4 cam.json --name PK_1   # own footage, see docs/FILMING_GUIDE.md
    python -E -P src/perception.py run rtsp://camera/stream cam.json --name live --minutes 10   # live, in chunks
    python -E -P src/perception.py run junction.mp4 cam.json --name PK_1 --detector uvh   # South Asian classes (three-wheelers), slower
    python -E -P src/perception.py run junction.mp4 cam.json --name PK_1 --detector yw    # YOLO-World added: rickshaws, carts, slow
    python -E -P src/perception.py run junction.mp4 cam.json --name PK_1 --detector pk    # the YOLO trained on Pakistani video (data/samples/pk_yolo11m.pt)
    python -E -P src/perception.py run junction.mp4 cam.json --name PK_1 --detector gpu   # SAM3 on your Colab GPU, then Kaggle, else the laptop's pk
    python -E -P src/remote_detect.py junction.mp4 --stride 5  # only the GPU step: boxes -> results/remote/<video>_s5/ (reused next time)
    # the detector trained on Pakistani video, and its two-fold test (train on half the videos, score on the other half):
    python -E -P src/label_tool.py                           # name the boxes on 176 frames -> data/labels_pk/answers.jsonl
    python -E -P src/pk_folds.py                             # training archives per half (duplicate boxes merged, eval_pk.dedup)
    python -E -P src/pk_extra_frames.py                      # 846 more frames of the same videos, for pseudo-labels
    python -E -P src/pk_pseudo.py --sam3-only                # SAM3's boxes on them (score 0.5+) -> pseudo_A.zip, pseudo_B.zip
    PK_TAG=pk2 PK_BASE=yolo11m.pt NO_REPLAY=1 PSEUDO=1 PK_REPEAT=6 PK_BATCH=8 python -E -P gpu/run_gpu.py pk_A pk_B
    python -E -P src/eval_folds.py --tag pk2                 # every frame scored by the model that never saw its video -> results/pk_folds/
    python -E -P src/pk_misses.py --tag pk2                  # what is still missed, by size and class
    python -E -P src/eval_detector.py                        # COCO vs UVH-26 vs merged on 600 Dhaka photos -> results/detector_eval.json
    python -E -P src/detector_precision.py                   # the same photos with false boxes counted, YOLO-World merges -> results/open_vocab/precision.json
    python -E -P src/detector_heldout.py score               # the chosen merge on 600 photos it was not chosen on -> results/open_vocab/heldout.json
    python -E -P src/yoloworld_cpu.py                        # YOLO-World small/medium/large on this CPU, names baked into results/yoloworld_sizes/yolow_pk_*.pt
    python -E -P src/validate_world.py                       # world model: brake only vs brake or steer -> results/world_validation.json
    python -E -P src/scenario.py DEL3 --t0 600 --minutes 2 --who motorcycle --kmh -5   # one what-if, both worlds audited
    python -E -P src/crash_overlay.py                        # near misses vs police-recorded crashes, Aachen -> results/crashes/
    python -E -P src/crash_flags.py --draw 6                 # possible crashes for review -> results/possible_crashes.csv
    python -E -P src/crash_reverse.py                        # from crash back to no crash: the smallest change that prevents each one -> results/crash_reverse.json
    python -E -P src/test_crash_reverse.py                   # known answer: two crossing cars are kept apart by exactly 0.63 s
    # on Colab GPUs, with checkpoints copied home every 90 s and a live page at results/gpu_results.html:
    python -E -P gpu/run_gpu.py ov trk                       # open-vocabulary detectors; YOLO11 + ByteTrack vs SAM2 vs CoTracker3
    python -E -P gpu/show_results.py                         # rebuild results/gpu_results.html from what has come home
    C:/Python314/python.exe gpu/colab_release.py             # release every Colab VM (a stopped session can keep billing)
    python -E -P src/action_sheet.py                         # plain-words action sheet per site -> results/action_<site>.html

## Running on another machine

Everything after conversion needs only `src/` (under 1 MB) and `data/tracks/` (about 560 MB);
the raw downloads (about 18 GB) are needed only to convert a dataset again. On the other
machine, with Python 3.11 or newer:

    pip install -r requirements.txt
    set FYP_WORKERS=12          # Windows cmd; PowerShell: $env:FYP_WORKERS=12; Linux: export FYP_WORKERS=12

`FYP_WORKERS` is how many processes every batch script starts (scan, margins, PET fill, flags);
the default of 4 suits this laptop's 4 cores. Results land in `results/` there and can be
copied back. Only the detector in the perception step can use a GPU; on this laptop's CPU it
runs at about 10 frames a second, and everything after it is CPU work.

## The common track format (`src/tracks.py`)

One compressed `.npz` per recording, one row per road user per frame, in metres and
metres per second: `frame, agent, x, y, vx, vy, yaw, real`. Per road user: original id,
common class (`car, bus, truck, motorcycle, bicycle, three_wheeler, pedestrian, other`),
the source's own label, footprint length and width. Every converter writes this format,
so the engine never needs to know which dataset a clip came from.

The original id is not always unique: DhaTraX tracks are cut where the detections stop for
too long, and every piece keeps the source id. Look a road user up by id and frame
(`run_margins.segment`).

    import tracks
    rec = tracks.load("data/tracks/fluid/FI_20250120_video.npz")
    rec.present(1200)        # road users on screen at frame 1200
    rec.track(5)             # every row of road user 5
