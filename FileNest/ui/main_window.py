"""Main FileNest window for the first development stage."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from database.db_manager import DatabaseManager
from database.models import Category, LibraryCounts
from ui.file_list import FileListWidget
from ui.sidebar import Sidebar

logger = logging.getLogger(__name__)


class _StatCard(QFrame):
    def __init__(self, caption: str, value: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.setMinimumWidth(144)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 11, 15, 11)
        layout.setSpacing(2)
        self.value_label = QLabel(str(value), self)
        self.value_label.setObjectName("StatValue")
        self.caption_label = QLabel(caption, self)
        self.caption_label.setObjectName("StatCaption")
        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)

    def set_value(self, value: int) -> None:
        self.value_label.setText(str(value))


class MainWindow(QMainWindow):
    """Resizable desktop shell; file operations arrive in later stages."""

    def __init__(self, database: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.database = database
        self.categories: list[Category] = database.list_categories()
        self._category_by_id = {category.id: category for category in self.categories}

        self.setWindowTitle("FileNest · 文件归档助手")
        self.setMinimumSize(930, 620)
        self.resize(1240, 800)

        central = QWidget(self)
        central.setObjectName("ContentRoot")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar(self.categories, central)
        self.sidebar.view_selected.connect(self._on_view_selected)
        root.addWidget(self.sidebar)

        page = QWidget(central)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(30, 26, 30, 18)
        page_layout.setSpacing(18)
        root.addWidget(page, 1)

        heading = QHBoxLayout()
        heading.setSpacing(20)
        title_column = QVBoxLayout()
        title_column.setSpacing(5)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.page_title = QLabel("全部文件", page)
        self.page_title.setObjectName("PageTitle")
        milestone = QLabel("第一阶段 · 界面与数据库", page)
        milestone.setObjectName("MilestoneBadge")
        milestone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_row.addWidget(self.page_title)
        title_row.addWidget(milestone, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        title_column.addLayout(title_row)

        self.page_subtitle = QLabel(
            "把分散的文件集中管理；FileNest 只记录路径，不移动原文件。", page
        )
        self.page_subtitle.setObjectName("PageSubtitle")
        title_column.addWidget(self.page_subtitle)
        heading.addLayout(title_column, 1)

        actions = QHBoxLayout()
        actions.setSpacing(9)
        self.search_box = QLineEdit(page)
        self.search_box.setObjectName("SearchBox")
        self.search_box.setPlaceholderText("搜索文件名称…（第二阶段开放）")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setEnabled(False)
        self.search_box.setFixedWidth(245)
        self.search_box.setToolTip("搜索将在第二阶段启用。")

        self.add_button = QPushButton("＋  添加文件", page)
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.setEnabled(False)
        self.add_button.setToolTip("文件导入将在第二阶段启用。")
        actions.addWidget(self.search_box)
        actions.addWidget(self.add_button)
        heading.addLayout(actions)
        page_layout.addLayout(heading)

        summary = QHBoxLayout()
        summary.setSpacing(12)
        counts = database.get_library_counts()
        self.total_card = _StatCard("库内文件", counts.total, page)
        self.available_card = _StatCard("当前可用", counts.available, page)
        self.unavailable_card = _StatCard("路径不可用", counts.unavailable, page)
        summary.addWidget(self.total_card)
        summary.addWidget(self.available_card)
        summary.addWidget(self.unavailable_card)
        summary.addStretch(1)
        page_layout.addLayout(summary)

        self.file_list = FileListWidget(page)
        self.file_list.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        page_layout.addWidget(self.file_list, 1)
        self._set_empty_state("all")

        self.statusBar().showMessage("就绪 · 数据保存在本机用户数据目录")
        self.statusBar().setSizeGripEnabled(True)

    def _on_view_selected(self, view_id: str) -> None:
        if view_id == "all":
            self.page_title.setText("全部文件")
            self.page_subtitle.setText("集中查看已归档文件；源文件仍保留在原位置。")
        elif view_id == "recent":
            self.page_title.setText("最近使用")
            self.page_subtitle.setText("通过 FileNest 打开的文件会出现在这里。")
        elif view_id == "favorites":
            self.page_title.setText("我的收藏")
            self.page_subtitle.setText("收藏常用文件，方便快速找到。")
        elif view_id == "starred":
            self.page_title.setText("星标文件")
            self.page_subtitle.setText("在这里集中查看特别重要的文件。")
        elif view_id.startswith("category:"):
            try:
                category_id = int(view_id.partition(":")[2])
            except ValueError:
                logger.warning("忽略无效的分类导航键：%s", view_id)
                return
            category = self._category_by_id.get(category_id)
            if category is None:
                logger.warning("导航到不存在的分类：%s", category_id)
                return
            self.page_title.setText(category.name)
            self.page_subtitle.setText("此分类为虚拟归档，不会改变文件在磁盘上的位置。")
        else:
            logger.warning("忽略未知的导航键：%s", view_id)
            return

        self._set_empty_state(view_id)

    def _set_empty_state(self, view_id: str) -> None:
        if view_id == "all":
            title = "你的文件库准备就绪"
            description = "下一阶段将开放拖拽导入和添加文件；原文件不会被移动或复制。"
            glyph = "▤"
        elif view_id == "recent":
            title = "还没有最近使用记录"
            description = "通过 FileNest 打开文件后，最近使用记录会显示在这里。"
            glyph = "◷"
        elif view_id == "favorites":
            title = "还没有收藏文件"
            description = "收藏功能将在后续阶段启用。"
            glyph = "♡"
        elif view_id == "starred":
            title = "还没有星标文件"
            description = "星标功能将在后续阶段启用。"
            glyph = "★"
        elif view_id.startswith("category:"):
            title = "这个分类还没有文件"
            description = "完成文件导入后，可以把文件归入此虚拟分类。"
            glyph = "•"
        else:
            title = "暂无内容"
            description = ""
            glyph = "▤"
        self.file_list.set_empty_state(title, description, glyph)

    def refresh_summary(self) -> None:
        """Refresh the status cards after a future file operation."""

        try:
            counts: LibraryCounts = self.database.get_library_counts()
        except Exception:
            logger.exception("刷新文件统计失败")
            return
        self.total_card.set_value(counts.total)
        self.available_card.set_value(counts.available)
        self.unavailable_card.set_value(counts.unavailable)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override name
        try:
            self.database.close()
        except Exception:
            logger.exception("关闭数据库连接时发生错误")
        event.accept()
