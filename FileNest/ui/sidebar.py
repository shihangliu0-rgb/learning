"""Navigation sidebar for library views and user-managed categories."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from database.models import Basket, Category


class Sidebar(QFrame):
    """Fixed-width navigation panel with refreshable categories and baskets."""

    view_selected = Signal(str)
    manage_categories_requested = Signal()
    manage_baskets_requested = Signal()

    def __init__(
        self,
        categories: list[Category],
        parent: QWidget | None = None,
        baskets: list[Basket] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(246)
        self._buttons: dict[str, QPushButton] = {}
        self.active_view_id = "all"

        root = QVBoxLayout(self)
        root.setContentsMargins(15, 18, 15, 14)
        root.setSpacing(10)

        brand = QWidget(self)
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(3, 0, 3, 4)
        brand_layout.setSpacing(11)
        mark = QLabel("F", brand)
        mark.setObjectName("BrandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(42, 42)

        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(1)
        name = QLabel("FileNest", brand)
        name.setObjectName("BrandName")
        subname = QLabel("文件归档助手", brand)
        subname.setObjectName("BrandSubname")
        brand_text.addWidget(name)
        brand_text.addWidget(subname)
        brand_layout.addWidget(mark)
        brand_layout.addLayout(brand_text, 1)
        root.addWidget(brand)

        scroll = QScrollArea(self)
        scroll.setObjectName("SidebarScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        content = QWidget(scroll)
        self._content_layout = QVBoxLayout(content)
        self._content_layout.setContentsMargins(0, 4, 3, 4)
        self._content_layout.setSpacing(3)

        self._add_section(self._content_layout, "文件库")
        for view_id, glyph, label in (
            ("all", "▦", "全部文件"),
            ("recent", "◷", "最近使用"),
            ("favorites", "♡", "我的收藏"),
            ("starred", "★", "星标文件"),
        ):
            self._add_nav_button(self._content_layout, view_id, glyph, label)

        self._add_section(self._content_layout, "文件分类")
        self._category_container = QWidget(content)
        self._category_layout = QVBoxLayout(self._category_container)
        self._category_layout.setContentsMargins(0, 0, 0, 0)
        self._category_layout.setSpacing(3)
        self._content_layout.addWidget(self._category_container)
        self.manage_categories_button = QPushButton("＋ 管理分类", content)
        self.manage_categories_button.setObjectName("NavButton")
        self.manage_categories_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.manage_categories_button.setMinimumHeight(34)
        self.manage_categories_button.clicked.connect(
            lambda _checked=False: self.manage_categories_requested.emit()
        )
        self._content_layout.addWidget(self.manage_categories_button)

        self._add_section(self._content_layout, "我的篮筐")
        self._basket_container = QWidget(content)
        self._basket_layout = QVBoxLayout(self._basket_container)
        self._basket_layout.setContentsMargins(0, 0, 0, 0)
        self._basket_layout.setSpacing(3)
        self._content_layout.addWidget(self._basket_container)
        self.manage_baskets_button = QPushButton("＋ 管理篮筐", content)
        self.manage_baskets_button.setObjectName("NavButton")
        self.manage_baskets_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.manage_baskets_button.setMinimumHeight(34)
        self.manage_baskets_button.clicked.connect(
            lambda _checked=False: self.manage_baskets_requested.emit()
        )
        self._content_layout.addWidget(self.manage_baskets_button)
        self._content_layout.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)
        footer = QLabel("本地保存 · 不上传文件", self)
        footer.setObjectName("SidebarFooter")
        footer.setContentsMargins(7, 5, 0, 0)
        root.addWidget(footer)

        self.set_categories(categories)
        self.set_baskets(baskets or [])
        self.set_active_view("all")

    @staticmethod
    def _add_section(layout: QVBoxLayout, title: str) -> None:
        label = QLabel(title)
        label.setObjectName("SidebarSection")
        layout.addWidget(label)

    def _add_nav_button(
        self,
        layout: QVBoxLayout,
        view_id: str,
        glyph: str,
        label: str,
    ) -> None:
        button = QPushButton(f"{glyph}    {label}")
        button.setObjectName("NavButton")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumHeight(37)
        button.setToolTip(label)
        button.clicked.connect(
            lambda _checked=False, selected_id=view_id: self._select_view(selected_id)
        )
        self._buttons[view_id] = button
        layout.addWidget(button)

    def _select_view(self, view_id: str) -> None:
        self.set_active_view(view_id)
        self.view_selected.emit(view_id)

    def set_active_view(self, view_id: str) -> None:
        self.active_view_id = view_id
        for key, button in self._buttons.items():
            button.setChecked(key == view_id)

    @staticmethod
    def _clear_collection_buttons(layout: QVBoxLayout, buttons: dict[str, QPushButton], prefix: str) -> None:
        for key in [key for key in buttons if key.startswith(prefix)]:
            buttons.pop(key, None)
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def set_categories(self, categories: list[Category]) -> None:
        for key in [key for key in self._buttons if key.startswith("category:")]:
            self._buttons.pop(key, None)
        self._clear_layout(self._category_layout)
        if not categories:
            hint = QLabel("还没有分类，点击下方管理分类添加", self._category_container)
            hint.setObjectName("BasketHint")
            hint.setWordWrap(True)
            hint.setContentsMargins(9, 3, 8, 5)
            self._category_layout.addWidget(hint)
        else:
            for category in categories:
                self._add_nav_button(
                    self._category_layout,
                    f"category:{category.id}",
                    "•",
                    category.name,
                )
        self._restore_checked_button()

    def set_baskets(self, baskets: list[Basket]) -> None:
        for key in [key for key in self._buttons if key.startswith("basket:")]:
            self._buttons.pop(key, None)
        self._clear_layout(self._basket_layout)
        if not baskets:
            hint = QLabel("还没有自定义篮筐", self._basket_container)
            hint.setObjectName("BasketHint")
            hint.setContentsMargins(9, 3, 8, 5)
            self._basket_layout.addWidget(hint)
        else:
            for basket in baskets:
                self._add_nav_button(
                    self._basket_layout,
                    f"basket:{basket.id}",
                    "▣",
                    basket.name,
                )
        self._restore_checked_button()

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _restore_checked_button(self) -> None:
        for key, button in self._buttons.items():
            button.setChecked(key == self.active_view_id)
