@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Environment not found. Run .\setup.cmd first.
    exit /b 1
)
echo MMT server: http://127.0.0.1:8000
echo API docs:   http://127.0.0.1:8000/docs
echo Stop with Ctrl+C.
".venv\Scripts\python.exe" -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --reload
