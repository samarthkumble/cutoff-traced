@echo off
REM Commits any changes in cutoff-traced and pushes them to GitHub.
cd /d "%~dp0"
set MSG=%~1
if "%MSG%"=="" set MSG=Write-up: final draft, links and README
git add -A
git commit -m "%MSG%"
git push
git log --oneline -3 > runs\git-log.txt
type runs\git-log.txt
echo Done.
pause
