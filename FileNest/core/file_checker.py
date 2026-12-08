"""Non-destructive helpers for checking a registered path."""

from __future__ import annotations

import os
from pathlib import Path


def is_file_available(file_path: str | os.PathLike[str]) -> bool:
    """Return whether the recorded path currently resolves to a regular file."""

    try:
        return Path(file_path).is_file()
    except (OSError, ValueError):
        return False
