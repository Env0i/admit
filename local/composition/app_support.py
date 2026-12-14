"""组合根的模块级辅助：app.py 的薄适配与装配壳，app.py 再导出同名。

这里的函数都只做「把三层的能力按 app 侧口径接起来」这一件事（取本机墙钟、注入
school_epoch / school_time_text、延迟导入托盘依赖），纯规则本身在 domain 里。搬出来
是为了让 app.py 只剩桥接方法、条款与启动入口；名字仍在 app 的命名空间里，测试按
app.X 打补丁或直接调用的语义不变（app.py 里是 from composition.app_support import ... 再导出）。

依赖方向：三层不得 import 本模块；本模块按需 import 三层。

@author Env0i
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from domain.common import demo_data as _demo_data
from domain.common import time_text as _time_text
from domain.login import login_rules as _login_rules
from domain.signup import retry_rules as _retry_rules
from infrastructure.clock.business_clock import ClockUnavailable
from infrastructure.clock.time_contract import school_epoch, school_time_text

if TYPE_CHECKING:
    from composition.deps import QueryDeps

# 计划里未终态场次离开放这么近（或已过开放）就先让人去抢：查询要等 worker，
# 抢的窗口只有几秒。与决策 020、决策 023「快开抢先不查」同一口径。
PLAN_SOON_S = 300.0
TERMINAL_TASKS = {"success", "failed", "canceled", "cancelled", "skipped"}


def _retry_options_payload() -> dict:
    """三种重试模式的权威选项与默认值：桌面/手机共用这一份口径。

    缺截止的 0 模式回退秒数也在这里声明，不各维护第二套清单。
    """
    return {
        "default": int(_retry_rules.DEFAULT_RETRY_SECONDS),
        "fallback_seconds": int(_retry_rules.DEFAULT_RETRY_SECONDS),
        "adaptive_cap_seconds": int(_retry_rules.ADAPTIVE_SECONDS),
        "choices": [
            {"value": 120, "label": "2 分钟"},
            {"value": 600, "label": "10 分钟"},
            {"value": 1800, "label": "30 分钟"},
            {"value": 3600, "label": "1 小时"},
            {"value": int(_retry_rules.ADAPTIVE_RETRY),
             "label": "自动延长（最多 25 分钟）"},
            {"value": 0, "label": "直到报名截止"},
        ],
    }


def _component_error(exc: Exception) -> str:
    """把**进程创建**抛出的异常归类为结构化组件错误码（check/list/login 收尾共用）。

    实现已下沉 domain.login.login_rules（纯分类）；此处保留旧名字兼容包装。
    """
    return _login_rules.component_error(exc)


def demo_items() -> list[dict]:
    """演示样例集：纯数据模型在 domain.common.demo_data，时间与格式化在此注入。"""
    return _demo_data.demo_items(time.time(), school_time_text)


def version_sweep_target(*, frozen, here, version):
    """冻结且正从 versions/<当前版本>/ 运行时返回 (版本根, current.json, 运行目录)，否则 None。

    独立 EXE、源码态没有版本目录，什么都不清理：不能把别人的 versions 当成自己的。
    """
    if not frozen:
        return None
    base = Path(here)
    if base.name != str(version) or base.parent.name != "versions":
        return None
    return base.parent, base.parent.parent / "current.json", base


class _UnavailableClock:
    """未配置时钟：所有业务读数显式失败，不提供任何墙钟替身。"""

    owner_id = ""
    generation = 0

    def now(self) -> float:
        raise ClockUnavailable("业务时钟未配置")

    def bounds(self):
        raise ClockUnavailable("业务时钟未配置")

    def elapsed_s(self) -> float:
        return time.monotonic()      # 仅用于本地监督，不当作业务时刻

    def state(self) -> str:
        return "unavailable"

    @property
    def reason(self) -> str:
        return "业务时钟未配置"

    def request_resync(self) -> None:
        pass

    def snapshot(self) -> dict:
        raise ClockUnavailable("业务时钟未配置")


def _credential_id(token: str) -> str:
    """本机内部凭证摘要（纯规则在 domain.login.login_rules）：只用于把 v2 锚点和具体凭证绑定。"""
    return _login_rules.credential_id(token)


def make_tray_icon(*, on_show, on_exit):
    """托盘图标的唯一创建点（纯装配，供 application.desktop_window 注入）。

    import 留在组合根：只有真要建托盘时才加载 pystray 依赖，启动路径不受影响；
    application 层因此不必也不许直接 import infrastructure。
    """
    from infrastructure.desktop import tray_icon as _tray_icon

    return _tray_icon.TrayIcon(on_show=on_show, on_exit=on_exit)


def _last_check_fields(last: dict) -> dict:
    """上次登录校验的时刻与结论（北京时间文本 + valid/expired/unknown）。

    S3：界面显示「上次校验」而不是按写死的寿命倒推剩余小时数。
    只有学校明确给出「有效」或「过期」才原样上报；none / checking / demo /
    认不出的结论一律归 unknown，避免把未确认当成失效或有效。
    """
    result = str((last or {}).get("result") or "unknown")
    state = result if result in ("valid", "expired") else "unknown"
    checked_at = (last or {}).get("checked_at")
    text = None
    if isinstance(checked_at, (int, float)) and checked_at > 0:
        try:
            text = school_time_text(float(checked_at))
        except Exception:
            text = None
    return {"last_check_at": text, "last_check_state": state}


def _now_text() -> str:
    """本地墙钟文本（兼容名；实现在 domain.common.time_text.format_local_text，取时在此）。"""
    return _time_text.format_local_text(datetime.now())


def _seconds_until(ts: str | None, now: "float | None") -> "int | None":
    """学校时间文本距现在多少秒（实现在 domain.common.time_text，换算函数在此注入）。"""
    return _time_text.seconds_until(ts, now, school_epoch)


CLOSE_ACTIONS = ("ask", "hide", "minimize", "exit")


def resolve_close_action(prefs, plan_running: bool) -> str:
    """点右上角 X 之后该做什么：ask（弹三选）/ hide（藏到后台）/ minimize / exit。

    计划在跑或已就绪时一律先问——这时候隐藏、最小化或退出都意味着手机那边可能
    正要打开报名，不能让一次误点静默地把计划带走。选项清单随常量一起搬到这里，
    app.py 仍以同名再导出。
    """
    if plan_running:
        return "ask"
    try:
        window = (prefs or {}).get("window") or {}
        value = str(window.get("close_action") or "")
    except Exception:
        value = ""
    return value if value in CLOSE_ACTIONS else "ask"


def screen_size():
    """主屏分辨率 (宽, 高)；取不到（QA/无显示环境）返回 None，不抛错。

    webview 只在起窗前后可用，这里按需延迟导入，不把 pywebview 变成
    composition 的导入期依赖。
    """
    try:
        import webview

        screen = webview.screens[0]
        return int(screen.width), int(screen.height)
    except Exception:
        return None


def plan_soon_for(api: QueryDeps, ns: Any) -> bool:
    """计划里有未终态场次离开放不到 300 秒或已过开放时返回 True。"""
    try:
        current = api._plan_manager.plan
        plan = current.snapshot() if current else None
        if not isinstance(plan, dict):
            return False
        if str(plan.get("status") or "") not in ("ready", "running"):
            return False
        now = api._clock_now()
        for task in plan.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            if str(task.get("status") or "") in TERMINAL_TASKS:
                continue
            at = school_epoch(task.get("sign_start"))
            if at is None:
                continue
            if at - now <= PLAN_SOON_S:
                return True
    except Exception:  # noqa: BLE001 - 判不出来就不拦查询
        return False
    return False

