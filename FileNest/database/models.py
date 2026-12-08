"""Small immutable data objects shared by the database and user interface."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    """A virtual file category stored in the local database."""

    id: int
    name: str


@dataclass(frozen=True)
class LibraryCounts:
    """Summary counts used by the main window's status area."""

    total: int = 0
    available: int = 0
    unavailable: int = 0
