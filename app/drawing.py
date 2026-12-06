# -*- coding: utf-8 -*-
"""抽取池与抽样算法（纯逻辑，不依赖界面，可单独测试）。"""

import random

from app.models import group_of, member_key


def build_pool(members, used_keys=(), groups=None, mode="norepeat"):
    """筛出本轮可抽的人，返回 [(原始下标, 成员)]。

    used_keys：不放回模式下已经抽过的 key；
    groups：勾选的分组集合，None 表示不过滤。
    """
    used = set(used_keys)
    out = []
    for i, m in enumerate(members):
        if m.get("excluded"):
            continue
        if groups is not None and group_of(m) not in groups:
            continue
        if mode != "repeat" and member_key(m) in used:
            continue
        out.append((i, m))
    return out


def weighted_sample(pool, count, use_weight=True):
    """从池子里不放回地抽 count 个，按权重或不按权重，返回 [(下标, 成员)]。"""
    pool = list(pool)
    picked = []
    for _ in range(min(count, len(pool))):
        if use_weight:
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