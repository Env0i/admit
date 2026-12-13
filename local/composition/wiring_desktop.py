"""桌面链路：生命周期、时钟服务与更新服务的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api，app.py 的模块级名字
（常量、函数、类、导入进来的模块别名）一律经 ns 取，测试按 app.X 打的补丁
因此照常在调用时生效，不因为搬家而失效。

@author Env0i
"""


from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from application.desktop.clock_service import ClockService, ClockServicePorts
from application.desktop.desktop_bootstrap import DesktopBootstrap, DesktopBootstrapPorts
from application.desktop.desktop_lifecycle import DesktopLifecycle, DesktopLifecyclePorts
from application.desktop.desktop_window import DesktopWindow, DesktopWindowPorts
from application.desktop.diagnostic_service import DiagnosticPorts, DiagnosticService
from application.desktop.event_log import EventLog, EventLogPorts
from application.desktop.event_publisher import EventPublisher, EventPublisherPorts
from application.desktop.update_actions import UpdateActionPorts, UpdateActions
from composition.wiring_autostart import program_mode
from infrastructure.school import site_target
from infrastructure.stores import runtime_paths
from infrastructure.worker import worker_log as _worker_log


def build_event_publisher(api: Any) -> EventPublisher:
    # 事件出口在 Api 构造的第一步就装：它读写的状态归后面才建的服务，端口一律调用时再取。
    ports: EventPublisherPorts = {
        "check_request_id": lambda: api._login_recovery.check_request_id,
        "list_request_id": lambda: api._activity_list.request_id,
        "remember_check": lambda value: setattr(api._login_recovery, "check_last", value),
        "remember_list": lambda value: setattr(api._activity_list, "last", value),
        "phone_relay_view": lambda: api._phone_relay_view(),
        "record_phone_event": lambda kind, payload: api._phone.record_event(kind, payload),
        "window": lambda: api._desktop_window.window}
    return EventPublisher(ports)


def build_event_log(api: Any, ns: Any) -> EventLog:
    # 日志出口紧跟事件出口装；模块级名字经 ns 在调用时取，测试按 app.X 打的补丁照常生效。
    ports: EventLogPorts = {
        "demo": lambda: ns.DEMO,
        "school_time": lambda: ns.school_time_text(now_fn=api._clock_now),
        "local_time": lambda: ns.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "append_line": lambda line: _worker_log.append_event_line(
            line, ensure_dir_fn=ns.ensure_data_dir, log_lock_file=ns.LOG_LOCK_FILE,
            log_file=ns.LOG_FILE, acquire_fn=ns._acquire_prefs_file_lock,
            release_fn=ns._release_prefs_file_lock, note_fn=_worker_log.stderr_note)}
    return EventLog(ports)


def build_desktop_lifecycle(api: Any, ns: Any) -> DesktopLifecycle:
    ports: DesktopLifecyclePorts = {
               "stop_tray": lambda: api._stop_tray(),
               "components": lambda: (getattr(api, "_component_service", None),
                                       getattr(api, "_ocr_component_service", None)),
               "stop_auto_relogin": lambda: (api._auto_relogin.stop(), api._auto_join.close()),
               "shutdown_relay": lambda: api._relay.shutdown(),
               "stop_tunnel": lambda: api._stop_cloudflare_checked(),
               "shutdown_phone": lambda: api._phone.shutdown(preserve_devices=True),
               "clear_phone_channel": lambda: setattr(api._phone_controller, "channel", ""),
               "kill_tree": lambda proc: ns._kill_tree(proc),
               "clear_unfinished": lambda: ns._startup_background.clear_unfinished(api._autostart)}
    return ns._desktop_lifecycle.DesktopLifecycle(
        lock=api._lock, coordination=api._coord, plan_manager=api._plan_manager, ports=ports)


