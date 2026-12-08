"""First-stage tests for SQLite initialization and backup behavior."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from database.db_manager import DEFAULT_CATEGORIES, DatabaseManager


class DatabaseManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "filenest.sqlite3"
        self.database = DatabaseManager(self.db_path)
        self.database.initialize()

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_first_launch_creates_schema_and_default_categories(self) -> None:
        self.assertTrue(self.db_path.exists())
        self.assertEqual(
            [category.name for category in self.database.list_categories()],
            list(DEFAULT_CATEGORIES),
        )
        self.assertEqual(self.database.get_library_counts().total, 0)

        with closing(sqlite3.connect(self.db_path)) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }

        self.assertEqual(version, 1)
        self.assertTrue({"files", "categories", "baskets", "file_baskets"}.issubset(tables))

    def test_reinitializing_does_not_duplicate_categories(self) -> None:
        self.database.initialize()
        self.assertEqual(
            [category.name for category in self.database.list_categories()],
            list(DEFAULT_CATEGORIES),
        )

    def test_backup_contains_initialized_database(self) -> None:
        backup_path = self.root / "backup" / "filenest-backup.sqlite3"
        self.database.backup_to(backup_path)
        self.assertTrue(backup_path.exists())

        with closing(sqlite3.connect(backup_path)) as connection:
            names = [row[0] for row in connection.execute("SELECT name FROM categories ORDER BY id")]
        self.assertEqual(names, list(DEFAULT_CATEGORIES))


if __name__ == "__main__":
    unittest.main()
