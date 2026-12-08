"""Shared Qt stylesheet for FileNest's light desktop theme."""

APP_STYLE = """
QWidget {
    color: #202938;
    font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 10pt;
}
QMainWindow, QWidget#ContentRoot {
    background: #F4F6FA;
}
QFrame#Sidebar {
    background: #FFFFFF;
    border-right: 1px solid #E6EAF0;
}
QLabel#BrandMark {
    background: #DDF4ED;
    color: #12745B;
    border-radius: 12px;
    font-size: 18pt;
    font-weight: 800;
}
QLabel#BrandName {
    color: #172231;
    font-size: 13pt;
    font-weight: 700;
}
QLabel#BrandSubname {
    color: #8490A1;
    font-size: 8.5pt;
}
QLabel#SidebarSection {
    color: #8A95A5;
    font-size: 8.5pt;
    font-weight: 700;
    padding: 12px 8px 4px 8px;
}
QPushButton#NavButton {
    background: transparent;
    color: #596578;
    border: none;
    border-radius: 8px;
    text-align: left;
    padding: 8px 10px;
    min-height: 20px;
    font-weight: 500;
}
QPushButton#NavButton:hover {
    background: #F3F6F8;
    color: #263445;
}
QPushButton#NavButton:checked {
    background: #E9F6F1;
    color: #13765C;
    font-weight: 700;
}
QLabel#BasketHint, QLabel#SidebarFooter {
    color: #98A2B1;
    font-size: 8.5pt;
}
QLabel#PageTitle {
    color: #1B2736;
    font-size: 22pt;
    font-weight: 750;
}
QLabel#PageSubtitle {
    color: #748093;
    font-size: 9.5pt;
}
QLabel#MilestoneBadge {
    background: #EDF2F8;
    color: #66748A;
    border-radius: 10px;
    padding: 4px 9px;
    font-size: 8pt;
    font-weight: 600;
}
QLineEdit#SearchBox {
    background: #FFFFFF;
    color: #273447;
    border: 1px solid #E0E5EC;
    border-radius: 9px;
    padding: 9px 12px;
    min-width: 195px;
}
QLineEdit#SearchBox:disabled {
    background: #EEF1F5;
    color: #8792A3;
    border-color: #E7EAF0;
}
QPushButton#PrimaryButton {
    background: #147A60;
    color: white;
    border: none;
    border-radius: 9px;
    padding: 10px 15px;
    font-weight: 700;
}
QPushButton#PrimaryButton:hover:!disabled {
    background: #106B54;
}
QPushButton#PrimaryButton:disabled {
    background: #C9D9D4;
    color: #F8FBFA;
}
QPushButton#ToolButton {
    background: #FFFFFF;
    color: #536174;
    border: 1px solid #E0E5EC;
    border-radius: 8px;
    padding: 8px 11px;
    font-weight: 600;
}
QPushButton#ToolButton:hover {
    background: #F6F8FA;
    border-color: #C8D1DC;
}
QComboBox#SortBox {
    background: #FFFFFF;
    color: #536174;
    border: 1px solid #E0E5EC;
    border-radius: 8px;
    padding: 8px 10px;
    min-height: 18px;
}
QComboBox#SortBox::drop-down {
    border: none;
    width: 24px;
}
QFrame#StatCard {
    background: #FFFFFF;
    border: 1px solid #E9EDF2;
    border-radius: 11px;
}
QLabel#StatValue {
    color: #202D3D;
    font-size: 17pt;
    font-weight: 700;
}
QLabel#StatCaption {
    color: #8290A2;
    font-size: 8.5pt;
}
QTableWidget#FileTable {
    background: #FFFFFF;
    border: 1px solid #E6EAF0;
    border-radius: 11px;
    gridline-color: #F0F2F5;
    selection-background-color: #E9F6F1;
    selection-color: #1D3D34;
    outline: 0;
}
QHeaderView::section {
    background: #FAFBFC;
    color: #687588;
    border: none;
    border-bottom: 1px solid #E6EAF0;
    padding: 12px 10px;
    font-weight: 700;
}
QTableWidget::item {
    padding-left: 8px;
    padding-right: 8px;
    border-bottom: 1px solid #F0F2F5;
}
QLabel#EmptyIcon {
    background: #E9F6F1;
    color: #17775E;
    border-radius: 34px;
    font-size: 23pt;
    font-weight: 700;
}
QLabel#EmptyTitle {
    color: #324052;
    font-size: 12pt;
    font-weight: 700;
}
QLabel#EmptyHint {
    color: #8792A3;
    font-size: 9pt;
}
QStatusBar {
    background: #FFFFFF;
    color: #7B8798;
    border-top: 1px solid #E6EAF0;
    font-size: 8.5pt;
}
QDialog {
    background: #F8FAFC;
}
QListWidget, QPlainTextEdit {
    background: #FFFFFF;
    border: 1px solid #E0E5EC;
    border-radius: 8px;
    padding: 6px;
}
QProgressDialog QLabel {
    color: #465469;
}
QScrollArea#SidebarScroll {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #D5DBE4;
    border-radius: 4px;
    min-height: 22px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""
