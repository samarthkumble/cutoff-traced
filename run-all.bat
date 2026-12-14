@echo off
REM One double-click: before (v3) and after (v4), both traced to Sentry. About 90 minutes, unattended.
REM Keep the laptop plugged in and awake. Results: runs\report.md and Sentry.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist .env ( echo Put your Sentry DSN in .env first. & pause & exit /b 1 )
.venv\Scripts\python.exe -m pip install --quiet -e ".[dev]"
.venv\Scripts\python.exe -m cutoff doctor

for %%V in (v3 v4) do call :measure %%V
echo.
echo ===== Numbers from the recorded spans =====
.venv\Scripts\python.exe -m cutoff.tracereport runs --md > runs\report.md
type runs\report.md
.venv\Scripts\python.exe -m cutoff.traceassert runs > runs\assertions.txt
type runs\assertions.txt
echo done > runs\DONE.txt
echo.
echo Done. Tell Claude "run-all finished".
pause
exit /b 0

:measure
set CUTOFF_PROMPT=%1
if "%1"=="v3" (set TAG=baseline) else (set TAG=sparse)
echo.
echo ===== %1 (%TAG%): real inbox, prompts stay on this laptop =====
set CUTOFF_RECORD_CONTENT=0
set CUTOFF_ENV=laptop
.venv\Scripts\python.exe -m cutoff eval --inbox data\inbox --labels data\labels.csv --trace --no-cache --release-tag %TAG%
echo ===== %1 (%TAG%): synthetic samples, prompts included =====
set CUTOFF_RECORD_CONTENT=1
set CUTOFF_ENV=synthetic
.venv\Scripts\python.exe -m cutoff run --inbox data\fixtures\emails --profile profile.example.yaml --trace --no-cache --release-tag %TAG% --now 2026-10-24T08:00 --out runs\fixtures-digest-%1.md
set CUTOFF_RECORD_CONTENT=0
set CUTOFF_ENV=
exit /b 0
