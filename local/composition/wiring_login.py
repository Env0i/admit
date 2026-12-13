"""登录链路：重登中继与自动重登调度的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api。测试会按 app.X 换掉
的名字，和 app.py 自己定义的常量、函数，经 ns 在调用时取，补丁因此照常生效；
其余模块与函数直接导入。

@author Env0i
"""


from typing import Any
import json
import threading
import time

from application.login.login_recovery import LoginRecovery, LoginRecoveryPorts
from application.login.relogin_entry import ReloginEntry
from application.login.terms_service import TermsPorts, TermsService
from application.ports import ReloginEntryPorts
from application.login import login_recovery as _login_recovery
from application.login import login_relay_service as _login_relay_service
from application.login import login_service as _login_service
from application.login import relogin_entry as _relogin_entry
from application.login.auto_relogin import AutoReloginMonitor
from composition.app_support import _component_error
from composition.app_support import _last_check_fields
from domain.common.errors import ClosingError as _ClosingError
from infrastructure.clock.time_contract import school_epoch
from infrastructure.components import advanced_features as _advanced_features
from infrastructure.notify import feishu_webhook as _feishu_webhook_post
from composition.deps import LoginDeps


def build_terms_service(api: LoginDeps, ns: Any) -> TermsService:
    # 条款授权：版本、演示模式、偏好读写与时间都经 ns 现取，测试按 app.X 打的补丁照常生效
    ports: TermsPorts = {
        "demo": lambda: ns.DEMO,
        "version": lambda: ns.TERMS_VERSION,
        "load_prefs": lambda: ns.load_prefs(),
        "update_prefs": lambda values: ns.update_prefs(values),
        "now_text": lambda: ns.time.strftime("%Y-%m-%d %H:%M:%S", ns.time.localtime()),
        "plan_active": lambda: api.plan_active_for_close(),
    }
    return TermsService(ports=ports)


def build_relay_service(api: LoginDeps, ns: Any) -> _login_relay_service.LoginRelayService:
    # 手机重登中继：凭据只在进程内存，singleflight，成功才建时钟锚点
    built = _login_relay_service.LoginRelayService(
        spawn=api._spawn_relay_worker, now=time.monotonic,
        emit=api._emit, log=api._log_event,
        on_success=api._anchor_login_success,
        on_finish=api._relay_finished,
        classify_captcha=lambda image: classify_captcha(ns, image),
        manual_after=ns._MANUAL_RELOGIN_AFTER)
    return built


LOGIN_EXPIRED_TITLE = "登录已失效"
LOGIN_EXPIRED_TEXT = "自动登录也没成功，规则选中的活动到点会报不上。"


def classify_captcha(ns: Any, image: str) -> str:
    """自动重登的验证码识别：识别组件没装好就给空串，中继据此改走手输。"""
    prefs = ns.load_prefs()
    if not _advanced_features.feature_ready(prefs, _advanced_features.RELOGIN_OCR,
                                            root=ns.DATA_DIR):
        return ""
    return _advanced_features.classify_captcha(image, root=ns.DATA_DIR)


def build_auto_relogin(api: LoginDeps, ns: Any) -> AutoReloginMonitor:
    # 调度器的端口写成 lambda：它读的是 Api 上那几个旧名字，替身改哪个名字都立刻生效
    monitor = AutoReloginMonitor(
        now=time.monotonic, check=api.check,
        start=lambda: api._begin_auto_relogin(),
        eligible=lambda: api._auto_relogin_eligible(),
        state=lambda: api._relay.state(),
        paused=lambda: api._auto_relogin_paused(),
        log=api._log_event,
        ready=lambda: api._relogin_entry._silent_relogin_ready(),
        on_change=lambda view: api._emit("login_auto", view),
        on_failed=lambda: notify_login_expired(api, ns))
    if not ns.DEMO:
        monitor.start()
    return monitor


def notify_login_expired(api: LoginDeps, ns: Any) -> None:
    """登录失效、自动登录这一轮也没成功：仅后台弹托盘，飞书不论前后台统一走橙色卡片推一次。"""
    window = api._desktop_window
    if window.is_away():
        window.notify_if_hidden(LOGIN_EXPIRED_TITLE, LOGIN_EXPIRED_TEXT)
    webhook = ns._feishu_webhook()
    if not webhook:
        return
    emit = getattr(api, "_emit", lambda *_a: None)
    post_json = ns._feishu_webhook_post.post_json
    recovery = api._login_recovery
    if recovery.claim_expired_push():
        recovery.push_expired(webhook=webhook, emit=emit, post_json=post_json)


