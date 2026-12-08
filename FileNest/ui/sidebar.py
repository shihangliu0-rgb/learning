"""Navigation sidebar for library views and virtual categories."""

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

from database.models import Category


class Sidebar(QFrame):
    """Fixed-width navigation panel; emits a stable view key when selected."""

    view_selected = Signal(str)

    def __init__(self, categories: list[Category], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(246)
        self._buttons: dict[str, QPushButton] = {}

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
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 4, 3, 4)
        content_layout.setSpacing(3)

        self._add_section(content_layout, "文件库")
        for view_id, glyph, label in (
            ("all", "▦", "全部文件"),
            ("recent", "◷", "最近使用"),
            ("favorites", "♡", "我的收藏"),
            ("starred", "★", "星标文件"),
        ):
            self._add_nav_button(content_layout, view_id, glyph, label)

        self._add_section(content_layout, "文件分类")
        for category in categories:
            self._add_nav_button(
                content_layout,
                f"category:{category.id}",
                "•",
                category.name,
            )

        self._add_section(content_layout, "我的篮筐")
        basket_hint = QLabel("自定义篮筐将在后续阶段加入", content)
        basket_hint.setObjectName("BasketHint")
        basket_hint.setWordWrap(True)
        basket_hint.setContentsMargins(9, 2, 8, 7)
        content_layout.addWidget(basket_hint)
        content_layout.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        footer = QLabel("本地保存 · 不上传文件", self)
        footer.setObjectName("SidebarFooter")
        footer.setContentsMargins(7, 5, 0, 0)
        root.addWidget(footer)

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
        """Update the checked item without emitting a navigation event."""

        for key, button in self._buttons.items():
            button.setChecked(key == view_id)
