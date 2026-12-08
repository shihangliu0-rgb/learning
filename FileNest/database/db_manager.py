"""SQLite initialization and access helpers for FileNest.

All SQL is parameterized. The connection is protected by an RLock so later Qt
workers can use the same manager one operation at a time. File rows are only
references; deleting a row never deletes the source file from disk.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Final, Self

from .models import Basket, Category, FileRecord, LibraryCounts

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
SCHEMA_VERSION: Final[int] = 2


class DatabaseError(RuntimeError):
    """Raised when FileNest cannot safely open or use its database."""


class DuplicatePathError(DatabaseError):
    """Raised when an already registered normalized file path is added."""


def get_app_data_dir() -> Path:
    """Return a writable per-user data directory, never the install folder."""

    override = os.environ.get("FILENEST_DATA_DIR")
    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(
            Path.home() / "AppData" / "Local"
        )
        return Path(base) / "FileNest"

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "FileNest"

    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "FileNest"


def get_default_database_path() -> Path:
    return get_app_data_dir() / "filenest.sqlite3"


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class DatabaseManager:
    """Own and initialize FileNest's local SQLite database."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = (
            Path(db_path).expanduser() if db_path else get_default_database_path()
        )
        self._lock = threading.RLock()
        self._closed = False

        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._connection = sqlite3.connect(
                str(self.db_path), timeout=5.0, check_same_thread=False
            )
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA busy_timeout = 5000")
            self._connection.execute("PRAGMA journal_mode = WAL")
        except (OSError, sqlite3.Error) as exc:
            connection = getattr(self, "_connection", None)
            if connection is not None:
                connection.close()
            raise DatabaseError(f"无法打开本地数据库：{self.db_path}\n{exc}") from exc

    def initialize(self) -> None:
        """Create or upgrade the database without discarding user data."""

        with self._lock:
            self._ensure_open()
            try:
                version = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
                if version > SCHEMA_VERSION:
                    raise DatabaseError(
                        "这个数据库由较新版本的 FileNest 创建。"
                        "请使用较新版本打开，以免损坏数据。"
                    )

                if version == 0:
                    with self._connection:
                        self._connection.execute("BEGIN IMMEDIATE")
                        self._create_v1_schema()
                        self._connection.executemany(
                            "INSERT INTO categories (name) VALUES (?)",
                            ((name,) for name in DEFAULT_CATEGORIES),
                        )
                        self._connection.execute("PRAGMA user_version = 1")
                    version = 1

                if version == 1:
                    # v2 stores individual open events. Existing file metadata
                    # and user-created categories are left unchanged.
                    with self._connection:
                        self._connection.execute("BEGIN IMMEDIATE")
                        self._connection.execute(
                            """
                            CREATE TABLE file_open_history (
                                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                                file_id   INTEGER NOT NULL,
                                opened_at TEXT NOT NULL,
                                FOREIGN KEY (file_id) REFERENCES files(id)
                                    ON DELETE CASCADE
                            )
                            """
                        )
                        self._connection.execute(
                            "CREATE INDEX idx_open_history_file_time "
                            "ON file_open_history(file_id, opened_at DESC)"
                        )
                        self._connection.execute("PRAGMA user_version = 2")
            except DatabaseError:
                raise
            except sqlite3.Error as exc:
                raise DatabaseError(
                    f"无法初始化或升级 FileNest 数据库：{self.db_path}\n{exc}"
                ) from exc

    def _create_v1_schema(self) -> None:
        """Create the first persisted schema; caller owns the transaction."""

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
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                name           TEXT NOT NULL,
                path           TEXT NOT NULL,
                path_key       TEXT NOT NULL UNIQUE,
                extension      TEXT NOT NULL DEFAULT '',
                size           INTEGER NOT NULL DEFAULT 0 CHECK (size >= 0),
                modified_at    TEXT,
                imported_at    TEXT NOT NULL,
                last_opened_at TEXT,
                open_count     INTEGER NOT NULL DEFAULT 0 CHECK (open_count >= 0),
                category_id    INTEGER,
                is_favorite    INTEGER NOT NULL DEFAULT 0 CHECK (is_favorite IN (0, 1)),
                is_starred     INTEGER NOT NULL DEFAULT 0 CHECK (is_starred IN (0, 1)),
                sha256         TEXT,
                status         TEXT NOT NULL DEFAULT 'normal'
                               CHECK (status IN ('normal', 'unavailable', 'relinking')),
                FOREIGN KEY (category_id) REFERENCES categories(id)
                    ON DELETE SET NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE file_baskets (
                file_id   INTEGER NOT NULL,
                basket_id INTEGER NOT NULL,
                PRIMARY KEY (file_id, basket_id),
                FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE,
                FOREIGN KEY (basket_id) REFERENCES baskets(id) ON DELETE CASCADE
            )
            """
        )
        self._connection.execute("CREATE INDEX idx_files_category_id ON files(category_id)")
        self._connection.execute("CREATE INDEX idx_files_status ON files(status)")

    def list_categories(self) -> list[Category]:
        with self._lock:
            self._ensure_open()
            rows = self._connection.execute(
                "SELECT id, name FROM categories ORDER BY id"
            ).fetchall()
            return [Category(int(row["id"]), str(row["name"])) for row in rows]

    @staticmethod
    def _validate_collection_name(name: str) -> str:
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("名称不能为空。")
        if len(cleaned) > 60:
            raise ValueError("名称不能超过 60 个字符。")
        if any(char in cleaned for char in "\r\n\0"):
            raise ValueError("名称不能包含换行或空字符。")
        return cleaned

    def create_category(self, name: str) -> Category:
        cleaned = self._validate_collection_name(name)
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        "INSERT INTO categories (name) VALUES (?)", (cleaned,)
                    )
                return Category(int(cursor.lastrowid), cleaned)
            except sqlite3.IntegrityError as exc:
                raise ValueError("该分类名称已存在，请换一个名称。") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"新增分类失败：{exc}") from exc

    def rename_category(self, category_id: int, name: str) -> Category:
        cleaned = self._validate_collection_name(name)
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        "UPDATE categories SET name = ? WHERE id = ?",
                        (cleaned, int(category_id)),
                    )
                if cursor.rowcount == 0:
                    raise KeyError("要修改的分类不存在。")
                return Category(int(category_id), cleaned)
            except sqlite3.IntegrityError as exc:
                raise ValueError("该分类名称已存在，请换一个名称。") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"修改分类失败：{exc}") from exc

    def delete_category(self, category_id: int) -> None:
        """Delete only the category row; associated files become uncategorized."""

        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        "DELETE FROM categories WHERE id = ?", (int(category_id),)
                    )
                if cursor.rowcount == 0:
                    raise KeyError("要删除的分类不存在。")
            except sqlite3.Error as exc:
                raise DatabaseError(f"删除分类失败：{exc}") from exc

    def list_baskets(self) -> list[Basket]:
        with self._lock:
            self._ensure_open()
            rows = self._connection.execute(
                "SELECT id, name, created_at FROM baskets ORDER BY id"
            ).fetchall()
            return [
                Basket(int(row["id"]), str(row["name"]), str(row["created_at"]))
                for row in rows
            ]

    def create_basket(self, name: str) -> Basket:
        cleaned = self._validate_collection_name(name)
        created_at = _now_iso()
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        "INSERT INTO baskets (name, created_at) VALUES (?, ?)",
                        (cleaned, created_at),
                    )
                return Basket(int(cursor.lastrowid), cleaned, created_at)
            except sqlite3.IntegrityError as exc:
                raise ValueError("该篮筐名称已存在，请换一个名称。") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"新增篮筐失败：{exc}") from exc

    def rename_basket(self, basket_id: int, name: str) -> Basket:
        cleaned = self._validate_collection_name(name)
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        "UPDATE baskets SET name = ? WHERE id = ?",
                        (cleaned, int(basket_id)),
                    )
                if cursor.rowcount == 0:
                    raise KeyError("要修改的篮筐不存在。")
                row = self._connection.execute(
                    "SELECT created_at FROM baskets WHERE id = ?", (int(basket_id),)
                ).fetchone()
                return Basket(int(basket_id), cleaned, str(row["created_at"]))
            except sqlite3.IntegrityError as exc:
                raise ValueError("该篮筐名称已存在，请换一个名称。") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"修改篮筐失败：{exc}") from exc

    def delete_basket(self, basket_id: int) -> None:
        with self._lock:
            self._ensure_open()
            with self._connection:
                cursor = self._connection.execute(
                    "DELETE FROM baskets WHERE id = ?", (int(basket_id),)
                )
            if cursor.rowcount == 0:
                raise KeyError("要删除的篮筐不存在。")

    def add_file_to_basket(self, file_id: int, basket_id: int) -> None:
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    self._connection.execute(
                        "INSERT OR IGNORE INTO file_baskets (file_id, basket_id) "
                        "VALUES (?, ?)",
                        (int(file_id), int(basket_id)),
                    )
            except sqlite3.IntegrityError as exc:
                raise ValueError("文件或篮筐不存在，无法添加。") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"加入篮筐失败：{exc}") from exc

    def remove_file_from_basket(self, file_id: int, basket_id: int) -> None:
        with self._lock:
            self._ensure_open()
            with self._connection:
                self._connection.execute(
                    "DELETE FROM file_baskets WHERE file_id = ? AND basket_id = ?",
                    (int(file_id), int(basket_id)),
                )

    def list_basket_file_ids(self, basket_id: int) -> list[int]:
        with self._lock:
            self._ensure_open()
            rows = self._connection.execute(
                "SELECT file_id FROM file_baskets WHERE basket_id = ? ORDER BY file_id",
                (int(basket_id),),
            ).fetchall()
            return [int(row["file_id"]) for row in rows]

    def list_file_basket_ids(self, file_id: int) -> list[int]:
        with self._lock:
            self._ensure_open()
            rows = self._connection.execute(
                "SELECT basket_id FROM file_baskets WHERE file_id = ? ORDER BY basket_id",
                (int(file_id),),
            ).fetchall()
            return [int(row["basket_id"]) for row in rows]

    def add_file(
        self,
        *,
        name: str,
        path: str,
        path_key: str,
        extension: str,
        size: int,
        modified_at: str | None,
        imported_at: str,
    ) -> int:
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        """
                        INSERT INTO files
                            (name, path, path_key, extension, size, modified_at, imported_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            name,
                            path,
                            path_key,
                            extension,
                            int(size),
                            modified_at,
                            imported_at,
                        ),
                    )
                return int(cursor.lastrowid)
            except sqlite3.IntegrityError as exc:
                if "files.path_key" in str(exc):
                    raise DuplicatePathError("该文件路径已经导入。") from exc
                raise DatabaseError(f"登记文件失败：{exc}") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"登记文件失败：{exc}") from exc

    def get_file(self, file_id: int) -> FileRecord | None:
        with self._lock:
            self._ensure_open()
            row = self._connection.execute(
                self._file_select_sql() + " WHERE f.id = ?", (int(file_id),)
            ).fetchone()
            return FileRecord.from_row(row) if row else None

    def list_files(
        self,
        *,
        view: str = "all",
        category_id: int | None = None,
        search: str = "",
        sort_by: str = "imported_at",
        descending: bool = True,
        limit: int | None = None,
        basket_id: int | None = None,
        extension_filter: str | None = None,
    ) -> list[FileRecord]:
        allowed_views = {
            "all", "recent", "favorites", "starred", "unavailable", "basket"
        }
        if view not in allowed_views:
            raise ValueError(f"未知的文件视图：{view}")
        sort_columns = {
            "name": "f.name COLLATE NOCASE",
            "extension": "f.extension COLLATE NOCASE",
            "size": "f.size",
            "modified_at": "COALESCE(f.modified_at, '')",
            "imported_at": "f.imported_at",
            "last_opened_at": "COALESCE(h.recent_opened_at, '')",
        }
        if sort_by not in sort_columns:
            raise ValueError(f"不支持的排序字段：{sort_by}")

        conditions: list[str] = []
        parameters: list[object] = []
        if view == "favorites":
            conditions.append("f.is_favorite = 1")
        elif view == "starred":
            conditions.append("f.is_starred = 1")
        elif view == "unavailable":
            conditions.append("f.status = 'unavailable'")
        elif view == "recent":
            conditions.append("h.recent_opened_at IS NOT NULL")
        elif view == "basket":
            if basket_id is None:
                raise ValueError("篮筐视图必须提供篮筐编号。")
            conditions.append(
                "EXISTS (SELECT 1 FROM file_baskets fb "
                "WHERE fb.file_id = f.id AND fb.basket_id = ?)"
            )
            parameters.append(int(basket_id))

        if category_id is not None:
            conditions.append("f.category_id = ?")
            parameters.append(int(category_id))
        if extension_filter is not None:
            conditions.append("f.extension = ?")
            parameters.append(extension_filter.lower())

        search = search.strip()
        if search:
            pattern = f"%{search}%"
            conditions.append(
                "(f.name LIKE ? OR f.path LIKE ? OR f.extension LIKE ? "
                "OR COALESCE(c.name, '') LIKE ? OR EXISTS ("
                "SELECT 1 FROM file_baskets fb JOIN baskets b ON b.id = fb.basket_id "
                "WHERE fb.file_id = f.id AND b.name LIKE ?))"
            )
            parameters.extend((pattern, pattern, pattern, pattern, pattern))

        where_sql = " WHERE " + " AND ".join(conditions) if conditions else ""
        if view == "recent":
            order_sql = "h.recent_opened_at DESC, f.name COLLATE NOCASE ASC"
        else:
            direction = "DESC" if descending else "ASC"
            order_sql = f"{sort_columns[sort_by]} {direction}, f.id DESC"

        sql = self._file_select_sql() + where_sql + f" ORDER BY {order_sql}"
        if limit is not None:
            if int(limit) < 1:
                raise ValueError("查询条数必须大于 0。")
            sql += " LIMIT ?"
            parameters.append(int(limit))

        with self._lock:
            self._ensure_open()
            rows = self._connection.execute(sql, parameters).fetchall()
            return [FileRecord.from_row(row) for row in rows]

    def list_extensions(self) -> list[str]:
        with self._lock:
            self._ensure_open()
            rows = self._connection.execute(
                "SELECT DISTINCT extension FROM files ORDER BY extension COLLATE NOCASE"
            ).fetchall()
            return [str(row["extension"] or "") for row in rows]

    @staticmethod
    def _file_select_sql() -> str:
        return """
            SELECT f.*, c.name AS category_name,
                   h.recent_opened_at AS recent_opened_at
            FROM files AS f
            LEFT JOIN categories AS c ON c.id = f.category_id
            LEFT JOIN (
                SELECT file_id, MAX(opened_at) AS recent_opened_at
                FROM file_open_history
                GROUP BY file_id
            ) AS h ON h.file_id = f.id
        """

    def set_file_category(self, file_id: int, category_id: int | None) -> None:
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        "UPDATE files SET category_id = ? WHERE id = ?",
                        (category_id, int(file_id)),
                    )
                if cursor.rowcount == 0:
                    raise KeyError("要修改的文件记录不存在。")
            except sqlite3.IntegrityError as exc:
                raise ValueError("选择的分类已不存在，请刷新后重试。") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"设置文件分类失败：{exc}") from exc

    def toggle_file_flag(self, file_id: int, flag: str) -> bool:
        if flag not in {"is_favorite", "is_starred"}:
            raise ValueError("不支持的文件标记。")
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    row = self._connection.execute(
                        f"SELECT {flag} FROM files WHERE id = ?", (int(file_id),)
                    ).fetchone()
                    if row is None:
                        raise KeyError("要修改的文件记录不存在。")
                    new_value = not bool(row[flag])
                    self._connection.execute(
                        f"UPDATE files SET {flag} = ? WHERE id = ?",
                        (int(new_value), int(file_id)),
                    )
                return new_value
            except sqlite3.Error as exc:
                raise DatabaseError(f"更新文件标记失败：{exc}") from exc

    def record_open(self, file_id: int, opened_at: str | None = None) -> None:
        timestamp = opened_at or _now_iso()
        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        "UPDATE files SET last_opened_at = ?, open_count = open_count + 1 "
                        "WHERE id = ?",
                        (timestamp, int(file_id)),
                    )
                    if cursor.rowcount == 0:
                        raise KeyError("要记录的文件不存在。")
                    self._connection.execute(
                        "INSERT INTO file_open_history (file_id, opened_at) VALUES (?, ?)",
                        (int(file_id), timestamp),
                    )
            except sqlite3.Error as exc:
                raise DatabaseError(f"记录文件使用历史失败：{exc}") from exc

    def clear_recent_history(self) -> None:
        """Clear only open-event rows; keep the files and their aggregate counters."""

        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    self._connection.execute("DELETE FROM file_open_history")
            except sqlite3.Error as exc:
                raise DatabaseError(f"清空最近使用记录失败：{exc}") from exc

    def update_file_status(self, file_id: int, status: str) -> None:
        if status not in {"normal", "unavailable", "relinking"}:
            raise ValueError("无效的文件状态。")
        with self._lock:
            self._ensure_open()
            with self._connection:
                cursor = self._connection.execute(
                    "UPDATE files SET status = ? WHERE id = ?",
                    (status, int(file_id)),
                )
            if cursor.rowcount == 0:
                raise KeyError("要更新的文件记录不存在。")

    def update_file_sha256(self, file_id: int, sha256: str | None) -> None:
        with self._lock:
            self._ensure_open()
            with self._connection:
                cursor = self._connection.execute(
                    "UPDATE files SET sha256 = ? WHERE id = ?",
                    (sha256, int(file_id)),
                )
            if cursor.rowcount == 0:
                raise KeyError("要保存哈希值的文件记录不存在。")

    def relink_file(
        self,
        file_id: int,
        *,
        name: str,
        path: str,
        path_key: str,
        extension: str,
        size: int,
        modified_at: str | None,
    ) -> None:
        """Point an existing record to a new path while keeping its associations."""

        with self._lock:
            self._ensure_open()
            try:
                with self._connection:
                    cursor = self._connection.execute(
                        """
                        UPDATE files
                        SET name = ?, path = ?, path_key = ?, extension = ?, size = ?,
                            modified_at = ?, status = 'normal', sha256 = NULL
                        WHERE id = ?
                        """,
                        (
                            name,
                            path,
                            path_key,
                            extension,
                            int(size),
                            modified_at,
                            int(file_id),
                        ),
                    )
                    if cursor.rowcount == 0:
                        raise KeyError("要重新定位的文件记录不存在。")
            except sqlite3.IntegrityError as exc:
                raise DuplicatePathError("新路径已经对应另一条文件记录。") from exc
            except sqlite3.Error as exc:
                raise DatabaseError(f"更新文件路径失败：{exc}") from exc

    def remove_file_record(self, file_id: int) -> None:
        """Remove a database record only; never touch its source file."""

        with self._lock:
            self._ensure_open()
            with self._connection:
                cursor = self._connection.execute(
                    "DELETE FROM files WHERE id = ?", (int(file_id),)
                )
            if cursor.rowcount == 0:
                raise KeyError("要移除的文件记录不存在。")

    def get_library_counts(self) -> LibraryCounts:
        with self._lock:
            self._ensure_open()
            row = self._connection.execute(
                """
                SELECT COUNT(*) AS total,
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
        with self._lock:
            if not self._closed:
                self._connection.close()
                self._closed = True

    def _ensure_open(self) -> None:
        if self._closed:
            raise DatabaseError("数据库连接已经关闭。")

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
