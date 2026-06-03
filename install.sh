#!/usr/bin/env bash
# RhythmBeatDetection — installer (Linux / macOS)
# Creates a local virtual environment and installs dependencies.
set -euo pipefail

cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
VENV=".venv"

echo "==> Using Python: $($PY --version 2>&1)"

if [ ! -d "$VENV" ]; then
  echo "==> Creating virtual environment in $VENV"
  "$PY" -m venv "$VENV"
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "==> Upgrading pip"
python -m pip install --upgrade pip >/dev/null

echo "==> Installing core dependencies (streamlit, numpy, librosa fallback)"
# Install everything except essentia first so the app always works.
python -m pip install streamlit numpy librosa soundfile

echo "==> Trying to install Essentia (reference engine)"
if python -m pip install essentia >/dev/null 2>&1; then
  echo "    Essentia installed."
else
  echo "    Essentia could not be installed on this platform."
  echo "    No problem: the app will use the librosa engine automatically."
fi

echo ""
echo "Done. Start the app with:  ./start.sh"
