# -*- coding: utf-8 -*-
"""课表本机记录（决策 023）：data 目录下 schedule.json。

只存学号摘要、学期、「第几周 = 哪个周一」与各周的课（课程名、星期、节次、教室、
教师的姓）。读不出或格式不对就当没有，绝不把坏文件抛成故障；写入复用
prefs_store.atomic_write。删除数据目录即清掉。

@author Env0i
"""
from __future__ import annotations

import json
from pathlib import Path

from infrastructure.stores import prefs_store


def load(path: Path) -> dict:
    """读本机记录；缺文件、坏 JSON、形状不对都返回空 dict。"""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict) or not isinstance(raw.get("owner"), str):
        return {}
    weeks = raw.get("weeks")
    anchor = raw.get("anchor")
    if not isinstance(weeks, dict) or not isinstance(anchor, dict):
        return {}
    return {"owner": raw["owner"], "term": str(raw.get("term") or ""),
            "anchor": {"week": anchor.get("week"), "monday": str(anchor.get("monday") or "")},
            "weeks": {k: v for k, v in weeks.items()
                      if isinstance(k, str) and k.isascii() and k.isdigit() and isinstance(v, dict)}}


def save(path: Path, record: dict) -> None:
    """原子写回本机课表记录（周次范围与上限由 domain 规则保证）。"""
    prefs_store.atomic_write(Path(path), record)
