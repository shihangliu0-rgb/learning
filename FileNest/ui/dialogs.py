"""Small dialogs for editing categories, baskets and reviewing scan results."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.duplicate_checker import DuplicateScanResult
from database.db_manager import DatabaseError, DatabaseManager


class _NamedCollectionDialog(QDialog):
    """Shared UI for the simple add/rename/delete collection dialogs."""

    changed = Signal()

    def __init__(self, database: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.database = database
        self.collection_title = "集合"
        self.collection_description = ""
        self._load_items = list
        self._create_item = lambda _name: None
        self._rename_item = lambda _item_id, _name: None
        self._delete_item = lambda _item_id: None

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(10)
        self.help_text = QLabel(self)
        self.help_text.setWordWrap(True)
        root.addWidget(self.help_text)

        self.item_list = QListWidget(self)
        self.item_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.item_list.itemDoubleClicked.connect(lambda _item: self._rename_selected())
        self.item_list.itemSelectionChanged.connect(self._update_action_state)
        root.addWidget(self.item_list, 1)

        actions = QHBoxLayout()
        self.add_button = QPushButton(self)
        self.rename_button = QPushButton("重命名", self)
        self.delete_button = QPushButton(self)
        self.add_button.clicked.connect(self._add_item)
        self.rename_button.clicked.connect(self._rename_selected)
        self.delete_button.clicked.connect(self._delete_selected)
        actions.addWidget(self.add_button)
        actions.addWidget(self.rename_button)
        actions.addWidget(self.delete_button)
        root.addLayout(actions)

        close_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        close_box.rejected.connect(self.reject)
        root.addWidget(close_box)

    def _selected_item(self) -> tuple[int, str] | None:
        item = self.item_list.currentItem()
        if item is None:
            return None
        return int(item.data(Qt.ItemDataRole.UserRole)), item.text()

    def _reload_items(self, selected_id: int | None = None) -> None:
        self.item_list.clear()
        try:
            items = self._load_items()
        except DatabaseError as exc:
            QMessageBox.critical(self, f"读取{self.collection_title}失败", str(exc))
            items = []
        selected_row = -1
        for index, (item_id, name) in enumerate(items):
            row = QListWidgetItem(name)
            row.setData(Qt.ItemDataRole.UserRole, item_id)
            self.item_list.addItem(row)
            if item_id == selected_id:
                selected_row = index
        if selected_row >= 0:
            self.item_list.setCurrentRow(selected_row)
        self._update_action_state()

    def _update_action_state(self) -> None:
        enabled = self._selected_item() is not None
        self.rename_button.setEnabled(enabled)
        self.delete_button.setEnabled(enabled)

    def _show_operation_error(self, title: str, exc: Exception) -> None:
        QMessageBox.warning(self, title, str(exc))

    def _add_item(self) -> None:
        name, accepted = QInputDialog.getText(
            self, f"新增{self.collection_title}", f"请输入{self.collection_title}名称："
        )
        if not accepted:
            return
        try:
            item = self._create_item(name)
        except (ValueError, DatabaseError) as exc:
            self._show_operation_error(f"无法新增{self.collection_title}", exc)
            return
        item_id = getattr(item, "id", None)
        self.changed.emit()
        self._reload_items(item_id)

    def _rename_selected(self) -> None:
        selected = self._selected_item()
        if selected is None:
            return
        item_id, old_name = selected
        name, accepted = QInputDialog.getText(
            self,
            f"重命名{self.collection_title}",
            f"请输入新的{self.collection_title}名称：",
            text=old_name,
        )
        if not accepted:
            return
        try:
            self._rename_item(item_id, name)
        except (ValueError, KeyError, DatabaseError) as exc:
            self._show_operation_error(f"无法修改{self.collection_title}", exc)
            return
        self.changed.emit()
        self._reload_items(item_id)

    def _delete_selected(self) -> None:
        selected = self._selected_item()
        if selected is None:
            return
        item_id, name = selected
        answer = QMessageBox.question(
            self,
            f"确认删除{self.collection_title}",
            self.collection_description.format(name=name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._delete_item(item_id)
        except (KeyError, DatabaseError) as exc:
            self._show_operation_error(f"无法删除{self.collection_title}", exc)
            return
        self.changed.emit()
        self._reload_items()


class CategoryManagerDialog(_NamedCollectionDialog):
    """Let the user add, rename and delete virtual categories."""

    categories_changed = Signal()

    def __init__(self, database: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(database, parent)
        self.setWindowTitle("管理文件分类")
        self.setMinimumWidth(430)
        self.setMinimumHeight(420)
        self.collection_title = "分类"
        self.help_text.setText(
            "分类由你自行维护。删除分类不会删除文件，只会让相关文件变为未分类。"
        )
        self.add_button.setText("＋ 新增分类")
        self.delete_button.setText("删除分类")
        self.collection_description = (
            "确定删除分类“{name}”吗？\n\n分类下的文件记录会保留，并变为未分类；"
            "不会删除磁盘上的文件。"
        )
        self._load_items = lambda: [
            (item.id, item.name) for item in self.database.list_categories()
        ]
        self._create_item = self.database.create_category
        self._rename_item = self.database.rename_category
        self._delete_item = self.database.delete_category
        self.changed.connect(self.categories_changed.emit)
        self._reload_items()


class BasketManagerDialog(_NamedCollectionDialog):
    """Let the user create independent named collections of files."""

    baskets_changed = Signal()

    def __init__(self, database: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(database, parent)
        self.setWindowTitle("管理我的篮筐")
        self.setMinimumWidth(430)
        self.setMinimumHeight(390)
        self.collection_title = "篮筐"
        self.help_text.setText(
            "一个文件可以加入多个篮筐。删除篮筐只会解除集合关系，不会删除文件。"
        )
        self.add_button.setText("＋ 新建篮筐")
        self.delete_button.setText("删除篮筐")
        self.collection_description = (
            "确定删除篮筐“{name}”吗？\n\n篮筐中的文件记录会保留，只移除篮筐关系。"
        )
        self._load_items = lambda: [
            (item.id, item.name) for item in self.database.list_baskets()
        ]
        self._create_item = self.database.create_basket
        self._rename_item = self.database.rename_basket
        self._delete_item = self.database.delete_basket
        self.changed.connect(self.baskets_changed.emit)
        self._reload_items()


class DuplicateResultsDialog(QDialog):
    """Show duplicate SHA-256 groups and their complete source paths."""

    def __init__(self, result: DuplicateScanResult, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("重复文件检测结果")
        self.resize(760, 520)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        completion = "（检测已取消，以下为已完成部分）" if result.cancelled else ""
        summary = QLabel(
            f"发现 {len(result.groups)} 组内容相同的文件；"
            f"已检查 {result.checked_files} 个候选文件，"
            f"跳过无法读取的路径 {len(result.skipped_paths)} 个。"
            f"不会自动删除任何文件。{completion}",
            self,
        )
        summary.setWordWrap(True)
        root.addWidget(summary)

        self.results_text = QPlainTextEdit(self)
        self.results_text.setReadOnly(True)
        self.results_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        if result.groups:
            blocks = []
            for index, group in enumerate(result.groups, start=1):
                lines = [
                    f"重复组 {index} · SHA-256: {group.sha256}",
                    *(
                        f"  {file_record.name} ({file_record.size:,} bytes)\n"
                        f"    {file_record.path}"
                        for file_record in group.files
                    ),
                ]
                blocks.append("\n".join(lines))
            self.results_text.setPlainText("\n\n".join(blocks))
        else:
            self.results_text.setPlainText("没有发现内容完全相同的文件。")
        root.addWidget(self.results_text, 1)

        footer = QHBoxLayout()
        copy_button = QPushButton("复制结果", self)
        copy_button.clicked.connect(
            lambda: QApplication.clipboard().setText(self.results_text.toPlainText())
        )
        footer.addWidget(copy_button)
        footer.addStretch(1)
        close_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        close_box.rejected.connect(self.reject)
        footer.addWidget(close_box)
        root.addLayout(footer)
