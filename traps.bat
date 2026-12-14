@echo off
REM The three SYNTHETIC trap emails (data\fixtures\traps), traced to Sentry WITH prompts (nothing real in them),
REM through v3, v4 and v5. For the Conversations screenshots and the public demo. About 8 minutes.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set CUTOFF_RECORD_CONTENT=1
set CUTOFF_ENV=traps
for %%V in (v3 v4 v5) do call :one %%V
.venv\Scripts\python.exe -m cutoff.tracereport runs --md > runs\report.md
echo done > runs\DONE-traps.txt
echo Done. Tell Claude "traps finished".
pause
exit /b 0

:one
set CUTOFF_PROMPT=%1
if "%1"=="v3" set TAG=baseline
if "%1"=="v4" set TAG=sparse
if "%1"=="v5" set TAG=fixed
echo ===== %1 (%TAG%) on the synthetic traps =====
.venv\Scripts\python.exe -m cutoff eval --inbox data\fixtures\traps --labels data\fixtures\traps\labels.csv --profile profile.example.yaml --trace --no-cache --release-tag %TAG% --out-dir runs\traps-eval-%1
exit /b 0
