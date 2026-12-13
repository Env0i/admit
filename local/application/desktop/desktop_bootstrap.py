"""桌面启动快照：拼 bootstrap 载荷，界面首屏与 F5 重载都靠它恢复。

各字段的来源都经端口取；持协调锁只读两样已发布的值（计划代次、最近一次登录校验
结论），不调端口、不取协调器锁（P2-1）。busy 与计划快照由 PlanControl 在同一个
判定点取好再交过来。

@author Env0i
"""
from __future__ import annotations

from typing import Any, Callable, TypedDict


class DesktopBootstrapPorts(TypedDict):
    demo: Callable[[], bool]
    version: Callable[[], str]
    load_prefs: Callable[[], dict]
    terms_state: Callable[[dict], dict]
    clock_payload: Callable[[], dict]
    help: Callable[[], dict]
    advanced_features: Callable[[], dict]
    migration: Callable[[], Any]
    feishu_webhook: Callable[[], str]
    retry_options: Callable[[], Any]
    # （计划快照或 None，busy）：PlanControl 在同一判定点取
    plan_snapshot: Callable[[], "tuple[Any, bool]"]
    update_snapshot: Callable[[], dict]
    login_state: Callable[[], dict]
    last_check_fields: Callable[[dict], dict]
    relogin_view: Callable[[bool], dict]
    lifecycle_snapshot: Callable[[], dict]
    trace: Callable[[str], object]


class DesktopBootstrap:
    def __init__(self, *, lock: Any, admission: Any, login: Any, ports: DesktopBootstrapPorts) -> None:
        self._lock = lock
        self._admission = admission
        self._login = login
        self._ports = ports

    def snapshot(self) -> dict:
        prefs = self._ports["load_prefs"]()
        login_info, lifecycle_info = self._login_and_lifecycle()
        payload = {
            "version": self._ports["version"](),
            "prefs": prefs,
            # 条款同意快照：界面据此决定是否弹条款、是否放行学校网络动作；同意状态本身只存 ui.json
            "terms": self._ports["terms_state"](prefs),
            "business_clock": self._ports["clock_payload"](),
            "help": self._ports["help"](),
            "advanced_features": self._ports["advanced_features"](),
            "login": login_info,
            # 生命周期元数据只作提示，不参与放行或拦截；F5 重载拿到的是同一份进程级快照
            "lifecycle": lifecycle_info,
            # 本次启动时旧数据迁移的结果，{moved, login_failed} 或 None；只给桌面横幅与运行记录
            "migration": self._ports["migration"](),
            # demo 标记：界面据此放行演示计划（真实模式仍要求登录校验 valid）
            "demo": self._ports["demo"](),
            "feishu_webhook": self._ports["feishu_webhook"](),   # 没配或不是 https 为空串
            # 三种重试模式的权威选项与默认值：桌面与手机共用这一份口径
            "retry_options": self._ports["retry_options"](),
        }
        # busy 与计划快照在同一判定点取（锁外取协调器快照，再回协调锁内确认），
        # 这里持锁只记 busy 与计划代次，不取协调器锁（P2-1 锁序）。
        snapshot, busy = self._ports["plan_snapshot"]()
        with self._lock:
            payload["busy"] = busy
            generation = self._admission.plan_generation
        # 更新状态读更新服务自己那把锁，和 busy 没有「同一瞬间」的要求
        payload["update_check"] = self._ports["update_snapshot"]()
        if snapshot is not None:
            # 页面重载会丢掉 plan/task 事件：计划快照一并交给 bootstrap，界面才能恢复
            # 任务列表和「停止」按钮；复制一份再补归属，不改写共享快照。
            boot_plan = dict(snapshot)
            boot_plan["plan_generation"] = generation
            boot_plan.setdefault("source", self._admission.source_of(boot_plan.get("plan_id")))
            boot_plan.setdefault("request_id", self._admission.find_request_id(boot_plan.get("plan_id")))
            payload["plan"] = boot_plan
        return payload

    def front_ready(self) -> dict:
        # 仅排障：前端 boot 完成时打一声招呼，确认桥接真的通了
        self._ports["trace"]("front_ready")
        return {"ok": True}

    def _login_and_lifecycle(self) -> "tuple[dict, dict]":
        """登录快照与生命周期元数据。演示模式完全离线（C07）；真实模式持协调锁复制最近一次校验结论。"""
        if self._ports["demo"]():
            # 演示模式不读 session/storage_state，也不碰真实生命周期文件（C07）
            login_info = {"hours_left": None, "session_present": None,
                          "estimated_expires_at": None, "saved_at": None,
                          "last_check_at": None, "last_check_state": "unknown",
                          "demo": True}
            lifecycle_info = {"close_quality": "unknown", "closed_for_s": None,
                              "last_heartbeat_at": None, "demo": True}
            return login_info, lifecycle_info
        login_info = self._ports["login_state"]()
        # 上次校验时刻与结论：界面据此显示「上次校验」，不再倒推剩余时间（S3）
        with self._lock:
            last_check = dict(self._login.last_check)
        login_info.update(self._ports["last_check_fields"](last_check))
        login_info.update(self._ports["relogin_view"](last_check.get("result") == "expired"))
        return login_info, self._ports["lifecycle_snapshot"]()
