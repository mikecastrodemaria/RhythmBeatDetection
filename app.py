"""Streamlit UI for RhythmBeatDetection.

Run with:  streamlit run app.py

Two modes:

* **Upload (drag & drop)** — drop one or many files; analyse in batch and
  download renamed *copies* as a ZIP. (Browser uploads are temporary copies, so
  the originals on your disk are never modified.)
* **Local folder** — point the app at a folder on this machine; analyse every
  audio file in batch and *actually rename them on disk* (in place, or into a
  ``renamed/`` sub-folder). This is what makes the BPM rename effective.
"""

from __future__ import annotations

import io
import os
import shutil
import tempfile
import zipfile

import numpy as np
import streamlit as st

from rhythm_beat_detection import __version__
from rhythm_beat_detection.analysis import analyze_file
from rhythm_beat_detection.engines import EngineError, available_engines
from rhythm_beat_detection.renamer import build_bpm_filename

st.set_page_config(page_title="RhythmBeatDetection", page_icon="🥁", layout="wide")

SUPPORTED = ["wav", "flac", "mp3", "ogg", "aiff", "aif", "m4a"]


# --------------------------------------------------------------------------- #
# Rendering helpers
# --------------------------------------------------------------------------- #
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
    # Trailing silence is highlighted because it is a common release blocker.
    max_tail = st.session_state.get("max_trailing_silence", 5.0)
    if f.trailing_silence_seconds > max_tail:
        c3.metric("Trailing silence", f"{f.trailing_silence_seconds:.1f}s", delta="over limit", delta_color="inverse")
    else:
        c3.metric("Trailing silence", f"{f.trailing_silence_seconds:.2f}s")
    st.caption(
        f"Rules: fade-out ≥ {f.min_fade_seconds:.0f}s · "
        f"trailing silence ≤ {max_tail:.0f}s. "
        f"Leading silence: {f.leading_silence_seconds:.2f}s."
    )


