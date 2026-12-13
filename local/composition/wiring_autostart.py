"""自动启动的接线：把域名、infrastructure 与本机数据目录拼给 AutostartService。

形态判定（源码态 / 安装版 / 单文件版）与注册表读写都在这里落到具体实现，
服务层只拿到一组端口，照着判断。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from application.desktop.autostart_service import AutostartPorts, AutostartService
from domain.desktop import autostart_rules as rules
from infrastructure.desktop import app_identity
from infrastructure.desktop import autostart_entry
from infrastructure.stores import unfinished_plan_store
from composition.app_support import version_sweep_target
from composition.deps import AutostartDeps, PlanEventDeps
from infrastructure.notify import feishu_webhook as _feishu_webhook_post

# 重启后要用的记录文件；只放场次编号、名称与开放时刻。
RECORD_FILE_NAME = "plan_unfinished.json"


def build_autostart_service(api: AutostartDeps, ns: Any) -> AutostartService:
    """组装自动启动服务；端口全部取组合根当前的模块级名字。"""
    record_path = Path(ns.DATA_DIR) / RECORD_FILE_NAME
    ports: AutostartPorts = {
        "mode": lambda: program_mode(ns),
        "exe_path": lambda: str(sys.executable or ""),
        "entry_read": autostart_entry.read,
        "entry_write": autostart_entry.write,
        "entry_delete": autostart_entry.delete,
        "path_exists": autostart_entry.exists,
        "load_prefs": lambda: ns.load_prefs(),
        "save_prefs": lambda patch: ns.update_prefs(patch),
        "record_load": lambda: unfinished_plan_store.load(record_path),
        "record_save": lambda record: unfinished_plan_store.save(record_path, record),
        "record_clear": lambda: unfinished_plan_store.clear(record_path),
        "close_quality": lambda: _close_quality(ns),
        "now": lambda: api._clock_now(),
        "notify_if_hidden": lambda title, text: api._desktop_window.notify_if_hidden(
            title, text),
        "display_name": lambda: app_identity.DISPLAY_NAME,
        "feishu_webhook": lambda: ns._feishu_webhook(),
        # 端口收的是字典，飞书适配器只认已编码的 JSON：在这里编码
        "post_json": lambda url, body: _feishu_webhook_post.post_json(
            url, json.dumps(body, ensure_ascii=False).encode("utf-8")),
    }
    return AutostartService(ports=ports)


def program_mode(ns) -> str:
    """当前这份程序是什么形态：源码态、安装版（versions/<版本>/）还是单文件版。

    判定沿用版本清理与切换守卫的同一套口径，别处改了这里跟着改，否则启动项
    会在两种冻结形态之间判错。
    """
    if not bool(getattr(sys, "frozen", False)):
        return rules.MODE_SOURCE
    target = version_sweep_target(frozen=True, here=ns.HERE, version=ns.APP_VERSION)
    if target is None:
        return rules.MODE_STANDALONE
    return rules.MODE_INSTALLED


def plan_event(api: PlanEventDeps, kind: str, payload: dict) -> None:
    """计划事件钩子：先维护「没跑完」的记录，再照常发给界面。

    记录只是提醒的原料，写失败不该让计划事件发不出去，所以这里吞掉异常。
    """
    try:
        api._autostart.observe_plan(kind, payload)
    except Exception:  # noqa: BLE001 - 记不下来就算了，事件必须照发
        pass
    api._emit(kind, payload)


def _close_quality(ns) -> str:
    try:
        snapshot = ns.get_lifecycle().snapshot()
    except Exception:
        return ""
    return str((snapshot or {}).get("close_quality") or "")
