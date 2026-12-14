# -*- coding: utf-8 -*-
"""课表纯规则：节次换算、占用时段、周次与日期、撞课分钟、本机记录合并（决策 023）。

只吃学校回包或本机记录里的普通值：不做网络、不读文件、不读墙钟，「今天」由调用方给。
学号不进这一层；本机记录里只有调用方算好的学号摘要。

@author Env0i
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

# 学校作息：第 1–10 节的开始、结束（从 0 点起的分钟）。
PERIODS = ((500, 545), (555, 600), (620, 665), (675, 720), (840, 885),
           (895, 940), (960, 1005), (1015, 1060), (1110, 1155), (1165, 1210))
# 相邻两节间隔不超过这么多分钟就连成一段；午休、晚饭比它长，不算上课。
JOIN_GAP_MIN = 20
MIN_WEEK, MAX_WEEK = 1, 22
TEACHER_MASKS = ("某",)
COMPOUND_SURNAMES = ("欧阳", "司马", "上官", "诸葛", "东方", "皇甫", "尉迟", "公孙", "慕容",
                     "令狐", "长孙", "宇文", "司徒", "夏侯", "轩辕", "端木", "百里", "呼延")
_JC = re.compile(r"^\s*(\d{1,2})\s*-\s*(\d{1,2})\s*$")
_CJK = re.compile(r"^[一-鿿]+$")


def parse_jc(jc: object) -> "tuple[int, int] | None":
    """「7-11」→ (7, 10)：左闭右开，取到的是第几节到第几节；不合法返回 None。"""
    match = _JC.match(str(jc or ""))
    if not match:
        return None
    first, stop = int(match.group(1)), int(match.group(2))
    last = stop - 1
    if first < 1 or last < first or last > len(PERIODS):
        return None
    return first, last


def class_spans(first: int, last: int) -> list[list[int]]:
    """第 first–last 节实际占用的时段（分钟）：相邻两节隔得近就连成一段。"""
    spans: list[list[int]] = []
    for start, end in PERIODS[first - 1:last]:
        if spans and start - spans[-1][1] <= JOIN_GAP_MIN:
            spans[-1][1] = end
        else:
            spans.append([start, end])
    return spans


def clock_text(minutes: int) -> str:
    return "%02d:%02d" % divmod(int(minutes), 60)


def room_text(skdd: object) -> str:
    """教室去掉院系前缀：前 6 个字以「学院」结尾才去掉，别的写法照原样。"""
    room = str(skdd or "").strip()
    if len(room) > 6 and room[:6].endswith("学院"):
        return room[6:].strip()
    return room


def _surname(name: str) -> str:
    """姓名只看开头：开头是汉字（不是「某」）就取姓，名字后面打了码也不影响。"""
    name = name.strip()
    if not name or not _CJK.match(name[0]) or name[0] in TEACHER_MASKS:
        return ""
    if len(name) >= 3 and name[:2] in COMPOUND_SURNAMES:
        return name[:2]
    return name[0]


def teacher_text(jsxm: object) -> str:
    """只留姓：「王小明,李**」→「王老师、李老师」；空白、整个打码或不是中文名的不写。"""
    out: list[str] = []
    for part in re.split(r"[,，、/;；\s]+", str(jsxm or "")):
        surname = _surname(part)
        label = surname + "老师" if surname else ""
        if label and label not in out:
            out.append(label)
    return "、".join(out)


def term_of(jxbid: object) -> str:
    """学期标识取前三段：「2026-2027-1-000…」→「2026-2027-1」；对不上返回空串。"""
    parts = str(jxbid or "").split("-")
    if len(parts) < 3 or not all(p.isdigit() for p in parts[:3]):
        return ""
    return "-".join(parts[:3])


def normalize_week(raw: object) -> "dict[str, Any] | None":
    """学校一周的回包 → {term, week, classes}；坏行丢掉，整包不对返回 None。"""
    if not isinstance(raw, dict):
        return None
    week = raw.get("week")
    rows = raw.get("list")
    if isinstance(week, bool) or not isinstance(week, int) or not isinstance(rows, list):
        return None
    if not MIN_WEEK <= week <= MAX_WEEK:
        return None
    classes = []
    for row in rows:
        item = _normalize_class(row)
        if item is not None:
            classes.append(item)
    classes.sort(key=lambda c: (c["day"], c["first"], c["name"]))
    return {"term": term_of(raw.get("jxbid")), "week": week, "classes": classes}


def _normalize_class(row: object) -> "dict[str, Any] | None":
    if not isinstance(row, dict):
        return None
    day = row.get("xq")
    if isinstance(day, str) and day.strip().isdigit():
        day = int(day.strip())
    if isinstance(day, bool) or not isinstance(day, int) or not 1 <= day <= 7:
        return None
    periods = parse_jc(row.get("jc"))
    name = str(row.get("kcmc") or "").strip()
    if periods is None or not name:
        return None
    first, last = periods
    return {"name": name, "day": day, "first": first, "last": last,
            "room": room_text(row.get("skdd")), "teacher": teacher_text(row.get("jsxm"))}


def monday_of(day: _dt.date) -> _dt.date:
    """给一个日期，返回那一周的周一。"""
    return day - _dt.timedelta(days=day.weekday())


def week_monday(anchor_week: int, anchor_monday: _dt.date, week: int) -> _dt.date:
    """「第 anchor_week 周 = anchor_monday 那周」推出第 week 周的周一。"""
    return anchor_monday + _dt.timedelta(weeks=week - anchor_week)


def week_of(anchor_week: int, anchor_monday: _dt.date, day: _dt.date) -> "int | None":
    """某天是第几周；推出 1–22 以外返回 None（假期或换了学期，当不知道）。"""
    week = anchor_week + (monday_of(day) - anchor_monday).days // 7
    return week if MIN_WEEK <= week <= MAX_WEEK else None


def dated_week(normalized: dict[str, Any], monday: _dt.date) -> dict[str, list[dict[str, Any]]]:
    """把一周的课挂到具体日期上：{"YYYY-MM-DD": [课…]}，每门课带钟点与占用时段。"""
    days: dict[str, list[dict[str, Any]]] = {}
    for item in normalized["classes"]:
        if not _valid_class(item):
            continue
        try:
            date = (monday + _dt.timedelta(days=item["day"] - 1)).isoformat()
        except OverflowError:
            continue
        spans = class_spans(item["first"], item["last"])
        days.setdefault(date, []).append(dict(
            item, spans=spans, start=clock_text(spans[0][0]), end=clock_text(spans[-1][1])))
    return days


def _valid_class(item: object) -> bool:
    """本机记录里的一门课形状对不对：文件被改坏也不让界面抛错。"""
    if not isinstance(item, dict) or not isinstance(item.get("name"), str):
        return False
    day, first, last = _int(item.get("day")), _int(item.get("first")), _int(item.get("last"))
    if day is None or first is None or last is None:
        return False
    return 1 <= day <= 7 and 1 <= first <= last <= len(PERIODS)


def _int(value: object) -> "int | None":
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def overlap_minutes(spans: list[list[int]], start: int, end: int) -> int:
    """活动 [start, end)（分钟）和一门课的占用时段重叠了几分钟。"""
    total = 0
    for span_start, span_end in spans:
        total += max(0, min(end, span_end) - max(start, span_start))
    return total


def _week_int(value: object) -> "int | None":
    """解析合法周次（1–22，仅接受非 bool 整数或 ASCII 数字串）。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if MIN_WEEK <= value <= MAX_WEEK else None
    if isinstance(value, str) and value.isascii() and value.isdigit():
        week = int(value)
        return week if MIN_WEEK <= week <= MAX_WEEK else None
    return None


