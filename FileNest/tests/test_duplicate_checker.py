"""SHA-256 duplicate detection tests; source files remain untouched."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from threading import Event

from core.duplicate_checker import calculate_sha256, find_duplicate_groups
from core.file_manager import FileManager
from database.db_manager import DatabaseManager


class DuplicateCheckerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = DatabaseManager(self.root / "filenest.sqlite3")
        self.database.initialize()
        self.manager = FileManager(self.database)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_same_content_at_different_paths_is_grouped(self) -> None:
        first = self.root / "report-a.txt"
        second = self.root / "报告 B.txt"
        unique = self.root / "other.bin"
        first.write_bytes(b"same contents")
        second.write_bytes(b"same contents")
        unique.write_bytes(b"different-size")
        records = self.manager.import_paths([first, second, unique]).imported

        result = find_duplicate_groups(records)
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(
            {item.path for item in result.groups[0].files},
            {str(first), str(second)},
        )
        self.assertEqual(
            result.groups[0].sha256,
            hashlib.sha256(b"same contents").hexdigest(),
        )
        self.assertTrue(first.exists())
        self.assertTrue(second.exists())
        self.assertEqual(len(result.hashes_by_file_id), 2)

    def test_hashing_reads_in_chunks_and_cancellation_is_supported(self) -> None:
        path = self.root / "large.bin"
        path.write_bytes(b"x" * 4096)
        chunks = []
        digest = calculate_sha256(path, chunk_size=512, chunk_callback=chunks.append)
        self.assertEqual(digest, hashlib.sha256(b"x" * 4096).hexdigest())
        self.assertEqual(len(chunks), 8)

        record = self.manager.import_one(path)
        cancel = Event()
        cancel.set()
        result = find_duplicate_groups([record], cancel_event=cancel)
        self.assertTrue(result.cancelled)
        self.assertEqual(result.checked_files, 0)


if __name__ == "__main__":
    unittest.main()
