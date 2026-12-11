"""组合根的模块级辅助（第 1 批）：工作进程、版本、偏好与生命周期的薄壳。

这些函数原先在 app.py 里直接读模块级常量、锁与导入别名。搬出来以后，函数体里
凡是要读 app 名字空间的东西一律在调用时经 _app_mod() 取：测试按
mock.patch.object(app, "PREFS") / patch.object(app, "load_prefs") 打的补丁因此
照常生效，不会被导入期的旧值截断。组合根导入本模块后立即调用
_bind_app_module 显式绑定自身模块，避免 `import app` 与 `import local.app`
两个模块名各绑一份、打补丁打偏（本仓库测试统一按 `import app` 口径导入）。

依赖方向：三层不得 import 本模块；本模块只在调用期取组合根，不 import app。

@author Env0i
"""

from __future__ import annotations

import os
import re
import sys
import threading
from datetime import datetime
from pathlib import Path

from infrastructure.stores import lifecycle_store as _lifecycle_store

_APP_MODULE = None


def _bind_app_module(module) -> None:
    """由组合根在导入时绑定自身模块；后续同名模块再导入时以最后一次绑定为准。"""
    global _APP_MODULE
    _APP_MODULE = module


def _app_mod():
    """取组合根模块：常量、锁与可打补丁的名字都在调用时从这里读。"""
    module = _APP_MODULE
    if module is not None:
        return module
    for name in ("app", "local.app"):
        module = sys.modules.get(name)
        if module is not None:
            return module
    raise RuntimeError("app_helpers 尚未绑定组合根模块")


def _credential_store_available() -> bool:
    """本机加密存储（DPAPI）是否可用：首次探测后缓存，结果只用于界面与门禁。

    探测失败一律当「不可用」，绝不退化成明文保存。
    """
    app = _app_mod()
    if app._CREDENTIAL_STORE_OK is None:
        probe = getattr(app._credential_store, "_protect", None)
        try:
            app._CREDENTIAL_STORE_OK = bool(probe and probe(b"probe"))
        except Exception:
            app._CREDENTIAL_STORE_OK = False
    return app._CREDENTIAL_STORE_OK


