"""Streaming SHA-256 duplicate detection without deleting or moving files."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from database.models import FileRecord


class ScanCancelled(Exception):
    """Internal signal used to stop a long hash operation cooperatively."""


@dataclass(frozen=True)
class DuplicateGroup:
    sha256: str
    files: tuple[FileRecord, ...]


@dataclass
class DuplicateScanResult:
    groups: list[DuplicateGroup] = field(default_factory=list)
    hashes_by_file_id: dict[int, str] = field(default_factory=dict)
    skipped_paths: list[str] = field(default_factory=list)
    checked_files: int = 0
    processed_bytes: int = 0
    total_bytes: int = 0
    cancelled: bool = False


def calculate_sha256(
    file_path: str | os.PathLike[str],
    *,
    cancel_event: Event | None = None,
    chunk_size: int = 1024 * 1024,
    chunk_callback: Callable[[int], None] | None = None,
) -> str:
    """Hash a file in bounded memory, optionally reporting each read chunk."""

    digest = hashlib.sha256()
    with Path(file_path).open("rb") as stream:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise ScanCancelled
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
            if chunk_callback is not None:
                chunk_callback(len(chunk))
    return digest.hexdigest()


def find_duplicate_groups(
    files: list[FileRecord],
    *,
    cancel_event: Event | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> DuplicateScanResult:
    """Hash accessible files with repeated sizes and group matching digests.

    File size is a safe pre-filter: identical byte content must have identical
    sizes. SHA-256 is still used as the final equality check. No file is changed.
    """

    result = DuplicateScanResult()
    by_size: dict[int, list[tuple[FileRecord, Path, int]]] = defaultdict(list)
    for record in files:
        if cancel_event is not None and cancel_event.is_set():
            result.cancelled = True
            return result
        path = Path(record.path)
        try:
            if not path.is_file():
                result.skipped_paths.append(record.path)
                continue
            current_size = path.stat().st_size
            by_size[current_size].append((record, path, current_size))
        except OSError:
            result.skipped_paths.append(record.path)

    candidates = [
        entry
        for same_size in by_size.values()
        if len(same_size) > 1
        for entry in same_size
    ]
    result.total_bytes = sum(size for _record, _path, size in candidates)
    hashes: dict[str, list[FileRecord]] = defaultdict(list)
    processed = 0

    for record, path, _size in candidates:
        if cancel_event is not None and cancel_event.is_set():
            result.cancelled = True
            break

        def on_chunk(byte_count: int, current_name: str = path.name) -> None:
            nonlocal processed
            processed += byte_count
            result.processed_bytes = processed
            if progress_callback is not None:
                progress_callback(processed, result.total_bytes, current_name)

        try:
            sha256 = calculate_sha256(
                path,
                cancel_event=cancel_event,
                chunk_callback=on_chunk,
            )
        except ScanCancelled:
            result.cancelled = True
            break
        except OSError:
            result.skipped_paths.append(str(path))
            continue

        result.checked_files += 1
        result.hashes_by_file_id[record.id] = sha256
        hashes[sha256].append(record)

    result.groups = [
        DuplicateGroup(sha256, tuple(group))
        for sha256, group in hashes.items()
        if len(group) > 1
    ]
    return result
