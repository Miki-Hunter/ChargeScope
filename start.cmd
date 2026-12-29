@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" "ChargeScope\app.py" %*
) else (
  python "ChargeScope\app.py" %*
)
