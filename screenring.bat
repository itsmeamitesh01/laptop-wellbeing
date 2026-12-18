@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python 3 was not found on PATH. Install Python from python.org and re-run.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Setting up ScreenRing environment...
  python -m venv .venv || (pause & exit /b 1)
  ".venv\Scripts\pip.exe" install --upgrade pip >nul 2>nul
  ".venv\Scripts\pip.exe" install -r requirements.txt || (pause & exit /b 1)
)

if not exist "rules.json" if exist "rules.example.json" (
  copy /y "rules.example.json" "rules.json" >nul
)

start "" wscript.exe //B "start_hidden.vbs"
start "" ".venv\Scripts\pythonw.exe" "widget.py"

timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:5000"
