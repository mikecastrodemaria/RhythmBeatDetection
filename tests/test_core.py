"""Unit tests that do not require Essentia/librosa.

The renamer is pure string logic, and the fade analyser works on a synthetic
numpy signal, so these run anywhere numpy is installed.
"""

import numpy as np

from rhythm_beat_detection.fades import analyze_fades
from rhythm_beat_detection.renamer import build_bpm_filename, format_bpm_tag


def test_format_bpm_tag_zero_padded():
    assert format_bpm_tag(128) == "128bpm"
    assert format_bpm_tag(90) == "090bpm"
    assert format_bpm_tag(128.6) == "129bpm"  # rounds


def test_build_bpm_filename_inserts_before_extension():
    assert build_bpm_filename("track.wav", 128) == "track_128bpm.wav"


def test_build_bpm_filename_replaces_existing_tag():
    out = build_bpm_filename("track_120bpm.wav", 128)
    assert out == "track_128bpm.wav"


def test_build_bpm_filename_preserves_directory():
    out = build_bpm_filename("music/sub/track.flac", 90)
    assert out == "music/sub/track_090bpm.flac"


def _make_signal(sr, body_s, fade_s, tail_silence_s=0.2):
    body = (np.random.rand(int(sr * body_s)) * 2 - 1) * 0.8
    n_fade = int(sr * fade_s)
    fade = (np.random.rand(n_fade) * 2 - 1) * 0.8 * np.linspace(1.0, 0.0, n_fade)
    tail = np.zeros(int(sr * tail_silence_s))
    return np.concatenate([body, fade, tail]).astype(np.float32)


def test_fade_out_detected_when_long_enough():
    sr = 44100
    sig = _make_signal(sr, body_s=5.0, fade_s=4.0)
    report = analyze_fades(sig, sr, min_fade_seconds=3.0)
    assert report.has_fade_out
    assert report.fade_out_ok
    assert report.fade_out_seconds >= 3.0


def test_fade_out_flagged_when_too_short():
    sr = 44100
    sig = _make_signal(sr, body_s=5.0, fade_s=1.0)
    report = analyze_fades(sig, sr, min_fade_seconds=3.0)
    assert not report.fade_out_ok


def test_no_fade_out_on_hard_cut():
    sr = 44100
    body = (np.random.rand(int(sr * 5.0)) * 2 - 1) * 0.8
    report = analyze_fades(body.astype(np.float32), sr, min_fade_seconds=3.0)
    assert not report.has_fade_out


def test_real_trailing_silence_is_detected():
    sr = 44100
    body = (np.random.rand(int(sr * 5.0)) * 2 - 1) * 0.8
    silence = np.zeros(int(sr * 8.0))  # 8 s of true silence at the end
    sig = np.concatenate([body, silence]).astype(np.float32)
    report = analyze_fades(sig, sr)
    assert report.trailing_silence_seconds > 5.0


def test_quiet_track_not_flagged_as_silence():
    # A quietly-mastered but continuous track must not read as one long silence
    # (this is the bug that produced "trailing silence: 144 s").
    sr = 44100
    quiet = ((np.random.rand(int(sr * 10.0)) * 2 - 1) * 0.05).astype(np.float32)
    report = analyze_fades(quiet, sr)
    assert report.trailing_silence_seconds < 1.0