def build_clock_service(api: Any, ns: Any, clock: Any) -> ClockService:
    ports: ClockServicePorts = {
               "demo": lambda: ns.DEMO, "ready": lambda: api._clock_ready(),
               "now": lambda: api._clock_now(), "snapshot": lambda: api.clock_snapshot(),
               "payload": lambda: api._clock_payload(),
               "list_wait": lambda: ns.LIST_CLOCK_WAIT_S, "list_poll": lambda: ns.LIST_CLOCK_POLL_S,
               "emit": api._emit}
    return ns._clock_service.ClockService(
        clock=clock if clock is not None else ns._UnavailableClock(),
        lock=api._lock, coordination=api._coord, plan_manager=api._plan_manager, ports=ports)


def build_update_service(api, ns):
    # 更新检查独立于登录/报名，只由帮助按钮触发；页面重载复用内存中的在途请求。
    # 状态与单飞槽位在 application.desktop.update_service.UpdateService：_updating 表示
    # 「任一更新动作在途」（检查或下载），_update_installer 是检查阶段选好的安装器
    # 资产（URL/大小/哈希），下载只信它、不收界面传来的地址；_update_installer_path
    # 是校验通过后的本地产物。这里只留转发与端口注入；请求号格式只在服务里检查，Api 不再重复。
    built = ns._update_service.UpdateService(
        emit=api._emit,
        is_closing=api._update_is_closing)
    return built


def _school_host() -> str:
    if not site_target.CONFIGURED:
        return ""
    parsed = urlparse(str(site_target.BASE_URL or ""))
    return (parsed.hostname or "").strip()


def _diag_stamp(api, ns) -> str:
    try:
        text = ns.school_time_text(now_fn=api._clock_now)
        digits = "".join(ch for ch in text if ch.isdigit())
        if len(digits) >= 14:
            return "%s-%s" % (digits[:8], digits[8:14])
    except Exception:
        pass
    return ""


def build_diagnostic_service(api: Any, ns: Any) -> DiagnosticService:
    """组装一键脱敏诊断包服务：绝不读取登录凭据与会话正文，只检查是否存在与大小。"""
    ports: DiagnosticPorts = {
        "data_dir": lambda: ns.ensure_data_dir(),
        "log_file": lambda: Path(ns.LOG_FILE),
        "ui_state_file": lambda: Path(ns.UI_STATE_FILE),
        "login_files": lambda: (
            ("session.json", Path(ns.SESSION_FILE)),
            ("storage_state.json", Path(runtime_paths.STATE_FILE)),
            ("relogin-credentials.dpapi.json", Path(ns.CREDENTIAL_FILE)),
        ),
        "app_version": lambda: str(getattr(ns, "APP_VERSION", "") or ""),
        "mode": lambda: program_mode(ns),
        "site_configured": lambda: bool(site_target.CONFIGURED),
        "school_host": _school_host,
        "clock_payload": lambda: api._clock_payload(),
        "contract_warnings": lambda: list(getattr(api._activity_list, "contract_warnings", []) or []),
        "now_stamp": lambda: _diag_stamp(api, ns),
        "open_dir": lambda path: os.startfile(str(path)),
    }
    return DiagnosticService(ports=ports)


def build_desktop_window(api: Any, ns: Any) -> DesktopWindow:
    ports: DesktopWindowPorts = {
               "plan": lambda: api._plan_manager.plan,
               "emit": api._emit,
               "log": lambda message: ns.phone_log(message),
               "load_prefs": lambda: ns.load_prefs(),
               "update_prefs": lambda patch: ns.update_prefs(patch),
               "resolve_close_action": lambda prefs, running: ns.resolve_close_action(
                   prefs, running),
               "phone_running": lambda: api._phone.is_running(),
               "phone_live": lambda: api._phone.has_live_session(),
               "clock_now": lambda: api._clock_now(),
               "clock_ready": lambda: api._clock_ready(),
               "epoch_of": lambda text: ns.school_epoch(text),
               "time_text_of": lambda epoch: ns.school_time_text(epoch),
               "plan_done_notice": lambda tasks: ns._plan_service.plan_done_notice(tasks),
               "tray_factory": lambda **kwargs: ns.make_tray_icon(**kwargs),
               "webview_memory": lambda low: ns._webview_memory.set_memory_level(
                   api._desktop_window.window, low),
               "ensure_data_dir": lambda: ns.ensure_data_dir(),
               "open_path": lambda path: ns.os.startfile(path),   # noqa: S606 - Windows 桌面工具
               "feishu_save": lambda url: ns._feishu_settings.save(
                   ns.CONFIG_FILE, url, read=ns._read_config_text, write=ns._prefs_store.atomic_write),
               "feishu_test": lambda url: ns._feishu_settings.test_message(
                   url, post=ns._feishu_webhook_post.post_json)}
    return ns._desktop_window.DesktopWindow(
        lock=api._lock, coordination=api._coord, ports=ports)


