# -*- coding: utf-8 -*-
"""名单/成员的数据结构与归一化。

成员统一用 dict 表示：{"name", "group", "weight", "excluded"}，
名单用 dict 表示：{"name", "members", "used", "filter"}。
"""

UNGROUPED = "未分组"
DEFAULT_LIST_NAME = "默认名单"


def member_key(member):
    """同一个「姓名 + 分组」视为同一个人，用于去重与不放回判断。"""
    return "%s|%s" % (member.get("name", ""), member.get("group", ""))


def group_of(member):
    """成员所属分组，空分组显示为「未分组」。"""
    return (member.get("group") or "").strip() or UNGROUPED


def make_member(name, group="", weight=1, excluded=False):
    return {
        "name": str(name).strip(),
        "group": str(group or "").strip(),
        "weight": clamp_weight(weight),
        "excluded": bool(excluded),
    }


def clamp_weight(value, default=1):
    """权重限定在 1~99，非法值回落到 default。"""
    try:
        return max(1, min(99, int(value)))
    except (TypeError, ValueError):
        return default


def new_list(name=DEFAULT_LIST_NAME):
    return {"name": name, "members": [], "used": [], "filter": None}


def normalize_member(raw):
    """从 data.json 读入的成员，丢弃无效项。"""
    if not isinstance(raw, dict) or not raw.get("name"):
        return None
    return {
        "name": str(raw.get("name")).strip(),
        "group": str(raw.get("group") or "").strip(),
        "weight": clamp_weight(raw.get("weight") or 1),
        "excluded": bool(raw.get("excluded")),
    }


def normalize_list(raw):
    """从 data.json 读入的名单，成员逐条归一化。"""
    members = []
    for item in raw.get("members") or []:
        m = normalize_member(item)
        if m:
            members.append(m)
    return {
        "name": str(raw.get("name") or "名单"),
        "members": members,
        "used": [str(x) for x in (raw.get("used") or [])],
        "filter": raw.get("filter") if isinstance(raw.get("filter"), list) else None,
    }