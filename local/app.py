#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校园活动自动报名 · 本机版（WebView2 外壳）。

界面在 ui/ 下用 HTML/CSS 写，这里只做三件事：

1. 起窗口、加载 ui/index.html；
2. 把 grab.py 的能力暴露成页面可调的方法（window.pywebview.api.*）；
3. 把子进程输出实时推给页面（window.onBackend.log / .state / .done）。

业务逻辑一律留在 grab.py：换界面不用碰它，界面出问题也能直接命令行复现。

@author Env0i
"""
from __future__ import annotations

import atexit
import contextlib
import ctypes
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid

# 演示模式的数据根隔离必须在导入 runtime_paths 之前完成：
# DATA_DIR 是导入期常量，晚一步就已经指向真实 %LOCALAPPDATA%，bootstrap 会读真实凭证。
# 只认显式 --demo；不覆盖用户自己指定的 CAMPUS_DATA_DIR。
if "--demo" in sys.argv and not os.environ.get("CAMPUS_DATA_DIR", "").strip():
    _demo_root = tempfile.mkdtemp(prefix="campus-demo-")
    os.environ["CAMPUS_DATA_DIR"] = _demo_root
    atexit.register(shutil.rmtree, _demo_root, True)
from datetime import datetime, timedelta
from pathlib import Path

import webview

from signup_plan import PlanCoordinator, TaskSpec, classify_signup_mode, validate_plan
from infrastructure.clock.business_clock import BusinessClock, ClockUnavailable
from infrastructure.clock.time_contract import school_epoch, school_time_text, configure_time_source
from infrastructure.update.update_check import check_latest_release
from infrastructure.update import update_check as _update_check
from urllib.error import HTTPError, URLError
from infrastructure.update import updater

# 登录态/偏好统一数据根：开发用 local/data，冻结 EXE 用 %LOCALAPPDATA%
# （CAMPUS_DATA_DIR 可覆盖），与 grab-worker 解析出同一份登录文件
from infrastructure.stores.runtime_paths import (DATA_DIR, CREDENTIAL_FILE, LOG_FILE, LOG_LOCK_FILE,
                           SESSION_FILE, UI_STATE_FILE, ensure_data_dir, migration_record, config_file_path,
                           legacy_config_candidates, worker_path)

# 分层依赖（只准向下）：app（interface 外观）→ application → domain 纯规则；
# 外部副作用统一走 infrastructure 适配器。旧模块级名字保留为兼容包装/再导出，
# 测试与调用方按原名注入、patch 的语义不变。
from domain.signup import cancel_rules as _cancel_rules
from domain.common import demo_data as _demo_data
from domain.desktop import lifecycle_rules as _lifecycle_rules
from domain.worker import log_events as _log_events
from domain.login import login_rules as _login_rules
from domain.login import terms_rules as _terms_rules
from domain.plan import plan_rules as _plan_rules
from domain.signup import retry_rules as _retry_rules
from domain.common import time_text as _time_text
from domain.worker import worker_lines as _worker_lines
from domain.common.errors import ClosingError as _ClosingError
from infrastructure.stores import lifecycle_store as _lifecycle_store
from infrastructure.stores import prefs_store as _prefs_store
from infrastructure.stores import auto_join_store as _auto_join_store
from infrastructure.desktop import process_tree as _process_tree
from infrastructure.desktop.keep_awake import KEEP_AWAKE
from infrastructure.phone import phone_http as _phone_http
from infrastructure.components import advanced_features as _advanced_features
from infrastructure.components import component_packages as _component_packages
from infrastructure.stores import credential_store as _credential_store
from infrastructure.notify import feishu_webhook as _feishu_webhook_post
from infrastructure.stores import phone_session_store as _phone_session_store
from infrastructure.phone import phone_qr as _phone_qr
from infrastructure.phone import tunnel_manager as _tunnel_manager
from infrastructure.desktop import app_identity as _identity, single_instance as _single_instance
from infrastructure.desktop import webview_memory as _webview_memory
from application import coordination as _coordination
from application.login import login_service as _login_service
from application.login import login_recovery as _login_recovery
from application.activity import activity_list_service as _activity_list_service
from application.login import login_relay_service as _login_relay_service
from application.login import relogin_entry as _relogin_entry
from application.login.auto_relogin import AutoReloginMonitor
from application.phone import phone_service as _phone_service
from application.components import advanced_component_service as _advanced_component
from application.components import component_auto_update as _component_auto_update
from application.components import component_projection as _component_projection
from application.components import component_actions as _component_actions
from application.plan import plan_service as _plan_service
from application.plan import plan_append as _plan_append
from application.plan import auto_join as _auto_join_service
from application.signup import signup_cancellation as _signup_cancellation
from application.worker import worker_service as _worker_service
from application.desktop import desktop_lifecycle as _desktop_lifecycle
from application.desktop import desktop_window as _desktop_window
from application.desktop import clock_service as _clock_service
from application.desktop import update_service as _update_service, autostart_service as _autostart_service, diagnostic_service as _diagnostic_service
from application.settings import feishu_settings as _feishu_settings

# 服务组装搬进 local/composition/：工厂从这里按名字取常量、函数与导入别名，
# 测试按 app.X 打的补丁因此在调用时照常生效。反过来不行——composition 不 import app。
from composition import wiring_activity as _wiring_activity, wiring_components as _wiring_components, wiring_desktop as _wiring_desktop
from composition import wiring_login as _wiring_login
from composition import wiring_phone as _wiring_phone
from composition import wiring_plan as _wiring_plan
from composition import wiring_score as _wiring_score
from composition import startup_background as _startup_background, wiring_autostart as _wiring_autostart
from composition.api_plan import ApiPlanMixin
from composition.api_login import ApiLoginMixin
from composition.api_phone import ApiPhoneMixin
from composition.api_components import ApiComponentsMixin
from composition.api_desktop import ApiDesktopMixin

_APP = sys.modules[__name__]

# D4：模块级辅助函数搬进 composition/app_support.py，这里留同名再导出，
# app.X 照常可调用、可打补丁。
from composition.app_support import (
    _UnavailableClock, _component_error, _credential_id, _last_check_fields, _now_text,
    _retry_options_payload, _seconds_until, demo_items, make_tray_icon,
    resolve_close_action, screen_size, version_sweep_target, CLOSE_ACTIONS,
)
# 旧名字继续可用：测试按 app._screen_size 打补丁，main() 也走这个别名
_screen_size = screen_size

HERE = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", HERE))
# 和报名进程同一份配置：界面只读其中的 feishu_webhook 一个键
CONFIG_FILE = config_file_path(frozen=getattr(sys, "frozen", False), here=HERE, data_dir=DATA_DIR)
UI = RESOURCE_ROOT / "ui" / "index.html"


# worker 唯一来源已下沉至 runtime_paths.worker_path：源码态跑 here/grab.py；
# 冻结态只看打包资源根（优先 w/grab-worker.exe，否则回退 resource_root / "grab-worker.exe"），绝不借用 EXE 旁旧文件。
resolve_worker_path = worker_path


GRAB = resolve_worker_path(getattr(sys, "frozen", False), HERE, RESOURCE_ROOT)
PREFS = UI_STATE_FILE
# 登录剩余时间不再按写死的寿命常数推算：真实界面只显示「剩余时间未知」，
# 也没观测到 token 自然过期（2026-11-03 架构修订 S3）。界面改为读上次校验时刻。
# GitHub 最新版本页：用户点「GitHub 最新版本」时由系统默认浏览器打开，
# 启动时不自动联网检查，也不在 WebView 里跳转
RELEASES_LATEST_URL = "https://github.com/Env0i/campus-activity-assistant/releases/latest"
_CREDENTIAL_STORE_OK = None
# 电脑自己识别验证码连续失败这么多次，才把图交给手机上的人来打。
# 只改这一个数字就能调整「多信任 OCR」的程度。
_MANUAL_RELOGIN_AFTER = 3
# G2：组件下载失败写进运行记录的说法，与界面红条（ui/features/components/state.js 的 PHONE_DOWNLOAD_REASON）同源
_DOWNLOAD_FAIL_REASONS = {
    "network_error": "连不上发布页",
    "http_error": "GitHub 暂时无法响应，请稍后重试",
    "rate_limited": "GitHub 暂时限制了查询次数，过一会再试，或到发布页手动下载后导入",
    "timeout": "连接超时",
    "not_published": "发布页上还没有这个版本的组件包，可以稍后再试，或手动下载后导入",
}
# 报名进程确认登录失效后等界面自动登录的秒数（决策 015）：本机自动登录要开浏览器、
# 认验证码，留够时间；只有电脑能自己登录时才传给 worker，否则传 0、照旧直接结束
RELOGIN_WAIT_S = 45.0


# 第 1 批瘦身：23 个模块级辅助已迁入 composition/app_helpers.py，这里只做同名再导出。
# 函数体经 _app_mod() 在调用时读 app 名字空间，测试对 app.X 的补丁照常生效；
# 显式绑定自身模块，避免 app / local.app 两个模块名各绑一份、补丁打偏。
from composition.app_helpers import (
    _bind_app_module,
    _check_reason_line,
    _check_result,
    _component_title,
    _credential_store_available,
    _env,
    _feishu_webhook,
    _phone_access_prefs,
    _phone_qr_data,
    _read_config_text,
    auto_update_outdated_components,
    defer_close_action,
    get_lifecycle,
    handle_window_close,
    load_prefs,
    phone_log,
    read_version,
    resolve_update_launcher_path,
    save_session_timing_anchor,
    sweep_versions_in_background,
    update_launcher_command,
    update_prefs,
    update_version_paths,
    version_switch_available,
)

_bind_app_module(sys.modules[__name__])
# 手机设备信任：只存 token 的 SHA-256，仍由 DPAPI 封在外层，明文 token 只活在手机浏览器里
DEVICE_FILE = DATA_DIR / "phone-devices.dpapi.json"
AUTO_JOIN_FILE = DATA_DIR / "auto_join.json"
PHONE_LOG = DATA_DIR / "phone.log"
_PHONE_LOG_LOCK = threading.Lock()
_PHONE_LOG_MAX_BYTES = 512 * 1024


def license_candidates(resource_root: Path, here: Path) -> tuple:
    """随包 LICENSE 的唯一候选链（纯函数，供契约测试）：冻结资源根 → 脚本旁 → 仓库根。

    与上面 VERSION 的三形态同构；只找 LICENSE 这一个名字，
    绝不指向任何登录态/凭据文件。
    """
    return (resource_root / "LICENSE", here / "LICENSE", here.parent / "LICENSE")


APP_VERSION = read_version()


# 条款的当前版本：与 docs/USER_AGREEMENT.md、docs/PRIVACY_POLICY.md 顶部的版本字段
# 是同一份（契约测试会核对两处一致）。条款内容更新时同步改这两处，
# 界面据此判断是否需要重新弹出条款确认。
#
# 版本形如「日期」或「日期-rN」：本轮修订修正了许可边界、通信披露和
# 「版本变化必须再次点击同意」的接受语义，旧版本（2026-10-27）的同意
# 记录不能静默覆盖新内容，所以提升到 -r1 而不是沿用同一天。
# 2026-11-03 升到 r4：披露报名默认直发、运行时密钥只在内存、自动登录代勾
# 学校《隐私协议》，以及用本工具登录会顶掉同一账号在其他地方的登录。
# 2026-11-07 升到 r5：只改说法——直发改称直接提交、条款入口改到设置、生效日期改为版本日、条款要点补适用范围句。
# 2026-11-09 升到 r6：只补披露——隐私第 3 节补手机访问两种通道与 GitHub 下载，第 1 节补手机配对记录，对外通信由三类改为四类。
# 2026-11-29 升到 r7：新增按规则自动加入的说明与提醒，隐私补自动加入记录与本机飞书提醒，对外通信由四类改为五类。
# 2026-11-30 升到 r8：新增「登录 Windows 后自动在后台启动」与其披露——启动项、
# 后台运行提醒、重启后没跑完的计划记录（只存本机）。
TERMS_VERSION = "2026-11-30-r8"


def terms_state(prefs: dict) -> dict:
    """条款同意快照：规则在 domain.login.terms_rules，版本取本文件的 TERMS_VERSION。"""
    return _terms_rules.terms_state(prefs, TERMS_VERSION)


# 主程序升级后自动补装组件：先验证码识别（决定登录失效能不能自己恢复），
# 再手机控制（远程入口最后才恢复）。
AUTO_UPDATE_FEATURES = (_advanced_features.RELOGIN_OCR, _advanced_features.PHONE_CONTROL)


CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# 组件诊断：结构化错误码 → 人话主文案。技术细节只进运行记录（日志），
# 主提示保持一句话——用户要的是「该做什么」，不是 WinError 2。
WORKER_PROBLEM_TEXT = {
    "worker_missing": "程序组件缺失，请重新下载完整版本",
    "worker_permission": "程序组件无法读取，请重新下载完整版本",
    "spawn_failed": "程序组件启动失败，请重新下载完整版本",
}
# 离线自检（--runtime-check）给内置 worker --help 的时限
RUNTIME_CHECK_TIMEOUT_S = 60


def worker_problem() -> str:
    """启动 worker 前的组件自检：返回结构化错误码，组件齐备返回空串。

    源码态要求 grab.py 可读；冻结态要求资源根里的 grab-worker.exe 存在且可执行。
    只看文件事实，不发起任何进程/网络动作——调用方据此决定拒绝还是放行。
    """
    if getattr(sys, "frozen", False):
        if not GRAB.is_file():
            return "worker_missing"
        if not os.access(GRAB, os.R_OK | os.X_OK):
            return "worker_permission"
        return ""
    if not GRAB.is_file():
        return "worker_missing"
    if not os.access(GRAB, os.R_OK):
        return "worker_permission"
    return ""


# 关闭屏障语义类型在 domain.common.errors；旧名字保留为再导出（同 class 对象）。
# 调用方必须把它与组件异常分开处理——关闭拒绝不得归类为 worker_* 组件码，
# 也不得冒充报名失败向上抛。

# --demo：用假数据起界面，方便调样式、截图，不需要登录
DEMO = False


# main 建立 BusinessClock 后登记快照路径与 owner（_env 给 worker 用）
_CLOCK_ENV = {"path": "", "owner": ""}


def worker_command(*args: str) -> list[str]:
    """普通 Python 调 grab.py；冻结主程序改调资源根里内置的 worker exe。"""
    if getattr(sys, "frozen", False):
        return [str(GRAB)] + list(args)
    return [sys.executable, str(GRAB)] + list(args)


# 偏好存储原语已下沉 infrastructure.stores.prefs_store；旧名字保留为再导出，
# 测试与调用方继续用 app.load_prefs_from / app._atomic_write_prefs 等注入。
load_prefs_from = _prefs_store.load_from
_load_prefs_for_update = _prefs_store.load_for_update
_atomic_write_prefs = _prefs_store.atomic_write
_PrefsLockTimeout = _prefs_store.PrefsLockTimeout
_acquire_prefs_file_lock = _prefs_store.acquire_file_lock
_release_prefs_file_lock = _prefs_store.release_file_lock
_prefs_transaction = _prefs_store.prefs_transaction


# ---- 手机访问通道偏好 ------------------------------------------------------
# 只记两件事：上次用的是哪个通道、要不要在下次启动时自动恢复 Tailscale。
# 不记地址、不记设备、不记配对码：地址由探测现算，设备信任有自己的存储。
_PHONE_PREF_NAMESPACE = "phone_access"
_PHONE_CHANNELS = ("tailscale", "cloudflare", "local")


# 帮助面板会定时来问状态，二维码按地址缓存一份：地址不变就不重复画 PNG
_QR_CACHE: dict = {}


# ---- 独立北京时间（决策 012）-----------------------------------------------
# 生产 main 恒注入 BusinessClock；未注入时这里是显式不可用，绝不回退本机墙钟。
# 测试需要可读时钟时必须显式注入 Fake（见 local/tests/fixtures/business_clock.py）。


# 界面偏好与生命周期心跳共用的持久化锁：读-合并-写必须串行，
# 否则心跳的整份快照会覆盖用户刚存的筛选/引导状态（反之亦然）。
# 锁与事务原语在 infrastructure.stores.prefs_store；这里保留旧常量名供注入/patch。
_PREFS_LOCK = _prefs_store.PREFS_LOCK
_PREFS_LOCK_TIMEOUT_S = _prefs_store.LOCK_TIMEOUT_S   # 生命周期元数据：拿不到就放弃本次写入
_PREFS_SAVE_TIMEOUT_S = _prefs_store.SAVE_TIMEOUT_S   # 用户偏好：给正在收尾的另一个进程留出时间


def login_state(clock=None) -> dict:
    """登录三态快照：界面靠它区分「从没登录过」和「登录过期」。

    「没有登录」= session.json 不存在、无法解析或缺少 token；只有 token 还在但
    已过期才叫登录态失效。缺 token 时 hours_left 必须是 None——按 saved_at 报
    一个假的小时数会把空壳会话显示成有效。登录有效性永远以学校真实校验为准，
    这些字段绝不参与放行或拦截（S3 起不再输出剩余小时数）。

    E1（计划 20261109，决策 006 修订 2026-11-09）：预计有效按本机 v2 锚点
    （session_timing_v2）+ 可信业务时钟估；估算只作提示，session_expired 恒由
    学校校验决定，估算到点也不算失效。分类规则在 domain.login.login_rules。
    """
    try:
        data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        token = str(data.get("token") or "").strip()
        saved_text = str(data.get("saved_at") or "").strip()
    except Exception:
        return _login_rules.build_session_state("", "", None, None)
    if not token:
        return _login_rules.build_session_state("", "", None, None)
    timing = None
    try:
        timing = (load_prefs() or {}).get("session_timing_v2")
    except Exception:
        timing = None
    now = None
    if clock is not None:
        try:
            now = clock.now()
        except Exception:
            now = None
    return _login_rules.build_session_state(token, saved_text, None, now, timing=timing)


# 时间文本换算已下沉 domain.common.time_text；旧名字保留为兼容包装（学校时间换算
# 在此注入 infrastructure.clock.time_contract.school_epoch，domain/application 不直连混合模块；
# 墙钟读取也留在此界面层，domain 只做纯格式化）。
_parse_local_time = _time_text.parse_local_time
_latest_moment = _time_text.latest_moment


# 生命周期纯记账已下沉 domain.desktop.lifecycle_rules；旧名字保留为再导出。
compute_lifecycle = _lifecycle_rules.compute_lifecycle
compute_lifecycle_v2 = _lifecycle_rules.compute_lifecycle_v2


# 生命周期持久化已下沉 infrastructure.stores.lifecycle_store；旧名字保留为再导出。
AppLifecycle = _lifecycle_store.AppLifecycle





_LIFECYCLE: "AppLifecycle | None" = None
_LIFECYCLE_LOCK = threading.Lock()


class _RelayTree:
    """relay worker 的受管句柄：终止走 Job Object，没有所有权时才回退到 Popen。"""

    def __init__(self, tree):
        self.proc = tree.proc
        self._tree = tree

    def terminate(self) -> None:
        try:
            if not self._tree.terminate():
                _kill_tree(self.proc)
        finally:
            self._tree.close()


# L1：拉活动列表前最多等约 8 秒北京时间；等不到照常拉，由 worker 用学校
# 回包的 HTTP Date 头兜底筛选（L2）。测试可 patch 这两个常量。
LIST_CLOCK_WAIT_S = 8.0
LIST_CLOCK_POLL_S = 0.25


class Api(ApiPlanMixin, ApiLoginMixin, ApiPhoneMixin, ApiComponentsMixin, ApiDesktopMixin,
          _coordination.CoordinatorFields,
          _plan_service.PlanFields,
          _autostart_service.AutostartFields, _diagnostic_service.DiagnosticFields):
    # ---------- 协调对象字段 ----------
    # 忙碌位、进程登记表与关停 Event 只在 application.coordination.Coordinator
    # （self._coord）上，组合根与测试都直接读写它。CoordinatorFields 的旧名代理暂留，
    # 只剩下面 _run_plan_task 的三处传参在用：发版测试按源码文本锁着其中一处，
    # 架构测试按类名核对成员索引，组合根那一批连同这两条断言一起改。

    def __init__(self, clock=None, emit=None, log_event=None, terms_gate=None,
                 run_worker=None) -> None:
        # 协调对象（第一层）：唯一那把锁、关闭屏障、在途槽位与四张进程登记表
        # 都由它持有；_lock 只是同一对象的本地别名，旧字段名见下方 property。
        self._coord = _coordination.Coordinator(plan_state=self._published_plan_state)
        self._lock = self._coord.lock
        # 事件出口与日志出口最先装，后面各服务接线时直接拿走 self._emit、self._log_event。
        # 测试要换就在构造时传 emit、log_event；构造完再改，已经接好的服务看不到。
        self._events = _wiring_desktop.build_event_publisher(self)
        self._emit = emit if emit is not None else self._events.emit
        self._event_log = _wiring_desktop.build_event_log(self, _APP)
        self._log_event = log_event if log_event is not None else self._event_log.write
        # 条款门禁紧跟两个出口装好，各服务经接线取 self._terms_gate。测试要放行或拦下
        # 就在构造时传 terms_gate；生产只有 main() 构造 Api，不传，用的是条款服务自己的门禁。
        self._terms = _wiring_login.build_terms_service(self, _APP)
        self._terms_gate = terms_gate if terms_gate is not None else self._terms.gate
        self._login_recovery = _wiring_login.build_login_recovery(self, _APP)
        self._activity_list = _wiring_activity.build_activity_list(self, _APP)
        self._signup_cancellation = _wiring_plan.build_signup_cancellation(self, _APP)
        self._score = _wiring_score.build_score_service(self, _APP)
        self._plan_manager = _wiring_plan.build_plan_manager(self, _APP)
        self._plan_control = _wiring_plan.build_plan_control(self, _APP)
        self._worker_service = _wiring_plan.build_worker_service(self, _APP)
        # 起一次性 worker 的出口：测试在构造时传 run_worker 换掉真进程；生产不传，用 WorkerService.run。
        self._run = run_worker if run_worker is not None else self._worker_service.run
        self._school_actions = _wiring_plan.build_school_actions(self, _APP)
        self._desktop_lifecycle = _wiring_desktop.build_desktop_lifecycle(self, _APP)
        # 独立北京时间（决策 012）：生产 main 注入 BusinessClock，未注入时显式不可用，测试须注入 Fake。
        self._clock_service = _wiring_desktop.build_clock_service(self, _APP, clock)
        self._desktop_window = _wiring_desktop.build_desktop_window(self, _APP)  # 窗口由 main() 在 create_window 后赋入
        self._desktop_bootstrap = _wiring_desktop.build_desktop_bootstrap(self, _APP)
        self._diagnostics = _wiring_desktop.build_diagnostic_service(self, _APP)
        self._credential_lock = threading.Lock()
        self._phone_access_lock = threading.Lock()
        self._component_actions = _wiring_components.build_component_actions(self, _APP)
        self._updates = _wiring_desktop.build_update_service(self, _APP)
        self._update_actions = _wiring_desktop.build_update_actions(self, _APP)
        self._phone = _wiring_phone.build_phone_service(self, _APP)
        self._phone_controller = _wiring_phone.build_phone_controller(self, _APP)
        self._component_service = _wiring_components.build_phone_component_service(self, _APP)
        self._ocr_component_service = _wiring_components.build_ocr_component_service(self, _APP)
        self._cloudflare = _wiring_phone.build_cloudflare_tunnel(self, _APP)
        self._relogin_entry = _wiring_login.build_relogin_entry(self, _APP)
        self._relay = _wiring_login.build_relay_service(self, _APP)
        self._auto_relogin = _wiring_login.build_auto_relogin(self, _APP)
        self._auto_join = _wiring_plan.build_auto_join(self, _APP)
        self._autostart = _wiring_autostart.build_autostart_service(self, _APP)

    def help(self) -> dict:
        return {
            "title": "使用帮助",
            "subtitle": "三步完成一次报名",
            # 版本与最新版本入口：界面据此显示「版本 1.1.0」和 GitHub 外链按钮
            # （APP_VERSION 恒来自 read_version()，这里只是示例注释，不写死实现）
            "version": APP_VERSION,
            "latest_url": RELEASES_LATEST_URL,
            # 三步只讲「怎么操作」：选中不等于开始，开始按钮必须点，结果逐场看。
            # 与 DEFAULT_HELP 逐字一致（test_ui_contract 比对两端），照抄原型 :745。
            "steps": [
                {"no": 1, "title": "确认登录",
                 "text": "顶部显示“已登录”就行；提示失效再重新登录。"},
                {"no": 2, "title": "选活动并开始",
                 "text": "勾选活动、核对右侧计划，再点“开始报名计划”。勾选不会自动开始。"},
                {"no": 3, "title": "看结果",
                 "text": "每场单独出结果；看到“待核对”，到学校活动页确认。"},
            ],
        }

    def open_latest_release(self) -> dict:
        """用户点「GitHub 最新版本」时用系统默认浏览器打开固定的 releases/latest 页。

        只打开常量地址：不收任意 URL、不在 WebView 内替换工具页面、
        启动时也不自动访问 GitHub——版本检查是人的事，不是工具的网络行为。
        """
        try:
            os.startfile(RELEASES_LATEST_URL)   # noqa: S606 - 系统默认浏览器
            return {"ok": True, "url": RELEASES_LATEST_URL}
        except Exception as exc:  # noqa: BLE001 - 打不开也要给界面一个可读结论
            return {"ok": False, "text": "没能打开浏览器（%s）" % type(exc).__name__,
                    "url": RELEASES_LATEST_URL}

    def get_license_text(self) -> dict:
        """全文弹窗「MIT 许可证」页签的随包 LICENSE 原文（UTF-8 读入，原样回传）。

        生产 UI 由 pywebview 直接加载本地 index.html、没有 HTTP 服务，许可证文本
        只能走桥。候选链见 license_candidates：冻结资源根 → 脚本旁 → 仓库根，
        拿第一个存在的；三个位置都没有（残缺包）或读取失败时给人话，让界面
        在页签内就地重试，而不是把异常抛给页面。只读 LICENSE，不碰任何凭据文件。
        """
        for path in license_candidates(RESOURCE_ROOT, HERE):
            try:
                if path.is_file():
                    text = path.read_text(encoding="utf-8")
                    return {"ok": True, "text": text, "path": str(path)}
            except OSError:
                continue  # 换下一个候选；三处都读不到就走统一的人话失败
        return {"ok": False,
                "text": "没有找到随包的 LICENSE 文件（安装目录、程序目录与仓库根都没有）。"
                        "请重新下载完整版本，或到仓库首页查看 MIT 许可证全文。"}

    def save_prefs(self, prefs: dict) -> dict:
        # 与生命周期心跳共用同一把锁的原子读-合并-写（update_prefs）
        if not update_prefs(prefs or {}):
            return {"ok": False, "error": "prefs_busy",
                    "text": "设置暂未保存，另一个窗口正在保存数据。"}
        return {"ok": True}

    def _run_plan_task(self, spec: TaskSpec, cancel_event: threading.Event,
                       status: callable) -> dict:
        """运行一个单活动脚本；取消只终止对应进程，不影响同批其他任务。

        用例实现在 application.plan.plan_service；worker 命令、环境、进程树创建、
        监督余量、学校时间换算与时钟异常类型都从这里以端口注入（裸名解析
        保持测试按 app.X 替换的语义）。
        """
        return _plan_service.run_plan_task(
            spec, cancel_event, status,
            emit=self._emit, lock=self._lock, plan_procs=self._plan_procs,
            plan_trees=self._plan_trees,
            clock_now=self._clock_now, is_closing=lambda: self._closing,
            worker_command=worker_command, env=_env, spawn=spawn_owned_worker,
            cwd=str(HERE), grace_s=SUPERVISE_GRACE_S,
            epoch_of=school_epoch, time_text_of=school_time_text,
            clock_unavailable=ClockUnavailable,
            relogin_wait_s=self._relogin_wait_s(),
            on_login_wait=self._request_auto_relogin)


# ---- 兼容包装：已下沉 domain / infrastructure 的纯规则与进程树适配器 ----
# 实现见 domain.common.time_text / domain.signup.retry_rules / domain.login.login_rules /
# domain.worker.worker_lines / infrastructure.desktop.process_tree；旧名字保留供测试与
# 内部调用按原名注入、patch。
_task_deadline = _time_text.task_deadline
_kill_tree = _process_tree.kill_tree
_SpawnFailure = _process_tree.SpawnFailure
_ProcessTree = _process_tree.ProcessTree
spawn_owned_worker = _process_tree.spawn_owned_worker
spawn_owned = _process_tree.spawn_owned
_win_kernel32 = _process_tree.win_kernel32
_parse_checkpoint_line = _worker_lines.parse_checkpoint_line
_parse_clock_line = _worker_lines.parse_clock_line
_attempts_of = _retry_rules.attempts_of
_with_attempts = _retry_rules.with_attempts
_retry_payload = _retry_rules.retry_payload
_ATTEMPT_RE = _retry_rules.ATTEMPT_RE


def _parse_retry_line(line: str) -> "dict | None":
    """解析 worker 的 [retry] 结构化终态行（实现在 domain.signup.retry_rules）。"""
    return _retry_rules.parse_retry_line(line)


def _check_hint(text: str, code: int) -> str:
    """把 check 的来源行粗分类：network / login / error（实现在 domain.login.login_rules）。"""
    return _login_rules.check_hint(text, code)








SUPERVISE_GRACE_S = 5.0








def _runtime_check_main(argv: list[str]) -> int:
    """离线自检 CLI（--runtime-check --report <绝对JSON路径>）。

    在 GUI/数据根/生命周期**之前**分发：只验证「冻结程序能按真实解析路径启动
    内置 worker --help 并正常退出」，不访问学校、不读凭证、不初始化统一数据根。
    缺 CAMPUS_DATA_DIR 直接拒绝——worker 自身启动会建数据根，验收必须显式指定
    临时目录，绝不摸到真实登录态。窗口版没有控制台：结论只经 JSON 文件与
    进程退出码表达（成功 0 / 失败 1 / 报告写不出去 2）。
    """
    report = ""
    for i, part in enumerate(argv):
        if part == "--report" and i + 1 < len(argv):
            report = argv[i + 1]
    result = {
        "version": APP_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
        "worker": str(GRAB),
        "ok": False,
        "exit_code": None,
    }
    if not report:
        print("[X] runtime-check 缺少 --report <绝对JSON路径>", file=sys.stderr)
        return 2
    try:
        report_path = Path(report)
        if not report_path.is_absolute():
            raise ValueError("--report 需要绝对路径（窗口版没有可依赖的 cwd）")
        if not os.environ.get("CAMPUS_DATA_DIR", "").strip():
            raise ValueError("缺少 CAMPUS_DATA_DIR：离线自检必须显式指定临时数据根，"
                             "拒绝触碰真实登录态")
        problem = worker_problem()
        if problem:
            result["component"] = problem
            raise RuntimeError(WORKER_PROBLEM_TEXT[problem])
        proc = subprocess.Popen(
            worker_command("--help"), cwd=str(HERE),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            env=_env(), creationflags=CREATE_NO_WINDOW)
        try:
            proc.communicate(timeout=RUNTIME_CHECK_TIMEOUT_S)
            result["exit_code"] = proc.returncode
            result["ok"] = proc.returncode == 0
            if not result["ok"]:
                result["error"] = "worker --help 退出码 %s" % proc.returncode
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            result["error"] = "worker --help 超时（%d 秒）" % RUNTIME_CHECK_TIMEOUT_S
    except Exception as exc:  # noqa: BLE001 - 结论一律落 JSON，不向上抛
        result.setdefault("error", str(exc))
    try:
        rp = Path(report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        tmp = rp.with_name(rp.name + ".tmp")
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        os.replace(tmp, rp)
    except Exception as exc:
        print("[X] runtime-check 报告写不出去：%s" % exc, file=sys.stderr)
        return 2
    return 0 if result["ok"] else 1


def _window_geometry(screen=None) -> tuple[int, int, int, int]:
    """窗口出厂几何 (width, height, min_w, min_h)。
    目标 1280×820（内容密度按 ≥1280 设计），最小 720×680；1920×1080
    在 100% 与 125% 缩放下贴半屏是 960 与 768 宽，落进中档，小于 720
    的窄档在电脑上到不了。screen 为主屏分辨率时，宽度按原值、高度先
    扣 80px 任务栏余量再收敛到目标，并托底到最小尺寸（屏过小时宁可
    略超也不塌缩）。screen 不可用则直接返回出厂值。
    """
    width, height, min_w, min_h = 1280, 820, 720, 680
    if screen:
        try:
            screen_w, screen_h = int(screen[0]), int(screen[1])
        except (TypeError, ValueError, IndexError):
            return width, height, min_w, min_h
        width = min(width, screen_w)
        height = min(height, screen_h - 80)
        width = max(width, min_w)
        height = max(height, min_h)
    return width, height, min_w, min_h


def main() -> int:
    # --runtime-check 先于一切副作用分发：不建数据根、不起生命周期、不开窗口
    if "--runtime-check" in sys.argv:
        return _runtime_check_main(sys.argv)
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    # 启动即确保统一数据根可用；冻结进程首次启动会顺带迁移旧 EXE 旁数据
    ensure_data_dir()
    global DEMO
    if "--demo" in sys.argv:
        DEMO = True
    if not UI.exists():
        print("找不到界面文件：%s" % UI, file=sys.stderr)
        return 1
    # 防止开两份（GL01）：只守图形界面启动，worker 子命令是别的进程、不经过这里。
    # 第二份唤回第一份后直接退出（退出码 0）；安装版跑的不是当前版本时在这里把活
    # 交给当前版本，连时钟、Api 与窗口都不建。--demo 不接入：假数据、不碰学校，
    # 提交不了报名；演示数据根又是临时目录，端口文件对不上，接入了反而会让演示和
    # 正式版互相挡住。守卫出任何意外都放行（fail-open）：绝不能让唯一的那份打不开。
    instance_guard = None
    instance_role = None
    if not DEMO:
        instance_guard = _startup_background.new_guard(_APP)
        if instance_guard is not None:
            instance_role = instance_guard.acquire()
    if instance_guard is not None and instance_role == _single_instance.SECOND:
        return _startup_background.second_instance(instance_guard)
    instance_guard, hand_over_code = _startup_background.own_guard(instance_guard, _APP)
    if hand_over_code is not None:
        return hand_over_code
    # 进程级生命周期：冻结上一运行周期并开始心跳（F5 重载不重置；
    # 懒创建兜底——bootstrap 先被调用时也能拿到同一实例）
    # 独立北京时间（决策 012）：主程序唯一 BusinessClock 生命周期；
    # 后台同步不阻塞 UI，Api import 时不联网；demo 完全离线（标「演示时间」）
    clock = BusinessClock(background=not DEMO)
    configure_time_source(clock.now)
    try:
        snap = clock.snapshot()
        if snap.get("owner_id"):
            _CLOCK_ENV["path"] = clock._snapshot_path()
            _CLOCK_ENV["owner"] = str(snap.get("owner_id"))
    except Exception:
        pass
    lifecycle = get_lifecycle(now_fn=clock.now)
    api = Api(clock=clock)
    api._start_clock_monitor()
    hidden = _startup_background.prepare_launch(api, _APP)  # 后台启动：这次建不建隐藏窗口
    if not DEMO:
        # 清理线程早于窗口创建，界面事件会丢；经 grab.log 落盘（只含数量或异常类型名）
        sweep_versions_in_background(
            log=lambda **fields: api._log_event("version_sweep", level="WARN", **fields))
    width, height, min_w, min_h = _window_geometry(_screen_size())
    window = webview.create_window(
        _identity.DISPLAY_NAME, str(UI),
        js_api=api, width=width, height=height, min_size=(min_w, min_h),
        background_color="#E9EEF6", hidden=hidden,
    )
    api._desktop_window.window = window
    api.schedule_phone_restore(window)
    if instance_guard is not None:
        # 窗口对象有了再开唤回监听：show()/evaluate_js 会等窗口真正显示、加载完
        instance_guard.start_listener(api._on_second_open)
    _startup_background.bootstrap(api, hidden)  # 每次启动都核对启动项，后台启动再补提醒

    def _closing() -> bool:
        """返回 False 取消关闭。默认 ask：弹出三选，绝不静默带走正在跑的计划。"""
        return handle_window_close(api, window)

    try:
        window.events.closing += _closing
    except AttributeError:
        # 老版本 pywebview 没有可取消的 closing：退化成「直接关」，
        # 行为与升级前一致，不假装能拦
        pass
    try:
        # 最小化/还原：计划在后台结束时据此决定要不要发系统通知
        window.events.minimized += api._on_window_minimized
        window.events.restored += api._on_window_restored
    except AttributeError:
        pass
    webview.start(debug=False)
    if instance_guard is not None:
        # 窗口没了先停监听：收尾期间再开的那份连不上，互斥量留到收尾完
        instance_guard.stop_listener()
    # 窗口已关（正常路径）：先收本实例登记的 worker（计划/登录/单活动/check/list）——
    # onefile 退出后运行期资源根即消失，绝不能留下还握着它的孤儿进程；
    # 再停心跳并落关闭时刻，clean/abnormal 的分界不变
    api.shutdown()
    lifecycle.finalize()
    clock.close()
    if instance_guard is not None:
        instance_guard.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
