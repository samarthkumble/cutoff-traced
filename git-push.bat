@echo off
REM Pushes cutoff-traced to https://github.com/samarthkumble/cutoff-traced (public).
REM The first time, Git opens your browser to sign in to GitHub.
cd /d "%~dp0"
git remote get-url origin >nul 2>nul || git remote add origin https://github.com/samarthkumble/cutoff-traced.git
git push -u origin main
echo.
echo If it says "main -> main", it worked. Tell Claude "pushed".
pause