def phone_log(message: str) -> None:
    """手机访问专用日志：一行一条，落 DATA_DIR/phone.log，超过 512KB 轮转一次。

    只记事实（方法/路径/状态码/主机名/带了哪些 cookie 名），
    绝不记配对码、cookie 值、账号密码与验证码——这文件会被随手贴出去。
    """
    app = _app_mod()
    if app.DEMO:
        # 演示/测试模式不落真实日志：否则替身数据会混进用户排障用的文件
        return
    try:
        with app._PHONE_LOG_LOCK:
            try:
                if app.PHONE_LOG.stat().st_size > app._PHONE_LOG_MAX_BYTES:
                    app.PHONE_LOG.replace(app.PHONE_LOG.with_name("phone.log.1"))
            except OSError:
                pass
            with app.PHONE_LOG.open("a", encoding="utf-8", newline=chr(10)) as fp:
                fp.write("%s %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                    message))
                fp.write(chr(10))
    except Exception:  # noqa: BLE001 - 日志写不进去也不能影响业务
        pass


def read_version() -> str:
    """读唯一的版本源 VERSION：源码从项目根、绿色版从脚本旁、冻结程序从打包资源根。

    版本格式只认 major.minor.patch；文件缺失或格式非法直接启动失败并给开发者
    可读错误——把版本读取失败静默成旧版本，会发布出 GUI、文件名、tag 对不上号的包。
    不能依赖启动 cwd：三种形态各有一个固定候选路径，按序取第一个存在的。
    """
    app = _app_mod()
    candidates = [
        app.RESOURCE_ROOT / "VERSION",   # 冻结程序：build_exe --add-data 打进资源根
        app.HERE / "VERSION",            # 绿色版：make_portable 复制到 app.py 旁
        app.HERE.parent / "VERSION",     # 源码：仓库根
    ]
    for path in candidates:
        if path.is_file():
            text = path.read_text(encoding="utf-8").strip()
            if re.fullmatch(r"\d+\.\d+\.\d+", text):
                return text
            raise SystemExit("[X] VERSION 内容不是 major.minor.patch：%r（%s）"
                             % (text, path))
    raise SystemExit("[X] 找不到 VERSION 文件（尝试过 %s）；版本号只有一个来源，不回退写死值"
                     % "、".join(str(p) for p in candidates))


def update_version_paths(*, here=None, version=None):
    """返回版本目录更新端口；程序版本与数据目录保持两个根。"""
    app = _app_mod()
    base = Path(app.HERE if here is None else here)
    version = app.APP_VERSION if version is None else version
    configured = os.environ.get("CAMPUS_VERSION_ROOT", "").strip()
    if configured:
        root = Path(configured)
    elif base.name == str(version) and base.parent.name == "versions":
        # 版本启动器进入 versions/<版本>/ 主程序后，更新根仍是安装根下的
        # versions，而不是当前版本目录里的第二层 versions。
        root = base.parent
    else:
        root = base / "versions"
    return {"root": root, "current_file": root.parent / "current.json",
            "base_dir": root / version}


def _feishu_webhook() -> str:
    """只取 config.json 里的 feishu_webhook；没配、读不出或不是 https 都当没配。"""
    app = _app_mod()
    return app._feishu_settings.configured_hook(app.CONFIG_FILE, read=app._read_config_text)


def _read_config_text(path) -> str:
    """读配置文件全文：缺失抛 FileNotFoundError，其余读失败原样抛，由调用方拒绝保存。"""
    return Path(path).read_text(encoding="utf-8")


def _component_title(feature: str) -> str:
    """组件的中文名：下载日志与「没有发布组件包」提示用，和 update_check 同一份。"""
    return _app_mod()._update_check.COMPONENT_TITLES.get(str(feature), str(feature))


def auto_update_outdated_components(**kwargs) -> list:
    """薄壳转发：把「用户启用过、只差版本」的过时组件交由应用层顺序自动更新。"""
    app = _app_mod()
    return app._component_auto_update.run(
        features=app.AUTO_UPDATE_FEATURES, title=app._component_title, **kwargs)


def _env() -> dict:
    app = _app_mod()
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    # 把主程序解析好的数据根传给 worker：即使 worker 所在目录不同，
    # 两侧也会读写同一份 session/storage_state
    env["CAMPUS_DATA_DIR"] = str(app.DATA_DIR)
    # 同实例时钟快照：worker 复用父进程校时结果，不各自另选源（决策 012）
    if app._CLOCK_ENV.get("path"):
        env["CAMPUS_CLOCK_SNAPSHOT"] = app._CLOCK_ENV["path"]
        env["CAMPUS_CLOCK_OWNER"] = app._CLOCK_ENV["owner"]
    return env


def resolve_update_launcher_path(frozen: bool, here: Path, resource_root: Path) -> Path:
    """更新启动器只来自固定 payload 入口，不接受界面传入的任意路径。"""
    if frozen:
        return here / "update-launcher.exe"
    return here / "update_launcher.py"


def update_launcher_command(mode: str, *, staging: str = "", version_root: Path | str = "",
                            target_version: str = "", parent_pid: int | None = None,
                            current_file: Path | str = "") -> list[str]:
    """构造启动器命令；路径由版本端口计算，调用方只传已校验的 staging。"""
    app = _app_mod()
    frozen = getattr(sys, "frozen", False)
    launcher = app.resolve_update_launcher_path(frozen, app.HERE, app.RESOURCE_ROOT)
    command = ([str(launcher)] if frozen
               else [sys.executable, str(launcher)])
    command += [("--start" if mode == "start" else "--apply"),
                "--version-root", str(version_root)]
    if current_file:
        command += ["--current-file", str(current_file)]
    if mode == "apply":
        command += ["--staging", str(staging), "--target-version", str(target_version),
                    "--parent-pid", str(parent_pid if parent_pid is not None else os.getpid())]
    return command


def sweep_versions_in_background(*, frozen=None, here=None, version=None,
                                 sweep=None, log=None):
    """启动后在后台线程清理一次版本目录；不满足条件返回 None。

    清理的是更新残留和超出 current/previous 的旧版本（updater.sweep_version_root），
    当前进程所在目录始终保留，数据目录不在版本根下。任何异常只经 log 回调记录
    （log(failed=数量) 或 log(error=异常类型名)，不带路径），绝不影响主程序启动。
    """
    app = _app_mod()
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    here = app.HERE if here is None else here
    if frozen:  # 先迁旧地址：下面的清理会删掉更早的版本目录，旧位置的地址随之消失
        try:
            app._feishu_settings.migrate_legacy(
                app.config_file_path(frozen=True, here=here, data_dir=app.DATA_DIR),
                app.legacy_config_candidates(here), read=app._read_config_text,
                write=app._prefs_store.atomic_write)
        except Exception as exc:  # noqa: BLE001 - 迁移失败不挡启动
            if log:
                log(error=type(exc).__name__)
    target = app.version_sweep_target(frozen=frozen, here=here,
                                      version=app.APP_VERSION if version is None else version)
    if target is None:
        return None
    root, current_file, running = target
    run_sweep = sweep or app.updater.sweep_version_root

    def _run() -> None:
        try:
            result = run_sweep(root, current_file=current_file, keep_dir=running)
            failed = result.get("failed") if isinstance(result, dict) else None
            if failed and log:
                log(failed=len(failed))   # 只报数量，不带目录名
        except Exception as exc:  # noqa: BLE001 - 清理失败不能影响启动
            if log:
                log(error=type(exc).__name__)

    thread = threading.Thread(target=_run, name="version-sweep", daemon=True)
    thread.start()
    return thread


def version_switch_available(*, frozen=None, here=None, version=None, launcher=None) -> bool:
    """能不能走版本目录切换：冻结态、update-launcher.exe 存在、当前进程正从 versions/<当前版本>/ 运行。

    三者缺一就走完整安装器：独立 EXE、源码态都没有版本目录可切换，下载版本目录包
    只会让用户在 update_launch 被拒绝后走进死胡同。参数只给测试注入，生产全部取默认。
    """
    app = _app_mod()
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    if not frozen:
        return False
    here = app.HERE if here is None else Path(here)
    version = app.APP_VERSION if version is None else version
    if app.version_sweep_target(frozen=True, here=here, version=version) is None:
        return False
    path = launcher if launcher is not None else app.resolve_update_launcher_path(
        True, here, app.RESOURCE_ROOT)
    return Path(path).is_file()


def load_prefs() -> dict:
    app = _app_mod()
    return app.load_prefs_from(app.PREFS)


def _phone_access_prefs(prefs: dict) -> dict:
    """读通道偏好；形状非法一律当「没配过」，不猜用户的意图。"""
    app = _app_mod()
    block = prefs.get(app._PHONE_PREF_NAMESPACE) if isinstance(prefs, dict) else None
    if not isinstance(block, dict):
        block = {}
    channel = str(block.get("preferred_channel") or "").strip().lower()
    if channel not in app._PHONE_CHANNELS:
        channel = ""
    return {"preferred_channel": channel,
            "tailscale_autostart": bool(block.get("tailscale_autostart"))}


def _phone_qr_data(address: str) -> str:
    """按地址缓存二维码 data URI；地址变了才重画，失败按「没有二维码」处理。"""
    app = _app_mod()
    if not address:
        return ""
    cached = app._QR_CACHE.get(address)
    if cached is not None:
        return cached
    try:
        data = app._phone_qr.png_data_uri(address, root=app.DATA_DIR)
    except Exception:  # noqa: BLE001 - 画不出二维码不该让整个状态接口失败
        return ""
    app._QR_CACHE.clear()          # 旧地址的图再没人要，只留当前这一份
    app._QR_CACHE[address] = data
    return data


def save_session_timing_anchor(token: str, epoch: float, uncertainty_s: float = 0.0) -> None:
    """新登录成功且有可信北京时间时建立 v2 锚点；换凭证必须换新锚点。"""
    if not token:
        return
    app = _app_mod()
    app.update_prefs({"session_timing_v2": {
        "credential_id": app._credential_id(token),
        "saved_epoch": float(epoch),
        "time_source": "ntp",
        "uncertainty_s": round(float(uncertainty_s), 3)}})


def update_prefs(patch: dict) -> bool:
    """统一的原子读-合并-写（Api.save_prefs 与生命周期心跳共用同一把锁）。

    实现已下沉 prefs_store.update：这里把 app 模块上**当前**的读、写、事务原语
    传进去，按 app._load_prefs_for_update / app._atomic_write_prefs /
    app._prefs_transaction 打的补丁照样生效。读用严格读：读不到当前偏好就放弃
    整次事务（返回 False、一个字节都不写），免得拿空字典合并再写回、把用户的
    条款同意与筛选一次冲掉；宽松的 app.load_prefs 只给界面与 bootstrap 的无锁
    读用。任何失败（锁拿不到、读不到当前偏好、写不进去）都返回 False，绝不把
    异常抛给界面。调用方可重试用户偏好；可选登录估算落盘失败也不影响真实登录。
    """
    app = _app_mod()
    return app._prefs_store.update(
        app.PREFS, patch, load=lambda: app._load_prefs_for_update(app.PREFS),
        write=app._atomic_write_prefs, transaction=app._prefs_transaction)


def defer_close_action(callback, delay: float = 0.25) -> None:
    """把「和界面打交道」的关窗动作挪到工作线程去跑。

    closing 事件回调在 UI 主线程里执行，回调里直接 evaluate_js / 弹自家对话框
    会在主线程抢 pywebview 的内部锁，窗口直接变「未响应」（pywebview#1699）。
    所以先取消这次关闭，再从工作线程把要问的话推给界面。
    """

    def _run() -> None:
        try:
            callback()
        except Exception:
            pass

    timer = threading.Timer(max(0.0, float(delay)), _run)
    timer.daemon = True
    timer.start()


def handle_window_close(api, window, *, defer=None) -> bool:
    """closing 回调的全部判定：返回 True 放行关闭，False 取消。

    与界面交互的部分（弹三选、最小化）一律经 defer 挪走，绝不在主线程直接调用。
    """
    app = _app_mod()
    defer = defer or app.defer_close_action
    if api._desktop_window.close_approved:
        return True
    action = app.resolve_close_action(app.load_prefs(), api.plan_active_for_close())
    if action == "exit":
        api._desktop_window.close_approved = True
        return True
    if action == "hide":
        defer(api.hide_window)
        return False
    if action == "minimize":
        defer(window.minimize)
        return False
    defer(api.ask_window_close)
    return False


def get_lifecycle(now_fn=None) -> _lifecycle_store.AppLifecycle:
    """进程级单例（懒创建）：main() 启动时先建，bootstrap 重复取同一实例。"""
    app = _app_mod()
    with app._LIFECYCLE_LOCK:
        if app._LIFECYCLE is None:
            # 偏好路径从 app 外观注入：测试 patch app.PREFS 后单例仍写隔离文件
            app._LIFECYCLE = app.AppLifecycle(prefs_file=app.PREFS, now_fn=now_fn)
        return app._LIFECYCLE


def _check_reason_line(out: str) -> tuple[str, str]:
    """从 check 的完整输出提取 (来源行, 末行)（实现在 domain.login.login_rules）。"""
    return _app_mod()._login_rules.check_reason_line(out)


def _check_result(state: dict, code: int, text: str) -> str:
    """check 的四态结论（实现在 domain.login.login_rules）。"""
    return _app_mod()._login_rules.check_result(state, code, text)
