@echo off
REM Same as trace.bat, but with prompt v4 (Gemma lists only the fields an email states).
REM Measure Cutoff with Sentry Agent Tracing. Double-click, then leave it running (about 40 minutes).
REM   Step 1: your real inbox (50 emails), no cache, prompts and emails NOT sent to Sentry.
REM   Step 2: the 10 synthetic sample emails, with prompts sent, for the Conversations screenshots.
REM Usage: trace.bat [release-tag]     e.g.  trace.bat baseline     or     trace.bat fix-retry
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set TAG=%1
if "%TAG%"=="" set TAG=sparse
set CUTOFF_PROMPT=v4
if not exist .env ( echo No .env yet: spans are recorded in runs\ on this laptop only, nothing goes to Sentry. )

.venv\Scripts\python.exe -m pip install --quiet -e ".[dev]"
.venv\Scripts\python.exe -m cutoff doctor

echo.
echo [1/2] Real inbox, traced, no cache (prompts stay on this laptop)...
set CUTOFF_RECORD_CONTENT=0
.venv\Scripts\python.exe -m cutoff eval --inbox data\inbox --labels data\labels.csv --trace --no-cache --release-tag %TAG%

echo.
echo [2/2] Synthetic sample emails, traced, prompts included (safe: no real email)...
set CUTOFF_RECORD_CONTENT=1
set CUTOFF_ENV=synthetic
.venv\Scripts\python.exe -m cutoff run --inbox data\fixtures\emails --profile profile.example.yaml --trace --no-cache --release-tag %TAG% --now 2026-10-24T08:00 --out runs\fixtures-digest.md
set CUTOFF_RECORD_CONTENT=0
set CUTOFF_ENV=

echo.
echo ===== Numbers from the recorded spans =====
.venv\Scripts\python.exe -m cutoff.tracereport runs --md > runs\report.md
type runs\report.md
echo.
echo ===== Trace assertions =====
.venv\Scripts\python.exe -m cutoff.traceassert runs
echo.
echo Done. Tell Claude "trace run finished".
pause
