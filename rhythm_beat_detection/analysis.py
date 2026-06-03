"""High-level analysis API.

``analyze_file`` runs beat detection plus the extra envelope checks and returns
a single :class:`AnalysisResult` that the Streamlit app and the CLI both use.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .engines import BeatResult, get_engine
from .fades import FadeReport, analyze_fades
from .renamer import build_bpm_filename, format_bpm_tag


@dataclass
class AnalysisResult:
    path: str
    bpm: float
    bpm_tag: str
    beats_confidence: float
    beat_count: int
    duration_seconds: float
    engine: str

    fades: FadeReport
    suggested_filename: str

    tempo_stability: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    raw: BeatResult | None = None

    def summary(self) -> dict:
        """A JSON-serialisable summary (no raw audio)."""
        return {
            "path": self.path,
            "bpm": round(self.bpm, 2),
            "bpm_tag": self.bpm_tag,
            "beats_confidence": (
                None if np.isnan(self.beats_confidence) else round(self.beats_confidence, 3)
            ),
            "beat_count": self.beat_count,
            "duration_seconds": round(self.duration_seconds, 3),
            "engine": self.engine,
            "suggested_filename": self.suggested_filename,
            "tempo_stability": self.tempo_stability,
            "fades": self.fades.as_dict(),
            "warnings": self.warnings,
        }


def _confidence_label(conf: float) -> str:
    """Essentia confidence is roughly 0..5.32; map it to words."""
    if np.isnan(conf):
        return "n/a"
    if conf >= 3.5:
        return "high"
    if conf >= 1.5:
        return "medium"
    return "low"


def analyze_file(
    path: str,
    engine: str = "auto",
    min_fade_seconds: float = 3.0,
    max_trailing_silence: float = 5.0,
    bpm_digits: int = 3,
    separator: str = "_",
) -> AnalysisResult:
    """Analyse a single audio file and return the full result.

    Parameters
    ----------
    path:
        Path to the audio file (wav, flac, mp3, ... — whatever the engine reads).
    engine:
        ``"auto"`` (default), ``"essentia"`` or ``"librosa"``.
    min_fade_seconds:
        Minimum acceptable fade-out length. Defaults to the 3 s requested.
    max_trailing_silence:
        Trailing silence above this (seconds) raises a warning. Defaults to 5 s.
    bpm_digits:
        Zero-padding width for the BPM tag (3 -> ``090bpm``).
    separator:
        Character placed between the original name and the BPM tag.
    """
    eng = get_engine(engine)
    result = eng.run(path)

    fades = analyze_fades(
        result.audio,
        result.sample_rate,
        min_fade_seconds=min_fade_seconds,
    )

    warnings: list[str] = []
    if not (40.0 <= result.bpm <= 250.0):
        warnings.append(
            f"Detected BPM ({result.bpm:.1f}) is outside the typical 40–250 range; "
            "the estimate may be unreliable."
        )
    if not fades.fade_out_ok:
        if not fades.has_fade_out:
            warnings.append("No fade-out detected at the end of the track.")
        else:
            warnings.append(
                f"Fade-out is only {fades.fade_out_seconds:.1f}s "
                f"(< {min_fade_seconds:.0f}s required)."
            )
    if fades.trailing_silence_seconds > max_trailing_silence:
        warnings.append(
            f"Trailing silence is {fades.trailing_silence_seconds:.1f}s "
            f"(must not exceed {max_trailing_silence:.0f}s)."
        )
    if fades.leading_silence_seconds > 2.0:
        warnings.append(
            f"{fades.leading_silence_seconds:.1f}s of leading silence at the start."
        )
    if not np.isnan(result.beats_confidence) and result.beats_confidence < 1.5:
        warnings.append(
            f"Low beat-tracking confidence ({result.beats_confidence:.2f}); "
            "BPM may be unreliable."
        )

    tempo_stability = dict(result.extra.get("bpm_histogram", {}))
    tempo_stability["confidence_label"] = _confidence_label(result.beats_confidence)
    if result.beats_intervals.size:
        tempo_stability["bpm_std"] = float(
            np.std(60.0 / result.beats_intervals[result.beats_intervals > 0])
        )

    return AnalysisResult(
        path=path,
        bpm=result.bpm,
        bpm_tag=format_bpm_tag(result.bpm, digits=bpm_digits),
        beats_confidence=result.beats_confidence,
        beat_count=int(result.beats.size),
        duration_seconds=fades.duration_seconds,
        engine=result.engine,
        fades=fades,
        suggested_filename=build_bpm_filename(
            path, result.bpm, separator=separator, digits=bpm_digits
        ),
        tempo_stability=tempo_stability,
        warnings=warnings,
        raw=result,
    )
