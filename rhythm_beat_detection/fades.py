"""Envelope-based analysis: fade-in, fade-out and edge silence.

These checks operate purely on the mono signal returned by the engine, so they
work the same whether the audio came from Essentia or librosa.

The fade-out check answers the practical question asked by DJs / mastering:
*"does the track end with a real fade-out, and is it at least N seconds long?"*
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Reference threshold (in dBFS) below which we treat a frame as effectively
# silent. -50 dBFS is a common practical noise floor for produced music.
SILENCE_DB = -50.0
# A frame is part of the "body" of the track when it is within this many dB of
# the loudest part of the signal.
BODY_DROP_DB = 6.0


@dataclass
class FadeReport:
    has_fade_out: bool
    fade_out_seconds: float
    fade_out_ok: bool  # fade_out_seconds >= min_fade_seconds
    min_fade_seconds: float

    has_fade_in: bool
    fade_in_seconds: float

    trailing_silence_seconds: float
    leading_silence_seconds: float

    duration_seconds: float

    def as_dict(self) -> dict:
        return {
            "has_fade_out": self.has_fade_out,
            "fade_out_seconds": round(self.fade_out_seconds, 3),
            "fade_out_ok": self.fade_out_ok,
            "min_fade_seconds": self.min_fade_seconds,
            "has_fade_in": self.has_fade_in,
            "fade_in_seconds": round(self.fade_in_seconds, 3),
            "trailing_silence_seconds": round(self.trailing_silence_seconds, 3),
            "leading_silence_seconds": round(self.leading_silence_seconds, 3),
            "duration_seconds": round(self.duration_seconds, 3),
        }


def _rms_envelope_db(
    audio: np.ndarray, sample_rate: int, hop_ms: float = 25.0
) -> tuple[np.ndarray, float]:
    """Return (frame dBFS array, hop in seconds)."""
    hop = max(1, int(sample_rate * hop_ms / 1000.0))
    n_frames = max(1, len(audio) // hop)
    trimmed = audio[: n_frames * hop].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(np.square(trimmed.astype(np.float64)), axis=1))
    # Avoid log(0); reference full-scale = 1.0.
    db = 20.0 * np.log10(np.maximum(rms, 1e-7))
    return db, hop / sample_rate


def _smooth(values: np.ndarray, window: int) -> np.ndarray:
    """Centered moving average; tames frame-to-frame RMS jitter."""
    if window <= 1 or values.size < window:
        return values
    kernel = np.ones(window) / window
    return np.convolve(values, kernel, mode="same")


def analyze_fades(
    audio: np.ndarray,
    sample_rate: int,
    min_fade_seconds: float = 3.0,
    silence_db: float = SILENCE_DB,
) -> FadeReport:
    """Detect fade-out / fade-in and edge silence on a mono signal."""
    duration = len(audio) / float(sample_rate) if sample_rate else 0.0

    if len(audio) == 0:
        return FadeReport(
            has_fade_out=False,
            fade_out_seconds=0.0,
            fade_out_ok=False,
            min_fade_seconds=min_fade_seconds,
            has_fade_in=False,
            fade_in_seconds=0.0,
            trailing_silence_seconds=0.0,
            leading_silence_seconds=0.0,
            duration_seconds=0.0,
        )

    db, hop_s = _rms_envelope_db(audio, sample_rate)
    smooth_window = max(1, int(round(0.225 / hop_s)))  # ~225 ms
    sdb = _smooth(db, smooth_window)
    peak_db = float(np.percentile(db, 95))  # robust "loud" reference
    body_level = float(np.percentile(sdb, 90))  # sustained full-level reference
    # Silence floor is relative to the track's own level: a frame is "silence"
    # only if it is far below the loud parts. This avoids treating a quietly
    # mastered (but musically present) track as one long silence — which is what
    # produced bogus values like "trailing silence: 144 s".
    silence_floor = min(silence_db, peak_db - 45.0)
    voiced = db > silence_floor  # frames that carry actual sound

    # ---- edge silence ----------------------------------------------------- #
    voiced_idx = np.flatnonzero(voiced)
    if voiced_idx.size == 0:
        leading_silence = trailing_silence = duration
        first_sound = last_sound = 0
    else:
        first_sound = int(voiced_idx[0])
        last_sound = int(voiced_idx[-1])
        leading_silence = first_sound * hop_s
        trailing_silence = (len(db) - 1 - last_sound) * hop_s

    # ---- fade-out --------------------------------------------------------- #
    # The fade-out is the trailing decay: from the last moment the (smoothed)
    # envelope sat at full "body" level, down to the last audible frame.
    # The knee is where the level last touched body level (within KNEE_DB).
    KNEE_DB = 1.5
    fade_out_seconds = 0.0
    has_fade_out = False
    if voiced_idx.size:
        at_body = np.flatnonzero(sdb[: last_sound + 1] >= body_level - KNEE_DB)
        if at_body.size:
            knee = int(at_body[-1])
            span_seconds = (last_sound - knee) * hop_s
            region = sdb[knee : last_sound + 1]
            # A fade-out is a sustained, mostly-monotone decay toward silence —
            # not a single abrupt cut.
            decreasing_ratio = (
                float(np.mean(np.diff(region) <= 0.3)) if region.size > 1 else 0.0
            )
            drops_to_silence = db[last_sound] <= silence_floor + 15.0
            ends_near_track_end = (len(db) - 1 - last_sound) * hop_s <= 1.0
            if (
                span_seconds >= 0.5
                and decreasing_ratio >= 0.6
                and drops_to_silence
                and ends_near_track_end
            ):
                has_fade_out = True
                fade_out_seconds = span_seconds

    # ---- fade-in ---------------------------------------------------------- #
    fade_in_seconds = 0.0
    has_fade_in = False
    if voiced_idx.size:
        at_body = np.flatnonzero(sdb[first_sound:] >= body_level - KNEE_DB)
        if at_body.size:
            knee = first_sound + int(at_body[0])
            span_seconds = (knee - first_sound) * hop_s
            region = sdb[first_sound : knee + 1]
            increasing_ratio = (
                float(np.mean(np.diff(region) >= -0.3)) if region.size > 1 else 0.0
            )
            if span_seconds >= 0.3 and increasing_ratio >= 0.6:
                has_fade_in = True
                fade_in_seconds = span_seconds

    return FadeReport(
        has_fade_out=has_fade_out,
        fade_out_seconds=fade_out_seconds,
        fade_out_ok=has_fade_out and fade_out_seconds >= min_fade_seconds,
        min_fade_seconds=min_fade_seconds,
        has_fade_in=has_fade_in,
        fade_in_seconds=fade_in_seconds,
        trailing_silence_seconds=trailing_silence,
        leading_silence_seconds=leading_silence,
        duration_seconds=duration,
    )
