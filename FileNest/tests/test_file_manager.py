"""File import, path normalization, failure isolation and relinking tests."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.file_manager import FileManager
from database.db_manager import DatabaseManager


class FileManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = DatabaseManager(self.root / "filenest.sqlite3")
        self.database.initialize()
        self.manager = FileManager(self.database)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_import_reads_metadata_and_keeps_source_in_place(self) -> None:
        original = self.root / "学习资料 with spaces" / "机器人报告.pdf"
        original.parent.mkdir()
        original.write_bytes(b"fake-pdf-data")

        record = self.manager.import_one(original)
        self.assertEqual(record.name, "机器人报告.pdf")
        self.assertEqual(record.extension, ".pdf")
        self.assertEqual(record.size, len(b"fake-pdf-data"))
        self.assertEqual(Path(record.path), original)
        self.assertTrue(original.exists())
        self.assertEqual(self.database.get_library_counts().total, 1)

    def test_removing_database_record_does_not_delete_source_file(self) -> None:
        source = self.root / "keep-on-disk.txt"
        source.write_text("keep this", encoding="utf-8")
        record = self.manager.import_one(source)
        self.database.remove_file_record(record.id)
        self.assertTrue(source.is_file())
        self.assertIsNone(self.database.get_file(record.id))

    def test_trash_request_is_separate_from_database_record_removal(self) -> None:
        source = self.root / "trash-test.txt"
        source.write_text("send to trash", encoding="utf-8")
        record = self.manager.import_one(source)
        handler = Mock()

        self.manager.move_source_to_trash(record.id, trash_handler=handler)
        handler.assert_called_once_with(str(source))
        self.assertIsNotNone(self.database.get_file(record.id))
        self.assertTrue(source.exists())

    def test_missing_source_is_not_sent_to_trash(self) -> None:
        source = self.root / "vanished.txt"
        source.write_text("temporary", encoding="utf-8")
        record = self.manager.import_one(source)
        source.unlink()
        handler = Mock()

        with self.assertRaises(FileNotFoundError):
            self.manager.move_source_to_trash(record.id, trash_handler=handler)
        handler.assert_not_called()
        self.assertIsNotNone(self.database.get_file(record.id))

    def test_open_operation_records_recent_history(self) -> None:
        source = self.root / "open-me.txt"
        source.write_text("open", encoding="utf-8")
        record = self.manager.import_one(source)

        with patch("core.file_manager.open_with_default_app") as opener:
            opened = self.manager.open_file(record.id)

        opener.assert_called_once_with(str(source))
        self.assertEqual(opened.open_count, 1)
        self.assertTrue(self.database.list_files(view="recent"))

    def test_same_path_is_detected_as_duplicate(self) -> None:
        source = self.root / "duplicate.txt"
        source.write_text("hello", encoding="utf-8")
        first = self.manager.import_one(source)
        result = self.manager.import_paths([source, self.root / "missing.txt"])
        self.assertEqual(len(result.imported), 0)
        self.assertEqual(result.duplicates, [str(source)])
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(self.database.get_library_counts().total, 1)
        self.assertEqual(self.database.get_file(first.id).path, str(source))

    def test_batch_continues_after_one_path_fails(self) -> None:
        good_a = self.root / "one.txt"
        good_b = self.root / "two.txt"
        folder = self.root / "folder"
        good_a.write_text("1", encoding="utf-8")
        good_b.write_text("2", encoding="utf-8")
        folder.mkdir()

        result = self.manager.import_paths(
            [good_a, folder, self.root / "missing.dat", good_b]
        )
        self.assertEqual(len(result.imported), 2)
        self.assertEqual(len(result.failures), 2)
        self.assertEqual(self.database.get_library_counts().total, 2)

    def test_missing_file_can_be_marked_unavailable_and_relinked(self) -> None:
        old_path = self.root / "old-name.txt"
        new_path = self.root / "新位置" / "新名字.txt"
        old_path.write_text("payload", encoding="utf-8")
        category = self.database.create_category("项目资料")
        record = self.manager.import_one(old_path)
        self.database.set_file_category(record.id, category.id)
        self.database.toggle_file_flag(record.id, "is_favorite")
        self.database.record_open(record.id, "2026-12-08T11:00:00+00:00")

        new_path.parent.mkdir()
        old_path.rename(new_path)
        self.assertFalse(self.manager.check_path(record.id))
        unavailable = self.database.get_file(record.id)
        self.assertEqual(unavailable.status, "unavailable")

        updated = self.manager.relink(record.id, new_path)
        self.assertEqual(updated.path, str(new_path))
        self.assertEqual(updated.status, "normal")
        self.assertEqual(updated.category_id, category.id)
        self.assertTrue(updated.is_favorite)
        self.assertEqual(updated.open_count, 1)
        self.assertTrue(new_path.exists())


if __name__ == "__main__":
    unittest.main()
