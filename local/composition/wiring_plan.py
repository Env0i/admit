"""计划链路：取消报名、worker 监督与自动加入的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api。测试会按 app.X 换掉
的名字，和 app.py 自己定义的常量、函数，经 ns 在调用时取，补丁因此照常生效；
其余模块与函数直接导入。

@author Env0i
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from application.plan.plan_control import PlanControl
from application.worker.school_actions import SchoolActions
from application.login import login_service as _login_service
from application.plan import auto_join as _auto_join_service
from application.plan import plan_append as _plan_append
from application.plan import plan_service as _plan_service
from application.signup import signup_cancellation as _signup_cancellation
from application.worker import worker_service as _worker_service
from composition import wiring_autostart as _wiring_autostart
from composition.app_support import _component_error
from domain.common.errors import ClosingError as _ClosingError
from infrastructure.desktop import process_tree as _process_tree
from infrastructure.notify import feishu_webhook as _feishu_webhook_post
from infrastructure.stores import auto_join_store as _auto_join_store
from signup_plan import TaskSpec
from signup_plan import classify_signup_mode
from composition.deps import PlanDeps

if TYPE_CHECKING:
    from application.plan.auto_join_types import AutoJoinPorts
    from application.plan.plan_control import PlanControlPorts
    from application.ports import PlanAdmissionPorts
    from application.signup.signup_cancellation import SignupCancellationPorts
    from application.worker.school_actions import SchoolActionPorts
    from application.worker.worker_service import WorkerServicePorts


def build_signup_cancellation(api: PlanDeps, ns: Any) -> _signup_cancellation.SignupCancellation:
    ports: SignupCancellationPorts = {
               "terms_gate": lambda: api._terms_gate(),
               "run": lambda aid: api._cancel_signup_run(aid),
               "after": lambda aid: api._signup_cancellation.after_cancelled(aid),
               "emit": api._emit,
               "demo": lambda: ns.DEMO, "worker_problem": lambda: ns.worker_problem(),
               "diagnose_problem": lambda problem: api._emit(
                   "log", "[X] 组件诊断 %s：组件路径 %s" % (problem, ns.GRAB)),
               "diagnose_error": lambda exc: api._emit(
                   "log", "[X] 组件诊断 %s：%s" % (_component_error(exc), type(exc).__name__)),
               "worker": lambda aid: api._run(
                   ns.worker_command("cancel", "--id", aid, "--json"),
                   timeout=api.CANCEL_WORKER_TIMEOUT_S),
               "closing_error": _ClosingError}
    return _signup_cancellation.SignupCancellation(
        lock=api._lock, coordination=api._coord, activity_list=api._activity_list,
        busy_text=api.CANCEL_BUSY_TEXT, ports=ports)


def build_plan_control(api: PlanDeps, ns: Any) -> PlanControl:
    ports: PlanControlPorts = {
        "auto_join": lambda: getattr(api, "_auto_join", None),
        "terminate_plan_procs": lambda: api._worker_service.terminate_plan_procs()}
    return PlanControl(admission=api._plan_manager, coordination=api._coord, lock=api._lock, ports=ports)


def build_school_actions(api: PlanDeps, ns: Any) -> SchoolActions:
    ports: SchoolActionPorts = {
        "demo": lambda: bool(ns.DEMO),
        "terms_gate": lambda: api._terms_gate(),
        "worker_command": lambda *args: ns.worker_command(*args),
        "spawn": lambda args, label, kind: api._spawn(args, label, kind=kind)}
    return SchoolActions(coordination=api._coord, lock=api._lock, ports=ports)


def build_worker_service(api: PlanDeps, ns: Any) -> _worker_service.WorkerService:
    ports: WorkerServicePorts = {
               "spawn": lambda args, **kwargs: ns.spawn_owned(args, cwd=str(ns.HERE), env=ns._env(), **kwargs),
               "kill_tree": lambda proc: ns._kill_tree(proc),
               "worker_problem": lambda: ns.worker_problem(),
               "problem_text": lambda problem: ns.WORKER_PROBLEM_TEXT[problem],
               "busy": lambda: api._is_busy_locked(),
               "diagnose_problem": lambda problem: api._emit(
                   "log", "[X] 组件诊断 %s：组件路径 %s" % (problem, ns.GRAB)),
               "component_error": lambda exc: _component_error(exc),
               "spawn_failure": _process_tree.SpawnFailure, "closing_error": _ClosingError,
               "relay_tree": lambda tree: ns._RelayTree(tree),
               "pump": lambda *args: api._pump(*args),
               "emit": api._emit,
               "observe_relay": lambda line: api._relay.observe_line(line),
               "done_result": lambda *args: _login_service.done_result(*args),
               "anchor_login": lambda: api._anchor_login_success(),
               "stop_plan": lambda: api._plan_control.stop_current()}
    return _worker_service.WorkerService(
        lock=api._lock, coordination=api._coord, login=api._login_recovery, ports=ports)


def build_auto_join(api: PlanDeps, ns: Any) -> _auto_join_service.AutoJoinService:
    ports: AutoJoinPorts = {
        "load_prefs": lambda: ns.load_prefs(), "update_prefs": lambda p: ns.update_prefs(p),
        "load_record": lambda: _auto_join_store.load(ns.AUTO_JOIN_FILE), "save_record": lambda r: _auto_join_store.save(ns.AUTO_JOIN_FILE, r),
        "demo": lambda: ns.DEMO, "terms_ok": lambda: api._terms_gate() is None, "ocr_ready": lambda: api._relogin_entry._relogin_ocr_ready(),
        "credentials_saved": lambda: ns._credential_store.has_credentials(ns.CREDENTIAL_FILE), "keep_awake": lambda: ns.KEEP_AWAKE,
        "clock_ready": lambda: api._clock_ready(), "clock_now": lambda: api._clock_now(), "feishu_webhook": lambda: ns._feishu_webhook(),
        "validate": lambda *a, **kw: ns.validate_plan(*a, **kw), "activities": lambda: api._activity_list.snapshot(),
        "emit": api._emit, "notify_if_hidden": lambda t, x: api._desktop_window.notify_if_hidden(t, x),
        "post_json": lambda u, b: _feishu_webhook_post.post_json(u, b), "list_now": lambda: api.list_activities(""),
        "plan_snapshot": lambda _p=None: api._plan_manager.plan.snapshot() if api._plan_manager.plan else None,
        "append_plan": lambda items, source="rule": _plan_append.append_to_running_plan(api._plan_manager, items, source=source),
        "start_plan": lambda items, h, rp, rid, source="rule": api.start_plan(items, h, rp, rid, source),
        # 规则场次进计划后补登录：auto_join 从端口表顶层取，别塞进 runtime_facts 的返回字典
        "request_relogin": lambda: api._request_auto_relogin(),
        "runtime_facts": lambda: {"closing": api._coord.closing, "listing": api._coord.listing, "cancelling": api._coord.cancelling,
            "checking": api._coord.checking, "login_pending": bool((api._relay.state() or {}).get("live")),
            "login_result": str((api._login_recovery.last_check or {}).get("result") or ""),
            "relogin_ready": bool(api._relogin_entry._silent_relogin_ready()[0]), "relogin_paused": bool(api._auto_relogin_paused()),
            "plan_snapshot": api._plan_manager.plan.snapshot() if api._plan_manager.plan else None}}
    # 端口表先落成带类型的局部变量再传：接错键、少必填键、lambda 形状不对都会在 mypy 里红。
    svc = _auto_join_service.AutoJoinService(ports=ports)
    if not ns.DEMO and isinstance((raw := (ns.load_prefs() or {}).get("auto_join")), dict) and raw.get("enabled") is True:
        svc.start()
    return svc


def build_plan_manager(api: PlanDeps, ns: Any) -> _plan_service.PlanAdmission:
    ports: PlanAdmissionPorts = {
               "terms_gate": lambda: api._terms_gate(),
               "start_inner": lambda *args: api._start_plan_inner(*args),
               "demo": lambda: ns.DEMO, "clock_ready": lambda: api._clock_ready(),
               "clock_now": lambda: api._clock_now(),
               "worker_problem": lambda: ns.worker_problem(),
               "worker_problem_text": lambda problem: ns.WORKER_PROBLEM_TEXT[problem],
               "classify": lambda *args: classify_signup_mode(*args),
               "validate": lambda *args, **kwargs: ns.validate_plan(*args, **kwargs),
               "task_spec": lambda *args, **kwargs: TaskSpec.from_activity(*args, **kwargs),
               "coordinator": lambda *args, **kwargs: ns.PlanCoordinator(*args, **kwargs),
               "run_task": lambda *args: api._run_plan_task(*args),
               "spawn_failure": _process_tree.SpawnFailure, "closing_error": _ClosingError,
               "confirm_signed": lambda *args: api._confirm_signed(*args),
               "emit": lambda kind, payload: _wiring_autostart.plan_event(
                   api, kind, payload),
               "keep_awake": lambda: ns.KEEP_AWAKE,
               "reserved_rows": lambda exclude=(): api._auto_join.reserved_rows(exclude),
               "notify_done": lambda snapshot: api._desktop_window._notify_plan_done(snapshot)}
    return _plan_service.PlanAdmission(
        lock=api._lock, coordination=api._coord,
        activity_list=api._activity_list, login=api._login_recovery,
        ports=ports)
