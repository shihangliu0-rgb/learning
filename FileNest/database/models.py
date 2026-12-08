"""Small immutable data objects shared by the database and user interface."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    """A virtual file category stored in the local database."""

    id: int
    name: str


@dataclass(frozen=True)
class Basket:
    """A named user-defined collection; files can belong to many baskets."""

    id: int
    name: str
    created_at: str


@dataclass(frozen=True)
class FileRecord:
    """A file reference and its cached metadata; it never owns the source file."""

    id: int
    name: str
    path: str
    extension: str
    size: int
    modified_at: str | None
    imported_at: str
    last_opened_at: str | None
    open_count: int
    category_id: int | None
    category_name: str | None
    is_favorite: bool
    is_starred: bool
    sha256: str | None
    status: str
    recent_opened_at: str | None = None

    @classmethod
    def from_row(cls, row) -> "FileRecord":
        """Build a record from a sqlite3.Row returned by the query layer."""

        columns = set(row.keys())
        return cls(
            id=int(row["id"]),
            name=str(row["name"]),
            path=str(row["path"]),
            extension=str(row["extension"] or ""),
            size=int(row["size"]),
            modified_at=row["modified_at"],
            imported_at=str(row["imported_at"]),
            last_opened_at=row["last_opened_at"],
            open_count=int(row["open_count"]),
            category_id=(int(row["category_id"]) if row["category_id"] is not None else None),
            category_name=row["category_name"] if "category_name" in columns else None,
            is_favorite=bool(row["is_favorite"]),
            is_starred=bool(row["is_starred"]),
            sha256=row["sha256"],
            status=str(row["status"]),
            recent_opened_at=(
                row["recent_opened_at"] if "recent_opened_at" in columns else None
            ),
        )


@dataclass(frozen=True)
class LibraryCounts:
    """Summary counts used by the main window's status area."""

    total: int = 0
    available: int = 0
    unavailable: int = 0
