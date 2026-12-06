# -*- coding: utf-8 -*-
"""分组关键词设置对话框：增删规则组、改分数、加删关键词。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from app.keywords import default_keywords, split_words
from app.ui.flow_layout import FlowLayout


class KeywordDialog(QDialog):
    CHIP_STYLE = (
        "QPushButton{background:#eef2f7;color:#334155;border:1px solid #cbd5e1;"
        "border-radius:12px;padding:3px 10px;font-size:12px;}"
        "QPushButton:hover{background:#e2e8f0;}"
    )

    def __init__(self, keywords, parent=None):
        super().__init__(parent)
        self.setWindowTitle("分组关键词设置")
        self.resize(620, 560)
        self.keywords = [dict(rule, words=list(rule.get("words", []))) for rule in keywords]
        self.rows = []

        lay = QVBoxLayout(self)
        tip = QLabel("导入时按这些词判断哪一列是分组。同一组里命中多个词只算一次。\n"
                     "分数越高越优先；负分表示排除这类列（如序号、姓名）。点标签上的 × 删除，回车添加。")
        tip.setStyleSheet("color:#666;")
        lay.addWidget(tip)

        holder = QWidget()
        self.list_layout = QVBoxLayout(holder)
        self.list_layout.setAlignment(Qt.AlignTop)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(holder)
        lay.addWidget(area, 1)

        self.rebuild()

        bottom = QHBoxLayout()
        add = QPushButton("添加一组")
        add.clicked.connect(self.add_group)
        reset = QPushButton("恢复默认")
        reset.clicked.connect(self.reset_default)
        bottom.addWidget(add)
        bottom.addWidget(reset)
        bottom.addStretch()
        ok = QPushButton("保存")
        ok.clicked.connect(self.on_ok)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        bottom.addWidget(ok)
        bottom.addWidget(cancel)
        lay.addLayout(bottom)

    # ---------------- 界面重建
    def rebuild(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.rows = []
        for idx, rule in enumerate(self.keywords):
            self.list_layout.addWidget(self._build_rule_box(idx, rule))
        self.rows = [self.list_layout.itemAt(i).widget() for i in range(self.list_layout.count())]

    def _build_rule_box(self, idx, rule):
        box = QGroupBox()
        box_layout = QVBoxLayout(box)

        top = QHBoxLayout()
        top.addWidget(QLabel("分数"))
        spin = QSpinBox()
        spin.setRange(-99, 99)
        spin.setValue(int(rule.get("score", 0)))
        top.addWidget(spin)
        hint = QLabel()
        hint.setStyleSheet("color:#888;")
        top.addWidget(hint)
        top.addStretch()
        del_btn = QPushButton("删除该组")
        del_btn.clicked.connect(lambda _=False, i=idx: self.del_group(i))
        top.addWidget(del_btn)
        box_layout.addLayout(top)

        holder = QWidget()
        flow = FlowLayout(holder, spacing=6)
        for word in rule.get("words", []):
            chip = QPushButton("%s  ×" % word)
            chip.setFlat(True)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setStyleSheet(self.CHIP_STYLE)
            chip.clicked.connect(lambda _=False, i=idx, w=word: self._remove_word(i, w))
            flow.addWidget(chip)

        editor = QLineEdit()
        editor.setPlaceholderText("回车添加关键词")
        editor.setFixedWidth(150)
        editor.returnPressed.connect(lambda e=editor, i=idx: self._add_words(i, e))
        flow.addWidget(editor)
        box_layout.addWidget(holder)

        def on_score(v, i=idx, h=hint):
            self.keywords[i]["score"] = v
            if v > 0:
                h.setText("（正分：越容易被选为分组列）")
            elif v < 0:
                h.setText("（负分：排除这类列）")
            else:
                h.setText("（0 分：不参与判断）")

        spin.valueChanged.connect(on_score)
        on_score(spin.value())
        return box

    # ---------------- 增删改
    def _add_words(self, idx, editor):
        existing = self.keywords[idx].setdefault("words", [])
        for w in split_words(editor.text()):
            if w and w not in existing:
                existing.append(w)
        self.rebuild()

    def _remove_word(self, idx, word):
        words = self.keywords[idx].get("words", [])
        self.keywords[idx]["words"] = [w for w in words if w != word]
        self.rebuild()

    def add_group(self):
        self.keywords.append({"score": 10, "words": []})
        self.rebuild()

    def del_group(self, idx):
        if 0 <= idx < len(self.keywords):
            self.keywords.pop(idx)
        self.rebuild()

    def reset_default(self):
        self.keywords = default_keywords()
        self.rebuild()

    def on_ok(self):
        self.keywords = [r for r in self.keywords if r.get("words")]
        self.accept()