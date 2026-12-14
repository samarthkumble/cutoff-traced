@echo off
REM Makes cutoff-traced a git repo: keeps the October Cutoff history (credit), then adds this entry on top.
REM Nothing is pushed. The list of committed files goes to runs\git-files.txt for checking.
cd /d "%~dp0"
where git >nul 2>nul || ( echo Git is not installed. Get it from git-scm.com, then run this again. & pause & exit /b 1 )
if exist .git ( echo This folder is already a git repo. Nothing done. & pause & exit /b 1 )
git init -b main
git fetch ..\cutoff main
git reset FETCH_HEAD
git add -A -- . ":(exclude)docs"
git commit -m "Sentry Agent Tracing for Cutoff: gen_ai spans for Ollama, check_outcome, trace report and assertions, prompts v4 and v5" -m "Built 14 Dec 2026 for the DEV Sentry Agent Tracing Challenge, on top of the October Cutoff commits above."
git add -A
git commit -m "Write-up material: DEV post draft, annotated Sentry screenshots, demo video"
git log --oneline > runs\git-log.txt
git ls-files > runs\git-files.txt
echo.
type runs\git-log.txt
echo.
echo Committed. Tell Claude "git done".
pause
