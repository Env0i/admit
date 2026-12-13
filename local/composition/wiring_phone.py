"""手机访问链路：手机访问服务与 Cloudflare 隧道的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api。测试会按 app.X 换掉
的名字，和 app.py 自己定义的常量、函数，经 ns 在调用时取，补丁因此照常生效；
其余模块与函数直接导入。

@author Env0i
"""
from __future__ import annotations

from typing import Any
import sys

from application.phone.phone_service import PhoneAccessController, PhoneControllerPorts
from application.phone import phone_service as _phone_service
from composition.app_helpers import _phone_access_prefs
from composition.app_helpers import _phone_qr_data
from composition.app_support import _last_check_fields
from composition.app_support import _retry_options_payload
from domain.login import login_rules as _login_rules
from infrastructure.clock.time_contract import school_epoch
from infrastructure.components import advanced_features as _advanced_features
from infrastructure.components import component_packages as _component_packages
from infrastructure.phone import phone_http as _phone_http
from infrastructure.phone import tunnel_manager as _tunnel_manager
from infrastructure.stores import phone_session_store as _phone_session_store
from composition.deps import PhoneDeps


def build_phone_service(api: PhoneDeps, ns: Any) -> _phone_service.PhoneAccessService:
    # 手机受限访问（默认关闭）：配对/会话只活在内存里，事件走有界缓冲。
    # 这里不建 socket——只有显式 start_phone_access 才监听。
    built = _phone_service.PhoneAccessService(
        actions=api._phone_actions(), now=api._clock_now, state_of=api._phone_raw_state,
        device_store=_phone_session_store.PhoneSessionStore(ns.DEVICE_FILE),
        log=ns.phone_log,
        server_factory=lambda host, port, svc, public_host="", public_scheme="http": _phone_http.PhoneHttpServer(
            host, port, svc, public_host=public_host, public_scheme=public_scheme,
            log=ns.phone_log))
    return built


def build_cloudflare_tunnel(api: PhoneDeps, ns: Any) -> _tunnel_manager.CloudflareTunnel:
    built = _tunnel_manager.CloudflareTunnel(
        _tunnel_manager.resolve_cloudflared(resource_root=ns.RESOURCE_ROOT, here=ns.HERE, root=ns.DATA_DIR),
        popen=_tunnel_manager.spawn_cloudflared,
        # 每次真正拉起隧道前再核一遍组件：缓存路径可能已被替换或删除
        verify=lambda path: _tunnel_manager.verify_managed_cloudflared(path, root=ns.DATA_DIR),
        usage=lambda path: _component_packages.cloudflared_usage(path, root=ns.DATA_DIR))
    return built


def build_phone_controller(api: PhoneDeps, ns: Any) -> PhoneAccessController:
    ports: PhoneControllerPorts = {
            "tunnel": lambda: api._cloudflare,
            "status_snapshot": lambda: api._phone_controller.status_snapshot(),
            "reconcile": lambda: api._phone_controller.reconcile(),
            "stop_locked": lambda: api._stop_phone_access(),
            "start_locked": lambda channel: api._phone_controller.start_locked(channel),
            "start": lambda channel: api.start_phone_access(channel),
            "restore": lambda: api.restore_phone_access(),
            "remember": lambda channel: api._phone_controller.remember(channel),
            "forget": lambda: api._phone_controller.forget_autostart(),
            "log": lambda message: ns.phone_log(message),
            "emit": api._emit,
            "load_prefs": lambda: ns.load_prefs(),
            "save_phone_prefs": lambda block: ns.update_prefs({ns._PHONE_PREF_NAMESPACE: block}),
            "phone_prefs": lambda prefs: _phone_access_prefs(prefs),
            "feature_state": lambda prefs: _advanced_features.feature_state(
                prefs, root=ns.DATA_DIR, frozen=bool(getattr(sys, "frozen", False))).get(
                    _advanced_features.PHONE_CONTROL, {}),
            "feature_ready": lambda prefs: _advanced_features.feature_ready(
                prefs, _advanced_features.PHONE_CONTROL, root=ns.DATA_DIR),
            "advanced": lambda: api.advanced_features_state(),
            "qr": lambda address: _phone_qr_data(address),
            "tailscale": lambda: _tunnel_manager.tailscale_endpoint(),
            "resolve_tunnel": lambda: _tunnel_manager.resolve_cloudflared(
                resource_root=ns.RESOURCE_ROOT, here=ns.HERE, root=ns.DATA_DIR),
            "cancel_relogin": lambda: api._relay.cancel(origin="phone"),
            "stop_tunnel": lambda: api._stop_cloudflare_checked(),
            "component_auto_update": lambda window: api.schedule_component_auto_update(window),
            "activities": lambda: api._activity_list.snapshot_locked(),
            "plan": lambda: api._plan_manager.plan,
            "last_plan": lambda: api._plan_manager.last_plan,
            "busy": lambda: api._is_busy_locked(),
            "list_error": lambda: api._activity_list.pc_list_error,
            "plan_source": lambda plan_id: api._plan_manager.source_of(plan_id),
            "login_state": lambda: ns.login_state(api._clock_service.clock),
            "last_check": lambda: api._login_recovery.last_check,
            "last_check_fields": lambda value: _last_check_fields(value),
            "relogin_state": lambda: api._silent_relogin_state(),
            "clock_payload": lambda: api._clock_service.payload(),
            "retry_options": lambda: _retry_options_payload(),
            "terms": lambda prefs: ns.terms_state(prefs),
            "terms_gate": lambda: api._terms_gate(),
            "relogin_setup": lambda: api._phone_controller.relogin_setup(),
            "relay_view": lambda: api._phone_relay_view(),
            "credentials_saved": lambda: ns._credential_store.has_credentials(ns.CREDENTIAL_FILE),
            "stored_username": lambda: ns._credential_store.stored_username(ns.CREDENTIAL_FILE),
            "mask_account": lambda account: _login_rules.mask_account(account),
            "ocr_ready": lambda: api._relogin_entry._relogin_ocr_ready(),
            "credentials_bad": lambda: ns._credential_store.is_bad(ns.CREDENTIAL_FILE),
            "school_epoch": school_epoch,
            "auto_join": lambda: api._auto_join.state(),
    }
    return _phone_service.PhoneAccessController(
        lock=api._phone_access_lock, coordination=api._coord,
        coordination_lock=api._lock, service=lambda: api._phone, ports=ports)
