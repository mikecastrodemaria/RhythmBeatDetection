#!/usr/bin/env bash
# RhythmBeatDetection — launcher (Linux / macOS)
# Activates the virtual environment and starts the Streamlit app.
set -euo pipefail

cd "$(dirname "$0")"

VENV=".venv"

if [ ! -d "$VENV" ]; then
  echo "Virtual environment not found. Run ./install.sh first." >&2
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "==> Launching RhythmBeatDetection (Streamlit)…"
echo "    The app will open in your browser at http://localhost:8501"
exec streamlit run app.py "$@"