def build_desktop_bootstrap(api: Any, ns: Any) -> DesktopBootstrap:
    ports: DesktopBootstrapPorts = {
               "demo": lambda: ns.DEMO, "version": lambda: ns.APP_VERSION,
               "load_prefs": lambda: ns.load_prefs(), "terms_state": lambda prefs: ns.terms_state(prefs),
               "clock_payload": lambda: api._clock_payload(), "help": lambda: api.help(),
               "advanced_features": lambda: api.advanced_features_state(),
               "migration": lambda: ns.migration_record(), "feishu_webhook": lambda: ns._feishu_webhook(),
               "retry_options": lambda: ns._retry_options_payload(),
               "plan_snapshot": lambda: api._plan_control.bootstrap_snapshot(),
               "update_snapshot": lambda: api._updates.snapshot(),
               "login_state": lambda: ns.login_state(api._clock_service.clock),
               "last_check_fields": lambda last_check: ns._last_check_fields(last_check),
               "relogin_view": lambda expired: api._auto_relogin.view(expired=expired),
               "lifecycle_snapshot": lambda: ns.get_lifecycle().snapshot(),
               "trace": lambda message: _trace(ns, message)}
    return DesktopBootstrap(lock=api._lock, admission=api._plan_manager, login=api._login_recovery, ports=ports)


def build_update_actions(api: Any, ns: Any) -> UpdateActions:
    # 端口在调用时现取 ns：测试按 app.threading、app.updater、app.check_latest_release 等打的补丁照旧生效
    ports: UpdateActionPorts = {
               "thread_factory": lambda *args, **kwargs: ns.threading.Thread(*args, **kwargs),
               "cleanup_staging": lambda *args, **kwargs: ns.updater.cleanup_staging(*args, **kwargs),
               "update_version_paths": lambda: ns.update_version_paths(),
               "current_version": lambda: ns.APP_VERSION,
               "latest_url": lambda: ns.RELEASES_LATEST_URL,
               "fetch": lambda *args, **kwargs: ns.check_latest_release(*args, **kwargs),
               "switch_available": lambda: ns.version_switch_available(),
               "stage_update": lambda *args, **kwargs: ns.updater.stage_update(*args, **kwargs),
               "download_payload": lambda *args, **kwargs: ns.updater.download_payload(*args, **kwargs),
               "download_installer": lambda *args, **kwargs: ns.updater.download_installer(*args, **kwargs),
               "cleanup_download": lambda *args, **kwargs: ns.updater.cleanup_download(*args, **kwargs),
               "launch_ports": lambda: ns._update_service.LaunchPorts(
                   version_switch_available=ns.version_switch_available,
                   update_version_paths=ns.update_version_paths,
                   launcher_command=ns.update_launcher_command,
                   spawn=ns.subprocess.Popen,
                   cwd=str(ns.HERE),
                   env_factory=ns._env,
                   creationflags=ns.CREATE_NO_WINDOW,
                   parent_pid=ns.os.getpid(),
                   defer_close=ns.defer_close_action,
                   request_close=lambda: api.request_window_close("exit"),
                   launch_installer=ns.updater.launch_installer)}
    return UpdateActions(updates=api._updates, ports=ports)


def _trace(ns: Any, message: str) -> None:
    """调试用：只有设了 CAMPUS_TRACE 才落盘，平时零副作用。"""
    path = ns.os.environ.get("CAMPUS_TRACE")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(str(message) + "\n")
    except Exception:
        pass