def _parse_anchor(anchor: object) -> "tuple[int, _dt.date] | None":
    """解析锚点字典为 (周次, 归到周一的日期)；不合法返回 None。"""
    if not isinstance(anchor, dict):
        return None
    week = _week_int(anchor.get("week"))
    raw_monday = anchor.get("monday")
    if week is None or not isinstance(raw_monday, str):
        return None
    try:
        day = _dt.date.fromisoformat(raw_monday)
        return week, monday_of(day)
    except (TypeError, ValueError, OverflowError):
        return None


def _anchor_week1(anchor: object) -> "_dt.date | None":
    """由锚点反推第 1 周周一；锚点解析不了或日期溢出返回 None。"""
    parsed = _parse_anchor(anchor)
    if parsed is None:
        return None
    try:
        return week_monday(parsed[0], parsed[1], 1)
    except OverflowError:
        return None


def merge_record(record: object, owner: str, fetched: dict[str, dict[str, Any]],
                 anchor: tuple[int, str], fetched_at: str) -> dict[str, Any]:
    """把这次查到的几周并进本机记录：学号摘要、学期或校历对不上就丢掉旧周。

    record：旧记录（可以是空）；owner：学号摘要；fetched：{周次: normalize_week 的结果}；
    anchor：(第几周, 这周一 ISO 日期)；fetched_at：查询时刻文本。
    """
    old = record if isinstance(record, dict) else {}
    same_owner = old.get("owner") == owner
    terms = {str(item["term"]) for item in fetched.values()
             if isinstance(item, dict) and item.get("term")}
    old_term = str(old.get("term") or "")
    if len(terms) > 1:
        term = ""
    elif len(terms) == 1:
        term = next(iter(terms))
    else:
        term = old_term if same_owner else ""
    old_week1 = _anchor_week1(old.get("anchor"))
    new_week1 = _anchor_week1({"week": anchor[0], "monday": anchor[1]})
    keep = (same_owner and len(terms) <= 1
            and (not term or not old_term or old_term == term)
            and old_week1 is not None and old_week1 == new_week1)
    weeks: dict[str, Any] = {}
    if keep and isinstance(old.get("weeks"), dict):
        for key, item in old["weeks"].items():
            wk = _week_int(key)
            if wk is not None and isinstance(item, dict):
                weeks[str(wk)] = item
    for week, item in fetched.items():
        wk = _week_int(week)
        if wk is not None and isinstance(item, dict) and isinstance(item.get("classes"), list):
            weeks[str(wk)] = {"fetched_at": fetched_at, "classes": item["classes"]}
    return {"owner": owner, "term": term,
            "anchor": {"week": anchor[0], "monday": anchor[1]}, "weeks": weeks}


