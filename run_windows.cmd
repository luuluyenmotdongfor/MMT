@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Environment not found. Run .\setup.cmd first.
    exit /b 1
)
".venv\Scripts\python.exe" scripts\run_demo.py --mode windows
