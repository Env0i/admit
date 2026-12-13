"""高级组件链路：登录端口与两个组件服务的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api，app.py 的模块级名字
（常量、函数、类、导入进来的模块别名）一律经 ns 取，测试按 app.X 打的补丁
因此照常在调用时生效，不因为搬家而失效。

@author Env0i
"""
from __future__ import annotations

from typing import Any

from infrastructure.update import component_release as _component_release
from application.components.component_actions import (
    ComponentActions, ComponentLoginPorts, ComponentPackagePorts, ComponentPhonePorts,
)


def component_login_ports(api: Any, ns: Any) -> ComponentLoginPorts:
    return {"has_credentials": lambda: ns._credential_store.has_credentials(ns.CREDENTIAL_FILE),
            "username": lambda: ns._credential_store.stored_username(ns.CREDENTIAL_FILE),
            "available": lambda: ns._credential_store_available(),
            "ocr_ready": lambda prefs: ns._advanced_features.feature_ready(
                prefs, ns._advanced_features.RELOGIN_OCR, root=ns.DATA_DIR),
            "automatic": lambda: api._auto_relogin.snapshot(),
            "staged": lambda: api._relay.has_staged(),
            "staged_hint": lambda: api._relay.staged_hint(),
            "last_origin": lambda: api._login_recovery.last_login_origin,
            "is_bad": lambda: ns._credential_store.is_bad(ns.CREDENTIAL_FILE),
            "cancel_auto": lambda: api._relay.cancel(origin="auto"),
            "clear_staged": lambda: api._relay.clear_staged()}


def _component_service_kwargs(api: Any, ns: Any, feature, resolver, install, commit) -> dict:
    return {
        "feature": feature, "root": ns.DATA_DIR, "download": ns.updater.download_installer,
        "asset_resolver": resolver, "install": install,
        "on_installed": lambda version: api._component_actions.installed(feature, version),
        "inspect_artifact": ns._component_packages.inspect_artifact, "commit_artifact_group": commit,
        "version": ns._component_packages.version, "inspect": ns._component_packages.inspect_archive,
        "status": ns._advanced_features.package_status, "remover": ns._component_packages.remove,
        "find_cached_artifact": ns._component_packages.find_cached_artifact,
        "cache_artifact": ns._component_packages.cache_artifact, "artifacts": ns._component_packages.ARTIFACTS,
        "cloudflared_version": ns._component_packages.CLOUDFLARED_VERSION,
        "on_finished": lambda: api._component_finished(feature), "log": ns.phone_log,
    }


def _resolve_component_asset(ns: Any, version: str, feature: str) -> dict:
    """解析 Release 里的组件资产（网络只在用户点下载时用），实现在 infrastructure.update.component_release。"""
    return _component_release.resolve_component_asset(
        version, feature, update_check=ns._update_check, title_of=ns._component_title)


def build_phone_component_service(api, ns):
    # 组件包下载：手机控制、验证码识别各一条事务。只有用户点「下载并安装」才动网络；
    # 失败不影响已有组件
    built = ns._advanced_component.AdvancedComponentService(
        **_component_service_kwargs(api, ns, ns._advanced_features.PHONE_CONTROL,
            lambda v: _resolve_component_asset(ns, v, ns._advanced_features.PHONE_CONTROL),
            api._install_downloaded_component, api._commit_downloaded_component_group))
    return built


def build_ocr_component_service(api, ns):
    built = ns._advanced_component.AdvancedComponentService(
        **_component_service_kwargs(api, ns, ns._advanced_features.RELOGIN_OCR,
            lambda v: _resolve_component_asset(ns, v, ns._advanced_features.RELOGIN_OCR),
            api._install_downloaded_ocr, api._commit_downloaded_ocr_group))
    return built


