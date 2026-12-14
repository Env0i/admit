# -*- coding: utf-8 -*-
"""我的二课服务的接线：把 api 的桥接、协调状态与模块级名字装配成端口。

工厂函数体放这里（照 composition 下其他文件的写法）：self 写成 api，测试会按 app.X
换掉的名字与 app.py 自己定义的名字经 ns 取，其余直接导入，不 import app。
学号不在这条链上出现，worker 自己从登录态取。

@author Env0i
"""
from __future__ import annotations

from typing import Any

from application.score import score_service
from application.score.score_service import ScorePorts, ScoreService
from composition.app_support import _component_error, plan_soon_for
from composition.deps import QueryDeps
from domain.common.demo_data import demo_score
from domain.common.errors import ClosingError as _ClosingError


def build_score_service(api: QueryDeps, ns: Any) -> ScoreService:
    """成绩查询服务：所有副作用（worker、日志、条款、时钟）都经端口进出。"""
    ports: ScorePorts = {
        "terms_gate": lambda: api._terms_gate(""),
        "demo": lambda: ns.DEMO,
        "demo_score": demo_score,
        "closing": lambda: api._coord.closing,
        "cancelling": lambda: api._coord.cancelling,
        "plan_soon": lambda: plan_soon_for(api, ns),
        "worker_problem": lambda: ns.worker_problem(),
        "problem_text": lambda code: ns.WORKER_PROBLEM_TEXT.get(code, "成绩查询没能启动"),
        "component_error": lambda exc: _component_error(exc),
        "diagnose_problem": lambda code: api._emit(
            "log", "[X] 组件诊断 %s：成绩查询没能启动" % code),
        "emit": api._emit,
        "run_worker": lambda args: api._run(ns.worker_command(*args), 90),
        "clock_text": lambda: clock_text_for(api, ns),
        "closing_error": _ClosingError,
    }
    return score_service.ScoreService(ports)


def clock_text_for(api: QueryDeps, ns: Any) -> str:
    """北京时间 HH:MM；时钟不可用给空串（界面就不写查询时刻）。"""
    try:
        return ns.school_time_text(api._clock_now())[11:16]
    except Exception:  # noqa: BLE001
        return ""