def build_login_recovery(api: LoginDeps, ns: Any) -> LoginRecovery:
    ports: LoginRecoveryPorts = {
               "terms_gate": lambda request_id: api._terms_gate(request_id),
               "do_check": lambda: api._do_check(),
               "do_check_inner": lambda: api._do_check_inner(),
               "emit": api._emit,
               "observe_check": lambda result: api._auto_relogin.observe_check(result),
               "note_conclusion": lambda result: api._login_recovery.note_conclusion(result),
               "silent_state": lambda: api._silent_relogin_state(),
               "request_recover": lambda: api._auto_relogin.request_recover(),
               "demo": lambda: ns.DEMO,
               "run_check": lambda: api._run(ns.worker_command("check"), timeout=90),
               "closing_error": _ClosingError,
               "component_error": lambda exc: _component_error(exc),
               "worker_problem": lambda code: ns.WORKER_PROBLEM_TEXT.get(
                   code, "程序组件启动失败，请重新下载完整版本"),
               "login_state": lambda: ns.login_state(api._clock_service.clock),
               "build_event": lambda *args: _login_service.build_check_event(*args),
               "last_check_fields": lambda state: _last_check_fields(state),
               "auto_view": lambda expired: api._auto_relogin.view(expired=expired),
               "log_event": api._log_event,
               # 配了飞书机器人才推；推不推由 LoginRecovery 判定，这里只给地址与事件出口
               "push_expired": lambda: api._login_recovery.push_expired(
                   webhook=ns._feishu_webhook(), emit=api._emit),
               "post_json": lambda url, body: _feishu_webhook_post.post_json(url, body),
               "relay_state": lambda: api._relay.state(),
               "mark_bad": lambda: ns._credential_store.mark_bad(ns.CREDENTIAL_FILE),
               "clear_staged": lambda: api._relay.clear_staged(),
               "auto_snapshot": lambda: api._auto_relogin.snapshot()}
    return _login_recovery.LoginRecovery(coordination=api._coord, lock=api._lock, ports=ports)


def build_relogin_entry(api: LoginDeps, ns: Any) -> ReloginEntry:
    ports: ReloginEntryPorts = {
               "terms_gate": lambda: api._terms_gate(),
               "emit": api._emit,
               "log_event": api._log_event,
               "relay": lambda: api._relay,
               "monitor": lambda: api._auto_relogin,
               "plan": lambda: api._plan_manager.plan,
               "demo": lambda: ns.DEMO,
               "load_prefs": lambda: ns.load_prefs(),
               "ocr_ready": lambda prefs: _advanced_features.feature_ready(
                   prefs, _advanced_features.RELOGIN_OCR, root=ns.DATA_DIR),
               "has_credentials": lambda: ns._credential_store.has_credentials(
                   ns.CREDENTIAL_FILE),
               "load_credentials": lambda: ns._credential_store.load(ns.CREDENTIAL_FILE),
               "save_credentials": lambda user, secret: ns._credential_store.save(
                   ns.CREDENTIAL_FILE, user, secret),
               "clear_credentials": lambda: ns._credential_store.clear(ns.CREDENTIAL_FILE),
               "credentials_bad": lambda: ns._credential_store.is_bad(ns.CREDENTIAL_FILE),
               "store_available": lambda: ns._credential_store_available(),
               "worker_command": lambda *args: ns.worker_command(*args),
               "clock_now": lambda: api._clock_now(),
               "epoch_of": lambda task: school_epoch(str(task.get("sign_start") or "")),
               "clock_bounds": lambda: api._clock_service.clock.bounds(),
               "session_token": lambda: str(json.loads(
                   ns.SESSION_FILE.read_text(encoding="utf-8")).get("token") or "").strip(),
               "save_anchor": lambda token, epoch, uncertainty: (
                   ns.save_session_timing_anchor(token, epoch, uncertainty)),
               "note_origin": lambda origin: setattr(api._login_recovery, "last_login_origin", origin),
               "refresh_check": lambda: threading.Thread(
                   target=api.check, daemon=True).start(),
               "wait_s": lambda: ns.RELOGIN_WAIT_S,
               "manual_after": lambda: ns._MANUAL_RELOGIN_AFTER}
    return _relogin_entry.ReloginEntry(
        coordination=api._coord, lock=api._lock,
        login_recovery=api._login_recovery, credential_lock=api._credential_lock, ports=ports)
