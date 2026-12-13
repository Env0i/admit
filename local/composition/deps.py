# -*- coding: utf-8 -*-
"""组合根的类型视图：Api 上各服务的声明，以及各接线文件能看到的那一部分。

运行期什么也不做：ApiServices 只有注解没有值，Api 的属性照旧在 __init__ 里按顺序装；
这里的类型只给 mypy 看，让接线函数里的 api.<名字> 有类型可查。

@author Env0i
"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from application.activity.activity_list_service import ActivityListService
    from application.components.advanced_component_service import AdvancedComponentService
    from application.components.component_actions import ComponentActions
    from application.coordination import Coordinator
    from application.desktop.autostart_service import AutostartService
    from application.desktop.clock_service import ClockService
    from application.desktop.desktop_bootstrap import DesktopBootstrap
    from application.desktop.desktop_lifecycle import DesktopLifecycle
    from application.desktop.desktop_window import DesktopWindow
    from application.desktop.diagnostic_service import DiagnosticService
    from application.desktop.event_log import EventLog
    from application.desktop.event_publisher import EventPublisher
    from application.desktop.update_actions import UpdateActions
    from application.desktop.update_service import UpdateService
    from application.login.auto_relogin import AutoReloginMonitor
    from application.login.login_recovery import LoginRecovery
    from application.login.login_relay_service import LoginRelayService
    from application.login.relogin_entry import ReloginEntry
    from application.login.terms_service import TermsService
    from application.phone.phone_access_session import PhoneAccessService
    from application.phone.phone_service import PhoneAccessController
    from application.plan.auto_join import AutoJoinService
    from application.plan.plan_admission import PlanAdmission
    from application.plan.plan_control import PlanControl
    from application.ports import EventEmitPort, LogSinkPort
    from application.score.score_service import ScoreService
    from application.signup.signup_cancellation import SignupCancellation
    from application.worker.school_actions import SchoolActions
    from application.worker.worker_service import WorkerService
    from infrastructure.phone.tunnel_manager import CloudflareTunnel


class TermsGatePort(Protocol):
    """条款门禁：放行返回 None，拦下返回给界面的回执。"""

    def __call__(self, request_id: str = "") -> dict[str, Any] | None: ...


class RunWorkerPort(Protocol):
    """起一次性 worker 并等它结束。"""

    def __call__(self, args: Any, timeout: Any) -> Any: ...


class ApiServices:
    """Api 在 __init__ 里装好的服务与出口（顺序见 app.Api.__init__）。只有注解。"""

    _coord: Coordinator
    _lock: threading.Lock
    _events: EventPublisher
    _emit: EventEmitPort
    _event_log: EventLog
    _log_event: LogSinkPort
    _terms: TermsService
    _terms_gate: TermsGatePort
    _login_recovery: LoginRecovery
    _activity_list: ActivityListService
    _signup_cancellation: SignupCancellation
    _score: ScoreService
    _plan_manager: PlanAdmission
    _plan_control: PlanControl
    _worker_service: WorkerService
    _run: RunWorkerPort
    _school_actions: SchoolActions
    _desktop_lifecycle: DesktopLifecycle
    _clock_service: ClockService
    _desktop_window: DesktopWindow
    _desktop_bootstrap: DesktopBootstrap
    _diagnostics: DiagnosticService
    _credential_lock: threading.Lock
    _phone_access_lock: threading.Lock
    _component_actions: ComponentActions
    _updates: UpdateService
    _update_actions: UpdateActions
    _phone: PhoneAccessService
    _phone_controller: PhoneAccessController
    _component_service: AdvancedComponentService
    _ocr_component_service: AdvancedComponentService
    _cloudflare: CloudflareTunnel
    _relogin_entry: ReloginEntry
    _relay: LoginRelayService
    _auto_relogin: AutoReloginMonitor
    _auto_join: AutoJoinService
    _autostart: AutostartService


class ScoreDeps(Protocol):
    """wiring_score 用到的部分。"""

    @property
    def _coord(self) -> Coordinator: ...
    @property
    def _emit(self) -> EventEmitPort: ...
    @property
    def _terms_gate(self) -> TermsGatePort: ...
    @property
    def _run(self) -> RunWorkerPort: ...
    @property
    def _plan_manager(self) -> PlanAdmission: ...
    def _clock_now(self) -> float: ...


class ActivityDeps(Protocol):
    """wiring_activity 用到的部分；_do_list、_do_list_inner 是测试替换点，经 api 现取。"""

    @property
    def SIGNED_SYNC_WINDOW_S(self) -> float: ...
    @property
    def _coord(self) -> Coordinator: ...
    @property
    def _lock(self) -> threading.Lock: ...
    @property
    def _emit(self) -> EventEmitPort: ...
    @property
    def _terms_gate(self) -> TermsGatePort: ...
    @property
    def _run(self) -> RunWorkerPort: ...
    @property
    def _activity_list(self) -> ActivityListService: ...
    @property
    def _clock_service(self) -> ClockService: ...
    @property
    def _auto_join(self) -> AutoJoinService: ...
    def _clock_now(self) -> float: ...
    def _do_list(self) -> None: ...
    def _do_list_inner(self) -> None: ...
    def _note_pc_list_error(self, reason: str) -> None: ...
    def _merge_list_activities(self, items: list[dict]) -> list[dict]: ...


class AutostartDeps(Protocol):
    """wiring_autostart 组装自动启动服务时用到的部分。"""

    @property
    def _desktop_window(self) -> DesktopWindow: ...
    def _clock_now(self) -> float: ...


class PlanEventDeps(Protocol):
    """计划事件钩子 wiring_autostart.plan_event 用到的部分（由 wiring_plan 传入）。"""

    @property
    def _autostart(self) -> AutostartService: ...
    @property
    def _emit(self) -> EventEmitPort: ...