def build_component_actions(api: Any, ns: Any) -> ComponentActions:
    phone: ComponentPhonePorts = {
               "status": lambda: api._cloudflare_status_snapshot(),
               "tailscale": lambda: ns._tunnel_manager.tailscale_endpoint(),
               "executable": lambda: api._cloudflare.executable,
               "refresh_executable": lambda: setattr(api._cloudflare, "executable",
                   ns._tunnel_manager.resolve_cloudflared(resource_root=ns.RESOURCE_ROOT, here=ns.HERE, root=ns.DATA_DIR)),
               "stop_tunnel": lambda: api._stop_cloudflare_checked(),
               "shutdown": lambda: api._phone.shutdown(preserve_devices=True),
               "clear_channel": lambda: setattr(api._phone_controller, "channel", ""),
               "running": lambda: api._phone.is_running(),
               "stop_locked": lambda: api._stop_phone_for_component_locked(),
               "preferences": lambda prefs: ns._phone_access_prefs(prefs)}
    component: ComponentPackagePorts = {
                   "install": lambda *args, **kwargs: ns._component_packages.install(*args, **kwargs),
                   "phone_service": lambda: api._component_service,
                   "ocr_service": lambda: api._ocr_component_service,
                   "commit": lambda *args, **kwargs: ns._component_packages.commit_artifact_group(*args, **kwargs),
                   "inspect": lambda key, path: api.inspect_advanced_component(key, path),
                   "install_selected": lambda key, path: api._install_selected_feature(key, path),
                   "install_cloudflared": lambda path: ns._component_packages.install_cloudflared(path, root=ns.DATA_DIR),
                   "install_feature": lambda key, frozen, archive: ns._advanced_features.install_feature(
                       key, frozen=frozen, root=ns.DATA_DIR, archive=archive),
                   "frozen_feature_state": lambda prefs: ns._advanced_features.feature_state(
                       prefs, root=ns.DATA_DIR, frozen=True),
                   "remove": lambda key: ns._component_packages.remove(key, root=ns.DATA_DIR)}
    return ns._component_actions.ComponentActions(
        allowed=lambda key: ns._advanced_features.allowed_feature(key),
        phone_key=ns._advanced_features.PHONE_CONTROL,
        inspect_executable=lambda path: ns._component_packages.inspect_cloudflared(path),
        inspect_archive=lambda path, key: ns._component_packages.inspect_archive(path, key),
        selected_dir=lambda key: ns._component_packages.selected_install_dir(key, root=ns.DATA_DIR),
        package_error=ns._component_packages.PackageError,
        open_directory=lambda path: ns.os.startfile(path),
        credential_lock=api._credential_lock, coordination=api._coord,
        coordination_lock=api._lock,
        load_prefs=lambda: ns.load_prefs(),
        feature_state=lambda prefs: ns._advanced_features.feature_state(
            prefs, root=ns.DATA_DIR, frozen=bool(getattr(ns.sys, "frozen", False))),
        save_prefs=lambda values: ns.update_prefs(values),
        ocr_key=ns._advanced_features.RELOGIN_OCR,
        reset_login=lambda: api._auto_relogin.reset(),
        window=lambda: api._desktop_window.window,
        select_file=lambda types: api._desktop_window.window.create_file_dialog(
            ns.webview.FileDialog.OPEN, allow_multiple=False, file_types=types),
        phone_lock=api._phone_access_lock,
        service_for=lambda key: api._component_service_for(key),
        frozen=lambda: bool(getattr(ns.sys, "frozen", False)),
        busy=lambda: api._is_busy_locked(), finished=lambda: api._component_finished(),
        emit=api._emit, title=ns._component_title,
        phone=phone,
        login=component_login_ports(api, ns),
        component=component,
        failure_reasons=ns._DOWNLOAD_FAIL_REASONS, log=lambda text: ns.phone_log(text),
        demo=lambda: ns.DEMO, auto_update=lambda **kwargs: ns.auto_update_outdated_components(**kwargs),
        download=lambda key: api.download_advanced_feature(key),
        wait_idle=lambda key: api._wait_component_settled(key))
