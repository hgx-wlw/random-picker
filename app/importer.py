# -*- coding: utf-8 -*-
"""表格读取与版式识别：把 Excel / CSV 变成成员列表。"""

import csv

from app.keywords import (
    BAD_KEYS, HEADER_WORDS, NAME_EXACT, NAME_SOFT, WEIGHT_KEYS,
    calc_group_score, guess_group_column, norm,
)
from app.models import make_member

try:
    import openpyxl
except ImportError:
    openpyxl = None


def read_table(path):
    """返回二维列表，空行已剔除。"""
    if path.lower().endswith(".csv"):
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
    """按 utf-8-sig → gbk → utf-8 依次尝试，自动猜分隔符。"""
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
    if all("\u4e00" <= ch <= "\u9fa5" or ch == "·" for ch in s) and 2 <= len(s) <= 6:
        return True
    if s[0].isalpha() and len(s) <= 20 and all(ch.isalpha() or ch in " .'-" for ch in s):
        return True
    return False


def looks_like_weight(value):
    s = str(value if value is not None else "").strip()
    return s.isdigit() and 1 <= int(s) <= 99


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
        name_col = _guess_name_column_by_content(rows, width)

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


def _guess_name_column_by_content(rows, width):
    """没有表头时，按「像人名的比例高、重复少、非纯数字」给每列打分。"""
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
    return best_col if best_col >= 0 else 0


def pad_row(row, width):
    return list(row) + [""] * (width - len(row))


def rows_to_members(rows, layout, name_col, group_col, weight_col):
    """竖排：每行一个人。"""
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
        if (name, group) in seen:
            continue
        seen.add((name, group))
        members.append(make_member(name, group, weight))
    return members


def _is_label_row(row):
    """整行多为表头/属性标签（序号、身份、姓名…），不是人名行。"""
    vals = [norm(v) for v in row if str(v).strip()]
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
        out.append(make_member(name, group))
    return out