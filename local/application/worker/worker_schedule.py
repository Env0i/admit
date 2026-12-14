# -*- coding: utf-8 -*-
"""worker 课表命令：查本周和指定的几周，stdout 只有一行 JSON（决策 023）。

学号取法同成绩查询：本机登录记录 → 本机保存的账号 → 学校 /auth/info 的 data.xh
（最后一步要登录有效，且学校站点已配置）。学号只交给课表请求；输出里只有它的摘要，
用来让界面进程分辨是不是同一个人的记录。课表请求、学号兜底、输出改道与日志全部由
调用方注入，本模块不 import grab 或 infrastructure，也不读业务时钟。

@author Env0i
"""
from __future__ import annotations

import hashlib
import json
import sys
import time

from domain.schedule import schedule_rules

MAX_EXTRA_WEEKS = 2
NETWORK_TEXT = "学校课表这会儿连不上，稍后再查。"


def add_schedule_parser(subparsers, handler):
    """schedule 子命令：先查本周（week=0），再查 --week 给的周次（最多两周）。"""
    parser = subparsers.add_parser(
        "schedule", help="查询本人课表（stdout 只有一行 JSON）")
    parser.add_argument("--json", action="store_true", required=True,
                        help="输出 JSON（本子命令恒只输出一行 JSON，给图形界面调用）")
    parser.add_argument("--week", type=int, action="append", default=[],
                        help="另外要查的周次 1–22，可给两次")
    parser.set_defaults(func=handler)


def owner_digest(xh):
    """学号摘要：只用来比对本机记录是不是同一个人的，不能反推出学号以外的东西。"""
    return hashlib.sha256(("admit-schedule:" + str(xh)).encode("utf-8")).hexdigest()[:16]


def run_schedule(args, *, url, fetch_week, load_session, saved_account, probe_student_no,
                 log, stdout_to_stderr):
    """跑完查询再打印那一行 JSON；有一周查到就返回 0，否则 2。"""
    started = time.perf_counter()
    with stdout_to_stderr(True):
        result = _query(args, url=url, fetch_week=fetch_week, load_session=load_session,
                        saved_account=saved_account, probe_student_no=probe_student_no,
                        log=log)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    print("[schedule] %.2fs" % (time.perf_counter() - started), file=sys.stderr, flush=True)
    return 0 if result.get("ok") else 2


def _student_no(load_session, saved_account, probe_student_no, log):
    """学号三步取法；读不出的一步当没有，异常只留类型名。"""
    steps = (lambda: (load_session() or {}).get("student_no"), saved_account, probe_student_no)
    for step in steps:
        try:
            xh = str(step() or "").strip()
        except Exception as exc:  # noqa: BLE001 - 某一步读不出来不该让查询直接失败
            log("[schedule] 取学号失败：%s" % type(exc).__name__)
            continue
        if xh:
            return xh
    return ""


def _query(args, *, url, fetch_week, load_session, saved_account, probe_student_no, log):
    if not url:
        return {"ok": False, "error": "unconfigured",
                "text": "这个版本没带学校课表的地址，课表和撞课提示都用不了。"}
    xh = _student_no(load_session, saved_account, probe_student_no, log)
    if not xh:
        log("[schedule] 课表查询失败：没有学号")
        return {"ok": False, "error": "no_student",
                "text": "还不知道你的学号：先在顶栏登录一次，或在设置里保存账号。"}
    current = _fetch(fetch_week, url, xh, 0, log)
    if current is None:
        return {"ok": False, "error": "network", "text": NETWORK_TEXT}
    weeks = {current["week"]: current}
    failed = []
    for week in _extra_weeks(args, current["week"]):
        got = _fetch(fetch_week, url, xh, week, log)
        if got is None:
            failed.append(week)
        else:
            weeks[week] = got
    log("[schedule] 课表查询完成：%d 周" % len(weeks))
    return {"ok": True, "owner": owner_digest(xh), "current_week": current["week"],
            "weeks": {str(week): item for week, item in sorted(weeks.items())},
            "failed": failed}


def _extra_weeks(args, current_week):
    out = []
    for week in getattr(args, "week", None) or []:
        if (isinstance(week, int) and schedule_rules.MIN_WEEK <= week <= schedule_rules.MAX_WEEK
                and week != current_week and week not in out):
            out.append(week)
    return out[:MAX_EXTRA_WEEKS]


def _fetch(fetch_week, url, xh, week, log):
    """查一周并规整；查不到或回包不像课表都返回 None，日志只留类别。"""
    try:
        raw = fetch_week(url, xh, week)
    except Exception as exc:  # noqa: BLE001 - 网络/解析异常只报类别
        log("[schedule] 第 %s 周查询失败：%s" % (week or "本", _reason(exc)))
        return None
    got = schedule_rules.normalize_week(raw)
    if got is None:
        log("[schedule] 第 %s 周回包不像课表" % (week or "本"))
        return None
    if week and got["week"] != week:
        log("[schedule] 第 %s 周回包周次对不上" % week)
        return None
    return got


def _reason(exc):
    if type(exc).__name__ == "ScheduleUnavailable":
        text = str(exc.args[0]) if getattr(exc, "args", None) else ""
        if text.isascii() and text.isalnum():
            return text
    return type(exc).__name__
