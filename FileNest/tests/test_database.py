"""SQLite schema, category, file metadata and open-history tests."""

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

    def _add_file(self, name: str, path_key: str, category_id: int | None = None) -> int:
        file_id = self.database.add_file(
            name=name,
            path=f"/sample/{name}",
            path_key=path_key,
            extension=Path(name).suffix.lower(),
            size=23,
            modified_at="2026-12-08T10:00:00+00:00",
            imported_at="2026-12-08T10:01:00+00:00",
        )
        if category_id is not None:
            self.database.set_file_category(file_id, category_id)
        return file_id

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
        self.assertEqual(version, 2)
        self.assertTrue(
            {"files", "categories", "baskets", "file_baskets", "file_open_history"}
            .issubset(tables)
        )

    def test_reinitializing_does_not_duplicate_categories(self) -> None:
        self.database.initialize()
        self.assertEqual(
            [category.name for category in self.database.list_categories()],
            list(DEFAULT_CATEGORIES),
        )

    def test_v1_database_is_upgraded_without_losing_categories(self) -> None:
        custom = self.database.create_category("我的课程")
        preserved_file_id = self._add_file("旧版资料.pdf", "v1-existing-path", custom.id)
        self.database.close()
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("DROP TABLE file_open_history")
            connection.execute("PRAGMA user_version = 1")

        self.database = DatabaseManager(self.db_path)
        self.database.initialize()
        self.assertEqual(
            [category.name for category in self.database.list_categories()][-1],
            "我的课程",
        )
        self.assertEqual(self.database.get_library_counts().total, 1)
        preserved = self.database.get_file(preserved_file_id)
        self.assertIsNotNone(preserved)
        self.assertEqual(preserved.category_id, custom.id)
        self.assertEqual(preserved.name, "旧版资料.pdf")

    def test_categories_can_be_added_renamed_and_deleted_safely(self) -> None:
        category = self.database.create_category("  嵌入式项目  ")
        self.assertEqual(category.name, "嵌入式项目")
        file_id = self._add_file("driver.c", "path-key-driver", category.id)
        renamed = self.database.rename_category(category.id, "Linux 驱动")
        self.assertEqual(renamed.name, "Linux 驱动")
        self.assertEqual(self.database.get_file(file_id).category_name, "Linux 驱动")

        with self.assertRaises(ValueError):
            self.database.create_category("linux 驱动")
        with self.assertRaises(ValueError):
            self.database.create_category("  ")

        self.database.delete_category(category.id)
        record = self.database.get_file(file_id)
        self.assertIsNotNone(record)
        self.assertIsNone(record.category_id)
        self.assertIsNone(record.category_name)

    def test_search_categories_favorites_and_stars_are_independent(self) -> None:
        category = self.database.create_category("课程资料")
        file_id = self._add_file("数字电路实验.pdf", "pdf-path-key", category.id)
        self.database.toggle_file_flag(file_id, "is_favorite")
        self.assertTrue(self.database.toggle_file_flag(file_id, "is_starred"))

        favorites = self.database.list_files(view="favorites")
        starred = self.database.list_files(view="starred")
        category_rows = self.database.list_files(category_id=category.id)
        search_rows = self.database.list_files(search="数字电路")
        self.assertEqual([item.id for item in favorites], [file_id])
        self.assertEqual([item.id for item in starred], [file_id])
        self.assertEqual([item.id for item in category_rows], [file_id])
        self.assertEqual([item.id for item in search_rows], [file_id])
        self.assertTrue(favorites[0].is_favorite)
        self.assertTrue(favorites[0].is_starred)

    def test_file_type_filter_returns_only_matching_extension(self) -> None:
        pdf_id = self._add_file("报告.PDF", "type-pdf-key")
        self._add_file("driver.py", "type-py-key")
        self.assertEqual(
            [record.id for record in self.database.list_files(extension_filter=".pdf")],
            [pdf_id],
        )
        self.assertEqual(
            self.database.list_extensions(),
            [".pdf", ".py"],
        )

    def test_baskets_are_many_to_many_and_do_not_delete_files(self) -> None:
        file_id = self._add_file("驱动记录.pdf", "basket-test-path")
        project = self.database.create_basket("机器人项目")
        review = self.database.create_basket("考试复习")
        self.database.add_file_to_basket(file_id, project.id)
        self.database.add_file_to_basket(file_id, review.id)
        self.database.add_file_to_basket(file_id, project.id)

        self.assertEqual(
            self.database.list_basket_file_ids(project.id),
            [file_id],
        )
        self.assertEqual(
            [item.id for item in self.database.list_files(view="basket", basket_id=review.id)],
            [file_id],
        )
        self.assertEqual(
            [item.id for item in self.database.list_files(search="机器人项目")],
            [file_id],
        )
        self.database.delete_basket(project.id)
        self.assertIsNotNone(self.database.get_file(file_id))
        self.assertNotIn(project.id, self.database.list_file_basket_ids(file_id))
        self.assertIn(review.id, self.database.list_file_basket_ids(file_id))

    def test_open_history_can_be_cleared_without_deleting_file(self) -> None:
        file_id = self._add_file("报告.docx", "docx-path-key")
        self.database.record_open(file_id, "2026-12-08T10:05:00+00:00")
        recent = self.database.list_files(view="recent")
        self.assertEqual([record.id for record in recent], [file_id])
        self.assertEqual(recent[0].open_count, 1)

        self.database.clear_recent_history()
        self.assertEqual(self.database.list_files(view="recent"), [])
        record = self.database.get_file(file_id)
        self.assertIsNotNone(record)
        self.assertEqual(record.open_count, 1)
        self.assertEqual(self.database.get_library_counts().total, 1)

    def test_duplicate_path_is_rejected(self) -> None:
        self._add_file("one.txt", "same-path-key")
        with self.assertRaises(Exception) as context:
            self._add_file("renamed.txt", "same-path-key")
        self.assertIn("已经导入", str(context.exception))

    def test_backup_contains_initialized_database(self) -> None:
        self.database.create_category("备份测试")
        backup_path = self.root / "backup" / "filenest-backup.sqlite3"
        self.database.backup_to(backup_path)
        self.assertTrue(backup_path.exists())

        with closing(sqlite3.connect(backup_path)) as connection:
            names = [
                row[0]
                for row in connection.execute("SELECT name FROM categories ORDER BY id")
            ]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
        self.assertIn("备份测试", names)
        self.assertEqual(version, 2)


if __name__ == "__main__":
    unittest.main()
