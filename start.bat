@echo off
REM RhythmBeatDetection - launcher (Windows)
REM Activates the virtual environment and starts the Streamlit app.
setlocal

cd /d "%~dp0"

set "VENV=.venv"

if not exist "%VENV%" (
  echo Virtual environment not found. Run install.bat first.
  exit /b 1
)

call "%VENV%\Scripts\activate.bat"

echo ==^> Launching RhythmBeatDetection (Streamlit)...
echo     The app will open in your browser at http://localhost:8501
streamlit run app.py %*
endlocal
