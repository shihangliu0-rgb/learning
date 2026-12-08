"""Open an existing file with the operating system's default application."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


class FileOpenError(RuntimeError):
    """Raised when a file cannot be handed to the system's default app."""


def open_with_default_app(file_path: str | Path) -> None:
    path = Path(file_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"文件当前无法访问：{path}")

    try:
        if os.name == "nt":
            # Windows-only API. Keep the actual source path unchanged.
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)], close_fds=True)
        else:
            subprocess.Popen(["xdg-open", str(path)], close_fds=True)
    except OSError as exc:
        raise FileOpenError(f"无法调用系统默认程序打开文件：{exc}") from exc
