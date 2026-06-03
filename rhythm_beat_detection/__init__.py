"""RhythmBeatDetection — BPM, beat and fade analysis for audio files.

A small toolkit built on top of Essentia's ``RhythmExtractor2013`` (with an
optional librosa fallback) that:

* estimates BPM and beat positions,
* analyses the tempo stability (BPM histogram),
* detects fade-in / fade-out and trailing silence,
* suggests a new filename embedding the detected BPM
  (e.g. ``my track_128bpm.wav``).

See https://essentia.upf.edu/tutorial_rhythm_beatdetection.html for the
reference rhythm-detection tutorial this project is based on.
"""

from .analysis import AnalysisResult, FadeReport, analyze_file
from .renamer import build_bpm_filename, format_bpm_tag

__all__ = [
    "AnalysisResult",
    "FadeReport",
    "analyze_file",
    "build_bpm_filename",
    "format_bpm_tag",
]

__version__ = "0.1.0"
