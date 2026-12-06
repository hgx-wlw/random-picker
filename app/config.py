# -*- coding: utf-8 -*-
"""运行时路径、全局常量与旧数据迁移。"""

import os
import shutil
import sys

APP_TITLE = "随机抽人"


def app_dir():
    """exe 所在目录（打包后）或源码目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir():
    """数据目录：按系统放到各自的用户数据目录下。"""
    if not getattr(sys, "frozen", False):
        return app_dir()

    home = os.path.expanduser("~")
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    elif sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")

    path = os.path.join(base, APP_TITLE)
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except OSError:
        return app_dir()


DATA_FILE = os.path.join(data_dir(), "data.json")


def migrate_legacy_data():
    """把旧版放在 exe 旁边的 data.json 搬到新数据目录。"""
    old = os.path.join(app_dir(), "data.json")
    if os.path.abspath(old) == os.path.abspath(DATA_FILE):
        return
    if os.path.exists(DATA_FILE) or not os.path.exists(old):
        return
    try:
        shutil.copy2(old, DATA_FILE)
    except OSError:
        pass