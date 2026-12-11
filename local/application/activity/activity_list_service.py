# -*- coding: utf-8 -*-
"""活动列表单飞、缓存和结果发布。"""
from __future__ import annotations

import json
import copy
import threading
import time
from collections.abc import Callable
from typing import Any, TypedDict

from application.ports import EventEmitPort


class _ActivityListPortsBase(TypedDict):
    terms_gate: Callable[[str], dict[str, Any] | None]
    do_list: Callable[[], object]
    do_list_inner: Callable[[], object]
    clock_text: Callable[[], Any]
    school_time_text: Callable[[], Any]
    note_error: Callable[[Any], object]
    closing_error: type[BaseException]
    component_error: Callable[[Exception], str]
    worker_problem: Callable[[str], str]
    emit: EventEmitPort
    clock_now: Callable[[], float]
    demo: Callable[[], bool]
    demo_items: Callable[[], Any]
    wait_clock: Callable[[], Any]
    run_list: Callable[[], dict[str, Any]]
    merge: Callable[[Any], Any]
    merge_rules: Callable[[Any, Any, Any, Any], Any]
    seconds_until: Callable[[Any, float | None], Any]


class ActivityListPorts(_ActivityListPortsBase, total=False):
    """活动列表端口表（build_activity_list 提供）；after_list 可缺省，服务按 get 取。"""

    after_list: Callable[[Any], object]


