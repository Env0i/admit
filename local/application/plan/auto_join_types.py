# -*- coding: utf-8 -*-
"""自动加入服务的内存状态形状（纯类型，无运行时行为）。

收的是 AutoJoinService 持锁读写的那份内存状态的形状（AutoJoinMemory）。
键的类型按现有写入点写：recheck_items 与 eval_items 没有待处理列表时是 None。
值类型按来源写：record 是经 load_record / save_record 端口存取的本地记录，
recheck_items 与 eval_items 是活动列表给的行，这两样内部键值异构，按宽类型记；
notices 是本目录函数产出的通知，值只原样转发，按 object 记。

@author Env0i
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Mapping, Protocol, Sequence, TypedDict

if TYPE_CHECKING:
    import threading


class AutoJoinMemory(TypedDict):
    """自动加入服务持锁读写的整份内存状态。"""

    loaded: bool
    record: dict[str, Any]
    recheck_items: list[dict[str, Any]] | None
    eval_items: list[dict[str, Any]] | None
    baseline_pending: bool
    last_refresh_mono: float | None
    last_refresh_req_mono: float | None
    editing_until: float | None
    last_errors: dict[str, str]
    notices: list[dict[str, object]]
    last_clock_now: float | None
    started: bool
    closed: bool
    thread: threading.Thread | None


class AutoJoinRuntimeFacts(TypedDict, total=False):
    """自动加入看到的运行时事实（组合根 runtime_facts 端口的返回值）。

    全部可选：服务里用 .get 读，测试与部分调用方用空字典表示「还不知道」。
    这里只放事实，不放端口——request_relogin 这类要动作的必须留在端口表顶层，
    塞进事实字典会让真实接线静默收不到。
    """

    closing: bool
    listing: bool
    cancelling: bool
    checking: bool
    login_pending: bool
    relogin_ready: bool
    relogin_paused: bool
    login_result: str
    plan_snapshot: Mapping[str, Any] | None


class AppendPlanPort(Protocol):
    """把场次追加进正在跑的计划。source 只能按关键字传。"""

    def __call__(self, items: Sequence[Mapping[str, Any]], /, *, source: str = ...) -> dict[str, Any]: ...


class StartPlanPort(Protocol):
    """新开一份报名计划。前四个参数只能按位置传，source 只能按关键字传。"""

    def __call__(self, items: Sequence[Mapping[str, Any]], headed: bool, retry_policy: dict[str, Any],
                 request_id: str, /, *, source: str = ...) -> Any: ...


class PlanSnapshotPort(Protocol):
    """取当前计划快照；没有计划时给 None。"""

    def __call__(self, plan_id: str | None = ..., /) -> Mapping[str, Any] | None: ...


class _AutoJoinPortsBase(TypedDict):
    """真实接线（build_auto_join）提供的端口，全部必填。"""

    load_prefs: Callable[[], dict[str, Any]]
    update_prefs: Callable[[dict[str, Any]], Any]
    load_record: Callable[[], dict[str, Any]]
    save_record: Callable[[dict[str, Any]], Any]
    demo: Callable[[], bool]
    terms_ok: Callable[[], bool]
    ocr_ready: Callable[[], bool]
    credentials_saved: Callable[[], bool]
    keep_awake: Callable[[], Any]
    clock_ready: Callable[[], bool]
    clock_now: Callable[[], Any]
    feishu_webhook: Callable[[], str]
    validate: Callable[..., dict[str, Any]]
    activities: Callable[[], Any]
    emit: Callable[[str, Any], None]
    notify_if_hidden: Callable[[str, str], Any]
    post_json: Callable[[str, bytes], Any]
    list_now: Callable[[], Any]
    # 接线里的 plan_snapshot 带默认参数，固定参数个数的 Callable 会让 mypy 推不出 lambda 类型
    plan_snapshot: PlanSnapshotPort
    append_plan: AppendPlanPort
    start_plan: StartPlanPort
    request_relogin: Callable[[], None]
    runtime_facts: Callable[[], AutoJoinRuntimeFacts]


class AutoJoinPorts(_AutoJoinPortsBase, total=False):
    """自动加入端口表：必填键来自真实接线，可选键只有测试注入用的那几个。"""

    now_mono: Callable[[], float]
    wake: Callable[[], None]
    wait: Callable[[float], Any]
