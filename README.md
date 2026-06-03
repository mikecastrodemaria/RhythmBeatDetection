# 🥁 RhythmBeatDetection

A small **Streamlit** app + **CLI** that analyses audio files for **BPM / beat
positions**, runs extra **end-of-track quality checks** (fade-out, fade-in,
edge silence, tempo stability), and **renames** tracks with the detected tempo:

```
Daft Punk - Aerodynamic.wav   ->   Daft Punk - Aerodynamic_128bpm.wav
```

Beat detection follows the official Essentia tutorial
[*Beat detection and BPM estimation*](https://essentia.upf.edu/tutorial_rhythm_beatdetection.html),
using `RhythmExtractor2013(method="multifeature")`. A pure-Python **librosa
fallback** is included so the tool still runs where Essentia is awkward to
install.

---

## Features

| Analysis | What you get |
|---|---|
| **BPM** | Estimated tempo + a `128bpm` style tag (zero-padded). |
| **Beats** | Beat positions (seconds), beat count, inter-beat intervals. |
| **Confidence** | Essentia's multifeature confidence (0–5.32), labelled low/medium/high. |
| **Tempo stability** | Two strongest tempo peaks (`BpmHistogramDescriptors`) + BPM std-dev. |
| **Fade-out** ✅ | Detected automatically — flags tracks whose fade-out is **shorter than 3 s** (configurable). |
| **Fade-in** | Length of any fade-in at the start. |
| **Edge silence** | Leading / trailing silence, so you can trim before release. |
| **Renaming** | Suggested filename + batch ZIP download (UI) or in-place rename (CLI). |

### Why the extra checks?

You asked specifically about a **fade-out of at least 3 seconds at the end** —
that's the headline check (`fade_out_ok`). The other envelope-based analyses
(fade-in, trailing/leading silence, tempo stability) reuse the same signal and
are cheap, common pre-release QA items for DJs and labels, so they're bundled
in. All thresholds are adjustable in the sidebar / CLI flags.

---

## Install

```bash
git clone https://github.com/<your-user>/RhythmBeatDetection.git
cd RhythmBeatDetection
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

> **Essentia note.** On macOS/Windows the Essentia wheel can be finicky. If
> `pip install essentia` fails, the app automatically uses the **librosa**
> engine (also in `requirements.txt`) — no extra steps needed. To force a
> specific engine, use the sidebar selector or `--engine librosa`.

---

## Run the Streamlit app

```bash
streamlit run app.py        # or ./start.sh  /  start.bat
```

The app has **two modes**:

* **📤 Upload (drag & drop)** — drop one or many files at once (true batch).
  You get the metrics, fade/silence verdict and warnings per file, plus a button
  to download renamed *copies* as a ZIP. Browser uploads are temporary copies,
  so your original files are **not** modified in this mode.
* **📁 Local folder (rename on disk)** — type a folder path on this machine.
  Every audio file is analysed in batch, shown in a summary table, and can be
  **renamed for real on disk** — either in place (`track.wav` → `track_128bpm.wav`)
  or copied into a `renamed/` sub-folder. This is the effective rename.

Sidebar controls: engine, **minimum fade-out** (default 3 s), **max trailing
silence** (default 5 s — tracks above it are flagged), BPM tag width and
separator.

---

## CLI

```bash
# Analyse and print a report
python cli.py analyze "tracks/*.wav"

# Machine-readable
python cli.py analyze "tracks/*.flac" --json

# Rename files in place (e.g. track.wav -> track_128bpm.wav)
python cli.py analyze "tracks/*.wav" --rename

# Copy renamed files into ./renamed instead of touching originals
python cli.py analyze "tracks/*.wav" --rename --outdir renamed

# Tweak the rules
python cli.py analyze song.mp3 --min-fade 4 --max-trailing-silence 5 \
    --digits 3 --separator _ --engine librosa
```

Example output:

```
my_track.wav  BPM= 128.0  tag=128bpm  fade-out=OK(4.2s)  -> my_track_128bpm.wav
short.wav     BPM=  90.0  tag=090bpm  fade-out=FAIL(0.0s) -> short_090bpm.wav
    ! No fade-out detected at the end of the track.
```

---

## Use as a library

```python
from rhythm_beat_detection import analyze_file

r = analyze_file("song.flac", min_fade_seconds=3.0)
print(r.bpm, r.bpm_tag, r.suggested_filename)
print(r.fades.fade_out_ok, r.fades.fade_out_seconds)
print(r.summary())          # JSON-serialisable dict
```

---

## Project layout

```
RhythmBeatDetection/
├── app.py                       # Streamlit UI
├── cli.py                       # Command-line interface
├── rhythm_beat_detection/
│   ├── analysis.py              # high-level analyze_file()
│   ├── engines.py               # Essentia + librosa back-ends
│   ├── fades.py                 # fade-out / fade-in / silence detection
│   └── renamer.py               # *_128bpm filename builder
├── tests/test_core.py           # pure-numpy unit tests (no audio libs needed)
├── .github/workflows/ci.yml     # GitHub Actions
├── .streamlit/config.toml
├── requirements.txt
├── LICENSE
└── README.md
```

---

## Tests

```bash
pip install pytest numpy
pytest -q
```

The core tests (renaming + fade detection on synthetic signals) need only
numpy, so CI stays fast and doesn't download Essentia.

---

## How BPM detection works (reference)

```python
import essentia.standard as es

audio = es.MonoLoader(filename="song.wav", sampleRate=44100)()
bpm, beats, beats_confidence, _, beats_intervals = \
    es.RhythmExtractor2013(method="multifeature")(audio)
```

See the [Essentia tutorial](https://essentia.upf.edu/tutorial_rhythm_beatdetection.html).

---

## License

MIT — see [LICENSE](LICENSE).
