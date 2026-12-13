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
from domain.common.demo_data import demo_score
from composition.app_support import _component_error
from composition.deps import ScoreDeps
from domain.common.errors import ClosingError as _ClosingError
from infrastructure.clock.time_contract import school_epoch

# 计划里未终态场次离开放这么近（或已过开放）就先让人去抢：查询要等 worker，
# 抢的窗口只有几秒。与决策 020「快开抢先不查」同一口径。
PLAN_SOON_S = 300.0
TERMINAL_TASKS = {"success", "failed", "canceled", "cancelled", "skipped"}


def build_score_service(api: ScoreDeps, ns: Any) -> ScoreService:
    """成绩查询服务：所有副作用（worker、日志、条款、时钟）都经端口进出。"""
    ports: ScorePorts = {
        "terms_gate": lambda: api._terms_gate(""),
        "demo": lambda: ns.DEMO,
        "demo_score": demo_score,
        "closing": lambda: api._coord.closing,
        "cancelling": lambda: api._coord.cancelling,
        "plan_soon": lambda: _plan_soon(api, ns),
        "worker_problem": lambda: ns.worker_problem(),
        "problem_text": lambda code: ns.WORKER_PROBLEM_TEXT.get(code, "成绩查询没能启动"),
        "component_error": lambda exc: _component_error(exc),
        "diagnose_problem": lambda code: api._emit(
            "log", "[X] 组件诊断 %s：成绩查询没能启动" % code),
        "emit": api._emit,
        "run_worker": lambda args: api._run(ns.worker_command(*args), 90),
        "clock_text": lambda: _clock_text(api, ns),
        "closing_error": _ClosingError,
    }
    return score_service.ScoreService(ports)


def _plan_soon(api: ScoreDeps, ns: Any) -> bool:
    """计划里有未终态场次离开放不到 300 秒或已过开放时返回 True。"""
    try:
        current = api._plan_manager.plan
        plan = current.snapshot() if current else None
        if not isinstance(plan, dict):
            return False
        if str(plan.get("status") or "") not in ("ready", "running"):
            return False
        now = api._clock_now()
        for task in plan.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            if str(task.get("status") or "") in TERMINAL_TASKS:
                continue
            at = school_epoch(task.get("sign_start"))
            if at is None:
                continue
            if at - now <= PLAN_SOON_S:
                return True
    except Exception:  # noqa: BLE001 - 判不出来就不拦查询
        return False
    return False


def _clock_text(api: ScoreDeps, ns: Any) -> str:
    """北京时间 HH:MM；时钟不可用给空串（界面就不写查询时刻）。"""
    try:
        return ns.school_time_text(api._clock_now())[11:16]
    except Exception:  # noqa: BLE001
        return ""
