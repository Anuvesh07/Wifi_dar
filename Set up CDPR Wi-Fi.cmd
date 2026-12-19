@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m backend.setup_wifi
) else (
    python -m backend.setup_wifi
)
pause
