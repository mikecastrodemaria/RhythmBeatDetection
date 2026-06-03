"""Streamlit UI for RhythmBeatDetection.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import io
import os
import tempfile
import zipfile

import numpy as np
import streamlit as st

from rhythm_beat_detection import __version__
from rhythm_beat_detection.analysis import analyze_file
from rhythm_beat_detection.engines import EngineError, available_engines
from rhythm_beat_detection.renamer import build_bpm_filename

st.set_page_config(
    page_title="RhythmBeatDetection",
    page_icon="🥁",
    layout="wide",
)

SUPPORTED = ["wav", "flac", "mp3", "ogg", "aiff", "aif", "m4a"]


def _save_upload(uploaded) -> str:
    suffix = os.path.splitext(uploaded.name)[1] or ".wav"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp.write(uploaded.getbuffer())
    tmp.flush()
    tmp.close()
    return tmp.name


def _metric_row(result):
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("BPM", f"{result.bpm:.1f}", help="Estimated tempo")
    c2.metric("BPM tag", result.bpm_tag)
    conf = result.beats_confidence
    c3.metric(
        "Confidence",
        "n/a" if np.isnan(conf) else f"{conf:.2f}",
        help="Essentia multifeature confidence (0–5.32).",
    )
    c4.metric("Duration", f"{result.duration_seconds:.1f}s")


def _fade_block(result):
    f = result.fades
    st.subheader("End-of-track checks")
    c1, c2, c3 = st.columns(3)
    if f.fade_out_ok:
        c1.success(f"Fade-out OK · {f.fade_out_seconds:.1f}s")
    elif f.has_fade_out:
        c1.warning(f"Short fade-out · {f.fade_out_seconds:.1f}s")
    else:
        c1.error("No fade-out detected")
    c2.metric("Fade-in", f"{f.fade_in_seconds:.1f}s" if f.has_fade_in else "none")
    c3.metric("Trailing silence", f"{f.trailing_silence_seconds:.2f}s")

    st.caption(
        f"Rule: fade-out must be ≥ {f.min_fade_seconds:.0f}s. "
        f"Leading silence: {f.leading_silence_seconds:.2f}s."
    )


def main():
    st.title("🥁 RhythmBeatDetection")
    st.caption(
        f"v{__version__} · BPM & beat detection (Essentia RhythmExtractor2013) "
        "+ fade / silence analysis + BPM-based renaming."
    )

    engines = available_engines()
    with st.sidebar:
        st.header("Settings")
        if not engines:
            st.error(
                "No analysis engine available.\n\n"
                "Install one of:\n"
                "`pip install essentia` (reference)\n"
                "`pip install librosa` (fallback)."
            )
        engine_choice = st.selectbox(
            "Engine",
            options=["auto"] + engines,
            help="Essentia is the reference engine; librosa is a pure-Python fallback.",
        )
        min_fade = st.slider(
            "Minimum fade-out (seconds)",
            min_value=0.0,
            max_value=10.0,
            value=3.0,
            step=0.5,
        )
        digits = st.selectbox("BPM tag width", options=[2, 3], index=1)
        separator = st.text_input("Tag separator", value="_", max_chars=3)
        st.divider()
        st.markdown(
            "[Essentia tutorial]"
            "(https://essentia.upf.edu/tutorial_rhythm_beatdetection.html)"
        )

    uploaded_files = st.file_uploader(
        "Drop one or more audio files",
        type=SUPPORTED,
        accept_multiple_files=True,
    )

    if not uploaded_files:
        st.info("Upload audio to start. Results appear below; "
                "renamed copies can be downloaded as a ZIP.")
        return

    if not engines:
        return

    results = []
    rename_pairs = []  # (new_name, original tmp path)
    progress = st.progress(0.0, text="Analysing…")

    for i, uploaded in enumerate(uploaded_files, start=1):
        tmp_path = _save_upload(uploaded)
        try:
            result = analyze_file(
                tmp_path,
                engine=engine_choice,
                min_fade_seconds=min_fade,
                bpm_digits=int(digits),
                separator=separator or "_",
            )
        except EngineError as exc:
            st.error(f"{uploaded.name}: {exc}")
            continue
        except Exception as exc:  # noqa: BLE001 - surface any decode error
            st.error(f"{uploaded.name}: failed to analyse ({exc}).")
            continue

        new_name = build_bpm_filename(
            uploaded.name,
            result.bpm,
            separator=separator or "_",
            digits=int(digits),
        )
        results.append((uploaded, result, new_name))
        rename_pairs.append((new_name, tmp_path))
        progress.progress(i / len(uploaded_files), text=f"Analysed {uploaded.name}")

    progress.empty()

    for uploaded, result, new_name in results:
        with st.container(border=True):
            st.markdown(f"### {uploaded.name}")
            _metric_row(result)
            st.markdown(
                f"**Suggested name:** `{os.path.basename(new_name)}`  "
                f"· engine: `{result.engine}`"
            )
            _fade_block(result)

            if result.tempo_stability:
                with st.expander("Tempo stability"):
                    st.json(result.tempo_stability)

            if result.warnings:
                for w in result.warnings:
                    st.warning(w)
            else:
                st.success("No issues flagged.")

            if result.raw is not None and result.raw.beats.size:
                with st.expander("Beat positions (seconds)"):
                    st.write(np.round(result.raw.beats, 3).tolist())

            with st.expander("Raw JSON"):
                st.json(result.summary())

    # ---- batch download of renamed copies -------------------------------- #
    if rename_pairs:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for new_name, src_path in rename_pairs:
                zf.write(src_path, arcname=os.path.basename(new_name))
        buffer.seek(0)
        st.download_button(
            "⬇️ Download renamed copies (ZIP)",
            data=buffer,
            file_name="rhythm_beat_detection_renamed.zip",
            mime="application/zip",
        )

    # cleanup temp files
    for _, src_path in rename_pairs:
        try:
            os.unlink(src_path)
        except OSError:
            pass


if __name__ == "__main__":
    main()
