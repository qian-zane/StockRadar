@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=py -3"
%PY% -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 (
  echo Please install Python 3.11 or newer from https://www.python.org/downloads/windows/
  goto fail
)
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" -c "from zoneinfo import ZoneInfo; ZoneInfo('America/New_York')" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install tzdata
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" windows.py %1
if errorlevel 1 goto fail
exit /b 0
:fail
if not defined CI pause
exit /b 1
