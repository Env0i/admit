"""直接起一次性 worker 的两个学校动作：手动登录与单场报名。

两条都先判演示模式与条款门禁，再经 spawn 端口起 worker；手动登录还要在协调锁内
确认没在关闭、计划没在跑——计划状态只经协调对象读锁外发布的值，持锁不碰别的服务。

@author Env0i
"""
from __future__ import annotations

from typing import Any, Callable, TypedDict


class SchoolActionPorts(TypedDict):
    demo: Callable[[], bool]
    terms_gate: Callable[[], dict | None]
    worker_command: Callable[..., list[str]]
    spawn: Callable[[list[str], str, str], dict]


class SchoolActions:
    def __init__(self, *, coordination: Any, lock: Any, ports: SchoolActionPorts) -> None:
        self._coord = coordination
        self._lock = lock
        self._ports = ports

    def login(self) -> dict:
        if self._ports["demo"]():
            # 演示模式不打开学校登录页、不写 session（R20）
            return {"ok": False, "demo": True,
                    "text": "演示模式不联网：这里不会打开学校登录页。"
                            "要看真实登录，请不带 --demo 启动。"}
        with self._lock:
            if self._coord.closing:
                # 不带 error 码：前端不得把关闭取消当成组件问题挂横幅
                return {"ok": False, "text": "程序正在关闭，已取消本次登录"}
            if self._coord.plan_active_locked():
                return {"ok": False, "text": "报名计划正在运行，先停止计划再登录"}
        # 条款门禁：登录要打开学校登录页并写回会话，未获授权不起 worker
        gate = self._ports["terms_gate"]()
        if gate is not None:
            return gate
        return self._ports["spawn"](self._ports["worker_command"]("login"), "登录", "login")

    def grab(self, activity_id: str, name: str, at: str = "", headed: bool = False) -> dict:
        if self._ports["demo"]():
            # 演示模式绝不起真实 worker：grab 是学校动作，demo 只给离线结论
            # （与计划协调器里的 demo runner 同一口径，不绕过条款门禁）
            return {"ok": False, "demo": True,
                    "text": "演示模式不联网：这里不会真正提交报名。"}
        # 条款门禁：单场报名直接打学校接口，未获授权不起 worker
        gate = self._ports["terms_gate"]()
        if gate is not None:
            return gate
        args = self._ports["worker_command"]("grab", "--activity-id", activity_id, "--name", name)
        if at:
            args += ["--at", at]
        if headed:
            args.append("--headed")
        return self._ports["spawn"](args, "等待并抢报名：%s" % name, "grab")
