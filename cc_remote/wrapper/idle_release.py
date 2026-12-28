"""What releasing an idle Claude process needs to remember and measure."""
from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

_LOW_MEMORY_RATIO = 0.2
_MEMINFO = Path("/proc/meminfo")


class IdleSelection(NamedTuple):
    """What a released session had selected, and its transcript at that moment."""

    model: str | None
    effort: str | None
    transcript: tuple[int, int] | None


def transcript_stamp(path: str | None) -> tuple[int, int] | None:
    """Size and mtime, to tell whether anyone else wrote the transcript."""
    try:
        status = os.stat(path) if path else None
    except OSError:
        return None
    return None if status is None else (status.st_size, status.st_mtime_ns)


def memory_is_low() -> bool:
    """Whether Linux reports under a fifth of physical memory as available."""
    try:
        values = dict(line.split(":", 1) for line in _MEMINFO.read_text().splitlines())
        available, total = (
            int(values[name].split()[0]) for name in ("MemAvailable", "MemTotal"))
    except (OSError, KeyError, ValueError, IndexError):
        return False
    return available < total * _LOW_MEMORY_RATIO
