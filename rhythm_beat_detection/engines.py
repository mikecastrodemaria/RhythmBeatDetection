"""Audio loading and BPM/beat extraction back-ends.

Two interchangeable engines are provided:

* :class:`EssentiaEngine` — the reference implementation, using Essentia's
  ``RhythmExtractor2013(method="multifeature")`` exactly as shown in the
  official tutorial.
* :class:`LibrosaEngine` — a pure-Python fallback (``librosa.beat.beat_track``)
  so the tool still runs where Essentia is hard to install (e.g. some macOS /
  Windows setups).

Both engines return the same :class:`BeatResult` so the rest of the code does
not care which one produced it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

# Common analysis sample rate. Essentia's MonoLoader defaults to 44100 Hz;
# we force the same value on every engine so frame-based fade analysis is
# comparable regardless of the back-end.
SAMPLE_RATE = 44100


@dataclass
class BeatResult:
    """Normalised output shared by every engine."""

    bpm: float
    beats: np.ndarray  # beat positions in seconds
    beats_confidence: float  # 0..5.32 for Essentia, NaN when unavailable
    beats_intervals: np.ndarray  # seconds between consecutive beats
    audio: np.ndarray  # mono signal, float32, range ~[-1, 1]
    sample_rate: int
    engine: str
    extra: dict = field(default_factory=dict)


class EngineError(RuntimeError):
    """Raised when an engine cannot be used (missing dependency, etc.)."""


# --------------------------------------------------------------------------- #
# Essentia (reference engine)
# --------------------------------------------------------------------------- #
class EssentiaEngine:
    name = "essentia"

    @staticmethod
    def available() -> bool:
        try:
            import essentia.standard  # noqa: F401
        except Exception:
            return False
        return True

    def run(self, path: str) -> BeatResult:
        try:
            import essentia.standard as es
        except Exception as exc:  # pragma: no cover - import guard
            raise EngineError(
                "Essentia is not installed. Install it with `pip install essentia` "
                "or use the librosa engine."
            ) from exc

        audio = es.MonoLoader(filename=path, sampleRate=SAMPLE_RATE)()

        rhythm_extractor = es.RhythmExtractor2013(method="multifeature")
        bpm, beats, beats_confidence, _, beats_intervals = rhythm_extractor(audio)

        extra: dict = {}
        # Tempo-stability descriptors from the beat intervals (two strongest
        # tempo peaks of the BPM histogram).
        try:
            descriptors = es.BpmHistogramDescriptors()(beats_intervals)
            (
                peak1_bpm,
                peak1_weight,
                peak1_spread,
                peak2_bpm,
                peak2_weight,
                peak2_spread,
                _hist,
            ) = descriptors
            extra["bpm_histogram"] = {
                "peak1_bpm": float(peak1_bpm),
                "peak1_weight": float(peak1_weight),
                "peak1_spread": float(peak1_spread),
                "peak2_bpm": float(peak2_bpm),
                "peak2_weight": float(peak2_weight),
                "peak2_spread": float(peak2_spread),
            }
        except Exception:
            pass

        return BeatResult(
            bpm=float(bpm),
            beats=np.asarray(beats, dtype=np.float64),
            beats_confidence=float(beats_confidence),
            beats_intervals=np.asarray(beats_intervals, dtype=np.float64),
            audio=np.asarray(audio, dtype=np.float32),
            sample_rate=SAMPLE_RATE,
            engine=self.name,
            extra=extra,
        )


# --------------------------------------------------------------------------- #
# Librosa (fallback engine)
# --------------------------------------------------------------------------- #
class LibrosaEngine:
    name = "librosa"

    @staticmethod
    def available() -> bool:
        try:
            import librosa  # noqa: F401
        except Exception:
            return False
        return True

    def run(self, path: str) -> BeatResult:
        try:
            import librosa
        except Exception as exc:  # pragma: no cover - import guard
            raise EngineError(
                "librosa is not installed. Install it with `pip install librosa`."
            ) from exc

        audio, sr = librosa.load(path, sr=SAMPLE_RATE, mono=True)
        tempo, beat_frames = librosa.beat.beat_track(y=audio, sr=sr, units="frames")
        beats = librosa.frames_to_time(beat_frames, sr=sr)
        beats = np.asarray(beats, dtype=np.float64)
        intervals = np.diff(beats) if beats.size > 1 else np.array([], dtype=np.float64)

        return BeatResult(
            bpm=float(np.atleast_1d(tempo)[0]),
            beats=beats,
            beats_confidence=float("nan"),  # librosa does not expose a confidence
            beats_intervals=intervals,
            audio=np.asarray(audio, dtype=np.float32),
            sample_rate=sr,
            engine=self.name,
        )


ENGINES = {
    "essentia": EssentiaEngine,
    "librosa": LibrosaEngine,
}


def get_engine(name: str = "auto"):
    """Return an engine instance.

    ``name`` may be ``"essentia"``, ``"librosa"`` or ``"auto"`` (prefer
    Essentia, fall back to librosa).
    """
    if name == "auto":
        for candidate in (EssentiaEngine, LibrosaEngine):
            if candidate.available():
                return candidate()
        raise EngineError(
            "Neither Essentia nor librosa is installed. "
            "Run `pip install -r requirements.txt`."
        )

    if name not in ENGINES:
        raise EngineError(f"Unknown engine '{name}'. Choose from {list(ENGINES)}.")
    engine = ENGINES[name]()
    if not engine.available():
        raise EngineError(
            f"Engine '{name}' is selected but its dependency is not installed."
        )
    return engine


def available_engines() -> list[str]:
    """List engines whose dependencies are importable right now."""
    return [name for name, cls in ENGINES.items() if cls.available()]
