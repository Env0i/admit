"""自动启动设置项与「没跑完的计划」提醒（决策 021）。

一个启动项开关、一个启动时的自我核对、一份重启后用的提醒记录。所有读写都
走注入的端口，这里只做判断与编排：形态判定、状态文案由域层给，注册表与
文件由 infrastructure 给，飞书与托盘由组合根给。
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any, TypedDict

from domain.desktop import autostart_rules as rules
from domain.plan import unfinished_plan as unfinished

# 设置项的偏好键；与界面读的同一份偏好文件。
PREFS_KEY = "autostart"


class AutostartPorts(TypedDict):
    """自动启动端口表（wiring_autostart.build_autostart_service 提供）。"""

    mode: Callable[[], str]
    exe_path: Callable[[], str]
    entry_read: Callable[[], str]
    entry_write: Callable[[str], bool]
    entry_delete: Callable[[], bool]
    path_exists: Callable[[Any], bool]
    load_prefs: Callable[[], Any]
    save_prefs: Callable[[Any], Any]
    record_load: Callable[[], dict[str, Any]]
    record_save: Callable[[dict[str, Any]], object]
    record_clear: Callable[[], object]
    close_quality: Callable[[], str]
    now: Callable[[], float]
    notify_if_hidden: Callable[[str, str], object]
    display_name: Callable[[], str]
    feishu_webhook: Callable[[], Any]
    post_json: Callable[[str, dict[str, Any]], object]


class AutostartService:
    """自动启动设置的读写、启动时的核对，以及没跑完计划的提醒。"""

    def __init__(self, ports: AutostartPorts) -> None:
        self._ports = ports

    # ---------- 设置项 ----------
    def state(self) -> dict:
        """界面要的开关状态：开关值、启动项状态、程序形态、飞书配没配。"""
        mode = self._mode()
        exe_path = self._exe()
        entry = self._ports["entry_read"]()
        status = rules.entry_status(entry=entry, exe_path=exe_path, mode=mode,
                                    exists=self._ports["path_exists"](
                                        rules.entry_target(entry)))
        enabled = bool(self._prefs_block().get("enabled")) and mode != rules.MODE_SOURCE
        return {"enabled": enabled, "status": status, "mode": mode,
                "feishu": bool(self._ports["feishu_webhook"]())}

    def set_enabled(self, on: bool, confirmed: bool = False) -> dict:
        """开或关自动启动。首次打开要用户在确认框里点过（confirmed）。"""
        if not on:
            self._ports["entry_delete"]()
            self._save_block({"enabled": False})
            return {"ok": True, "state": self.state()}
        if self._mode() == rules.MODE_SOURCE:
            return {"ok": False, "text": "源码运行时不支持"}
        if not self._prefs_block().get("enabled") and not confirmed:
            return {"need_confirm": True}
        if not self._ports["entry_write"](rules.entry_command(self._exe())):
            return {"ok": False, "text": "启动项没写成功"}
        self._save_block({"enabled": True, "confirmed_at": self._now_text()})
        return {"ok": True, "state": self.state()}

    def fix_entry(self) -> dict:
        """把启动项改成指向现在这份程序（只在界面点了「改成现在这个」时用）。"""
        if self._mode() == rules.MODE_SOURCE:
            # 源码态没有能长期指到的程序，写进去的启动项下次登录会跑失败
            return {"ok": False, "text": "源码运行时不支持"}
        written = self._ports["entry_write"](rules.entry_command(self._exe()))
        return {"ok": written, "state": self.state()}

    def on_startup(self) -> str:
        """程序启动时核对启动项：安装版指错就静默改回，其余只记状态。

        只在设置里开着时才核对；没开就什么都不做，免得用户关了开关还被写。
        """
        if not self._prefs_block().get("enabled"):
            return ""
        status = self.state()["status"]
        if status == rules.STATUS_REWRITE:
            self._ports["entry_write"](rules.entry_command(self._exe()))
        return status

    # ---------- 没跑完的计划 ----------
    def observe_plan(self, kind: str, payload: dict) -> None:
        """跟着计划事件维护记录：还在跑就记待提醒的场次，结束就清掉。"""
        if kind == "plan_done":
            self.clear()
            return
        if kind != "plan":
            return
        rows = unfinished.rows_to_record(payload or {})
        if not rows:
            self.clear()
            return
        self._ports["record_save"]({"rows": rows, "dismissed": False})

    def notice(self) -> dict:
        """横幅内容：重启前还没开放的场次（重启后或重开界面时问一次）。"""
        rows = self._reminder_rows()
        payload = [dict(row, open_text=unfinished.open_text(row["sign_start"]))
                   for row in rows]
        return {"rows": payload, "count": len(payload),
                "text": unfinished.notice_text(payload)}

    def dismiss(self) -> dict:
        """用户点了「知道了」：记录清掉，横幅与后续提醒都不再出现。"""
        self.clear()
        return {"cleared": True}

    def after_window_hidden(self) -> bool:
        """后台启动、窗口没露脸时，把「没跑完」提醒发出去（每份记录只发一次）。"""
        record = self._ports["record_load"]()
        if record.get("notified") or not self._reminder_rows():
            return False
        rows = self._reminder_rows()
        text = unfinished.notice_text(rows)
        if not text:
            return False
        self._ports["notify_if_hidden"](self._display_name(), text)
        webhook = self._ports["feishu_webhook"]()
        if webhook:
            self._ports["post_json"](webhook, {"msg_type": "text",
                                              "content": {"text": text}})
        self._ports["record_save"](dict(record, notified=True))
        return True

    def clear(self) -> None:
        """计划结束、被停、被清空，或程序正常退出时把记录清掉。"""
        self._ports["record_clear"]()

    # ---------- 内部 ----------
    def _reminder_rows(self) -> list[dict]:
        try:
            now_epoch = float(self._ports["now"]())
        except Exception:  # 时钟还没就绪：判断不了到没到点，这轮就不提醒
            return []
        return unfinished.reminder_rows(self._ports["record_load"](),
                                       self._ports["close_quality"](),
                                       now_epoch)

    def _display_name(self) -> str:
        """通知来源名由组合根注入：应用层不认识品牌名（决策 022）。"""
        try:
            return str(self._ports["display_name"]() or "")
        except KeyError:
            return ""

    def _mode(self) -> str:
        return str(self._ports["mode"]() or rules.MODE_SOURCE)

    def _exe(self) -> str:
        return str(self._ports["exe_path"]() or "")

    def _prefs_block(self) -> dict:
        prefs = self._ports["load_prefs"]() or {}
        block = prefs.get(PREFS_KEY) if isinstance(prefs, dict) else None
        return dict(block) if isinstance(block, dict) else {}

    def _save_block(self, patch: dict) -> bool:
        block = dict(self._prefs_block())
        block.update(patch)
        return bool(self._ports["save_prefs"]({PREFS_KEY: block}))

    def _now_text(self) -> str:
        try:
            moment = float(self._ports["now"]())
        except Exception:  # 时钟没就绪时开关照常生效，只是不记同意时刻
            return ""
        return dt.datetime.fromtimestamp(moment, unfinished.SCHOOL_TZ).strftime(
            "%Y-%m-%d %H:%M:%S")
