@echo off
setlocal
cd /d "%~dp0"
title TRACE and SOUL
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
)
if not exist ".venv\Scripts\python.exe" goto problem
".venv\Scripts\python.exe" -c "import sys;sys.exit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 goto problem
if not exist ".venv\installed.txt" goto install
fc /b requirements.txt ".venv\installed.txt" >nul
if not errorlevel 1 goto launch
:install
echo Installing dependencies for this folder...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto problem
copy /y requirements.txt ".venv\installed.txt" >nul
:launch
echo Starting TRACE and SOUL. Keep this window open. Press Ctrl+C to stop.
".venv\Scripts\python.exe" start.py
if errorlevel 1 goto problem
exit /b 0
:problem
echo Please check Python 3.11+ and your network connection. See README.md.
pause
exit /b 1
