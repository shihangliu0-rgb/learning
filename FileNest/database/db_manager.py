"""SQLite initialization and access helpers for FileNest.

The connection is kept for the lifetime of the manager and protected by an
RLock. This gives the GUI a simple synchronous API while still allowing later
Qt worker threads to safely use the same manager one operation at a time.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import threading
from pathlib import Path
from typing import Final

from .models import Category, LibraryCounts

DEFAULT_CATEGORIES: Final[tuple[str, ...]] = (
    "学习资料",
    "编程代码",
    "实验报告",
    "图片素材",
    "视频音频",
    "工作文档",
    "压缩文件",
    "其他",
)
SCHEMA_VERSION: Final[int] = 1


class DatabaseError(RuntimeError):
    """Raised when FileNest cannot safely open or initialize its database."""


def get_app_data_dir() -> Path:
    """Return a writable, per-user data directory (never the install folder).

    ``FILENEST_DATA_DIR`` is a deliberate override useful for portable setups
    and tests. Without it, each operating system uses its conventional local
    application-data location.
    """

    override = os.environ.get("FILENEST_DATA_DIR")
    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        if not base:
            base = str(Path.home() / "AppData" / "Local")
        return Path(base) / "FileNest"

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "FileNest"

    base = os.environ.get("XDG_DATA_HOME")
    if not base:
        base = str(Path.home() / ".local" / "share")
    return Path(base) / "FileNest"


def get_default_database_path() -> Path:
    """Return the default SQLite database path for this user."""

    return get_app_data_dir() / "filenest.sqlite3"


class DatabaseManager:
    """Own and initialize FileNest's local SQLite database."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path).expanduser() if db_path else get_default_database_path()
        self._lock = threading.RLock()
        self._closed = False

        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._connection = sqlite3.connect(
                str(self.db_path),
                timeout=5.0,
                check_same_thread=False,
            )
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA busy_timeout = 5000")
            # WAL makes brief reads possible while a future worker writes a
            # scan result; it also keeps the database safe on normal shutdown.
            self._connection.execute("PRAGMA journal_mode = WAL")
        except (OSError, sqlite3.Error) as exc:
            connection = getattr(self, "_connection", None)
            if connection is not None:
                connection.close()
            raise DatabaseError(
                f"无法打开本地数据库：{self.db_path}\n{exc}"
            ) from exc

    def initialize(self) -> None:
        """Create the v1 schema and seed categories on first launch."""

        with self._lock:
            self._ensure_open()
            try:
                current_version = int(
                    self._connection.execute("PRAGMA user_version").fetchone()[0]
                )
                if current_version > SCHEMA_VERSION:
                    raise DatabaseError(
                        "这个数据库由较新版本的 FileNest 创建。"
                        "请使用较新版本打开，以免损坏数据。"
                    )
                if current_version == SCHEMA_VERSION:
                    return

                with self._connection:
                    # DDL is transactional in SQLite. Begin explicitly so a
                    # failed first-run setup cannot leave a half-created schema.
                    self._connection.execute("BEGIN IMMEDIATE")
                    self._connection.execute(
                        """
                        CREATE TABLE categories (
                            id   INTEGER PRIMARY KEY AUTOINCREMENT,
                            name TEXT NOT NULL COLLATE NOCASE UNIQUE
                        )
                        """
                    )
                    self._connection.execute(
                        """
                        CREATE TABLE baskets (
                            id         INTEGER PRIMARY KEY AUTOINCREMENT,
                            name       TEXT NOT NULL COLLATE NOCASE UNIQUE,
                            created_at TEXT NOT NULL
                        )
                        """
                    )
                    self._connection.execute(
                        """
                        CREATE TABLE files (
                            id            INTEGER PRIMARY KEY AUTOINCREMENT,
                            name          TEXT NOT NULL,
                            path          TEXT NOT NULL,
                            path_key      TEXT NOT NULL UNIQUE,
                            extension     TEXT NOT NULL DEFAULT '',
                            size          INTEGER NOT NULL DEFAULT 0 CHECK (size >= 0),
                            modified_at   TEXT,
                            imported_at   TEXT NOT NULL,
                            last_opened_at TEXT,
                            open_count    INTEGER NOT NULL DEFAULT 0 CHECK (open_count >= 0),
                            category_id   INTEGER,
                            is_favorite   INTEGER NOT NULL DEFAULT 0 CHECK (is_favorite IN (0, 1)),
                            is_starred    INTEGER NOT NULL DEFAULT 0 CHECK (is_starred IN (0, 1)),
                            sha256        TEXT,
                            status        TEXT NOT NULL DEFAULT 'normal'
                                          CHECK (status IN ('normal', 'unavailable', 'relinking')),
                            FOREIGN KEY (category_id) REFERENCES categories(id)
                                ON DELETE SET NULL
                        )
                        """
                    )
                    self._connection.execute(
                        """
                        CREATE TABLE file_baskets (
                            file_id    INTEGER NOT NULL,
                            basket_id  INTEGER NOT NULL,
                            PRIMARY KEY (file_id, basket_id),
                            FOREIGN KEY (file_id) REFERENCES files(id)
                                ON DELETE CASCADE,
                            FOREIGN KEY (basket_id) REFERENCES baskets(id)
                                ON DELETE CASCADE
                        )
                        """
                    )
                    self._connection.execute(
                        "CREATE INDEX idx_files_category_id ON files(category_id)"
                    )
                    self._connection.execute(
                        "CREATE INDEX idx_files_status ON files(status)"
                    )
                    self._connection.executemany(
                        "INSERT INTO categories (name) VALUES (?)",
                        ((name,) for name in DEFAULT_CATEGORIES),
                    )
                    self._connection.execute(
                        f"PRAGMA user_version = {SCHEMA_VERSION}"
                    )
            except DatabaseError:
                raise
            except sqlite3.Error as exc:
                raise DatabaseError(
                    f"无法初始化 FileNest 数据库：{self.db_path}\n{exc}"
                ) from exc

    def list_categories(self) -> list[Category]:
        """Return categories in their intended display order."""

        with self._lock:
            self._ensure_open()
            rows = self._connection.execute(
                "SELECT id, name FROM categories ORDER BY id"
            ).fetchall()
            return [Category(id=int(row["id"]), name=str(row["name"])) for row in rows]

    def get_library_counts(self) -> LibraryCounts:
        """Return total and current path-status counts for the library."""

        with self._lock:
            self._ensure_open()
            row = self._connection.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN status = 'normal' THEN 1 ELSE 0 END), 0)
                        AS available,
                    COALESCE(SUM(CASE WHEN status IN ('unavailable', 'relinking')
                                      THEN 1 ELSE 0 END), 0) AS unavailable
                FROM files
                """
            ).fetchone()
            return LibraryCounts(
                total=int(row["total"]),
                available=int(row["available"]),
                unavailable=int(row["unavailable"]),
            )

    def backup_to(self, destination: str | Path) -> Path:
        """Create a consistent SQLite backup at ``destination``."""

        target_path = Path(destination).expanduser()
        if target_path.resolve() == self.db_path.resolve():
            raise ValueError("备份文件不能与当前数据库文件相同。")
        target_path.parent.mkdir(parents=True, exist_ok=True)

        with self._lock:
            self._ensure_open()
            target = None
            try:
                target = sqlite3.connect(str(target_path), timeout=5.0)
                self._connection.backup(target)
            except (OSError, sqlite3.Error) as exc:
                raise DatabaseError(f"创建数据库备份失败：{exc}") from exc
            finally:
                if target is not None:
                    target.close()
        return target_path

    def close(self) -> None:
        """Flush and close the connection. Safe to call more than once."""

        with self._lock:
            if not self._closed:
                self._connection.close()
                self._closed = True

    def _ensure_open(self) -> None:
        if self._closed:
            raise DatabaseError("数据库连接已经关闭。")

    def __enter__(self) -> "DatabaseManager":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
