# -*- coding: utf-8 -*-
"""表头关键词：姓名列 / 分组列的识别规则与打分。"""

import json

DEFAULT_KEYWORDS = [
    {"score": 20, "words": ["班级", "分组", "组别", "小组", "角色", "参赛角色", "项目",
                            "部门", "队伍", "战队", "代表队", "社团", "赛区", "赛道"]},
    {"score": 10, "words": ["身份", "备注", "岗位", "类型", "类别", "科室", "单位",
                            "职称", "职务", "team", "group", "class", "dept", "role"]},
    {"score": -30, "words": ["序号", "编号", "学号", "工号", "id", "姓名", "名字", "电话", "手机"]},
]
GROUP_THRESHOLD = 5

NAME_EXACT = ["姓名", "名字", "学生姓名", "员工姓名", "成员姓名", "人员姓名", "姓名栏",
              "人员", "成员", "name", "fullname"]
NAME_SOFT = ["姓名", "名字", "名称", "昵称", "name"]
WEIGHT_KEYS = ["权重", "概率", "比例", "weight", "rate"]
BAD_KEYS = ["序号", "编号", "学号", "工号", "id", "电话", "手机", "身份证", "邮箱",
            "地址", "时间", "日期", "性别"]


def norm(text):
    """去掉所有空白并转小写，用于中文表头的宽松比较。"""
    return "".join(str(text if text is not None else "").split()).lower()


HEADER_WORDS = {norm(w) for w in (
    NAME_EXACT + NAME_SOFT + WEIGHT_KEYS + BAD_KEYS +
    ["身份", "角色", "参赛角色", "分组", "组别", "小组", "部门", "队伍", "战队",
     "代表队", "社团", "赛区", "赛道", "备注", "类型", "类别", "科室", "单位",
     "职称", "职务", "名称", "昵称", "team", "group", "class", "dept", "role"]
)}


def default_keywords():
    """默认关键词规则的深拷贝，避免调用方改到常量。"""
    return json.loads(json.dumps(DEFAULT_KEYWORDS, ensure_ascii=False))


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


def split_words(text):
    """把「张三，李四、王五」这类输入拆成关键词列表。"""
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