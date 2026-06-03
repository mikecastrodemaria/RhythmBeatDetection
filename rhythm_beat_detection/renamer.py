"""Build filenames that embed the detected BPM.

The convention requested for this project is a zero-padded, 3-digit BPM tag,
e.g. ``128`` -> ``128bpm`` and ``90`` -> ``090bpm``. The tag is inserted just
before the file extension::

    "Daft Punk - Aerodynamic.wav"  ->  "Daft Punk - Aerodynamic_128bpm.wav"
"""

from __future__ import annotations

import re
from pathlib import Path

# Matches an existing BPM tag like ``_128bpm`` or ``-090BPM`` so we can replace
# it instead of stacking a second one on re-runs.
_BPM_TAG_RE = re.compile(r"[ _\-]*\d{2,3}\s*bpm", re.IGNORECASE)


def format_bpm_tag(bpm: float, digits: int = 3) -> str:
    """Return the zero-padded BPM tag, e.g. ``128bpm`` or ``090bpm``."""
    value = int(round(bpm))
    return f"{value:0{digits}d}bpm"


def build_bpm_filename(
    filename: str,
    bpm: float,
    separator: str = "_",
    digits: int = 3,
    replace_existing: bool = True,
) -> str:
    """Return ``filename`` with the BPM tag inserted before the extension.

    Only the file name is changed; any directory part of ``filename`` is
    preserved. If a BPM tag is already present it is replaced (unless
    ``replace_existing`` is ``False``).
    """
    path = Path(filename)
    stem = path.stem
    suffix = path.suffix

    if replace_existing:
        stem = _BPM_TAG_RE.sub("", stem).rstrip(" _-")

    tag = format_bpm_tag(bpm, digits=digits)
    new_name = f"{stem}{separator}{tag}{suffix}"
    if path.parent != Path("."):
        return str(path.parent / new_name)
    return new_name
