"""Main FileNest window: file import, search, category assignment and opening."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.duplicate_checker import DuplicateScanResult
from core.file_checker import is_file_available
from core.file_manager import FileManager
from database.db_manager import DatabaseManager
from database.models import Basket, Category, FileRecord, LibraryCounts
from ui.dialogs import (
    BasketManagerDialog,
    CategoryManagerDialog,
    DuplicateResultsDialog,
)
from ui.file_list import FileListWidget
from ui.sidebar import Sidebar
from ui.workers import DuplicateScanWorker, FileStatusWorker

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
    """Resizable window with user-managed virtual categories."""

    def __init__(self, database: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.database = database
        self.file_manager = FileManager(database)
        self.categories: list[Category] = database.list_categories()
        self.baskets: list[Basket] = database.list_baskets()
        self._category_by_id = {category.id: category for category in self.categories}
        self._basket_by_id = {basket.id: basket for basket in self.baskets}
        self._current_view_id = "all"
        self._sort_by = "imported_at"
        self._descending = True
        self._files_by_id: dict[int, FileRecord] = {}
        self._status_worker: FileStatusWorker | None = None
        self._duplicate_worker: DuplicateScanWorker | None = None
        self._path_progress: QProgressDialog | None = None
        self._duplicate_progress: QProgressDialog | None = None

        self.setWindowTitle("FileNest · 文件归档助手")
        self.setMinimumSize(1020, 640)
        self.resize(1280, 820)
        self.setAcceptDrops(True)

        central = QWidget(self)
        central.setObjectName("ContentRoot")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar(self.categories, central, self.baskets)
        self.sidebar.view_selected.connect(self._on_view_selected)
        self.sidebar.manage_categories_requested.connect(self._open_category_manager)
        self.sidebar.manage_baskets_requested.connect(self._open_basket_manager)
        root.addWidget(self.sidebar)

        page = QWidget(central)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(28, 24, 28, 18)
        page_layout.setSpacing(16)
        root.addWidget(page, 1)

        heading = QHBoxLayout()
        heading.setSpacing(16)
        title_column = QVBoxLayout()
        title_column.setSpacing(5)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.page_title = QLabel("全部文件", page)
        self.page_title.setObjectName("PageTitle")
        milestone = QLabel("本地文件库", page)
        milestone.setObjectName("MilestoneBadge")
        milestone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_row.addWidget(self.page_title)
        title_row.addWidget(milestone, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        title_column.addLayout(title_row)

        self.page_subtitle = QLabel(
            "文件只登记在 FileNest 中；导入、分类都不会移动原文件。", page
        )
        self.page_subtitle.setObjectName("PageSubtitle")
        title_column.addWidget(self.page_subtitle)
        heading.addLayout(title_column, 1)

        page_layout.addLayout(heading)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.search_box = QLineEdit(page)
        self.search_box.setObjectName("SearchBox")
        self.search_box.setPlaceholderText("搜索名称、扩展名、分类或路径…")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setMinimumWidth(180)
        self.search_box.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.search_box.textChanged.connect(self.refresh_file_list)

        self.type_filter = QComboBox(page)
        self.type_filter.setObjectName("SortBox")
        self.type_filter.setMinimumWidth(112)
        self.type_filter.setMaximumWidth(150)
        self.refresh_type_filter()
        self.type_filter.currentIndexChanged.connect(self.refresh_file_list)

        self.sort_box = QComboBox(page)
        self.sort_box.setObjectName("SortBox")
        self.sort_box.addItem("导入时间（最新）", "imported_at")
        self.sort_box.addItem("名称（A–Z）", "name")
        self.sort_box.addItem("文件大小（大到小）", "size")
        self.sort_box.addItem("修改时间（最新）", "modified_at")
        self.sort_box.addItem("最近打开", "last_opened_at")
        self.sort_box.setMinimumWidth(130)
        self.sort_box.setMaximumWidth(165)
        self.sort_box.currentIndexChanged.connect(self._on_sort_changed)

        self.add_button = QPushButton("＋ 添加文件", page)
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(self._pick_files)
        filters.addWidget(self.search_box, 1)
        filters.addWidget(self.type_filter)
        filters.addWidget(self.sort_box)
        filters.addWidget(self.add_button)
        page_layout.addLayout(filters)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.check_paths_button = QPushButton("检查状态", page)
        self.check_paths_button.setObjectName("ToolButton")
        self.check_paths_button.clicked.connect(self._start_path_scan)
        self.duplicates_button = QPushButton("重复检测", page)
        self.duplicates_button.setObjectName("ToolButton")
        self.duplicates_button.clicked.connect(self._start_duplicate_scan)
        self.clear_recent_button = QPushButton("清空最近记录", page)
        self.clear_recent_button.setObjectName("ToolButton")
        self.clear_recent_button.setVisible(False)
        self.clear_recent_button.clicked.connect(self._clear_recent_history)
        tools.addWidget(self.check_paths_button)
        tools.addWidget(self.duplicates_button)
        tools.addWidget(self.clear_recent_button)
        tools.addStretch(1)
        page_layout.addLayout(tools)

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
        self.file_list.file_open_requested.connect(self._open_file)
        self.file_list.file_context_menu_requested.connect(self._show_file_menu)
        page_layout.addWidget(self.file_list, 1)

        self.statusBar().showMessage("就绪 · 文件仅记录在本机数据库")
        self.statusBar().setSizeGripEnabled(True)
        self._set_empty_state("all")
        self.refresh_file_list()
        if counts.total > 0:
            QTimer.singleShot(250, self._start_path_scan)

    def refresh_type_filter(self) -> None:
        selected = self.type_filter.currentData() if self.type_filter.count() else None
        self.type_filter.blockSignals(True)
        self.type_filter.clear()
        self.type_filter.addItem("所有类型", None)
        for extension in self.database.list_extensions():
            label = extension if extension else "无扩展名"
            self.type_filter.addItem(label, extension)
        selected_index = self.type_filter.findData(selected)
        self.type_filter.setCurrentIndex(max(selected_index, 0))
        self.type_filter.blockSignals(False)

    def _on_sort_changed(self, index: int) -> None:
        sort_by = self.sort_box.itemData(index)
        self._sort_by = str(sort_by or "imported_at")
        self._descending = self._sort_by != "name"
        self.refresh_file_list()

    def _on_view_selected(self, view_id: str) -> None:
        self._current_view_id = view_id
        self.clear_recent_button.setVisible(view_id == "recent")
        if view_id == "all":
            self.page_title.setText("全部文件")
            self.page_subtitle.setText("文件只登记在 FileNest 中；原文件仍保留在原位置。")
        elif view_id == "recent":
            self.page_title.setText("最近使用")
            self.page_subtitle.setText("通过 FileNest 打开的文件会按最近时间排列。")
        elif view_id == "favorites":
            self.page_title.setText("我的收藏")
            self.page_subtitle.setText("常用文件的快捷集合，不会改变文件本身。")
        elif view_id == "starred":
            self.page_title.setText("星标文件")
            self.page_subtitle.setText("集中查看特别重要的文件。")
        elif view_id.startswith("basket:"):
            basket = self._basket_for_view(view_id)
            if basket is None:
                self.sidebar.set_active_view("all")
                self._on_view_selected("all")
                return
            self.page_title.setText(basket.name)
            self.page_subtitle.setText("篮筐是自定义文件集合，一个文件可以加入多个篮筐。")
        elif view_id.startswith("category:"):
            category = self._category_for_view(view_id)
            if category is None:
                self.sidebar.set_active_view("all")
                self._on_view_selected("all")
                return
            self.page_title.setText(category.name)
            self.page_subtitle.setText("此分类为虚拟归档，不会改变文件在磁盘上的位置。")
        else:
            logger.warning("忽略未知的导航键：%s", view_id)
            return
        self.refresh_file_list()

    def _category_for_view(self, view_id: str) -> Category | None:
        try:
            category_id = int(view_id.partition(":")[2])
        except ValueError:
            return None
        return self._category_by_id.get(category_id)

    def _basket_for_view(self, view_id: str) -> Basket | None:
        try:
            basket_id = int(view_id.partition(":")[2])
        except ValueError:
            return None
        return self._basket_by_id.get(basket_id)

    def _view_and_filters(self) -> tuple[str, int | None, int | None]:
        if self._current_view_id.startswith("category:"):
            category = self._category_for_view(self._current_view_id)
            return "all", category.id if category else None, None
        if self._current_view_id.startswith("basket:"):
            basket = self._basket_for_view(self._current_view_id)
            return "basket", None, basket.id if basket else None
        return self._current_view_id, None, None

    def refresh_file_list(self, *_args) -> None:
        try:
            view, category_id, basket_id = self._view_and_filters()
            records = self.database.list_files(
                view=view,
                category_id=category_id,
                basket_id=basket_id,
                search=self.search_box.text() if hasattr(self, "search_box") else "",
                extension_filter=(
                    self.type_filter.currentData()
                    if hasattr(self, "type_filter")
                    else None
                ),
                sort_by=self._sort_by,
                descending=self._descending,
                limit=50 if view == "recent" else None,
            )
        except Exception:
            logger.exception("刷新文件列表失败")
            self.statusBar().showMessage("读取文件列表失败，请检查本机日志。")
            return

        self._files_by_id = {record.id: record for record in records}
        self.file_list.set_recent_view(view == "recent")
        self.file_list.set_files(records)
        self.refresh_summary()
        if not records:
            self._set_empty_state(self._current_view_id)
        self.statusBar().showMessage(f"当前视图：{len(records)} 个文件")

    def _set_empty_state(self, view_id: str) -> None:
        if view_id == "all":
            title = "你的文件库准备就绪"
            description = "将文件拖进窗口，或点击“添加文件”选择一个或多个文件。"
            glyph = "▤"
        elif view_id == "recent":
            title = "还没有最近使用记录"
            description = "通过 FileNest 打开文件后，最近使用记录会显示在这里。"
            glyph = "◷"
        elif view_id == "favorites":
            title = "还没有收藏文件"
            description = "在文件上右键，可以添加或取消收藏。"
            glyph = "♡"
        elif view_id == "starred":
            title = "还没有星标文件"
            description = "在文件上右键，可以添加或取消星标。"
            glyph = "★"
        elif view_id.startswith("category:"):
            category = self._category_for_view(view_id)
            title = f"“{category.name}”分类还没有文件" if category else "分类不存在"
            description = "在文件上右键即可分配分类；分类不会移动原文件。"
            glyph = "•"
        elif view_id.startswith("basket:"):
            basket = self._basket_for_view(view_id)
            title = f"“{basket.name}”篮筐还没有文件" if basket else "篮筐不存在"
            description = "在文件上右键，选择“加入篮筐”即可添加。"
            glyph = "▣"
        else:
            title = "暂无内容"
            description = ""
            glyph = "▤"
        self.file_list.set_empty_state(title, description, glyph)

    def refresh_summary(self) -> None:
        try:
            counts: LibraryCounts = self.database.get_library_counts()
        except Exception:
            logger.exception("刷新文件统计失败")
            return
        self.total_card.set_value(counts.total)
        self.available_card.set_value(counts.available)
        self.unavailable_card.set_value(counts.unavailable)

    def _clear_recent_history(self) -> None:
        answer = QMessageBox.question(
            self,
            "清空最近使用记录",
            "确定清空最近使用列表吗？\n\n文件库中的登记、收藏、星标和文件本身都会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.database.clear_recent_history()
        except Exception as exc:
            logger.exception("清空最近使用记录失败")
            QMessageBox.warning(self, "清空失败", str(exc))
        self.refresh_file_list()

    def _pick_files(self) -> None:
        paths, _selected_filter = QFileDialog.getOpenFileNames(
            self,
            "添加文件到 FileNest（不会复制或移动原文件）",
            "",
            "所有文件 (*)",
        )
        if paths:
            self._import_paths(paths)

    def _import_paths(self, paths: list[str]) -> None:
        result = self.file_manager.import_paths(paths)
        self.refresh_type_filter()
        self.refresh_file_list()
        lines = [f"成功登记：{len(result.imported)} 个文件"]
        if result.duplicates:
            lines.append(f"已存在，跳过：{len(result.duplicates)} 个")
        if result.failures:
            lines.append(f"导入失败：{len(result.failures)} 个")
            lines.extend(f"• {path}: {reason}" for path, reason in result.failures[:5])
            if len(result.failures) > 5:
                lines.append(f"另有 {len(result.failures) - 5} 个错误未展开。")
        if result.duplicates:
            lines.append("\n重复路径不会重复登记；原文件没有被移动或复制。")
        QMessageBox.information(self, "文件导入结果", "\n".join(lines))

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if not paths:
            QMessageBox.information(self, "无法导入", "请拖入本机文件。")
            event.ignore()
            return
        self._import_paths(paths)
        event.acceptProposedAction()

    def _open_file(self, file_id: int) -> None:
        try:
            self.file_manager.open_file(file_id)
        except FileNotFoundError:
            try:
                self.database.update_file_status(file_id, "unavailable")
            except Exception:
                logger.exception("更新失效文件状态失败")
            self.refresh_file_list()
            self._prompt_unavailable_file(file_id)
            return
        except Exception as exc:
            logger.exception("打开文件失败：id=%s", file_id)
            QMessageBox.warning(self, "打开失败", f"无法打开该文件：\n\n{exc}")
        else:
            self.statusBar().showMessage("已交给系统默认程序打开文件。", 4000)
        self.refresh_file_list()

    def _show_file_menu(self, file_id: int, global_position) -> None:
        record = self.database.get_file(file_id)
        if record is None:
            self.refresh_file_list()
            return

        menu = QMenu(self)
        open_action = menu.addAction("打开")
        open_action.triggered.connect(lambda _checked=False: self._open_file(file_id))
        menu.addSeparator()

        category_menu = menu.addMenu("设置分类")
        uncategorize_action = category_menu.addAction("未分类")
        uncategorize_action.setCheckable(True)
        uncategorize_action.setChecked(record.category_id is None)
        uncategorize_action.triggered.connect(
            lambda _checked=False: self._set_file_category(file_id, None)
        )
        for category in self.categories:
            action = category_menu.addAction(category.name)
            action.setCheckable(True)
            action.setChecked(record.category_id == category.id)
            action.triggered.connect(
                lambda _checked=False, category_id=category.id: self._set_file_category(
                    file_id, category_id
                )
            )

        basket_menu = menu.addMenu("加入或移出篮筐")
        if not self.baskets:
            no_baskets = basket_menu.addAction("还没有篮筐，请先创建")
            no_baskets.setEnabled(False)
        else:
            current_baskets = set(self.database.list_file_basket_ids(file_id))
            for basket in self.baskets:
                action = basket_menu.addAction(basket.name)
                action.setCheckable(True)
                action.setChecked(basket.id in current_baskets)
                action.triggered.connect(
                    lambda checked=False, basket_id=basket.id: self._toggle_file_basket(
                        file_id, basket_id, checked
                    )
                )

        favorite_action = menu.addAction(
            "取消收藏" if record.is_favorite else "加入收藏"
        )
        favorite_action.triggered.connect(
            lambda _checked=False: self._toggle_file_flag(file_id, "is_favorite")
        )
        starred_action = menu.addAction("取消星标" if record.is_starred else "设为星标")
        starred_action.triggered.connect(
            lambda _checked=False: self._toggle_file_flag(file_id, "is_starred")
        )
        menu.addSeparator()
        check_path_action = menu.addAction("检查路径状态")
        check_path_action.triggered.connect(
            lambda _checked=False: self._check_file_path(file_id)
        )
        relink_action = menu.addAction("重新定位文件…")
        relink_action.triggered.connect(
            lambda _checked=False: self._relink_file(file_id)
        )
        menu.addSeparator()
        copy_path_action = menu.addAction("复制完整路径")
        copy_path_action.triggered.connect(
            lambda _checked=False: QApplication.clipboard().setText(record.path)
        )
        remove_action = menu.addAction("仅从 FileNest 移除记录…")
        remove_action.triggered.connect(
            lambda _checked=False: self._remove_file_record(file_id)
        )
        trash_action = menu.addAction("将源文件移入回收站并移除记录…")
        trash_action.triggered.connect(
            lambda _checked=False: self._delete_source_to_trash(file_id)
        )
        menu.exec(global_position)

    def _set_file_category(self, file_id: int, category_id: int | None) -> None:
        try:
            self.database.set_file_category(file_id, category_id)
        except Exception as exc:
            logger.exception("修改文件分类失败：id=%s", file_id)
            QMessageBox.warning(self, "分类未修改", str(exc))
        self.refresh_file_list()

    def _toggle_file_flag(self, file_id: int, flag: str) -> None:
        try:
            self.database.toggle_file_flag(file_id, flag)
        except Exception as exc:
            logger.exception("修改文件标记失败：id=%s", file_id)
            QMessageBox.warning(self, "标记未修改", str(exc))
        self.refresh_file_list()

    def _toggle_file_basket(self, file_id: int, basket_id: int, included: bool) -> None:
        try:
            if included:
                self.database.add_file_to_basket(file_id, basket_id)
            else:
                self.database.remove_file_from_basket(file_id, basket_id)
        except Exception as exc:
            logger.exception("修改文件篮筐关系失败：file=%s basket=%s", file_id, basket_id)
            QMessageBox.warning(self, "篮筐未更新", str(exc))
        self.refresh_file_list()

    def _check_file_path(self, file_id: int) -> None:
        try:
            available = self.file_manager.check_path(file_id)
        except Exception as exc:
            logger.exception("检查文件路径失败：id=%s", file_id)
            QMessageBox.warning(self, "检查失败", str(exc))
            return
        self.refresh_file_list()
        if available:
            self.statusBar().showMessage("文件路径正常。", 4000)
            return
        self._prompt_unavailable_file(file_id)

    def _prompt_unavailable_file(self, file_id: int) -> None:
        record = self.database.get_file(file_id)
        if record is None:
            return
        prompt = QMessageBox(self)
        prompt.setIcon(QMessageBox.Icon.Warning)
        prompt.setWindowTitle("文件无法访问")
        prompt.setText(f"文件“{record.name}”当前无法访问。")
        prompt.setInformativeText(
            f"原始路径：\n{record.path}\n\n"
            "可能是文件被移动、改名、删除，或所在的磁盘暂时不可用。"
            "FileNest 不会自动删除此记录。"
        )
        relink_button = prompt.addButton("重新定位文件", QMessageBox.ButtonRole.AcceptRole)
        remove_button = prompt.addButton(
            "仅移除库记录", QMessageBox.ButtonRole.DestructiveRole
        )
        keep_button = prompt.addButton("暂时保留", QMessageBox.ButtonRole.RejectRole)
        prompt.setDefaultButton(keep_button)
        prompt.exec()
        clicked = prompt.clickedButton()
        if clicked == relink_button:
            self._relink_file(file_id)
        elif clicked == remove_button:
            self._remove_file_record(file_id)

    def _relink_file(self, file_id: int) -> None:
        record = self.database.get_file(file_id)
        if record is None:
            return
        start_dir = str(Path(record.path).parent)
        new_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            f"为“{record.name}”选择新位置",
            start_dir,
            "所有文件 (*)",
        )
        if not new_path:
            return
        try:
            self.file_manager.relink(file_id, new_path)
        except Exception as exc:
            logger.exception("重新定位文件失败：id=%s", file_id)
            QMessageBox.warning(self, "重新定位失败", str(exc))
            return
        self.refresh_type_filter()
        self.refresh_file_list()
        self.statusBar().showMessage("文件路径已更新，分类和标记已保留。", 5000)

    def _delete_source_to_trash(self, file_id: int) -> None:
        record = self.database.get_file(file_id)
        if record is None:
            return
        source_exists = is_file_available(record.path)
        if not source_exists:
            QMessageBox.warning(
                self,
                "无法删除源文件",
                "当前路径找不到文件，因此不会执行物理删除。\n\n"
                "你可以重新定位文件、仅移除库记录，或暂时保留。",
            )
            return

        answer = QMessageBox.question(
            self,
            "确认移入回收站",
            "以下源文件将被移入系统回收站：\n\n"
            f"{record.path}\n\n"
            "确认后，FileNest 会再移除对应的库记录。此操作不会永久删除文件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            self.file_manager.move_source_to_trash(file_id)
        except Exception as exc:
            logger.exception("移入回收站失败：%s", record.path)
            QMessageBox.critical(
                self,
                "移入回收站失败",
                f"源文件没有被 FileNest 移除，数据库记录仍保留。\n\n{exc}",
            )
            return

        try:
            self.database.remove_file_record(file_id)
        except Exception as exc:
            logger.exception("源文件已进回收站，但移除库记录失败：id=%s", file_id)
            try:
                self.database.update_file_status(file_id, "unavailable")
            except Exception:
                logger.exception("标记已入回收站的文件记录为不可用失败")
            QMessageBox.warning(
                self,
                "源文件已移入回收站",
                "文件已进入回收站，但数据库记录未能移除；记录会保留，"
                f"之后可手动处理。\n\n{exc}",
            )
        else:
            QMessageBox.information(self, "已移入回收站", "源文件已移入系统回收站。")
        self.refresh_type_filter()
        self.refresh_file_list()

    def _remove_file_record(self, file_id: int) -> None:
        record = self.database.get_file(file_id)
        if record is None:
            return
        answer = QMessageBox.question(
            self,
            "仅移除库记录",
            f"要从 FileNest 中移除这条记录吗？\n\n{record.path}\n\n"
            "这只会删除数据库记录，不会删除、移动或修改磁盘上的源文件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.database.remove_file_record(file_id)
        except Exception as exc:
            logger.exception("移除文件记录失败：id=%s", file_id)
            QMessageBox.warning(self, "移除失败", str(exc))
        self.refresh_type_filter()
        self.refresh_file_list()

    def _open_category_manager(self) -> None:
        dialog = CategoryManagerDialog(self.database, self)
        dialog.categories_changed.connect(self.refresh_categories)
        dialog.exec()

    def _open_basket_manager(self) -> None:
        dialog = BasketManagerDialog(self.database, self)
        dialog.baskets_changed.connect(self.refresh_baskets)
        dialog.exec()

    def refresh_baskets(self) -> None:
        try:
            self.baskets = self.database.list_baskets()
        except Exception:
            logger.exception("刷新篮筐列表失败")
            return
        self._basket_by_id = {basket.id: basket for basket in self.baskets}
        self.sidebar.set_baskets(self.baskets)
        if self._current_view_id.startswith("basket:"):
            basket = self._basket_for_view(self._current_view_id)
            if basket is None:
                self._current_view_id = "all"
                self.sidebar.set_active_view("all")
                self._on_view_selected("all")
                return
            self.page_title.setText(basket.name)
        self.refresh_file_list()

    def refresh_categories(self) -> None:
        try:
            self.categories = self.database.list_categories()
        except Exception:
            logger.exception("刷新分类列表失败")
            return
        self._category_by_id = {category.id: category for category in self.categories}
        self.sidebar.set_categories(self.categories)

        if self._current_view_id.startswith("category:"):
            category = self._category_for_view(self._current_view_id)
            if category is None:
                self._current_view_id = "all"
                self.sidebar.set_active_view("all")
                self._on_view_selected("all")
                return
            self.page_title.setText(category.name)
        self.refresh_file_list()

    def _start_path_scan(self) -> None:
        if self._status_worker is not None and self._status_worker.isRunning():
            return
        total = self.database.get_library_counts().total
        if total == 0:
            QMessageBox.information(self, "检查文件状态", "文件库当前没有登记文件。")
            return
        progress = QProgressDialog("正在检查文件路径…", "取消", 0, total, self)
        progress.setWindowTitle("文件状态检查")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        worker = FileStatusWorker(self.database, self)
        self._status_worker = worker
        self._path_progress = progress
        worker.progress.connect(self._update_path_progress)
        progress.canceled.connect(worker.cancel)
        worker.scan_complete.connect(self._on_path_scan_complete)
        worker.finished.connect(
            lambda _=None, current=worker: self._release_worker("status", current)
        )
        progress.show()
        worker.start()

    def _update_path_progress(self, current: int, total: int) -> None:
        if self._path_progress is not None:
            self._path_progress.setMaximum(max(1, total))
            self._path_progress.setValue(current)

    def _on_path_scan_complete(
        self, normal: int, unavailable: int, checked: int, cancelled: bool, error: str
    ) -> None:
        if self._path_progress is not None:
            self._path_progress.close()
            self._path_progress = None
        self.refresh_file_list()
        if error:
            QMessageBox.warning(self, "检查未完成", f"检查过程中发生错误：\n\n{error}")
        elif cancelled:
            self.statusBar().showMessage(f"检查已取消：已检查 {checked} 个文件。", 6000)
        else:
            self.statusBar().showMessage(
                f"检查完成：可用 {normal} 个，不可用 {unavailable} 个。", 7000
            )

    def _start_duplicate_scan(self) -> None:
        if self._duplicate_worker is not None and self._duplicate_worker.isRunning():
            return
        if self.database.get_library_counts().total == 0:
            QMessageBox.information(self, "重复文件检测", "文件库当前没有登记文件。")
            return
        progress = QProgressDialog("正在准备重复文件检测…", "取消", 0, 1000, self)
        progress.setWindowTitle("重复文件检测")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        worker = DuplicateScanWorker(self.database, self)
        self._duplicate_worker = worker
        self._duplicate_progress = progress
        worker.progress.connect(self._update_duplicate_progress)
        progress.canceled.connect(worker.cancel)
        worker.scan_complete.connect(self._on_duplicate_scan_complete)
        worker.finished.connect(
            lambda _=None, current=worker: self._release_worker("duplicate", current)
        )
        progress.show()
        worker.start()

    def _update_duplicate_progress(self, processed: int, total: int, filename: str) -> None:
        if self._duplicate_progress is None:
            return
        value = int(processed * 1000 / total) if total > 0 else 0
        self._duplicate_progress.setValue(min(value, 1000))
        self._duplicate_progress.setLabelText(f"正在计算：{filename}")

    def _on_duplicate_scan_complete(
        self, result: DuplicateScanResult, error: str
    ) -> None:
        if self._duplicate_progress is not None:
            self._duplicate_progress.close()
            self._duplicate_progress = None
        if error:
            QMessageBox.warning(self, "重复检测失败", error)
            return
        if result.cancelled:
            self.statusBar().showMessage("重复检测已取消；显示已完成部分的结果。", 6000)
        DuplicateResultsDialog(result, self).exec()

    def _release_worker(self, kind: str, worker) -> None:
        if kind == "status" and self._status_worker is worker:
            self._status_worker = None
        elif kind == "duplicate" and self._duplicate_worker is worker:
            self._duplicate_worker = None

    def closeEvent(self, event) -> None:
        for worker in (self._status_worker, self._duplicate_worker):
            if worker is not None and worker.isRunning():
                worker.cancel()
                worker.wait()
        for progress in (self._path_progress, self._duplicate_progress):
            if progress is not None:
                progress.close()
        try:
            self.database.close()
        except Exception:
            logger.exception("关闭数据库连接时发生错误")
        event.accept()
