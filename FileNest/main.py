"""Application entry point for FileNest."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from database.db_manager import DatabaseError, DatabaseManager, get_app_data_dir
from ui.main_window import MainWindow
from ui.styles import APP_STYLE


def configure_logging() -> None:
    """Write a small UTF-8 rotating log in the user's local app-data folder."""

    try:
        data_dir = get_app_data_dir()
        data_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            data_dir / "filenest.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[handler],
        )
    except OSError:
        # Still keep useful diagnostics if a restricted machine prevents a
        # log file from being created; the database will show its own error.
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )


def main() -> int:
    configure_logging()
    logger = logging.getLogger(__name__)
    app = QApplication(sys.argv)
    app.setApplicationName("FileNest")
    app.setApplicationDisplayName("FileNest · 文件归档助手")
    app.setOrganizationName("FileNest")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(APP_STYLE)

    database: DatabaseManager | None = None
    try:
        database = DatabaseManager()
        database.initialize()
    except DatabaseError as exc:
        logger.exception("数据库初始化失败")
        QMessageBox.critical(
            None,
            "FileNest 启动失败",
            "无法安全地初始化本地数据库。\n\n"
            f"{exc}\n\n没有删除或修改任何原始文件。",
        )
        if database is not None:
            database.close()
        return 1

    assert database is not None

    try:
        window = MainWindow(database)
    except Exception as exc:
        logger.exception("创建主窗口失败")
        QMessageBox.critical(
            None,
            "FileNest 启动失败",
            f"创建主窗口时发生错误：\n\n{exc}",
        )
        database.close()
        return 1

    window.show()
    exit_code = app.exec()
    # MainWindow.closeEvent closes the manager; this is an idempotent safety
    # net in case the event loop exits by another route.
    database.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
