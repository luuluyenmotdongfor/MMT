@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python was not found. Install Python 3.12, then reopen PowerShell.
        exit /b 1
    )
    python scripts\setup_env.py
) else (
    py -3 scripts\setup_env.py
)
if errorlevel 1 exit /b 1
exit /b 0
