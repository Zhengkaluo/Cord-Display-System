@echo off
cd /d "%~dp0"
py -3 --version >nul 2>&1
if errorlevel 1 (
  python run.py --source auto --open --replace-running --keep-awake
) else (
  py -3 run.py --source auto --open --replace-running --keep-awake
)
pause
