# -*- coding: utf-8 -*-
"""导入表格对话框：预览识别结果，允许手动改列。"""

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QTextEdit, QVBoxLayout,
)

from app.importer import detect_layout, horizontal_to_members, rows_to_members


class ImportDialog(QDialog):
    def __init__(self, rows, keywords, parent=None):
        super().__init__(parent)
        self.setWindowTitle("导入表格")
        self.resize(560, 520)
        self.rows = rows
        self.keywords = keywords
        self.layout_info = detect_layout(rows, keywords)
        self.members = []
        self.replace_mode = False

        info = self.layout_info
        head = rows[info["header_row"]] if info and info["has_head"] else []
        header_names = [str(c) for c in head] if head else []

        lay = QVBoxLayout(self)
        tip = QLabel("自动识别结果，可手动改列；选哪列，下面的预览就跟着变。")
        tip.setStyleSheet("color:#666;")
        lay.addWidget(tip)

        grid = QGridLayout()
        self.cb_name = QComboBox()
        self.cb_group = QComboBox()
        self.cb_weight = QComboBox()
        self.cb_group.addItem("不使用分组", -1)
        self.cb_weight.addItem("不使用权重", -1)
        for i in range(info["width"] if info else 0):
            label = header_names[i] if i < len(header_names) and header_names[i] else "第%d列" % (i + 1)
            sample = self._sample(i)
            text = "%s（第%d列）· %s" % (label, i + 1, sample) if sample else "%s（第%d列）" % (label, i + 1)
            self.cb_name.addItem(text, i)
            self.cb_group.addItem(text, i)
            self.cb_weight.addItem(text, i)

        if info:
            horizontal = bool(info.get("horizontal"))
            for cb in (self.cb_name, self.cb_group, self.cb_weight):
                cb.setEnabled(not horizontal)
            if info["name_col"] >= 0:
                self.cb_name.setCurrentIndex(info["name_col"])
            if info["group_col"] >= 0:
                self.cb_group.setCurrentIndex(info["group_col"] + 1)
            if info["weight_col"] >= 0:
                self.cb_weight.setCurrentIndex(info["weight_col"] + 1)
            if horizontal:
                tip.setText("识别为横排表格（一人一列），列选择已停用；点「确定导入」即可。")

        grid.addWidget(QLabel("姓名列"), 0, 0)
        grid.addWidget(self.cb_name, 0, 1)
        grid.addWidget(QLabel("分组列"), 1, 0)
        grid.addWidget(self.cb_group, 1, 1)
        grid.addWidget(QLabel("权重列"), 2, 0)
        grid.addWidget(self.cb_weight, 2, 1)
        lay.addLayout(grid)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("导入方式"))
        self.rb_replace = QCheckBox("覆盖名单（勾选=覆盖，不勾=追加）")
        mode_row.addWidget(self.rb_replace)
        mode_row.addStretch()
        lay.addLayout(mode_row)

        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setStyleSheet("font-size:12px;")
        lay.addWidget(self.preview, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        ok = QPushButton("确定导入")
        ok.setDefault(True)
        ok.clicked.connect(self.on_ok)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        lay.addLayout(btns)

        for cb in (self.cb_name, self.cb_group, self.cb_weight):
            cb.currentIndexChanged.connect(self.refresh_preview)
        self.refresh_preview()

    def _sample(self, col):
        """列出该列前 3 个不同取值，方便判断这是哪一列。"""
        start = self.layout_info["start_row"] if self.layout_info else 0
        vals = []
        for row in self.rows[start:]:
            if col < len(row):
                v = str(row[col]).strip()
                if v and v not in vals:
                    vals.append(v[:8])
            if len(vals) >= 3:
                break
        return "、".join(vals)

    def current_cols(self):
        return self.cb_name.currentData(), self.cb_group.currentData(), self.cb_weight.currentData()

    def build(self):
        info = self.layout_info
        if info and info["horizontal"]:
            return horizontal_to_members(self.rows)
        name_col, group_col, weight_col = self.current_cols()
        return rows_to_members(self.rows, info, name_col, group_col, weight_col)

    def refresh_preview(self):
        if not self.rows:
            return
        members = self.build()
        lines = []
        info = self.layout_info
        if info and info.get("horizontal"):
            lines.append("版式：横排（一人一列）")
        elif info and info["has_head"]:
            lines.append("版式：竖排 · 已识别表头 · 共 %d 行数据" % (len(self.rows) - info["start_row"]))
        else:
            lines.append("版式：竖排 · 无表头 · 共 %d 行数据" % len(self.rows))
        lines.append("识别到 %d 人，预览：" % len(members))
        for m in members[:8]:
            s = "· " + m["name"]
            if m["group"]:
                s += "（%s）" % m["group"]
            if m["weight"] != 1:
                s += " 权重%d" % m["weight"]
            lines.append(s)
        if len(members) > 8:
            lines.append("…")
        self.preview.setPlainText("\n".join(lines))

    def on_ok(self):
        self.members = self.build()
        if not self.members:
            QMessageBox.warning(self, "提示", "没识别到有效姓名，请手动改一下姓名列")
            return
        self.replace_mode = self.rb_replace.isChecked()
        self.accept()