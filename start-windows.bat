@echo off
cd /d "%~dp0"
if not exist ".venv\ready-0.3" (
  echo Setting up CleanSweep. This happens once and needs internet.
  python -m venv .venv || goto failed
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto failed
  echo ok> ".venv\ready-0.3"
)
".venv\Scripts\python.exe" -m cleansweep %* || goto failed
exit /b 0

:failed
echo CleanSweep could not start. Check that Python 3.11 or later is installed.
pause
exit /b 1
