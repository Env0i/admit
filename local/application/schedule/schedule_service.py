# -*- coding: utf-8 -*-
"""界面进程里的课表：读本机记录、单飞查询、合并落盘与前置拒绝（决策 023）。

学号不在这一层出现：worker 自己取学号，只回学号摘要。查不到时照样把本机记录给界面，
外加一个 error，界面据此写「连不上，下面是上次查到的」。结果不写运行记录、不发事件。

@author Env0i
"""
from __future__ import annotations

import datetime as _dt
import threading
from collections.abc import Callable
from typing import Any, TypedDict

from application.ports import EventEmitPort
from domain.common.demo_data import demo_schedule
from domain.common.errors import ERR_BUSY, ERR_CLOSING, ClosingError
from domain.schedule import schedule_rules
from domain.worker import worker_lines

WORKER_TIMEOUT_S = 60
_UNSET: Any = object()


class SchedulePorts(TypedDict):
    """课表端口表（wiring_schedule.build_schedule_service 提供）。"""

    terms_gate: Callable[[], dict[str, Any] | None]
    configured: Callable[[], bool]
    demo: Callable[[], bool]
    closing: Callable[[], bool]
    cancelling: Callable[[], bool]
    plan_soon: Callable[[], bool]
    worker_problem: Callable[[], str]
    problem_text: Callable[[str], str]
    component_error: Callable[[Exception], str]
    emit: EventEmitPort
    run_worker: Callable[[list[str]], Any]
    school_now: Callable[[], tuple[_dt.date, str] | None]
    load_record: Callable[[], dict]
    save_record: Callable[[dict], None]


class ScheduleService:
    def __init__(self, ports: SchedulePorts) -> None:
        self._ports = ports
        self._lock = threading.Lock()
        self._querying = False

    def cached(self):
        """只读本机记录，不联网；没配地址、没同意条款时同样给出原因。"""
        refused = self._refuse_early()
        if refused is not None:
            return refused
        if self._ports["demo"]():
            return self._demo_view()
        return self._view(self._ports["load_record"]())

    def query(self, weeks=None):
        """查本周和 weeks（最多两周）；同一时刻只许一个查询，拒绝时也带本机记录。"""
        refused = self._refuse_early()
        if refused is not None:
            return refused
        if self._ports["demo"]():
            return self._demo_view()
        with self._lock:
            reason = self._busy_reason()
            if reason is None:
                self._querying = True
        if reason is not None:
            return self._view(self._ports["load_record"](), *reason)
        try:
            return self._run(_week_args(weeks))
        finally:
            with self._lock:
                self._querying = False

    def _refuse_early(self):
        gate = self._ports["terms_gate"]()
        if gate is not None:
            return dict(gate)
        if not self._ports["configured"]() and not self._ports["demo"]():
            return {"ok": False, "error": "unconfigured", "configured": False,
                    "text": "这个版本没带学校课表的地址，课表和撞课提示都用不了；报名不受影响。"}
        return None

    def _busy_reason(self):
        if self._querying:
            return ERR_BUSY, "正在查课表，等这次查完"
        if self._ports["closing"]():
            return ERR_CLOSING, "程序正在关闭，先不查"
        if self._ports["cancelling"]():
            return ERR_BUSY, "正在取消报名，等它结束再查"
        if self._ports["plan_soon"]():
            return "plan_soon", "快开抢了，先不查；等这一批报完再查"
        return None

    def _run(self, week_args):
        record = self._ports["load_record"]()
        now = self._ports["school_now"]()
        if now is None:
            return self._view(record, "clock", "北京时间还没校准，先不查课表", today=None)
        today, hm = now
        problem = self._ports["worker_problem"]()
        if problem:
            return self._view(record, problem, self._ports["problem_text"](problem), today=today)
        try:
            res = self._ports["run_worker"](["schedule", "--json"] + week_args)
        except ClosingError:
            return self._view(record, ERR_CLOSING, "程序正在关闭，先不查", today=today)
        except OSError as exc:
            code = self._ports["component_error"](exc)
            self._ports["emit"]("log", "[X] 组件诊断 %s：%s" % (code, type(exc).__name__))
            return self._view(record, code, self._ports["problem_text"](code), today=today)
        result = _parse_output(res)
        if not result.get("ok"):
            return self._view(record, str(result.get("error") or "worker"),
                              str(result.get("text") or "课表查询没有返回可用的结果，稍后再试"), today=today)
        merged = self._merge(record, result, today, hm)
        if merged is None:
            return self._view(record, "worker", "课表查询没有返回可用的结果，稍后再试", today=today)
        raw_failed = result.get("failed")
        failed = ([w for w in raw_failed if isinstance(w, int) and not isinstance(w, bool)]
                  if isinstance(raw_failed, list) else [])
        if failed:
            return self._view(merged, "partial", "第 %s 周没查到，稍后再试"
                              % "、".join(str(w) for w in failed), today=today)
        return self._view(merged, today=today)

    def _merge(self, record, result, today, hm):
        current_week = result.get("current_week")
        if (isinstance(current_week, bool) or not isinstance(current_week, int)
                or not schedule_rules.MIN_WEEK <= current_week <= schedule_rules.MAX_WEEK):
            return None
        raw_weeks = result.get("weeks")
        fetched = {}
        if isinstance(raw_weeks, dict):
            for key, item in raw_weeks.items():
                if (isinstance(key, str) and key.isascii() and key.isdigit()
                        and schedule_rules.MIN_WEEK <= int(key) <= schedule_rules.MAX_WEEK
                        and isinstance(item, dict) and isinstance(item.get("classes"), list)):
                    fetched[str(int(key))] = item
        anchor = (current_week, schedule_rules.monday_of(today).isoformat())
        stamp = ("%s %s" % (today.isoformat()[5:], hm)).strip()
        merged = schedule_rules.merge_record(record, str(result.get("owner") or ""),
                                             fetched, anchor, stamp)
        try:
            self._ports["save_record"](merged)
        except OSError as exc:
            self._ports["emit"]("log", "[!] 课表没能存到本机：%s" % type(exc).__name__)
        return merged

    def _demo_view(self):
        now = self._ports["school_now"]()
        today = now[0] if now is not None else None
        demo = demo_schedule()
        fetched = {k: schedule_rules.normalize_week(v) for k, v in demo["weeks"].items()}
        view_day = today or demo["today"]
        record = schedule_rules.merge_record(
            {}, "demo", {k: v for k, v in fetched.items() if v},
            (demo["current_week"], schedule_rules.monday_of(view_day).isoformat()), "演示数据")
        return self._view(record, today=view_day)

    def _view(self, record, error="", text="", today=_UNSET):
        if today is _UNSET:
            now = self._ports["school_now"]()
            day = now[0] if now is not None else None
        else:
            day = today
        view = schedule_rules.record_view(record, day)
        view.update(ok=not error, error=error, text=text,
                    configured=True, has_record=bool(view["weeks"]))
        return view


def _week_args(weeks):
    picked = []
    for week in weeks or []:
        if (isinstance(week, int) and not isinstance(week, bool)
                and schedule_rules.MIN_WEEK <= week <= schedule_rules.MAX_WEEK
                and week not in picked):
            picked.append(week)
            if len(picked) == 2:
                break
    out = []
    for week in picked:
        out += ["--week", str(week)]
    return out


def _parse_output(res):
    return worker_lines.json_result((res or {}).get("stdout") or "", "课表查询没有返回可用的结果，稍后再试")
