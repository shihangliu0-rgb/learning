"""Background workers for potentially slow file-system scans."""

from __future__ import annotations

from threading import Event

from PySide6.QtCore import QThread, Signal

from core.duplicate_checker import DuplicateScanResult, find_duplicate_groups
from core.file_checker import is_file_available
from database.db_manager import DatabaseManager


class FileStatusWorker(QThread):
    progress = Signal(int, int)
    scan_complete = Signal(int, int, int, bool, str)

    def __init__(self, database: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.database = database
        self._cancel_event = Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        normal = unavailable = checked = 0
        try:
            records = self.database.list_files()
            total = len(records)
            for index, record in enumerate(records, start=1):
                if self._cancel_event.is_set():
                    break
                available = is_file_available(record.path)
                status = "normal" if available else "unavailable"
                if status != record.status:
                    self.database.update_file_status(record.id, status)
                if available:
                    normal += 1
                else:
                    unavailable += 1
                checked += 1
                self.progress.emit(index, total)
            self.scan_complete.emit(
                normal,
                unavailable,
                checked,
                self._cancel_event.is_set(),
                "",
            )
        except Exception as exc:  # noqa: BLE001 - report worker failures to the GUI
            self.scan_complete.emit(
                normal,
                unavailable,
                checked,
                self._cancel_event.is_set(),
                str(exc),
            )


class DuplicateScanWorker(QThread):
    progress = Signal(int, int, str)
    scan_complete = Signal(object, str)

    def __init__(self, database: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.database = database
        self._cancel_event = Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            records = self.database.list_files()
            result = find_duplicate_groups(
                records,
                cancel_event=self._cancel_event,
                progress_callback=self.progress.emit,
            )
            for file_id, digest in result.hashes_by_file_id.items():
                self.database.update_file_sha256(file_id, digest)
            self.scan_complete.emit(result, "")
        except Exception as exc:  # noqa: BLE001 - report worker failures to the GUI
            self.scan_complete.emit(DuplicateScanResult(), str(exc))
