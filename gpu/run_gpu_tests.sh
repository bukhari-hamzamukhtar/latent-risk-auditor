#!/usr/bin/env bash
# gpu/run_gpu_tests.sh  -  rent ONE GPU on Colab (L4, or a T4 when no L4 is free), run both GPU
# tests, bring the results home, and ALWAYS stop the VM and release it at the end.
#
#     bash gpu/run_gpu_tests.sh
#
# 1. gpu/open_vocab.py on the 600 Dhaka-AI photos and frames from Pakistani videos -> results/open_vocab/
# 2. gpu/track_refine.py on the Lahore Safe City clip, 8 s, SAM2 on the 8 longest tracks -> results/track_refine/
#    (SAM2 following all 54 road users of that clip ran at 14.6 s a frame on a T4: 2.4 hours for 20 s)
#
# Each script runs in its own process through gpu/launch.py: run inside the shared notebook kernel,
# the detectors' memory stayed on the GPU, the L4 ran out of memory and the VM was lost.
# Results are downloaded right after each step, so one failure cannot lose the other's.
#
# Git Bash rewrites any argument that starts with "/" into a Windows path, which turned the VM's
# /content/... into C:/Program Files/Git/content/... So path conversion is off, and local paths are
# written the Windows way (C:/...).

set -u
export MSYS_NO_PATHCONV=1
# the VM's install logs print emoji; the Windows console's cp1252 cannot, and the CLI crashed on one
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
C="C:/Users/Hamza Bukhari/AppData/Roaming/Python/Python314/Scripts/colab.exe"
PY="C:/Python314/python.exe"
S=fyp-gpu
FYP="C:/Users/Hamza Bukhari/Desktop/fyp"
SP="${SCRATCH:-C:/Users/HAMZAB~1/AppData/Local/Temp/claude/4fb57ee76a7c4619/4e8f521a-502d-4b2c-995c-61638169d05d/scratchpad}"
mkdir -p "$FYP/results/track_refine" "$FYP/results/open_vocab"

# stop the session, then release anything still assigned on the server (a stopped session can
# linger as an orphan and keep billing), and show the meter
cleanup() { echo "== stopping $S"; "$C" stop -s "$S" || true; "$PY" "$FYP/gpu/colab_release.py" || true; "$C" usage | tail -3; }
trap cleanup EXIT INT TERM

"$C" new -s "$S" --gpu L4 || { "$PY" "$FYP/gpu/colab_release.py"; "$C" new -s "$S" --gpu T4; } || exit 1

for f in open_vocab.py track_refine.py; do "$C" upload -s "$S" "$FYP/gpu/$f" "/content/$f" || exit 1; done
"$C" upload -s "$S" "$SP/dhaka_val.zip" /content/dhaka_val.zip || exit 1
"$C" upload -s "$S" "$SP/pk_frames.zip" /content/pk_frames.zip || exit 1
clip="Accident__Road_Accident_(11).mp4"
tag=$(echo "$clip" | sed 's/[^A-Za-z0-9]/_/g; s/_mp4$//')
"$C" upload -s "$S" "$FYP/data/pak_road_anomaly/videos/$clip" "/content/$tag.mp4" || exit 1

# ---- 1. open-vocabulary detectors (fast, the most useful)
"$C" exec -s "$S" --timeout 0 --env "SCRIPT=/content/open_vocab.py" -f "$FYP/gpu/launch.py"
for f in yoloworld.json gdino.json pk.zip; do
  "$C" download -s "$S" "/content/out_ov/$f" "$FYP/results/open_vocab/$f"
done

# ---- 2. trackers, bounded
"$C" exec -s "$S" --timeout 0 --env "SCRIPT=/content/track_refine.py" --env "CLIP=/content/$tag.mp4" \
  --env "OUT=/content/out_$tag" --env "MAX_FRAMES=240" --env "SAM2_OBJECTS=8" -f "$FYP/gpu/launch.py"
"$C" download -s "$S" "/content/out_$tag/track_refine.json" "$FYP/results/track_refine/$tag.json"
"$C" download -s "$S" "/content/out_$tag/overlay.mp4" "$FYP/results/track_refine/${tag}_overlay.mp4"

echo "== results in results/open_vocab and results/track_refine"
ls -la "$FYP/results/open_vocab" "$FYP/results/track_refine"
