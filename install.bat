@echo off
REM RhythmBeatDetection - installer (Windows)
REM Creates a local virtual environment and installs dependencies.
setlocal

cd /d "%~dp0"

set "PY=python"
set "VENV=.venv"

echo ==^> Using Python:
%PY% --version
if errorlevel 1 (
  echo Python was not found on PATH. Install Python 3.10+ from https://python.org
  exit /b 1
)

if not exist "%VENV%" (
  echo ==^> Creating virtual environment in %VENV%
  %PY% -m venv "%VENV%"
)

call "%VENV%\Scripts\activate.bat"

echo ==^> Upgrading pip
python -m pip install --upgrade pip >nul

echo ==^> Installing core dependencies (streamlit, numpy, librosa fallback)
python -m pip install streamlit numpy librosa soundfile
if errorlevel 1 (
  echo Failed to install core dependencies.
  exit /b 1
)

echo ==^> Trying to install Essentia (reference engine)
python -m pip install essentia >nul 2>&1
if errorlevel 1 (
  echo     Essentia could not be installed on this platform.
  echo     No problem: the app will use the librosa engine automatically.
) else (
  echo     Essentia installed.
)

echo.
echo Done. Start the app with:  start.bat
endlocal
