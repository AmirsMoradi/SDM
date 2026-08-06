"""Safe destination and temporary-file helpers."""

from __future__ import annotations

import re
from pathlib import Path

INVALID_WINDOWS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def sanitize_filename(name: str, fallback: str = "download") -> str:
    candidate = INVALID_WINDOWS.sub("_", Path(name).name).strip(" .")
    if not candidate:
        candidate = fallback
    stem = Path(candidate).stem
    if stem.upper() in RESERVED:
        candidate = f"_{candidate}"
    return candidate[:240]


def unique_path(directory: Path, filename: str) -> Path:
    directory = directory.resolve()
    safe = sanitize_filename(filename)
    candidate = directory / safe
    index = 1
    while candidate.exists():
        suffixes = "".join(Path(safe).suffixes)
        stem = safe[: -len(suffixes)] if suffixes else safe
        candidate = directory / f"{stem} ({index}){suffixes}"
        index += 1
    if candidate.parent.resolve() != directory:
        raise ValueError("Destination escaped the selected directory")
    return candidate


def segment_path(base: Path, index: int) -> Path:
    return base.with_name(f"{base.name}.{index:03d}.seg")
