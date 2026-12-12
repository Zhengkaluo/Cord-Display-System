@echo off
setlocal
pushd "%~dp0" || exit /b 1
py -3 --version >nul 2>&1
if errorlevel 1 (
  python run.py --stop %*
) else (
  py -3 run.py --stop %*
)
set "CORD_STOP_EXIT=%ERRORLEVEL%"
popd
if not "%CORD_STOP_EXIT%"=="0" pause
exit /b %CORD_STOP_EXIT%
