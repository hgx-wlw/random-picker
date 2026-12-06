# -*- coding: utf-8 -*-
"""随机抽人 · Python 桌面版

依赖：PySide6、openpyxl
运行：python main.py
打包：pyinstaller -F -w -n 随机抽人 main.py
"""

import os
import sys
import csv
import json
import random
import shutil
import datetime

from PySide6.QtCore import Qt, QRect, QPoint, QSize
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QLineEdit, QSpinBox, QCheckBox, QComboBox, QTableWidget,
    QTableWidgetItem, QDialog, QGroupBox, QTextEdit, QMessageBox, QFileDialog,
    QListWidget, QListWidgetItem, QInputDialog, QAbstractItemView, QSplitter, QLayout
)

try:
    import openpyxl
except ImportError:
    openpyxl = None


APP_TITLE = "随机抽人"

# ---------------------------------------------------------------- 路径与配置

def app_dir():
    """exe 所在目录（打包后）或源码目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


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

DEFAULT_KEYWORDS = [
    {"score": 20, "words": ["班级", "分组", "组别", "小组", "角色", "参赛角色", "项目",
                            "部门", "队伍", "战队", "代表队", "社团", "赛区", "赛道"]},
    {"score": 10, "words": ["身份", "备注", "岗位", "类型", "类别", "科室", "单位",
                            "职称", "职务", "team", "group", "class", "dept", "role"]},
    {"score": -30, "words": ["序号", "编号", "学号", "工号", "id", "姓名", "名字", "电话", "手机"]},
]
GROUP_THRESHOLD = 5


def default_data():
    return {
        "version": 2,
        "keywords": json.loads(json.dumps(DEFAULT_KEYWORDS, ensure_ascii=False)),
        "lists": [{"name": "默认名单", "members": [], "used": [], "filter": None}],
        "cur": 0,
        "history": [],
        "settings": {"drawMode": "norepeat", "removeAfter": False, "useWeight": True},
    }


def load_data():
    data = default_data()
    if not os.path.exists(DATA_FILE):
        return data
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return data

    if not isinstance(raw, dict):
        return data
    if isinstance(raw.get("keywords"), list) and raw["keywords"]:
        data["keywords"] = raw["keywords"]
    if isinstance(raw.get("lists"), list) and raw["lists"]:
        lists = []
        for item in raw["lists"]:
            if not isinstance(item, dict):
                continue
            members = []
            for m in item.get("members") or []:
                if not isinstance(m, dict) or not m.get("name"):
                    continue
                members.append({
                    "name": str(m.get("name")).strip(),
                    "group": str(m.get("group") or "").strip(),
                    "weight": max(1, min(99, int(m.get("weight") or 1))),
                    "excluded": bool(m.get("excluded")),
                })
            lists.append({
                "name": str(item.get("name") or "名单"),
                "members": members,
                "used": [str(x) for x in (item.get("used") or [])],
                "filter": item.get("filter") if isinstance(item.get("filter"), list) else None,
            })
        if lists:
            data["lists"] = lists
    if isinstance(raw.get("history"), list):
        data["history"] = [h for h in raw["history"] if isinstance(h, dict) and "names" in h]
    if isinstance(raw.get("settings"), dict):
        data["settings"].update({k: v for k, v in raw["settings"].items() if k in data["settings"]})
    if isinstance(raw.get("cur"), int) and 0 <= raw["cur"] < len(data["lists"]):
        data["cur"] = raw["cur"]
    return data


def save_data(data):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)


# ---------------------------------------------------------------- 表头识别

NAME_EXACT = ["姓名", "名字", "学生姓名", "员工姓名", "成员姓名", "人员姓名", "姓名栏", "人员", "成员", "name", "fullname"]
NAME_SOFT = ["姓名", "名字", "名称", "昵称", "name"]
WEIGHT_KEYS = ["权重", "概率", "比例", "weight", "rate"]
BAD_KEYS = ["序号", "编号", "学号", "工号", "id", "电话", "手机", "身份证", "邮箱", "地址", "时间", "日期", "性别"]


def norm(text):
    return "".join(str(text if text is not None else "").split()).lower()


HEADER_WORDS = {norm(w) for w in (
    NAME_EXACT + NAME_SOFT + WEIGHT_KEYS + BAD_KEYS +
    ["身份", "角色", "参赛角色", "分组", "组别", "小组", "部门", "队伍", "战队",
     "代表队", "社团", "赛区", "赛道", "备注", "类型", "类别", "科室", "单位",
     "职称", "职务", "名称", "昵称", "team", "group", "class", "dept", "role"]
)}


def calc_group_score(text, keywords):
    """同一组里命多个词只算一次，分数稳定可预期。"""
    h = norm(text)
    if not h:
        return 0
    total = 0
    for rule in keywords:
        try:
            score = int(rule.get("score", 0))
        except (TypeError, ValueError):
            score = 0
        if any(w and norm(w) in h for w in rule.get("words", [])):
            total += score
    return total


def guess_group_column(header, keywords):
    best_idx, best_score = -1, -999
    for idx, h in enumerate(header):
        sc = calc_group_score(h, keywords)
        if sc > best_score:
            best_score, best_idx = sc, idx
    return best_idx if best_score >= GROUP_THRESHOLD else -1


def guess_name_column(header):
    best_idx, best_score = -1, 0
    for idx, h in enumerate(header):
        h = norm(h)
        if not h:
            continue
        for kw in NAME_EXACT:
            if kw in h:
                sc = 100 - len(h)  # 表头越短越可能就是「姓名」本身
                if sc > best_score:
                    best_score, best_idx = sc, idx
                break
        else:
            for kw in NAME_SOFT:
                if kw in h and not any(b in h for b in BAD_KEYS):
                    sc = 60 - len(h)
                    if sc > best_score:
                        best_score, best_idx = sc, idx
                    break
    return best_idx


def looks_like_name(value):
    s = str(value if value is not None else "").strip()
    if not s or len(s) > 12:
        return False
    if s.replace(".", "", 1).isdigit():
        return False
    h = norm(s)
    if h in HEADER_WORDS:
        return False
    if any(norm(b) in h for b in BAD_KEYS):
        return False
    if all("\u4e00" <= ch <= "\u9fa5" or ch in "·" for ch in s) and 2 <= len(s) <= 6:
        return True
    if s[0].isalpha() and len(s) <= 20 and all(ch.isalpha() or ch in " .'-" for ch in s):
        return True
    return False


def looks_like_weight(value):
    s = str(value if value is not None else "").strip()
    return s.isdigit() and 1 <= int(s) <= 99


# ---------------------------------------------------------------- 读表格

def read_table(path):
    """返回二维列表，空行已剔除。"""
    lower = path.lower()
    if lower.endswith(".csv"):
        return read_csv_rows(path)
    if openpyxl is None:
        raise RuntimeError("缺少 openpyxl，请先执行：pip install openpyxl")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = []
    for row in ws.iter_rows(values_only=True):
        if row is None:
            continue
        cells = ["" if v is None else str(v).strip() for v in row]
        if any(cells):
            rows.append(cells)
    wb.close()
    return rows


def read_csv_rows(path):
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                sample = f.read(2048)
                f.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
                except csv.Error:
                    dialect = csv.excel
                rows = [[(c or "").strip() for c in row] for row in csv.reader(f, dialect)]
            return [r for r in rows if any(r)]
        except UnicodeDecodeError:
            continue
    raise RuntimeError("CSV 编码无法识别，请另存为 UTF-8 或 GBK")


def detect_layout(rows, keywords):
    """返回 dict：header_row, name_col, group_col, weight_col, start_row, horizontal"""
    if not rows:
        return None
    width = max(len(r) for r in rows)
    header_row, head_score, name_col = -1, 0, -1

    for i in range(min(len(rows), 12)):
        cells = rows[i]
        score, n = 0, -1
        for k, c in enumerate(cells):
            h = norm(c)
            if not h:
                continue
            if any(kw == h for kw in NAME_EXACT):
                score += 3
                if n < 0:
                    n = k
            elif any(kw in h for kw in NAME_SOFT) and not any(b in h for b in BAD_KEYS):
                score += 2
                if n < 0:
                    n = k
            elif calc_group_score(c, keywords) > 0 or any(w in h for w in WEIGHT_KEYS) \
                    or any(b in h for b in BAD_KEYS):
                score += 1
        if n >= 0 and score > head_score:
            header_row, head_score, name_col = i, score, n

    has_head = header_row >= 0 and head_score >= 3

    # 横排识别：行少列多，且同一行里多个像人名的单元格
    horiz_hits = max((sum(1 for v in r if looks_like_name(v)) for r in rows), default=0)
    horizontal = (not has_head) and (
        (len(rows) <= 4 and width >= 4 and horiz_hits >= 3) or
        (horiz_hits >= 4 and horiz_hits >= len(rows) * 0.6)
    )
    # 表头行本身就有多个人名（姓名、张三、李四、王五…）也算横排
    if has_head:
        head_names = sum(1 for v in rows[header_row] if looks_like_name(v))
        if head_names >= 3 and width >= 4:
            horizontal = True

    if not has_head:
        # 按内容猜姓名列
        best_col, best = -1, 0.0
        for c in range(width):
            vals = [str(r[c]).strip() for r in rows if c < len(r) and str(r[c]).strip()]
            if not vals:
                continue
            uniq = len(set(vals))
            score = sum(1 for v in vals if looks_like_name(v)) / len(vals)
            if uniq == len(vals):
                score += 0.15
            if sum(1 for v in vals if v.isdigit()) / len(vals) > 0.7:
                score -= 1.5
            if score > best:
                best, best_col = score, c
        name_col = best_col if best_col >= 0 else 0

    group_col, weight_col = -1, -1
    if has_head:
        group_col = guess_group_column(rows[header_row], keywords)
        for k, c in enumerate(rows[header_row]):
            if any(w in norm(c) for w in WEIGHT_KEYS):
                weight_col = k
                break
    if group_col == name_col:
        group_col = -1

    return {
        "header_row": header_row,
        "has_head": has_head,
        "name_col": name_col,
        "group_col": group_col,
        "weight_col": weight_col,
        "start_row": header_row + 1 if has_head else 0,
        "horizontal": horizontal,
        "width": width,
    }


def pad_row(row, width):
    return list(row) + [""] * (width - len(row))


def rows_to_members(rows, layout, name_col, group_col, weight_col):
    members, seen = [], set()
    start = layout["start_row"] if layout else 0
    width = layout["width"] if layout else 0
    for row in rows[start:]:
        row = pad_row(row, max(width, len(row)))
        name = str(row[name_col]).strip() if 0 <= name_col < len(row) else ""
        if not name or name.lower() in ("nan", "none"):
            continue
        if norm(name) in HEADER_WORDS or name in ("合计", "总计", "小计"):
            continue
        group = str(row[group_col]).strip() if 0 <= group_col < len(row) else ""
        if group.lower() in ("nan", "none"):
            group = ""
        weight = 1
        if 0 <= weight_col < len(row):
            raw = str(row[weight_col]).strip()
            if raw.isdigit():
                weight = max(1, min(99, int(raw)))
        key = (name, group)
        if key in seen:
            continue
        seen.add(key)
        members.append({"name": name, "group": group, "weight": weight, "excluded": False})
    return members


def _is_label_row(r):
    """整行多为表头/属性标签（序号、身份、姓名…），不是人名行。"""
    vals = [norm(v) for v in r if str(v).strip()]
    if not vals:
        return True
    hits = sum(1 for v in vals if v in HEADER_WORDS)
    return hits >= max(1, len(vals) * 0.5)


def horizontal_to_members(rows):
    """横排：一人一列，人名那一行，上下找一行当分组。"""
    best_row, best = -1, 0
    for i, r in enumerate(rows):
        if _is_label_row(r):
            continue
        c = sum(1 for v in r if looks_like_name(v))
        first = norm(r[0]) if r else ""
        # 行首标签就是「姓名/name」时优先，避免和身份、角色行打平选错
        if any(kw == first for kw in NAME_EXACT) or any(kw in first for kw in NAME_SOFT):
            c += 10
        if c > best:
            best, best_row = c, i
    if best_row < 0:
        return []
    name_row = rows[best_row]
    group_row = None
    for i in range(best_row - 1, -1, -1):
        if sum(1 for v in rows[i] if str(v).strip()) > 1:
            group_row = rows[i]
            break
    if group_row is None:
        for i in range(best_row + 1, len(rows)):
            if sum(1 for v in rows[i] if str(v).strip()) > 1:
                group_row = rows[i]
                break
    out, seen = [], set()
    for i, name in enumerate(name_row):
        name = str(name).strip()
        if not name or norm(name) in HEADER_WORDS:
            continue
        group = str(group_row[i]).strip() if group_row and i < len(group_row) else ""
        if (name, group) in seen:
            continue
        seen.add((name, group))
        out.append({"name": name, "group": group, "weight": 1, "excluded": False})
    return out


# ---------------------------------------------------------------- 导入对话框

class ImportDialog(QDialog):
    def __init__(self, rows, keywords, parent=None):
        super().__init__(parent)
        self.setWindowTitle("导入表格")
        self.resize(560, 520)
        self.rows = rows
        self.keywords = keywords
        self.layout_info = detect_layout(rows, keywords)
        self.members = []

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


# ---------------------------------------------------------------- 关键词编辑

class FlowLayout(QLayout):
    """标签自动换行流式布局。"""

    def __init__(self, parent=None, margin=0, spacing=6):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect, test_only):
        m = self.contentsMargins()
        x = rect.x() + m.left()
        y = rect.y() + m.top()
        line_height = 0
        right = rect.right() - m.right()
        for item in self._items:
            w = item.sizeHint().width()
            h = item.sizeHint().height()
            if x + w > right and line_height > 0:
                x = rect.x() + m.left()
                y += line_height + self._spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), item.sizeHint()))
            x += w + self._spacing
            line_height = max(line_height, h)
        return y + line_height - rect.y() + m.bottom()


class KeywordDialog(QDialog):
    def __init__(self, keywords, parent=None):
        super().__init__(parent)
        self.setWindowTitle("分组关键词设置")
        self.resize(620, 560)
        self.keywords = json.loads(json.dumps(keywords, ensure_ascii=False))
        self.rows = []

        lay = QVBoxLayout(self)
        tip = QLabel("导入时按这些词判断哪一列是分组。同一组里命中多个词只算一次。\n"
                     "分数越高越优先；负分表示排除这类列（如序号、姓名）。点标签上的 × 删除，回车添加。")
        tip.setStyleSheet("color:#666;")
        lay.addWidget(tip)

        scroll_holder = QWidget()
        self.list_layout = QVBoxLayout(scroll_holder)
        self.list_layout.setAlignment(Qt.AlignTop)
        from PySide6.QtWidgets import QScrollArea
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(scroll_holder)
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

    CHIP_STYLE = (
        "QPushButton{background:#eef2f7;color:#334155;border:1px solid #cbd5e1;"
        "border-radius:12px;padding:3px 10px;font-size:12px;}"
        "QPushButton:hover{background:#e2e8f0;}"
    )

    def rebuild(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.rows = []
        for idx, rule in enumerate(self.keywords):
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
                h.setText("（正分：越容易被选为分组列）" if v > 0 else "（负分：排除这类列）" if v < 0 else "（0 分：不参与判断）")
            spin.valueChanged.connect(on_score)
            on_score(spin.value())

            self.list_layout.addWidget(box)
            self.rows.append(box)

    def _add_words(self, idx, editor):
        existing = self.keywords[idx].get("words", [])
        for w in split_words(editor.text()):
            if w and w not in existing:
                existing.append(w)
        self.keywords[idx]["words"] = existing
        self.rebuild()

    def _remove_word(self, idx, word):
        self.keywords[idx]["words"] = [w for w in self.keywords[idx].get("words", []) if w != word]
        self.rebuild()

    def add_group(self):
        self.sync()
        self.keywords.append({"score": 10, "words": []})
        self.rebuild()

    def del_group(self, idx):
        self.sync()
        if 0 <= idx < len(self.keywords):
            self.keywords.pop(idx)
        self.rebuild()

    def reset_default(self):
        self.sync()
        self.keywords = json.loads(json.dumps(DEFAULT_KEYWORDS, ensure_ascii=False))
        self.rebuild()

    def sync(self):
        """把界面上最新输入写回（分数和词已经实时写入，这里只是兜底）。"""

    def on_ok(self):
        self.keywords = [r for r in self.keywords if r.get("words")]
        self.accept()


def split_words(text):
    out = []
    buf = ""
    for ch in str(text):
        if ch in "，,、;； \u3000\t\n\r":
            if buf.strip():
                out.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if buf.strip():
        out.append(buf.strip())
    return out


# ---------------------------------------------------------------- 主窗口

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

        # 顶部：标题 / 名单切换 / 主题无关按钮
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
        root.addLayout(top)

        body = QSplitter(Qt.Horizontal)

        # 左侧：名单
        left = QWidget()
        left_lay = QVBoxLayout(left)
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
        left_lay.addLayout(head)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["选", "#", "姓名", "分组/备注", "权重", "排除", "操作"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setColumnWidth(0, 34)
        self.table.setColumnWidth(1, 40)
        self.table.setColumnWidth(2, 150)
        self.table.setColumnWidth(3, 160)
        self.table.setColumnWidth(4, 60)
        self.table.setColumnWidth(5, 56)
        self.table.setColumnWidth(6, 64)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemChanged.connect(self.on_item_changed)
        left_lay.addWidget(self.table, 1)
        body.addWidget(left)

        # 右侧：抽取
        right = QWidget()
        right_lay = QVBoxLayout(right)

        set_box = QGroupBox("抽取设置")
        s = QVBoxLayout(set_box)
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
        right_lay.addWidget(set_box)

        grp_box = QGroupBox("分组筛选")
        g = QVBoxLayout(grp_box)
        self.lbl_pool = QLabel("可抽 0 人")
        self.lbl_pool.setStyleSheet("color:#666;")
        g.addWidget(self.lbl_pool)
        self.group_list = QListWidget()
        self.group_list.setMaximumHeight(110)
        self.group_list.itemChanged.connect(self.on_group_filter_changed)
        g.addWidget(self.group_list)
        gb = QHBoxLayout()
        for text, fn in (("全选", lambda: self.set_all_groups(True)),
                         ("全不选", lambda: self.set_all_groups(False)),
                         ("重置抽取池", self.reset_pool)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            gb.addWidget(b)
        gb.addStretch()
        g.addLayout(gb)
        right_lay.addWidget(grp_box)

        self.btn_draw = QPushButton("开始抽取")
        self.btn_draw.setMinimumHeight(44)
        self.btn_draw.setStyleSheet("font-size:16px;font-weight:bold;")
        self.btn_draw.clicked.connect(self.start_draw)
        right_lay.addWidget(self.btn_draw)

        self.result_label = QLabel("准备就绪")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setMinimumHeight(90)
        self.result_label.setStyleSheet("font-size:22px;font-weight:bold;border:1px dashed #ccc;border-radius:10px;")
        self.result_label.setWordWrap(True)
        right_lay.addWidget(self.result_label)

        his_box = QGroupBox("抽取记录")
        h = QVBoxLayout(his_box)
        hb = QHBoxLayout()
        hb.addStretch()
        for text, fn in (("导出记录", self.export_history), ("清空记录", self.clear_history)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            hb.addWidget(b)
        h.addLayout(hb)
        self.his_table = QTableWidget(0, 2)
        self.his_table.setHorizontalHeaderLabels(["时间", "抽中人员"])
        self.his_table.verticalHeader().setVisible(False)
        self.his_table.setColumnWidth(0, 130)
        self.his_table.horizontalHeader().setStretchLastSection(True)
        self.his_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        h.addWidget(self.his_table, 1)
        right_lay.addWidget(his_box, 1)

        body.addWidget(right)
        body.setSizes([640, 460])
        root.addWidget(body, 1)

        self.hint = QLabel("数据自动保存到：" + DATA_FILE)
        self.hint.setStyleSheet("color:#888;font-size:12px;")
        root.addWidget(self.hint)

        self.refresh_lists_combo()
        self.restore_settings()
        self.refresh_all()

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

    # ---------------- 数据存取
    @property
    def cur_list(self):
        if not self.data["lists"]:
            self.data["lists"] = [{"name": "默认名单", "members": [], "used": []}]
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

    # ---------------- 刷新界面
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
            self.table.setItem(row, 0, chk)

            idx = QTableWidgetItem(str(row + 1))
            idx.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 1, idx)

            name_item = QTableWidgetItem(m["name"])
            self.table.setItem(row, 2, name_item)
            group_item = QTableWidgetItem(m.get("group", ""))
            self.table.setItem(row, 3, group_item)

            w_item = QTableWidgetItem(str(m.get("weight", 1)))
            self.table.setItem(row, 4, w_item)

            ex_item = QTableWidgetItem()
            ex_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            ex_item.setCheckState(Qt.Checked if m.get("excluded") else Qt.Unchecked)
            self.table.setItem(row, 5, ex_item)

            btn = QPushButton("删除")
            btn.clicked.connect(lambda _=False, r=row: self.delete_member(r))
            self.table.setCellWidget(row, 6, btn)

        self.lbl_count.setText("成员名单（共 %d 人）" % len(members))
        self._loading = False

    def refresh_groups(self):
        self._loading = True
        groups = sorted({(m.get("group") or "").strip() or "未分组" for m in self.members})
        chosen = self.cur_list.get("filter")
        self.group_list.clear()
        for g in groups:
            item = QListWidgetItem(g)
            item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            item.setCheckState(Qt.Unchecked if (chosen is not None and g not in chosen) else Qt.Checked)
            self.group_list.addItem(item)
        self._loading = False

    def refresh_history(self):
        hist = self.data["history"]
        self.his_table.setRowCount(len(hist))
        for row, h in enumerate(hist[:200]):
            self.his_table.setItem(row, 0, QTableWidgetItem(str(h.get("time", ""))))
            self.his_table.setItem(row, 1, QTableWidgetItem("、".join(map(str, h.get("names", [])))))

    def selected_groups(self):
        if self.group_list.count() == 0:
            return None
        return self.cur_list.get("filter")

    def pool(self):
        used = set(self.cur_list.get("used", []))
        sel = self.selected_groups()
        out = []
        for i, m in enumerate(self.members):
            if m.get("excluded"):
                continue
            g = (m.get("group") or "").strip() or "未分组"
            if sel is not None and g not in sel:
                continue
            key = "%s|%s" % (m["name"], m.get("group", ""))
            if self.settings["drawMode"] == "norepeat" and key in used:
                continue
            out.append((i, m))
        return out

    def refresh_pool(self):
        self.lbl_pool.setText("可抽 %d 人" % len(self.pool()))

    # ---------------- 名单切换与管理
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
        self.data["lists"].append({"name": name.strip(), "members": [], "used": []})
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

    # ---------------- 表格编辑
    def on_item_changed(self, item):
        if self._loading:
            return
        row, col = item.row(), item.column()
        if row < 0 or row >= len(self.members):
            return
        m = self.members[row]
        if col == 2:
            m["name"] = item.text().strip()
        elif col == 3:
            m["group"] = item.text().strip()
        elif col == 4:
            text = item.text().strip()
            if not (text.isdigit() and 1 <= int(text) <= 99):
                self._loading = True
                item.setText(str(m.get("weight", 1)))
                self._loading = False
            else:
                m["weight"] = int(text)
        elif col == 5:
            m["excluded"] = item.checkState() == Qt.Checked
        self.refresh_groups()
        self.refresh_pool()
        self.autosave()

    def add_member(self):
        self.members.append({"name": "新成员", "group": "", "weight": 1, "excluded": False})
        self.refresh_all()
        self.autosave()

    def delete_member(self, row):
        if 0 <= row < len(self.members):
            self.members.pop(row)
            self.refresh_all()
            self.autosave()

    def delete_checked(self):
        idx = [r for r in range(self.table.rowCount())
               if self.table.item(r, 0) and self.table.item(r, 0).checkState() == Qt.Checked]
        if not idx:
            QMessageBox.information(self, "提示", "请先在第一列勾选要删除的成员")
            return
        if QMessageBox.question(self, "确认", "确定删除选中的 %d 人？" % len(idx)) != QMessageBox.Yes:
            return
        keep = [m for r, m in enumerate(self.members) if r not in set(idx)]
        self.cur_list["members"] = keep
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

    # ---------------- 导入 / 导出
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
        members = dlg.members
        if dlg.replace_mode:
            self.cur_list["members"] = members
        else:
            exist = {"%s|%s" % (m["name"], m.get("group", "")) for m in self.members}
            for m in members:
                key = "%s|%s" % (m["name"], m.get("group", ""))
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
                w.writerow([m["name"], m.get("group", ""), m.get("weight", 1), "是" if m.get("excluded") else "否"])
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

    # ---------------- 关键词
    def edit_keywords(self):
        dlg = KeywordDialog(self.keywords, self)
        if dlg.exec() == QDialog.Accepted:
            self.keywords = dlg.keywords or json.loads(json.dumps(DEFAULT_KEYWORDS, ensure_ascii=False))
            self.data["keywords"] = self.keywords
            self.autosave()

    # ---------------- 抽取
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
        self.cur_list["used"] = []
        self.refresh_pool()
        self.autosave()

    def weighted_sample(self, pool, n):
        pool = list(pool)
        picked = []
        for _ in range(min(n, len(pool))):
            if self.settings["useWeight"]:
                weights = [max(1, m.get("weight", 1)) for _, m in pool]
                total = sum(weights)
                r = random.uniform(0, total)
                acc = 0
                chosen = len(pool) - 1
                for k, w in enumerate(weights):
                    acc += w
                    if r <= acc:
                        chosen = k
                        break
            else:
                chosen = random.randrange(len(pool))
            picked.append(pool.pop(chosen))
        return picked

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

        n = self.spin_count.value()
        picked = self.weighted_sample(pool, n)
        names = [m["name"] for _, m in picked]

        self.result_label.setText("、".join(names))

        if self.settings["drawMode"] == "norepeat":
            used = self.cur_list.setdefault("used", [])
            for _, m in picked:
                key = "%s|%s" % (m["name"], m.get("group", ""))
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


def main():
    migrate_legacy_data()
    QApplication.setApplicationName(APP_TITLE)
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()