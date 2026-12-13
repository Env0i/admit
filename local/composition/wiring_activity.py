"""活动列表链路：活动列表服务的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api。测试会按 app.X 换掉
的名字，和 app.py 自己定义的常量、函数，经 ns 在调用时取，补丁因此照常生效；
其余模块与函数直接导入。

@author Env0i
"""
from __future__ import annotations

from typing import Any

from application.activity.activity_list_service import ActivityListPorts, ActivityListService
from application.activity import activity_list_service as _activity_list_service
from composition.app_support import _component_error
from composition.app_support import demo_items
from composition.deps import ActivityDeps
from domain.common.errors import ClosingError as _ClosingError
from domain.plan import plan_rules as _plan_rules


def build_activity_list(api: ActivityDeps, ns: Any) -> ActivityListService:
    ports: ActivityListPorts = {
               "terms_gate": lambda request_id: api._terms_gate(request_id),
               "do_list": lambda: api._do_list(),
               "do_list_inner": lambda: api._do_list_inner(),
               "clock_text": lambda: api._activity_list.clock_text(),
               "school_time_text": lambda: ns.school_time_text(now_fn=api._clock_now),
               "note_error": lambda reason: api._note_pc_list_error(reason),
               "closing_error": _ClosingError,
               "component_error": lambda exc: _component_error(exc),
               "worker_problem": lambda code: ns.WORKER_PROBLEM_TEXT.get(code, "活动列表没能加载"),
               "emit": api._emit,
               "clock_now": lambda: api._clock_now(),
               "demo": lambda: ns.DEMO, "demo_items": lambda: demo_items(),
               "wait_clock": lambda: api._clock_service.wait_for_list(),
               "run_list": lambda: api._run(ns.worker_command("list", "--json"), timeout=120),
               "merge": lambda items: api._merge_list_activities(items),
               "merge_rules": lambda *args: _plan_rules.merge_list_activities(*args),
               "seconds_until": lambda value, now: ns._seconds_until(value, now),
               "after_list": lambda items: api._auto_join.on_list(items)}
    return _activity_list_service.ActivityListService(
        coordination=api._coord, lock=api._lock, sync_window=lambda: api.SIGNED_SYNC_WINDOW_S,
        ports=ports)