def record_view(record: object, today: "_dt.date | None") -> dict[str, Any]:
    """本机记录 → 给界面的样子：每一周挂好日期，today 为 None 时不推本周。"""
    today_text = today.isoformat() if today else ""
    data = record if isinstance(record, dict) else {}
    parsed = _parse_anchor(data.get("anchor"))
    if parsed is None:
        return {"current_week": None, "today": today_text, "weeks": {}}
    anchor_week, anchor_monday = parsed
    raw_weeks = data.get("weeks")
    valid_weeks: list[tuple[int, dict[str, Any]]] = []
    if isinstance(raw_weeks, dict):
        for key, item in raw_weeks.items():
            wk = _week_int(key)
            if wk is not None and isinstance(item, dict) and isinstance(item.get("classes"), list):
                valid_weeks.append((wk, item))
    weeks: dict[str, Any] = {}
    for wk, item in sorted(valid_weeks, key=lambda kv: kv[0]):
        try:
            monday = week_monday(anchor_week, anchor_monday, wk)
        except OverflowError:
            continue
        weeks[str(wk)] = {"monday": monday.isoformat(),
                          "fetched_at": str(item.get("fetched_at") or ""),
                          "days": dated_week({"classes": item["classes"]}, monday)}
    current = week_of(anchor_week, anchor_monday, today) if today else None
    return {"current_week": current, "today": today_text, "weeks": weeks}
