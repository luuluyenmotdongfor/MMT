@echo off
setlocal
cd /d "%~dp0"
for %%P in (
    "%ProgramFiles%\Python312\python.exe"
    "%ProgramFiles%\Python313\python.exe"
    "%ProgramFiles%\Python311\python.exe"
) do (
    if exist "%%~P" (
        "%%~P" scripts\setup_env.py
        if errorlevel 1 exit /b 1
        exit /b 0
    )
)
py -3.12 -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>nul
if not errorlevel 1 (
    py -3.12 scripts\setup_env.py
    if errorlevel 1 exit /b 1
    exit /b 0
)
py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>nul
if not errorlevel 1 (
    py -3 scripts\setup_env.py
    if errorlevel 1 exit /b 1
    exit /b 0
)
for %%P in (
    "%LocalAppData%\Programs\Python\Python312\python.exe"
    "%LocalAppData%\Python\pythoncore-3.12-64\python.exe"
) do (
    if exist "%%~P" (
        "%%~P" scripts\setup_env.py
        if errorlevel 1 exit /b 1
        exit /b 0
    )
)
where python >nul 2>nul
if errorlevel 1 (
    echo Python was not found. Install Python 3.12, then reopen PowerShell.
    exit /b 1
)
python scripts\setup_env.py
if errorlevel 1 exit /b 1
exit /b 0