def _render_result(title: str, result, new_basename: str):
    with st.container(border=True):
        st.markdown(f"### {title}")
        _metric_row(result)
        st.markdown(
            f"**Suggested name:** `{new_basename}`  · engine: `{result.engine}`"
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


def _settings():
    return {
        "engine": st.session_state["engine"],
        "min_fade_seconds": st.session_state["min_fade"],
        "max_trailing_silence": st.session_state["max_trailing_silence"],
        "bpm_digits": int(st.session_state["digits"]),
        "separator": st.session_state["separator"] or "_",
    }


# --------------------------------------------------------------------------- #
# Mode: Upload (drag & drop)
# --------------------------------------------------------------------------- #
def mode_upload():
    st.info(
        "Drag & drop one or more files below. Originals on disk are **not** "
        "changed — you get a ZIP of renamed copies. To rename your real files, "
        "use the **Local folder** mode."
    )
    uploaded_files = st.file_uploader(
        "Drop audio files here (batch supported)",
        type=SUPPORTED,
        accept_multiple_files=True,
    )
    if not uploaded_files:
        return

    cfg = _settings()
    rename_pairs = []  # (new_name, tmp_path)
    progress = st.progress(0.0, text="Analysing…")
    for i, uploaded in enumerate(uploaded_files, start=1):
        tmp_path = _save_upload(uploaded)
        try:
            result = analyze_file(tmp_path, **cfg)
        except EngineError as exc:
            st.error(f"{uploaded.name}: {exc}")
            continue
        except Exception as exc:  # noqa: BLE001
            st.error(f"{uploaded.name}: failed to analyse ({exc}).")
            continue
        new_name = build_bpm_filename(
            uploaded.name, result.bpm,
            separator=cfg["separator"], digits=cfg["bpm_digits"],
        )
        _render_result(uploaded.name, result, os.path.basename(new_name))
        rename_pairs.append((new_name, tmp_path))
        progress.progress(i / len(uploaded_files), text=f"Analysed {uploaded.name}")
    progress.empty()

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
    for _, src_path in rename_pairs:
        try:
            os.unlink(src_path)
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# Mode: Local folder (effective rename on disk)
# --------------------------------------------------------------------------- #
def _scan_folder(folder: str, recursive: bool) -> list[str]:
    files: list[str] = []
    exts = {f".{e}" for e in SUPPORTED}
    if recursive:
        for root, _dirs, names in os.walk(folder):
            for n in names:
                if os.path.splitext(n)[1].lower() in exts:
                    files.append(os.path.join(root, n))
    else:
        for n in sorted(os.listdir(folder)):
            p = os.path.join(folder, n)
            if os.path.isfile(p) and os.path.splitext(n)[1].lower() in exts:
                files.append(p)
    return sorted(files)


def mode_folder():
    st.info(
        "Point at a folder **on this machine**. Files are analysed in batch and "
        "can be renamed **directly on disk** — this is the effective rename."
    )
    folder = st.text_input(
        "Folder path",
        value=st.session_state.get("last_folder", ""),
        placeholder="/Users/you/Music/tracks",
    )
    recursive = st.checkbox("Include sub-folders", value=False)

    if not folder:
        return
    if not os.path.isdir(folder):
        st.error("That path is not a folder.")
        return
    st.session_state["last_folder"] = folder

    files = _scan_folder(folder, recursive)
    st.write(f"Found **{len(files)}** audio file(s).")
    if not files:
        return

    if st.button("🔍 Analyse folder", type="primary"):
        cfg = _settings()
        analyzed = []
        progress = st.progress(0.0, text="Analysing…")
        for i, path in enumerate(files, start=1):
            try:
                result = analyze_file(path, **cfg)
            except EngineError as exc:
                st.error(f"{os.path.basename(path)}: {exc}")
                continue
            except Exception as exc:  # noqa: BLE001
                st.error(f"{os.path.basename(path)}: failed ({exc}).")
                continue
            new_path = build_bpm_filename(
                path, result.bpm,
                separator=cfg["separator"], digits=cfg["bpm_digits"],
            )
            analyzed.append(
                {
                    "path": path,
                    "new_path": new_path,
                    "result": result,
                }
            )
            progress.progress(i / len(files), text=f"Analysed {os.path.basename(path)}")
        progress.empty()
        st.session_state["folder_analyzed"] = analyzed

    analyzed = st.session_state.get("folder_analyzed")
    if not analyzed:
        return

    # Batch summary table
    rows = []
    for item in analyzed:
        r = item["result"]
        rows.append(
            {
                "file": os.path.basename(item["path"]),
                "BPM": round(r.bpm, 1),
                "tag": r.bpm_tag,
                "fade-out OK": r.fades.fade_out_ok,
                "trail.sil. (s)": round(r.fades.trailing_silence_seconds, 1),
                "warnings": len(r.warnings),
                "-> new name": os.path.basename(item["new_path"]),
            }
        )
    st.subheader("Batch summary")
    st.dataframe(rows, use_container_width=True, hide_index=True)

    # Effective rename controls
    st.subheader("Rename on disk")
    target = st.radio(
        "Where to write",
        ["Rename in place", "Copy into 'renamed/' sub-folder"],
        horizontal=True,
    )
    confirm = st.checkbox("I understand this will modify files on disk.")
    if st.button("✅ Apply rename", disabled=not confirm):
        copy_mode = target.startswith("Copy")
        outdir = os.path.join(folder, "renamed")
        if copy_mode:
            os.makedirs(outdir, exist_ok=True)
        done, errors = 0, []
        for item in analyzed:
            src, dst = item["path"], item["new_path"]
            try:
                if copy_mode:
                    dst = os.path.join(outdir, os.path.basename(dst))
                    shutil.copy2(src, dst)
                else:
                    if os.path.abspath(src) != os.path.abspath(dst):
                        os.rename(src, dst)
                done += 1
            except OSError as exc:
                errors.append(f"{os.path.basename(src)}: {exc}")
        st.success(f"Renamed {done} file(s)" + (f" into {outdir}" if copy_mode else " in place") + ".")
        for e in errors:
            st.error(e)
        # Force a fresh scan next time.
        st.session_state.pop("folder_analyzed", None)

    st.divider()
    st.caption("Per-file details:")
    for item in analyzed:
        _render_result(
            os.path.basename(item["path"]),
            item["result"],
            os.path.basename(item["new_path"]),
        )


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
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
                "Install one of:\n`pip install essentia` (reference)\n"
                "`pip install librosa` (fallback)."
            )
        st.session_state["engine"] = st.selectbox(
            "Engine", options=["auto"] + engines,
            help="Essentia is the reference engine; librosa is a pure-Python fallback.",
        )
        st.session_state["min_fade"] = st.slider(
            "Minimum fade-out (seconds)", 0.0, 10.0, 3.0, 0.5
        )
        st.session_state["max_trailing_silence"] = st.slider(
            "Max trailing silence (seconds)", 0.0, 15.0, 5.0, 0.5,
            help="Tracks with more trailing silence than this are flagged.",
        )
        st.session_state["digits"] = st.selectbox("BPM tag width", [2, 3], index=1)
        st.session_state["separator"] = st.text_input("Tag separator", value="_", max_chars=3)
        st.divider()
        st.markdown(
            "[Essentia tutorial]"
            "(https://essentia.upf.edu/tutorial_rhythm_beatdetection.html)"
        )

    if not engines:
        st.stop()

    mode = st.radio(
        "Input mode",
        ["📤 Upload (drag & drop)", "📁 Local folder (rename on disk)"],
        horizontal=True,
    )
    if mode.startswith("📤"):
        mode_upload()
    else:
        mode_folder()


if __name__ == "__main__":
    main()
