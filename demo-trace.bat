@echo off
REM For the demo video: Cutoff (v5) reads the 10 SYNTHETIC sample emails, traced to Sentry with prompts included.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set CUTOFF_PROMPT=v5
set CUTOFF_RECORD_CONTENT=1
set CUTOFF_ENV=synthetic
.venv\Scripts\python.exe -m cutoff run --inbox data\fixtures\emails --profile profile.example.yaml --trace --no-cache --release-tag demo --now 2026-10-24T08:00 --out runs\demo-digest.md
pause
