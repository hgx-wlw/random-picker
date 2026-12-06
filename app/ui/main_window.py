# -*- coding: utf-8 -*-
"""主窗口：名单管理、导入导出、抽取与记录。"""

import csv
import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog, QGroupBox,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.config import APP_TITLE, DATA_FILE
from app.drawing import build_pool, weighted_sample
from app.importer import read_table
from app.keywords import default_keywords
from app.models import group_of, make_member, member_key
from app.storage import load_data, save_data
from app.ui.import_dialog import ImportDialog
from app.ui.keyword_dialog import KeywordDialog

COL_CHECK, COL_INDEX, COL_NAME, COL_GROUP, COL_WEIGHT, COL_EXCLUDE, COL_ACTION = range(7)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1120, 720)

        self.data = load_data()
        self.keywords = self.data["keywords"]
        self.settings = self.data["settings"]
        self._loading = False

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.addLayout(self._build_top_bar())

        body = QSplitter(Qt.Horizontal)
        body.addWidget(self._build_member_panel())
        body.addWidget(self._build_draw_panel())
        body.setSizes([640, 460])
        root.addWidget(body, 1)

        self.hint = QLabel("数据自动保存到：" + DATA_FILE)
        self.hint.setStyleSheet("color:#888;font-size:12px;")
        root.addWidget(self.hint)

        self.refresh_lists_combo()
        self.restore_settings()
        self.refresh_all()

    # ------------------------------------------------------------ 界面构建
    def _build_top_bar(self):
        """顶部：标题 / 名单切换 / 关键词设置。"""
        top = QHBoxLayout()
        self.title_edit = QLineEdit(self.data.get("title") or APP_TITLE)
        self.title_edit.setMaximumWidth(180)
        self.title_edit.editingFinished.connect(self.on_title_changed)
        top.addWidget(QLabel("标题"))
        top.addWidget(self.title_edit)

        self.cb_lists = QComboBox()
        self.cb_lists.setMinimumWidth(180)
        self.cb_lists.currentIndexChanged.connect(self.on_switch_list)
        top.addWidget(QLabel("名单"))
        top.addWidget(self.cb_lists)
        for text, fn in (("新建", self.new_list), ("重命名", self.rename_list), ("删除", self.delete_list)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
        top.addStretch()
        b_kw = QPushButton("关键词设置")
        b_kw.clicked.connect(self.edit_keywords)
        top.addWidget(b_kw)
        return top

    def _build_member_panel(self):
        """左侧：成员表格与批量操作。"""
        left = QWidget()
        lay = QVBoxLayout(left)

        head = QHBoxLayout()
        self.lbl_count = QLabel("成员名单")
        head.addWidget(self.lbl_count)
        head.addStretch()
        for text, fn in (("+ 添加", self.add_member), ("导入表格", self.import_file),
                         ("导出名单", self.export_members), ("删除选中", self.delete_checked),
                         ("清空", self.clear_members)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            head.addWidget(b)
        lay.addLayout(head)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["选", "#", "姓名", "分组/备注", "权重", "排除", "操作"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        for col, width in ((COL_CHECK, 34), (COL_INDEX, 40), (COL_NAME, 150),
                           (COL_GROUP, 160), (COL_WEIGHT, 60), (COL_EXCLUDE, 56), (COL_ACTION, 64)):
            self.table.setColumnWidth(col, width)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemChanged.connect(self.on_item_changed)
        lay.addWidget(self.table, 1)
        return left

    def _build_draw_panel(self):
        """右侧：抽取设置、分组筛选、抽取按钮与记录。"""
        right = QWidget()
        lay = QVBoxLayout(right)

        lay.addWidget(self._build_settings_box())
        lay.addWidget(self._build_group_box())

        self.btn_draw = QPushButton("开始抽取")
        self.btn_draw.setMinimumHeight(44)
        self.btn_draw.setStyleSheet("font-size:16px;font-weight:bold;")
        self.btn_draw.clicked.connect(self.start_draw)
        lay.addWidget(self.btn_draw)

        self.result_label = QLabel("准备就绪")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setMinimumHeight(90)
        self.result_label.setWordWrap(True)
        self.result_label.setStyleSheet(
            "font-size:22px;font-weight:bold;border:1px dashed #ccc;border-radius:10px;")
        lay.addWidget(self.result_label)

        lay.addWidget(self._build_history_box(), 1)
        return right

    def _build_settings_box(self):
        box = QGroupBox("抽取设置")
        s = QVBoxLayout(box)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("抽取人数"))
        self.spin_count = QSpinBox()
        self.spin_count.setRange(1, 9999)
        r1.addWidget(self.spin_count)
        r1.addStretch()
        s.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("方式"))
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("不放回（抽过的本轮不再出现）", "norepeat")
        self.cb_mode.addItem("放回（每次都全员随机）", "repeat")
        r2.addWidget(self.cb_mode, 1)
        s.addLayout(r2)

        self.ck_remove = QCheckBox("抽中后从名单移出")
        self.ck_weight = QCheckBox("按权重抽取")
        self.ck_weight.setChecked(True)
        s.addWidget(self.ck_remove)
        s.addWidget(self.ck_weight)

        self.cb_mode.currentIndexChanged.connect(self.on_settings_changed)
        self.ck_weight.toggled.connect(self.on_settings_changed)
        self.ck_remove.toggled.connect(self.on_settings_changed)
        return box

    def _build_group_box(self):
        box = QGroupBox("分组筛选")
        g = QVBoxLayout(box)

        self.lbl_pool = QLabel("可抽 0 人")
        self.lbl_pool.setStyleSheet("color:#666;")
        g.addWidget(self.lbl_pool)

        self.group_list = QListWidget()
        self.group_list.setMaximumHeight(110)
        self.group_list.itemChanged.connect(self.on_group_filter_changed)
        g.addWidget(self.group_list)

        row = QHBoxLayout()
        for text, fn in (("全选", lambda: self.set_all_groups(True)),
                         ("全不选", lambda: self.set_all_groups(False)),
                         ("重置抽取池", self.reset_pool)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        g.addLayout(row)
        return box

    def _build_history_box(self):
        box = QGroupBox("抽取记录")
        h = QVBoxLayout(box)

        row = QHBoxLayout()
        row.addStretch()
        for text, fn in (("导出记录", self.export_history), ("清空记录", self.clear_history)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        h.addLayout(row)

        self.his_table = QTableWidget(0, 2)
        self.his_table.setHorizontalHeaderLabels(["时间", "抽中人员"])
        self.his_table.verticalHeader().setVisible(False)
        self.his_table.setColumnWidth(0, 130)
        self.his_table.horizontalHeader().setStretchLastSection(True)
        self.his_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        h.addWidget(self.his_table, 1)
        return box

    # ------------------------------------------------------------ 数据存取
    @property
    def cur_list(self):
        if not self.data["lists"]:
            self.data["lists"] = [{"name": "默认名单", "members": [], "used": [], "filter": None}]
            self.data["cur"] = 0
        self.data["cur"] = max(0, min(self.data["cur"], len(self.data["lists"]) - 1))
        return self.data["lists"][self.data["cur"]]

    @property
    def members(self):
        return self.cur_list["members"]

    def autosave(self):
        self.data["keywords"] = self.keywords
        self.data["settings"] = self.settings
        self.data["title"] = self.title_edit.text().strip() or APP_TITLE
        try:
            save_data(self.data)
        except Exception as e:
            self.hint.setText("保存失败：%s" % e)

    def closeEvent(self, event):
        self.autosave()
        super().closeEvent(event)

    def restore_settings(self):
        self._loading = True
        mode = self.settings.get("drawMode", "norepeat")
        self.cb_mode.setCurrentIndex(1 if mode == "repeat" else 0)
        self.ck_weight.setChecked(bool(self.settings.get("useWeight", True)))
        self.ck_remove.setChecked(bool(self.settings.get("removeAfter", False)))
        self._loading = False

    def on_settings_changed(self):
        if self._loading:
            return
        self.settings["drawMode"] = self.cb_mode.currentData() or "norepeat"
        self.settings["useWeight"] = self.ck_weight.isChecked()
        self.settings["removeAfter"] = self.ck_remove.isChecked()
        self.refresh_pool()
        self.autosave()

    # ------------------------------------------------------------ 刷新界面
    def refresh_lists_combo(self):
        self._loading = True
        self.cb_lists.clear()
        for i, lst in enumerate(self.data["lists"]):
            self.cb_lists.addItem("%s（%d人）" % (lst["name"], len(lst["members"])), i)
        self.cb_lists.setCurrentIndex(self.data["cur"])
        self._loading = False

    def refresh_all(self):
        self.refresh_table()
        self.refresh_groups()
        self.refresh_history()
        self.refresh_pool()
        self.refresh_lists_combo()

    def refresh_table(self):
        self._loading = True
        members = self.members
        self.table.setRowCount(len(members))
        for row, m in enumerate(members):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Unchecked)
            self.table.setItem(row, COL_CHECK, chk)

            idx = QTableWidgetItem(str(row + 1))
            idx.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, COL_INDEX, idx)

            self.table.setItem(row, COL_NAME, QTableWidgetItem(m["name"]))
            self.table.setItem(row, COL_GROUP, QTableWidgetItem(m.get("group", "")))
            self.table.setItem(row, COL_WEIGHT, QTableWidgetItem(str(m.get("weight", 1))))

            ex_item = QTableWidgetItem()
            ex_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            ex_item.setCheckState(Qt.Checked if m.get("excluded") else Qt.Unchecked)
            self.table.setItem(row, COL_EXCLUDE, ex_item)

            btn = QPushButton("删除")
            btn.clicked.connect(lambda _=False, r=row: self.delete_member(r))
            self.table.setCellWidget(row, COL_ACTION, btn)

        self.lbl_count.setText("成员名单（共 %d 人）" % len(members))
        self._loading = False

    def refresh_groups(self):
        self._loading = True
        groups = sorted({group_of(m) for m in self.members})
        chosen = self.cur_list.get("filter")
        self.group_list.clear()
        for g in groups:
            item = QListWidgetItem(g)
            item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            item.setCheckState(Qt.Unchecked if (chosen is not None and g not in chosen) else Qt.Checked)
            self.group_list.addItem(item)
        self._loading = False

    def refresh_history(self):
        hist = self.data["history"][:200]
        self.his_table.setRowCount(len(hist))
        for row, h in enumerate(hist):
            self.his_table.setItem(row, 0, QTableWidgetItem(str(h.get("time", ""))))
            self.his_table.setItem(row, 1, QTableWidgetItem("、".join(map(str, h.get("names", [])))))

    def selected_groups(self):
        if self.group_list.count() == 0:
            return None
        return self.cur_list.get("filter")

    def pool(self):
        return build_pool(
            self.members,
            used_keys=self.cur_list.get("used", []),
            groups=self.selected_groups(),
            mode=self.settings["drawMode"],
        )

    def refresh_pool(self):
        self.lbl_pool.setText("可抽 %d 人" % len(self.pool()))

    # ------------------------------------------------------------ 名单切换
    def on_switch_list(self):
        if self._loading:
            return
        idx = self.cb_lists.currentData()
        if isinstance(idx, int):
            self.data["cur"] = idx
            self.refresh_all()

    def new_list(self):
        name, ok = QInputDialog.getText(self, "新建名单", "名称：", text="名单%d" % (len(self.data["lists"]) + 1))
        if not ok or not name.strip():
            return
        self.data["lists"].append({"name": name.strip(), "members": [], "used": [], "filter": None})
        self.data["cur"] = len(self.data["lists"]) - 1
        self.autosave()
        self.refresh_all()

    def rename_list(self):
        name, ok = QInputDialog.getText(self, "重命名", "名称：", text=self.cur_list["name"])
        if ok and name.strip():
            self.cur_list["name"] = name.strip()
            self.autosave()
            self.refresh_all()

    def delete_list(self):
        if len(self.data["lists"]) <= 1:
            QMessageBox.information(self, "提示", "至少保留一个名单")
            return
        if QMessageBox.question(self, "确认", "确定删除名单「%s」？" % self.cur_list["name"]) != QMessageBox.Yes:
            return
        self.data["lists"].pop(self.data["cur"])
        self.data["cur"] = 0
        self.autosave()
        self.refresh_all()

    def on_title_changed(self):
        self.setWindowTitle(self.title_edit.text().strip() or APP_TITLE)
        self.autosave()

    # ------------------------------------------------------------ 表格编辑
    def on_item_changed(self, item):
        if self._loading:
            return
        row, col = item.row(), item.column()
        if row < 0 or row >= len(self.members):
            return
        m = self.members[row]
        if col == COL_NAME:
            m["name"] = item.text().strip()
        elif col == COL_GROUP:
            m["group"] = item.text().strip()
        elif col == COL_WEIGHT:
            text = item.text().strip()
            if not (text.isdigit() and 1 <= int(text) <= 99):
                self._loading = True
                item.setText(str(m.get("weight", 1)))
                self._loading = False
            else:
                m["weight"] = int(text)
        elif col == COL_EXCLUDE:
            m["excluded"] = item.checkState() == Qt.Checked
        self.refresh_groups()
        self.refresh_pool()
        self.autosave()

    def add_member(self):
        self.members.append(make_member("新成员"))
        self.refresh_all()
        self.autosave()

    def delete_member(self, row):
        if 0 <= row < len(self.members):
            self.members.pop(row)
            self.refresh_all()
            self.autosave()

    def delete_checked(self):
        idx = [r for r in range(self.table.rowCount())
               if self.table.item(r, COL_CHECK) and self.table.item(r, COL_CHECK).checkState() == Qt.Checked]
        if not idx:
            QMessageBox.information(self, "提示", "请先在第一列勾选要删除的成员")
            return
        if QMessageBox.question(self, "确认", "确定删除选中的 %d 人？" % len(idx)) != QMessageBox.Yes:
            return
        drop = set(idx)
        self.cur_list["members"] = [m for r, m in enumerate(self.members) if r not in drop]
        self.refresh_all()
        self.autosave()

    def clear_members(self):
        if not self.members:
            return
        if QMessageBox.question(self, "确认", "确定清空当前名单？") != QMessageBox.Yes:
            return
        self.cur_list["members"] = []
        self.cur_list["used"] = []
        self.cur_list["filter"] = None
        self.refresh_all()
        self.autosave()

    # ------------------------------------------------------------ 导入导出
    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择表格", "", "表格 (*.xlsx *.xlsm *.csv)")
        if not path:
            return
        try:
            rows = read_table(path)
        except Exception as e:
            QMessageBox.critical(self, "读取失败", str(e))
            return
        if not rows:
            QMessageBox.warning(self, "提示", "表格里没有数据")
            return

        dlg = ImportDialog(rows, self.keywords, self)
        if dlg.exec() != QDialog.Accepted:
            return
        imported = dlg.members
        if dlg.replace_mode:
            self.cur_list["members"] = imported
        else:
            exist = {member_key(m) for m in self.members}
            for m in imported:
                key = member_key(m)
                if key not in exist:
                    self.members.append(m)
                    exist.add(key)
        self.cur_list["used"] = []
        self.cur_list["filter"] = None
        self.refresh_all()
        self.autosave()
        QMessageBox.information(self, "导入完成", "当前名单共 %d 人" % len(self.members))

    def export_members(self):
        if not self.members:
            QMessageBox.information(self, "提示", "名单为空")
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出名单", "名单.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["姓名", "分组", "权重", "排除"])
            for m in self.members:
                w.writerow([m["name"], m.get("group", ""), m.get("weight", 1),
                            "是" if m.get("excluded") else "否"])
        self.hint.setText("已导出：%s" % path)

    def export_history(self):
        if not self.data["history"]:
            QMessageBox.information(self, "提示", "暂无抽取记录")
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出记录", "抽取记录.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["时间", "抽中人员"])
            for h in self.data["history"]:
                w.writerow([h.get("time", ""), "、".join(map(str, h.get("names", [])))])
        self.hint.setText("已导出：%s" % path)

    def clear_history(self):
        if not self.data["history"]:
            return
        if QMessageBox.question(self, "确认", "确定清空全部抽取记录？") != QMessageBox.Yes:
            return
        self.data["history"] = []
        self.refresh_history()
        self.autosave()

    # ------------------------------------------------------------ 关键词
    def edit_keywords(self):
        dlg = KeywordDialog(self.keywords, self)
        if dlg.exec() == QDialog.Accepted:
            self.keywords = dlg.keywords or default_keywords()
            self.data["keywords"] = self.keywords
            self.autosave()

    # ------------------------------------------------------------ 分组筛选
    def on_group_filter_changed(self, _item=None):
        if self._loading:
            return
        picked = [self.group_list.item(i).text()
                  for i in range(self.group_list.count())
                  if self.group_list.item(i).checkState() == Qt.Checked]
        self.cur_list["filter"] = None if len(picked) == self.group_list.count() else picked
        self.refresh_pool()
        self.autosave()

    def set_all_groups(self, on):
        self._loading = True
        for i in range(self.group_list.count()):
            self.group_list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self._loading = False
        self.cur_list["filter"] = None if on else []
        self.refresh_pool()
        self.autosave()

    def reset_pool(self):
        """清空「已抽过」记录，所有人重新回到抽取池。"""
        self.cur_list["used"] = []
        self.refresh_pool()
        self.autosave()

    # ------------------------------------------------------------ 抽取
    def start_draw(self):
        pool = self.pool()
        if not self.members:
            QMessageBox.information(self, "提示", "名单为空，请先导入或添加成员")
            return
        if not pool:
            QMessageBox.information(
                self, "提示",
                "没有可抽的人：可能已抽完（点「重置抽取池」）或分组筛选后为空")
            return

        picked = weighted_sample(pool, self.spin_count.value(), self.settings["useWeight"])
        names = [m["name"] for _, m in picked]
        self.result_label.setText("、".join(names))

        if self.settings["drawMode"] == "norepeat":
            used = self.cur_list.setdefault("used", [])
            for _, m in picked:
                key = member_key(m)
                if key not in used:
                    used.append(key)

        if self.ck_remove.isChecked():
            drop = {i for i, _ in picked}
            self.cur_list["members"] = [m for i, m in enumerate(self.members) if i not in drop]

        now = datetime.datetime.now().strftime("%m-%d %H:%M:%S")
        self.data["history"].insert(0, {"time": now, "names": names})
        self.data["history"] = self.data["history"][:300]

        self.refresh_all()
        self.autosave()