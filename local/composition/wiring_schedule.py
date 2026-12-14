# -*- coding: utf-8 -*-
"""课表服务的接线：把 api 的桥接、协调状态、本机记录与时钟装配成端口（决策 023）。

照 wiring_score 的写法：self 写成 api，测试会按 app.X 换掉的名字经 ns 取，不 import app。
快开抢判定取自 app_support，两边口径一致。

@author Env0i
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

from application.schedule.schedule_service import WORKER_TIMEOUT_S, SchedulePorts, ScheduleService
from composition.app_support import _component_error, plan_soon_for
from composition.deps import QueryDeps
from infrastructure.school import site_target
from infrastructure.stores import schedule_store


def build_schedule_service(api: QueryDeps, ns: Any) -> ScheduleService:
    """课表服务：worker、本机记录、条款、时钟都经端口进出。"""
    ports: SchedulePorts = {
        "terms_gate": lambda: api._terms_gate(""),
        "configured": lambda: site_target.TIMETABLE_CONFIGURED,
        "demo": lambda: ns.DEMO,
        "closing": lambda: api._coord.closing,
        "cancelling": lambda: api._coord.cancelling,
        "plan_soon": lambda: plan_soon_for(api, ns),
        "worker_problem": lambda: ns.worker_problem(),
        "problem_text": lambda code: ns.WORKER_PROBLEM_TEXT.get(code, "课表查询没能启动"),
        "component_error": lambda exc: _component_error(exc),
        "emit": api._emit,
        "run_worker": lambda args: api._run(ns.worker_command(*args), WORKER_TIMEOUT_S),
        "school_now": lambda: _school_now(api, ns),
        "load_record": lambda: schedule_store.load(ns.SCHEDULE_FILE),
        "save_record": lambda record: schedule_store.save(ns.SCHEDULE_FILE, record),
    }
    return ScheduleService(ports)


def _school_now(api: QueryDeps, ns: Any) -> tuple[_dt.date, str] | None:
    """一次取出北京时间的今天与 HH:MM；时钟不可用返回 None。"""
    try:
        text = ns.school_time_text(api._clock_now())
        return _dt.date.fromisoformat(text[:10]), text[11:16]
    except Exception:  # noqa: BLE001
        return None
