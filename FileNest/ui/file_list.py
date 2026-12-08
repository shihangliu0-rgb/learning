"""File table with an empty-state overlay and row interaction signals."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from database.models import FileRecord


def _format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def _format_timestamp(value: str | None) -> str:
    if not value:
        return "—"
    return value.replace("T", " ")[:16]


class _EmptyAwareTable(QTableWidget):
    """A table that keeps its column header visible while showing empty text."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(0, 7, parent)
        self.setObjectName("FileTable")
        self.setHorizontalHeaderLabels(
            ["名称", "类型", "分类", "大小", "路径状态", "打开次数", "导入时间"]
        )
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(48)
        self.setShowGrid(False)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(False)
        self.setSortingEnabled(False)
        self.setWordWrap(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        header = self.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3, 4, 5, 6):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(1, 105)
        self.setColumnWidth(2, 135)
        self.setColumnWidth(3, 90)
        self.setColumnWidth(4, 105)
        self.setColumnWidth(5, 82)
        self.setColumnWidth(6, 150)

        self._empty_overlay = QWidget(self.viewport())
        self._empty_overlay.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        overlay_layout = QVBoxLayout(self._empty_overlay)
        overlay_layout.setContentsMargins(18, 18, 18, 18)
        overlay_layout.setSpacing(9)
        overlay_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._empty_icon = QLabel("▤", self._empty_overlay)
        self._empty_icon.setObjectName("EmptyIcon")
        self._empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_icon.setFixedSize(68, 68)
        self._empty_title = QLabel("文件库准备就绪", self._empty_overlay)
        self._empty_title.setObjectName("EmptyTitle")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint = QLabel("", self._empty_overlay)
        self._empty_hint.setObjectName("EmptyHint")
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setWordWrap(True)
        self._empty_hint.setMaximumWidth(470)
        overlay_layout.addWidget(self._empty_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        overlay_layout.addWidget(self._empty_title)
        overlay_layout.addWidget(self._empty_hint)
        self._empty_overlay.setGeometry(self.viewport().rect())
        self._refresh_empty_overlay()

        self.model().rowsInserted.connect(self._refresh_empty_overlay)
        self.model().rowsRemoved.connect(self._refresh_empty_overlay)
        self.model().modelReset.connect(self._refresh_empty_overlay)

    def set_empty_state(self, title: str, description: str, glyph: str = "▤") -> None:
        self._empty_icon.setText(glyph)
        self._empty_title.setText(title)
        self._empty_hint.setText(description)
        self._refresh_empty_overlay()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._empty_overlay.setGeometry(self.viewport().rect())

    def _refresh_empty_overlay(self, *_args) -> None:
        self._empty_overlay.setVisible(self.rowCount() == 0)
        if self.rowCount() == 0:
            self._empty_overlay.raise_()


class FileListWidget(QWidget):
    """Table wrapper that exposes open and context-menu events to the window."""

    file_open_requested = Signal(int)
    file_context_menu_requested = Signal(int, QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = _EmptyAwareTable(self)
        self._recent_mode = False
        self.table.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.table.customContextMenuRequested.connect(self._on_context_menu_requested)
        layout.addWidget(self.table)

    def set_empty_state(self, title: str, description: str, glyph: str = "▤") -> None:
        self.table.set_empty_state(title, description, glyph)

    def set_recent_view(self, enabled: bool) -> None:
        self._recent_mode = enabled
        header_text = "最近打开" if enabled else "导入时间"
        self.table.setHorizontalHeaderItem(6, QTableWidgetItem(header_text))

    def set_files(self, files: list[FileRecord]) -> None:
        self.table.setRowCount(len(files))
        for row, file_record in enumerate(files):
            cells = (
                file_record.name,
                file_record.extension or "无扩展名",
                file_record.category_name or "未分类",
                _format_size(file_record.size),
                "正常" if file_record.status == "normal" else "不可用",
                str(file_record.open_count),
                _format_timestamp(
                    file_record.recent_opened_at
                    if self._recent_mode
                    else file_record.imported_at
                ),
            )
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, file_record.id)
                item.setToolTip(file_record.path)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole + 1, file_record.path)
                if column == 4 and file_record.status != "normal":
                    item.setForeground(QColor("#B42318"))
                self.table.setItem(row, column, item)
        self.table._refresh_empty_overlay()

    def _on_item_double_clicked(self, item: QTableWidgetItem) -> None:
        file_id = self.table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        if file_id is not None:
            self.file_open_requested.emit(int(file_id))

    def _on_context_menu_requested(self, position: QPoint) -> None:
        item = self.table.itemAt(position)
        if item is None:
            return
        file_id = self.table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        if file_id is None:
            return
        global_position = self.table.viewport().mapToGlobal(position)
        self.file_context_menu_requested.emit(int(file_id), global_position)
