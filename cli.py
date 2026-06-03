"""Command-line interface for RhythmBeatDetection.

Examples
--------
Analyse a folder and print JSON::

    python cli.py analyze ./tracks/*.wav

Analyse and actually rename files on disk (in place)::

    python cli.py analyze ./tracks/*.wav --rename

Copy renamed files into another folder instead of renaming in place::

    python cli.py analyze ./tracks/*.wav --rename --outdir ./renamed
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import sys

from rhythm_beat_detection import __version__
from rhythm_beat_detection.analysis import analyze_file
from rhythm_beat_detection.engines import EngineError, available_engines


def _expand(patterns: list[str]) -> list[str]:
    files: list[str] = []
    for pattern in patterns:
        matched = glob.glob(pattern)
        files.extend(matched if matched else [pattern])
    return [f for f in files if os.path.isfile(f)]


def cmd_analyze(args: argparse.Namespace) -> int:
    files = _expand(args.files)
    if not files:
        print("No matching files.", file=sys.stderr)
        return 2

    summaries = []
    for path in files:
        try:
            result = analyze_file(
                path,
                engine=args.engine,
                min_fade_seconds=args.min_fade,
                max_trailing_silence=args.max_trailing_silence,
                bpm_digits=args.digits,
                separator=args.separator,
            )
        except EngineError as exc:
            print(f"[error] {path}: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # noqa: BLE001
            print(f"[skip] {path}: {exc}", file=sys.stderr)
            continue

        summaries.append(result.summary())

        if not args.json:
            tag = result.bpm_tag
            fade = "OK" if result.fades.fade_out_ok else "FAIL"
            print(
                f"{os.path.basename(path)}  "
                f"BPM={result.bpm:6.1f}  tag={tag}  "
                f"fade-out={fade}({result.fades.fade_out_seconds:.1f}s)  "
                f"-> {os.path.basename(result.suggested_filename)}"
            )
            for w in result.warnings:
                print(f"    ! {w}")

        if args.rename:
            dst = result.suggested_filename
            if args.outdir:
                os.makedirs(args.outdir, exist_ok=True)
                dst = os.path.join(args.outdir, os.path.basename(dst))
                shutil.copy2(path, dst)
            else:
                os.rename(path, dst)
            if not args.json:
                print(f"    renamed -> {dst}")

    if args.json:
        print(json.dumps(summaries, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rhythm-beat-detection",
        description="BPM / beat / fade analysis and BPM-based renaming.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    a = sub.add_parser("analyze", help="Analyse one or more audio files.")
    a.add_argument("files", nargs="+", help="Audio files or glob patterns.")
    a.add_argument(
        "--engine",
        default="auto",
        choices=["auto"] + available_engines() + ["essentia", "librosa"],
        help="Analysis back-end (default: auto).",
    )
    a.add_argument("--min-fade", type=float, default=3.0, help="Min fade-out seconds.")
    a.add_argument(
        "--max-trailing-silence",
        type=float,
        default=5.0,
        help="Warn if trailing silence exceeds this many seconds (default 5).",
    )
    a.add_argument("--digits", type=int, default=3, help="BPM tag zero-padding width.")
    a.add_argument("--separator", default="_", help="Separator before the BPM tag.")
    a.add_argument("--rename", action="store_true", help="Apply the suggested rename.")
    a.add_argument("--outdir", help="Copy renamed files here instead of in-place rename.")
    a.add_argument("--json", action="store_true", help="Emit JSON only.")
    a.set_defaults(func=cmd_analyze)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
