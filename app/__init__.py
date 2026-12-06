# -*- coding: utf-8 -*-
"""随机抽人 · 桌面版应用包。

模块划分：
    config    运行时路径、全局常量、旧数据迁移
    models    成员/名单的数据结构与归一化
    storage   data.json 读写
    keywords  表头关键词与分组列识别
    importer  Excel / CSV 读取与版式识别
    drawing   抽取池与加权抽样
    ui        界面：主窗口与两个对话框
"""

__version__ = "2.1.0"