"""Empty-capable file table used by the main window."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)


class _EmptyAwareTable(QTableWidget):
    """A table that keeps its column header visible while showing empty text."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(0, 5, parent)
        self.setObjectName("FileTable")
        self.setHorizontalHeaderLabels(
            ["名称", "类型", "分类", "路径状态", "最后修改"]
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

        header = self.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(1, 100)
        self.setColumnWidth(2, 130)
        self.setColumnWidth(3, 115)
        self.setColumnWidth(4, 160)

        # The overlay is a child of the viewport, so headers remain visible.
        # It is mouse-transparent and is hidden as soon as rows are populated.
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

        overlay_layout.addWidget(
            self._empty_icon, 0, Qt.AlignmentFlag.AlignHCenter
        )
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

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override name
        super().resizeEvent(event)
        self._empty_overlay.setGeometry(self.viewport().rect())

    def _refresh_empty_overlay(self, *_args) -> None:
        self._empty_overlay.setVisible(self.rowCount() == 0)
        if self.rowCount() == 0:
            self._empty_overlay.raise_()


class FileListWidget(QWidget):
    """Small wrapper that exposes the table and its empty-state message."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = _EmptyAwareTable(self)
        layout.addWidget(self.table)

    def set_empty_state(self, title: str, description: str, glyph: str = "▤") -> None:
        self.table.set_empty_state(title, description, glyph)
