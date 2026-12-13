# -*- coding: utf-8 -*-
"""登录检查的单飞、补查与结果收尾；副作用由组合根注入。"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from typing import Any, TypedDict

from application.ports import EventEmitPort, LogSinkPort
from domain.common.contracts import RelayState


class LoginRecoveryPorts(TypedDict):
    """登录检查端口表（build_login_recovery 提供）。"""

    terms_gate: Callable[[str], dict[str, Any] | None]
    do_check: Callable[[], object]
    do_check_inner: Callable[[], object]
    emit: EventEmitPort
    observe_check: Callable[[str], object]
    note_conclusion: Callable[[str], object]
    silent_state: Callable[[], tuple[bool, Any]]
    request_recover: Callable[[], object]
    demo: Callable[[], bool]
    run_check: Callable[[], dict[str, Any]]
    closing_error: type[BaseException]
    component_error: Callable[[Exception], str]
    worker_problem: Callable[[str], str]
    login_state: Callable[[], Any]
    build_event: Callable[[Any, Any, str, str], tuple[str, Any, dict[str, Any]]]
    last_check_fields: Callable[[dict[str, Any]], dict[str, Any]]
    auto_view: Callable[[bool], dict[str, Any]]
    log_event: LogSinkPort
    push_expired: Callable[[], object]
    post_json: Callable[[str, bytes], object]
    relay_state: Callable[[], RelayState]
    mark_bad: Callable[[], object]
    clear_staged: Callable[[], object]
    auto_snapshot: Callable[[], dict[str, Any]]


class LoginRecovery:
    def __init__(self, *, coordination: Any, lock: Any, ports: LoginRecoveryPorts) -> None:
        self._coordination = coordination
        self._lock = lock
        self._ports = ports
        # 最近一次 check 的四态结论：start_plan 的放行/拒绝只信它
        self.last_check: dict[str, Any] = {}
        # 去重期间又被要求刷新的标记：本轮收尾时补查一次，重登成功后的刷新
        # 不能被「已在检查」静默丢掉（只补一次，不排循环）
        self.check_again = False
        # 在途请求 ID：去重跳过时界面才能对上账（R11）
        self.check_request_id = ""
        self.check_last = {"request_id": "", "payload": None}
        self.relay_proc_tree = None
        # 最近一次自动登录发起时刻（单调钟）：成功/失败落盘日志时算整轮耗时
        self.auto_relogin_started_at: float | None = None
        self.relay_creds_source = ""
        self.pending_save: dict[str, str] | None = None
        self.once_creds_rejected = False
        # 登录失效推飞书：本次运行里校验过有效，之后变成失效才推；同一次失效只推一次
        self.login_seen_valid = False
        self.expiry_pushed = False
        # 同一段失效只落一次 login_expired_detected：检查每 60 秒一轮，不重复刷日志
        self.login_expired_logged = False
        # 上一次登录真实成功后由谁完成（auto_ocr / phone_manual）：只用于说明文案
        self.last_login_origin = ""

    def note_conclusion(self, conclusion):
        silent, reason = False, ""
        if conclusion == "expired":
            try:
                silent, reason = self._ports["silent_state"]()
            except Exception:  # noqa: BLE001 - 状态读取异常时不阻塞失效通知
                silent, reason = False, ""
        with self._lock:
            if conclusion == "valid":
                self.login_seen_valid = True
                self.expiry_pushed = False
                self.login_expired_logged = False
                return
            if conclusion != "expired":
                return
            first_expired = not self.login_expired_logged
            self.login_expired_logged = True
            # 具备自动重登条件时先交由自动重登恢复，失败后再推；不具备时照旧立刻推
            push = bool(self.login_seen_valid and not self.expiry_pushed and not silent)
            if push:
                self.expiry_pushed = True
        if first_expired:
            try:
                self._ports["log_event"]("login_expired_detected",
                                         silent="true" if silent else "false", reason=reason or "none")
            except Exception:  # noqa: BLE001 - 日志不阻碍失效通知
                pass
        if push:
            self._ports["push_expired"]()

    def claim_expired_push(self) -> bool:
        """占用本段失效的唯一一次飞书推送配额（登录恢复有效前不重复推）。"""
        with self._lock:
            if self.expiry_pushed:
                return False
            self.expiry_pushed = True
            return True

    def relay_finished(self):
        with self._lock:
            relay_tree = self.relay_proc_tree
            self.relay_proc_tree = None
            tree = None
            coord = self._coordination
            if relay_tree is not None and coord.proc_tree is relay_tree:
                tree = relay_tree
                coord.proc_tree = None
                if coord.proc is relay_tree.proc and coord.proc.poll() is not None:
                    coord.proc = None
            elif coord.proc is not None and coord.proc.poll() is not None:
                coord.proc = None
                tree = coord.proc_tree
                coord.proc_tree = None
            began = self.auto_relogin_started_at
        if tree is not None:
            tree.close()
        try:
            last = self._ports["relay_state"]()
        except Exception:
            last = {}
        state = str(last.get("state") or "")
        with self._lock:
            source = self.relay_creds_source
            if state != "success":
                self.pending_save = None
        if state == "failed" and last.get("safe_error") == "bad_password":
            self._bad_password(source)
        if last.get("origin") == "auto" and state in ("failed", "canceled"):
            self._ports["log_event"]("auto_relogin_failed", level="WARN",
                reason=str(last.get("safe_error") or state or "unknown"),
                failures=int(self._ports["auto_snapshot"]().get("failures") or 0),
                **({"elapsed_s": time.monotonic() - began} if began is not None else {}))
        elif last.get("origin") != "auto" and state in ("success", "failed", "canceled"):
            self._ports["log_event"]("relogin_manual_result", state=state,
                                     safe_error=str(last.get("safe_error") or ""))

    def _bad_password(self, source):
        if source == "saved":
            try:
                self._ports["mark_bad"]()
            except OSError:
                pass
            self._ports["emit"]("log", "保存的密码学校不认，自动登录已暂停；到设置里换成新密码。")
        else:
            self._ports["clear_staged"]()
            with self._lock:
                self.once_creds_rejected = True

    def push_expired(self, *, webhook, emit, post_json=None):
        """配了飞书机器人才推；消息只说失效和怎么办，不带账号。在后台线程里发，不拖界面。

        推送体放在这里，是因为「同一次失效只推一次」的判定本来就归本服务：
        note_conclusion 决定推不推，这里只负责怎么推。webhook 与 emit 由组合根注入；
        真正联网的那一步经 ports["post_json"] 走 infrastructure 适配器——应用层
        不 import urllib，也不自己决定超时与读多少响应。
        """
        if not webhook:
            return
        sender = post_json if post_json is not None else self._ports["post_json"]
        card = {
            "config": {"wide_screen_mode": True},
            "header": {"template": "orange",
                       "title": {"tag": "plain_text", "content": "登录已失效"}},
            "elements": [{"tag": "div", "text": {
                "tag": "lark_md", "content": "登录已失效，回电脑或手机上重新登录。"}}],
        }
        body = json.dumps({"msg_type": "interactive", "card": card},
                          ensure_ascii=False).encode("utf-8")

        def send() -> None:
            try:
                sender(webhook, body)
                emit("log", "登录失效已推送到飞书")
            except Exception as exc:  # noqa: BLE001 - 推送失败只记类别，不影响登录流程
                emit("log", "飞书推送失败：%s" % type(exc).__name__)

        threading.Thread(target=send, name="feishu-login-expired", daemon=True).start()

    def check(self, request_id=""):
        gate = self._ports["terms_gate"](request_id)
        if gate is not None:
            return dict(gate, queued=False)
        with self._lock:
            if self._coordination.closing:
                return {"ok": False, "queued": False, "request_id": request_id,
                        "text": "程序正在关闭，已取消本次检查"}
            if self._coordination.cancelling:
                return {"ok": False, "queued": False, "request_id": request_id,
                        "text": "正在取消报名，等它结束再刷新"}
            if self._coordination.checking:
                self.check_again = True
                answer = {"ok": True, "queued": True, "skipped": "已在检查登录态",
                          "request_id": self.check_request_id}
                if self.check_last.get("payload") and self.check_last.get("request_id") == self.check_request_id:
                    answer["result"] = self.check_last["payload"]
                return answer
            self._coordination.checking = True
            self.check_request_id = request_id or ""
        threading.Thread(target=self._ports["do_check"], daemon=True).start()
        return {"ok": True, "queued": True, "request_id": request_id}

    def do_check(self):
        try:
            self._ports["do_check_inner"]()
        except Exception as exc:  # noqa: BLE001 - 结论构造异常也必须收尾
            with self._lock:
                self.last_check = {"result": "unknown", "checked_at": time.time(), "runtime_error": ""}
            self._ports["emit"]("check", {"ok": False, "result": "unknown",
                                          "text": "检查登录态没跑完，请点「刷新」再试一次"})
            self._ports["emit"]("log", "[X] 检查收尾异常 %s: %s" % (type(exc).__name__, exc))
        finally:
            with self._lock:
                self._coordination.checking = False
                conclusion = self.last_check.get("result", "unknown")
                again = self.check_again and not self._coordination.closing
                self.check_again = False
                if again:
                    self._coordination.checking = True
            self._ports["observe_check"](conclusion)
            self._ports["note_conclusion"](conclusion)
            if conclusion == "expired" and self._ports["silent_state"]()[0]:
                self._ports["request_recover"]()
            if again:
                threading.Thread(target=self._ports["do_check"], daemon=True).start()

    def do_check_inner(self):
        if self._ports["demo"]():
            self.last_check = {"result": "demo", "checked_at": time.time(), "runtime_error": ""}
            self._ports["emit"]("check", {
                "ok": True, "result": "demo", "demo": True,
                "text": "演示模式：使用内存样例，不检查真实登录", "hours_left": None,
                "session_present": None, "session_expired": False, "saved_at": None,
                "estimated_expires_at": None, "reason": "", "hint": "",
                "clock": {"source": "http_date", "state": "unknown", "checked_at": None,
                          "offset_s": None, "uncertainty_s": None, "rtt_s": None,
                          "detail": "演示模式不做校时"}})
            return
        err_code = ""
        try:
            res = self._ports["run_check"]()
            code, out = res["code"], res["out"]
        except self._ports["closing_error"]:
            self._ports["emit"]("check", {"ok": False, "result": "unknown",
                                          "text": "程序正在关闭，本次检查已取消"})
            return
        except OSError as exc:
            err_code = self._ports["component_error"](exc)
            code = -1
            out = "[X] %s" % self._ports["worker_problem"](err_code)
            self._ports["emit"]("log", "[X] 组件诊断 %s：%s: %s" % (err_code, type(exc).__name__, exc))
        except Exception as exc:
            code = -1
            out = "[X] 检查登录态没跑完，请点「刷新」再试一次"
            self._ports["emit"]("log", "[X] 检查登录态异常 %s: %s" % (type(exc).__name__, exc))
        state = self._ports["login_state"]()
        result, _clock, payload = self._ports["build_event"](state, code, out, err_code)
        payload["estimate_reason"] = state.get("estimate_reason")
        self.last_check = {"result": result, "checked_at": time.time(), "runtime_error": err_code}
        payload = dict(payload, **self._ports["last_check_fields"](self.last_check))
        if result == "expired":
            silent, block = self._ports["silent_state"]()
            payload["recovering"] = silent
            payload["recover_block"] = block
        payload.update(self._ports["auto_view"](result == "expired"))
        self._ports["emit"]("check", payload)
