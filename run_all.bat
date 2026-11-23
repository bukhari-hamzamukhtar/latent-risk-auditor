@echo off
rem The whole audit, resumable. Every step skips work that is already finished and up to date,
rem so after a power cut, a reboot or a closed laptop, running this file again carries on where
rem it stopped. Progress goes to results\run_all.log. Delete results\PIPELINE_DONE.txt to make
rem it check everything again (for example after new recordings are converted).
cd /d "C:\Users\Hamza Bukhari\Desktop\fyp"
if exist results\PIPELINE_DONE.txt exit /b 0
set FYP_WORKERS=8
set PY=python -E -P -X utf8
echo started %date% %time% >> results\run_all.log

rem 1. the audit itself: scan, margins, PET, flags, the what-if sweep, report and replay pages
%PY% src\audit.py dataset fluid >> results\run_all.log 2>&1 || exit /b 1
%PY% src\audit.py dataset pneuma --max-pairs 4000 >> results\run_all.log 2>&1 || exit /b 1
%PY% src\audit.py dataset dhatrax --max-pairs 4000 >> results\run_all.log 2>&1 || exit /b 1
if exist data\tracks\ind %PY% src\audit.py dataset ind --max-pairs 4000 >> results\run_all.log 2>&1 || exit /b 1
if exist data\tracks\india %PY% src\audit.py dataset india --max-pairs 4000 >> results\run_all.log 2>&1 || exit /b 1
if exist data\tracks\songdo %PY% src\audit.py dataset songdo --max-pairs 4000 >> results\run_all.log 2>&1 || exit /b 1

rem 2. the analyses on top of it
%PY% src\prob_conflict.py >> results\run_all.log 2>&1 || exit /b 1
%PY% src\evt_risk.py >> results\run_all.log 2>&1
%PY% src\react.py --dataset FLUID >> results\run_all.log 2>&1 || exit /b 1
%PY% src\analyze_margins.py >> results\run_all.log 2>&1 || exit /b 1
%PY% src\camera_range.py >> results\run_all.log 2>&1 || exit /b 1
if exist data\tracks\ind %PY% src\compare_ind.py >> results\run_all.log 2>&1 || exit /b 1
if exist data\tracks\songdo %PY% src\compare_songdo.py >> results\run_all.log 2>&1 || exit /b 1
if exist data\crashes\unfallatlas if exist data\tracks\ind %PY% src\crash_overlay.py >> results\run_all.log 2>&1
%PY% src\crash_flags.py --draw 6 >> results\run_all.log 2>&1
%PY% src\crash_reverse.py >> results\run_all.log 2>&1
%PY% src\validate_world.py >> results\run_all.log 2>&1
if exist data\dhaka_ai %PY% src\eval_detector.py >> results\run_all.log 2>&1
%PY% src\make_figures.py >> results\run_all.log 2>&1 || exit /b 1

rem 3. every page again (with the index of all sites), and the paper from the final numbers
%PY% src\make_report.py >> results\run_all.log 2>&1 || exit /b 1
%PY% src\make_replay.py >> results\run_all.log 2>&1 || exit /b 1
%PY% paper\make_numbers.py >> results\run_all.log 2>&1 || exit /b 1
%PY% paper\make_figure.py >> results\run_all.log 2>&1 || exit /b 1
%PY% webapp\build.py >> results\run_all.log 2>&1
%PY% src\action_sheet.py >> results\run_all.log 2>&1
pushd paper
rem pdflatex and bibtex directly: latexmk needs Perl, which cmd.exe does not have here
pdflatex -interaction=nonstopmode -halt-on-error main.tex >> ..\results\run_all.log 2>&1
bibtex main >> ..\results\run_all.log 2>&1
pdflatex -interaction=nonstopmode -halt-on-error main.tex >> ..\results\run_all.log 2>&1
pdflatex -interaction=nonstopmode -halt-on-error main.tex >> ..\results\run_all.log 2>&1
popd

echo done %date% %time% > results\PIPELINE_DONE.txt
echo finished %date% %time% >> results\run_all.log