class ActivityListService:
    def __init__(self, *, coordination: Any, lock: Any, ports: ActivityListPorts,
                 sync_window: Callable[[], float]) -> None:
        self._coordination = coordination
        self._lock = lock
        self._ports = ports
        self._sync_window = sync_window
        self.activities: dict[str, dict[str, Any]] = {}
        self.request_id = ""
        self.last = {"request_id": "", "payload": None}
        # EX05/BE2：电脑侧最近一次拉活动列表失败（安全原因短语 + 北京 HH:MM）。
        # 只进手机快照，不写日志；成功刷新即清空（None）。R-P3-4：另记最后一次
        # 成功刷新的时刻——pc_list_error.at 优先用它，因为文案说的是「手机现在这份
        # 列表」的更新时刻，不是失败时刻
        self.pc_list_error: dict[str, Any] | None = None
        self.pc_list_ok_at = ""
        self.contract_warnings: list[str] = []

    def snapshot(self):
        with self._lock:
            return self.snapshot_locked()

    def snapshot_locked(self):
        """调用方已持协调锁；对外返回独立副本。"""
        return copy.deepcopy(self.activities)

    def confirm_signed(self, activity_id: str, status: str, *, now: Callable[[], float]) -> bool:
        """worker 终态为 success/already_signed 时原子回写活动缓存。

        unconfirmed/failed/canceled/auth_unavailable 一律不写：未知结果不能被
        猜成成功，也不能因为本地停止就撤销学校已确认的事实。
        """
        aid = str(activity_id or "")
        if not aid or status not in {"success", "already_signed"}:
            return False
        try:
            confirmed_at = float(now())
        except Exception:
            # 校时不可用时也保留事实，只是同步窗口改由「无截止」处理（见合并）
            confirmed_at = 0.0
        with self._lock:
            item = self.activities.get(aid)
            if not item:
                return False
            item = dict(item)
            item["signed"] = True
            item["signed_source"] = ("plan_success" if status == "success"
                                     else "plan_already_signed")
            item["signed_confirmed_at"] = confirmed_at
            item["sync_pending"] = False
            self.activities[aid] = item
            return True

    def list_activities(self, request_id=""):
        gate = self._ports["terms_gate"](request_id)
        if gate is not None:
            return dict(gate, queued=False)
        with self._lock:
            if self._coordination.closing:
                return {"ok": False, "queued": False, "request_id": request_id,
                        "text": "程序正在关闭，已取消拉取活动列表"}
            if self._coordination.cancelling:
                return {"ok": False, "queued": False, "request_id": request_id,
                        "text": "正在取消报名，等它结束再刷新"}
            if self._coordination.listing:
                answer = {"ok": True, "queued": True, "skipped": "已经在拉活动列表",
                          "request_id": self.request_id}
                if self.last.get("payload") and self.last.get("request_id") == self.request_id:
                    answer["result"] = self.last["payload"]
                return answer
            self._coordination.listing = True
            self.request_id = request_id or ""
        threading.Thread(target=self._ports["do_list"], daemon=True).start()
        return {"ok": True, "queued": True, "request_id": request_id}

    def clock_text(self):
        try:
            return self._ports["school_time_text"]()[11:16]
        except Exception:
            return ""

    def note_error(self, reason):
        when = self._ports["clock_text"]()
        with self._lock:
            self.pc_list_error = {"reason": str(reason), "at": self.pc_list_ok_at or when}

    def do_list(self):
        items = None
        try:
            items = self._ports["do_list_inner"]()
        except self._ports["closing_error"]:
            self._ports["emit"]("activities", {"ok": False,
                                "text": "程序正在关闭，活动列表加载已取消", "items": []})
        except OSError as exc:
            err_code = self._ports["component_error"](exc)
            self._ports["emit"]("log", "[X] 组件诊断 %s：%s: %s" % (err_code, type(exc).__name__, exc))
            self._ports["note_error"]("列表程序启动失败")
            self._ports["emit"]("activities", {"ok": False, "text": self._ports["worker_problem"](err_code),
                                               "items": [], "runtime_error": err_code})
        except Exception as exc:
            self._ports["emit"]("log", "[X] 列表请求异常 %s: %s" % (type(exc).__name__, exc))
            self._ports["note_error"]("活动列表没能加载")
            self._ports["emit"]("activities", {"ok": False, "text": "活动列表没能加载", "items": []})
        finally:
            with self._lock:
                self._coordination.listing = False
        if items is not None:
            after = self._ports.get("after_list")
            if after:
                after(items)

    def merge(self, items):
        try:
            now = float(self._ports["clock_now"]())
        except Exception:
            now = None
        return self._ports["merge_rules"](items, self.activities, now, self._sync_window())

    def _record_contract_warnings(self, res) -> None:
        fresh: list[str] = []
        for line in (res.get("stderr") or "").splitlines():
            if not line.startswith("[contract] "):
                continue
            msg = line[len("[contract] "):].strip()
            if not msg:
                continue
            with self._lock:
                if msg not in self.contract_warnings:
                    self.contract_warnings.append(msg)
                    fresh.append(msg)
        for msg in fresh:
            self._ports["emit"]("log", "[!] 学校接口结构提醒：" + msg)

    def do_list_inner(self):
        if self._ports["demo"]():
            items = self._ports["demo_items"]()
            self.activities = {str(it["id"]): it for it in items}
            with self._lock:
                self.pc_list_error = None
                self.pc_list_ok_at = self._ports["clock_text"]()
            self._ports["emit"]("activities", {"ok": True, "items": items})
            return items
        clock_wait_s = self._ports["wait_clock"]()
        started = time.monotonic()
        res = self._ports["run_list"]()
        elapsed = time.monotonic() - started
        if res["code"] != 0:
            self._ports["note_error"]("活动列表没能加载")
            self._ports["emit"]("activities", {"ok": False, "text": res["out"].strip(), "items": []})
            return
        try:
            items = json.loads(res.get("stdout", res["out"]).strip() or "[]")
        except json.JSONDecodeError:
            self._ports["note_error"]("活动列表解析失败")
            self._ports["emit"]("activities", {"ok": False, "text": "活动列表解析失败", "items": []})
            return
        self._ports["emit"]("log", _timing_text(res, elapsed, clock_wait_s))
        self._record_contract_warnings(res)
        try:
            now = self._ports["clock_now"]()
        except Exception:
            now = None
        items = self._ports["merge"](items)
        for item in items:
            item["seconds_to_open"] = self._ports["seconds_until"](item.get("sign_start"), now)
        with self._lock:
            self.activities = {str(it.get("id")): dict(it) for it in items if it.get("id")}
            self.pc_list_error = None
            self.pc_list_ok_at = self._ports["clock_text"]()
        pending = sum(1 for it in items if it.get("attendance_state") == "pending")
        failed = sum(1 for it in items if it.get("attendance_state") == "unknown")
        self._ports["emit"]("activities", {"ok": True, "items": items,
                                           "attendance": {"pending": pending, "unknown": failed}})
        return items


def _timing_text(res, elapsed, clock_wait_s):
    fallback = "活动列表用时 %.1f 秒" % elapsed
    try:
        for line in (res.get("stderr") or "").splitlines():
            if not line.startswith("[timing] list "):
                continue
            fields = dict(part.split("=", 1) for part in line[len("[timing] list "):].split() if "=" in part)
            total_s = float(fields["total_s"])
            extra = "，等北京时间约 %.1f 秒" % clock_wait_s if clock_wait_s >= 0.05 else ""
            source = fields.get("filter_time_source", "clock")
            if source == "school_date":
                extra += "，按学校服务器时间筛选"
            elif source == "none":
                extra += "，时钟和学校时间都不可用"
            return ("活动列表用时 %.1f 秒：程序启动约 %.1f 秒，联网约 %.1f 秒"
                    "（列表约 %d 页，补详情 %d 场%s）" %
                    (elapsed, max(0.0, elapsed - total_s), total_s,
                     int(fields.get("pages", 0)), int(fields.get("details", 0)), extra))
    except Exception:
        pass
    return fallback
