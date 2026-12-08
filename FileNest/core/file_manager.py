"""File import, metadata collection, status checks and safe relinking."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core.file_checker import is_file_available
from core.file_opener import open_with_default_app
from database.db_manager import (
    DatabaseError,
    DatabaseManager,
    DuplicatePathError,
)
from database.models import FileRecord


def _timestamp(value: float) -> str:
    return datetime.fromtimestamp(value).astimezone().isoformat(timespec="seconds")


def _path_details(raw_path: str | os.PathLike[str]) -> tuple[Path, str, str, os.stat_result]:
    candidate = Path(raw_path).expanduser()
    if not candidate.exists():
        raise FileNotFoundError(f"找不到文件：{candidate}")
    if not candidate.is_file():
        raise ValueError(f"只能导入文件，不能导入文件夹：{candidate}")

    stat = candidate.stat()
    # abspath normalizes relative paths; normcase folds case on Windows only.
    # Do not resolve symlinks: two user-visible paths remain distinct records.
    full_path = os.path.abspath(os.fspath(candidate))
    key = os.path.normcase(os.path.normpath(full_path))
    return candidate, full_path, key, stat


@dataclass
class ImportBatchResult:
    imported: list[FileRecord] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    failures: list[tuple[str, str]] = field(default_factory=list)


class FileManager:
    """Application-level file operations; source files are never moved here."""

    def __init__(self, database: DatabaseManager) -> None:
        self.database = database

    def import_paths(self, paths: list[str | os.PathLike[str]]) -> ImportBatchResult:
        """Try each path independently so one failure does not stop a batch."""

        result = ImportBatchResult()
        for raw_path in paths:
            display_path = os.fspath(raw_path)
            try:
                record = self.import_one(raw_path)
                result.imported.append(record)
            except DuplicatePathError:
                result.duplicates.append(display_path)
            except (OSError, ValueError, DatabaseError) as exc:
                result.failures.append((display_path, str(exc)))
        return result

    def import_one(self, raw_path: str | os.PathLike[str]) -> FileRecord:
        candidate, full_path, path_key, stat = _path_details(raw_path)
        file_id = self.database.add_file(
            name=candidate.name,
            path=full_path,
            path_key=path_key,
            extension=candidate.suffix.lower(),
            size=stat.st_size,
            modified_at=_timestamp(stat.st_mtime),
            imported_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        )
        record = self.database.get_file(file_id)
        if record is None:
            raise DatabaseError("文件已登记，但读取记录失败。")
        return record

    def open_file(self, file_id: int) -> FileRecord:
        record = self.database.get_file(file_id)
        if record is None:
            raise KeyError("文件记录不存在或已被移除。")
        open_with_default_app(record.path)
        self.database.record_open(file_id)
        updated = self.database.get_file(file_id)
        return updated or record

    def move_source_to_trash(
        self,
        file_id: int,
        trash_handler: Callable[[str], None] | None = None,
    ) -> FileRecord:
        """Move an existing source to the OS trash, but do not remove its DB row.

        The UI must obtain explicit confirmation before calling this method.
        Keeping the database deletion as a separate step makes failures easier
        to recover from and keeps the two operations unmistakably distinct.
        ``trash_handler`` is injectable for tests; normal use imports send2trash.
        """

        record = self.database.get_file(file_id)
        if record is None:
            raise KeyError("文件记录不存在。")
        if not is_file_available(record.path):
            raise FileNotFoundError(f"源文件当前不存在，不能移入回收站：{record.path}")
        if trash_handler is None:
            from send2trash import send2trash

            trash_handler = send2trash
        trash_handler(record.path)
        return record

    def check_path(self, file_id: int) -> bool:
        """Refresh one record's availability without removing it."""

        record = self.database.get_file(file_id)
        if record is None:
            raise KeyError("文件记录不存在。")
        available = is_file_available(record.path)
        self.database.update_file_status(
            file_id, "normal" if available else "unavailable"
        )
        return available

    def relink(self, file_id: int, new_path: str | os.PathLike[str]) -> FileRecord:
        """Point an existing record at a validated replacement path."""

        candidate, full_path, path_key, stat = _path_details(new_path)
        self.database.relink_file(
            file_id,
            name=candidate.name,
            path=full_path,
            path_key=path_key,
            extension=candidate.suffix.lower(),
            size=stat.st_size,
            modified_at=_timestamp(stat.st_mtime),
        )
        record = self.database.get_file(file_id)
        if record is None:
            raise DatabaseError("路径已更新，但读取文件记录失败。")
        return record
