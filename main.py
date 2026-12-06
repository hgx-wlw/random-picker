# -*- coding: utf-8 -*-
"""随机抽人 · Python 桌面版入口

依赖：PySide6、openpyxl
运行：python main.py
打包：pyinstaller 随机抽人.spec
"""

import sys

from PySide6.QtWidgets import QApplication

from app.config import APP_TITLE, migrate_legacy_data
from app.ui.main_window import MainWindow


def main():
    migrate_legacy_data()
    QApplication.setApplicationName(APP_TITLE)
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()