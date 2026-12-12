"""运行中计划的控制：取消单场、停止计划、追加场次、启动快照与开始后的收尾。

计划本体由 PlanAdmission 持有；这里按 plan_id 核对归属后转给协调器，并把用户取消、
开始成功这两件事告诉自动加入。持协调锁时只读计划引用与协调对象已发布的忙碌位，
不调端口、不取协调器锁（P2-1）。

@author Env0i
"""
from __future__ import annotations

from typing import Any, Callable, TypedDict

from application.plan import plan_append


class PlanControlPorts(TypedDict):
    # 自动加入服务在 Api 构造的最后才装好，之前返回 None
    auto_join: Callable[[], Any]
    terminate_plan_procs: Callable[[], None]


class PlanControl:
    def __init__(self, *, admission: Any, coordination: Any, lock: Any, ports: PlanControlPorts) -> None:
        self._admission = admission
        self._coord = coordination
        self._lock = lock
        self._ports = ports

    def _is_busy_locked(self) -> bool:
        """G1 忙碌判定；调用方持协调锁。只读协调对象已发布的状态。"""
        return bool(self._coord.is_busy_locked())

    def bootstrap_snapshot(self) -> tuple["dict | None", bool]:
        """锁外取计划快照，再锁内确认归属；返回 (快照, busy)。

        取快照期间计划可能被替换或结束：重读最多三次，最终以协调锁内的
        当前计划/终态快照为准，不返回已过期计划。
        """
        for _ in range(3):
            with self._lock:
                plan = self._admission.plan
            if plan is None:
                with self._lock:
                    return self._admission.last_plan, self._is_busy_locked()
            try:
                snapshot = plan.snapshot()
            except Exception:
                snapshot = None
            with self._lock:
                # 只有「这份快照仍属于当前计划」时才连 busy 一起返回：
                # 否则重新读，避免把旧计划的运行态配上新计划的忙态
                if self._admission.plan is plan:
                    return snapshot, self._is_busy_locked()
        with self._lock:
            return self._admission.last_plan, self._is_busy_locked()

    def start_inner(self, items: list[dict], headed: bool,
                    retry_policy: dict | None, request_id: str = "") -> dict:
        res = self._admission.start_plan_inner(items, headed, retry_policy, request_id)
        auto_join = self._ports["auto_join"]()
        if isinstance(res, dict) and res.get("ok") and auto_join is not None:
            auto_join.editing(False)
        return res

    def cancel_task(self, plan_id: str, task_id: str) -> dict:
        with self._lock:
            plan = self._admission.plan
        if not plan or plan.plan_id != str(plan_id):
            return {"ok": False, "text": "计划已经结束"}
        ok = plan.cancel_task(str(task_id))
        if ok:
            self._ports["auto_join"]().note_cancel(str(plan_id), str(task_id))
        return {"ok": ok, "text": "已请求取消这一场" if ok else "这一场已经结束"}

    def stop_current(self) -> "dict | None":
        """有计划就按它的 plan_id 停；没有回 None，由 worker 服务去停单个任务。"""
        with self._lock:
            plan = self._admission.plan
        if not plan:
            return None
        return self.stop_plan(plan.plan_id)

    def stop_plan(self, plan_id: str) -> dict:
        with self._lock:
            plan = self._admission.plan
        if not plan or plan.plan_id != str(plan_id):
            return {"ok": False, "text": "当前没有这个计划"}
        # 幂等：重复停止同一个计划也返回 ok。顺序必须是「先置停协调器，
        # 再杀还活着的 worker」——反过来杀，等待中的批次可能在杀完之后
        # 又被拉起来。树终止不等 Playwright 自然超时，确认后立即生效。
        plan.stop()
        self._ports["terminate_plan_procs"]()
        return {"ok": True, "text": "已停止计划"}

    def append(self, activity_id: str = "") -> dict:
        return plan_append.append_to_running_plan(self._admission, [{"id": str(activity_id or "")}], source="user")

    def append_many(self, activity_ids: list[str] | None = None) -> dict:
        return plan_append.append_each(self._admission, list(activity_ids or []), source="user")
