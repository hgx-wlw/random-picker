# -*- coding: utf-8 -*-
"""data.json 的读写：默认值、容错加载、原子保存。"""

import json
import os

from app.config import DATA_FILE
from app.keywords import default_keywords
from app.models import new_list, normalize_list


def default_data():
    return {
        "version": 2,
        "title": "",
        "keywords": default_keywords(),
        "lists": [new_list()],
        "cur": 0,
        "history": [],
        "settings": {"drawMode": "norepeat", "removeAfter": False, "useWeight": True},
    }


def load_data():
    """读取 data.json；文件缺失或字段异常时回落到默认值，保证能启动。"""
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
        lists = [normalize_list(item) for item in raw["lists"] if isinstance(item, dict)]
        if lists:
            data["lists"] = lists
    if isinstance(raw.get("history"), list):
        data["history"] = [h for h in raw["history"] if isinstance(h, dict) and "names" in h]
    if isinstance(raw.get("settings"), dict):
        data["settings"].update({k: v for k, v in raw["settings"].items() if k in data["settings"]})
    if isinstance(raw.get("cur"), int) and 0 <= raw["cur"] < len(data["lists"]):
        data["cur"] = raw["cur"]
    if isinstance(raw.get("title"), str):
        data["title"] = raw["title"].strip()
    return data


def save_data(data):
    """先写临时文件再替换，避免中途崩溃写坏 data.json。"""
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)