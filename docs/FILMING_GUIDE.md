# Filming a Pakistani junction (BO-7) and measuring the position error (BO-1)

What the team needs to do on site, and what to run afterwards. One visit is enough.

## Before going
- Get permission from whoever controls the spot (the building you film from, the campus
  security office for the GIKI gate, or the traffic police for a public junction). The scope
  promises footage "recorded, with permission".
- Bring: a phone or camera that records at 25 or 30 fps in 1080p, a tripod or clamp, a power
  bank, a 20 to 30 m measuring tape, chalk or tape for marks, a notebook.

## Where to put the camera
- **High and looking down at an angle**, like a Safe City pole camera: a rooftop, a footbridge,
  a second-floor window. 5 to 10 m up is good. Higher is better; straight down is worse (the
  detector is trained on street-level views and confuses cars seen from directly above with
  phones, which we measured).
- The whole conflict area in view: the stop lines, the crossing, the turning lanes.
- Do not move or zoom the camera during the recording. One fixed view, 30 to 60 minutes,
  ideally at a busy hour (morning or evening rush).

## Ground points for the homography (and the position error)
1. Pick 10 or more spots on the road surface that are easy to see in the video: lane-marking
   corners, kerb corners, manhole centres, chalk marks you make yourselves.
2. Measure each one's position in metres from one corner you call (0, 0), with the x axis
   along one kerb. Write them down in order. Two people with a tape can do this in 20 minutes
   when traffic allows; never stand in moving traffic.
3. Use 6 or more for fitting and keep 4 or more aside as check points. Spread both sets over
   the whole area, near and far.

## Afterwards, on the laptop
    python -E -P src/mark_points.py junction.mp4 cam.json             # click the fitting points
    python -E -P src/mark_points.py junction.mp4 cam.json --check     # click the check points
    # type the measured metres into cam.json ("world" and "check_world"), same order
    python -E -P src/perception.py calibrate cam.json                  # prints the position error in metres
    python -E -P src/perception.py run junction.mp4 cam.json --name PK_junction_1 --site PK1
    python -E -P src/scan_conflicts.py PK_junction_1
    python -E -P src/run_margins.py PK_junction_1
    python -E -P src/fill_pet.py PK_junction_1
    python -E -P src/analyze_margins.py
    python -E -P src/make_report.py --dataset OWN
    python -E -P src/make_replay.py

Detection runs at about 10 frames a second on the team laptop's CPU at 768x432 (measured);
an hour of 1080p video is faster on a GPU (a friend's laptop or a free Kaggle notebook), or
use `--stride 2` to analyse every second frame.

## Privacy
Only tracks are kept. Delete the video after the tracks are made if the permission requires
it; nothing downstream needs it. Faces and number plates never reach any output.
