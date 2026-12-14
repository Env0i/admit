# -*- coding: utf-8 -*-
"""application 用例的内存替身测试：端口全注入，零文件/零进程/零网络。

覆盖：更新检查用例（fetch 端口）、check 事件整理（纯分类）、计划项归一化
（domain 纯策略经 application 边界暴露的形状）。

@author Env0i
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import json
import hashlib
import shutil
import zipfile
from pathlib import Path
from types import SimpleNamespace

LOCAL = Path(__file__).resolve().parents[2]
TESTS = Path(__file__).resolve().parents[1]
for _p in (str(LOCAL), str(TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from application.login import login_service  # noqa: E402
from application.schedule import schedule_service  # noqa: E402
from application.score import score_service  # noqa: E402
from application.desktop import (  # noqa: E402
    autostart_service, diagnostic_service, event_log, event_publisher, update_service)
from application.settings import feishu_settings  # noqa: E402
from composition import startup_background  # noqa: E402
from composition import wiring_autostart  # noqa: E402
from composition import wiring_login  # noqa: E402
from domain.desktop import autostart_rules, diagnostic_sanitizer  # noqa: E402
from domain.plan import plan_rules  # noqa: E402
from domain.plan import unfinished_plan  # noqa: E402
from domain.worker import log_events  # noqa: E402
from fixtures import busy_states  # noqa: E402
from fixtures.api_threads import PortSpy, stop_auto_relogin_on_cleanup  # noqa: E402
from fixtures.business_clock import OverridableClock  # noqa: E402
from infrastructure.clock import time_contract  # noqa: E402
from infrastructure.desktop import single_instance  # noqa: E402
from infrastructure.stores import unfinished_plan_store  # noqa: E402
from signup_plan import TaskSpec  # noqa: E402


class FakeState:
    """UpdateState 协议的内存替身：只记字段与事件。"""

    def __init__(self, closing: bool = False):
        self._lock = threading.Lock()
        self._closing = closing
        self._updating = True
        self._update_result = {"state": "old"}
        self._update_installer = {"name": "stale.exe"}
        self._update_installer_path = str(Path(tempfile.gettempdir()).resolve() / "stale.exe")
        self._update_cancelled = False
        self.events = []

    def is_closing(self):
        return self._closing

    def _emit(self, kind, payload):
        self.events.append((kind, payload))


class UpdateServiceTests(unittest.TestCase):
    def test_check_success_stores_installer_and_clears_old_download(self):
        state = FakeState()
        expected = {"state": "available", "latest_version": "1.2.0",
                    "installer": {"name": "a.exe"}}

        def fetch(current_version):
            self.assertEqual(current_version, "1.1.0")
            return expected

        update_service.run_check(state, "req-1", fetch=fetch,
                                 current_version="1.1.0", latest_url="https://x")
        self.assertEqual(state._update_result["request_id"], "req-1")
        self.assertEqual(state._update_installer["name"], "a.exe")
        self.assertEqual(state._update_installer_path, "", "旧产物必须作废")
        self.assertFalse(state._updating)
        self.assertEqual(state.events, [("update", state._update_result)])

    def test_check_crash_unlocks_and_reports_error_state(self):
        state = FakeState()

        def fetch(current_version):
            raise RuntimeError("boom")

        update_service.run_check(state, "req-2", fetch=fetch,
                                 current_version="1.1.0", latest_url="https://x")
        self.assertFalse(state._updating)
        self.assertEqual(state._update_result["state"], "error")
        self.assertEqual(state._update_result["error_code"], "unexpected_error")
        self.assertEqual(state._update_result["request_id"], "req-2")

    def test_closing_suppresses_update_event(self):
        state = FakeState(closing=True)
        update_service.run_check(state, "req-3", fetch=lambda v: {"state": "current"},
                                 current_version="1.1.0", latest_url="https://x")
        self.assertEqual(state.events, [], "关闭中不推事件（终态仍留档）")
        self.assertEqual(state._update_result["state"], "current")


class EventPublisherTests(unittest.TestCase):
    """事件出口：check/activities 补本轮请求 ID；手机缓冲总会收到；窗口在时才留终态快照并推给界面。"""

    def _publisher(self, window):
        seen = {"phone": [], "check": [], "list": []}
        ports = {
            "check_request_id": lambda: "rid-check",
            "list_request_id": lambda: "rid-list",
            "remember_check": seen["check"].append,
            "remember_list": seen["list"].append,
            "phone_relay_view": lambda: {"relay": "view"},
            "record_phone_event": lambda kind, payload: seen["phone"].append((kind, payload)),
            "window": lambda: window,
        }
        return event_publisher.EventPublisher(ports), seen

    def test_stamps_request_id_and_keeps_snapshot_only_with_window(self):
        class _Window:
            def __init__(self):
                self.js = []

            def evaluate_js(self, js):
                self.js.append(js)

        window = _Window()
        publisher, seen = self._publisher(window)
        publisher.emit("check", {"state": "valid"})
        publisher.emit("activities", {"items": [], "request_id": "own"})
        publisher.emit("phone_relogin", {"raw": 1})
        stamped = {"state": "valid", "request_id": "rid-check"}
        self.assertEqual(seen["phone"], [("check", stamped),
                                         ("activities", {"items": [], "request_id": "own"}),
                                         ("phone_relogin", {"relay": "view"})])
        self.assertEqual(seen["check"], [{"request_id": "rid-check", "payload": stamped}])
        self.assertEqual(seen["list"], [{"request_id": "own",
                                         "payload": {"items": [], "request_id": "own"}}])
        self.assertEqual(window.js[0], "window.onBackend && window.onBackend.check("
                                       '{"state": "valid", "request_id": "rid-check"})')
        self.assertEqual(len(window.js), 3)

        quiet, quiet_seen = self._publisher(None)
        quiet.emit("check", {"state": "valid"})
        self.assertEqual(quiet_seen["phone"], [("check", stamped)])
        self.assertEqual(quiet_seen["check"], [], "没有窗口时不留终态快照")

    def test_real_api_replays_the_last_list_result_to_a_merged_refresh(self):
        """真实接线：推给窗口的活动列表结果补上在途请求 ID、记进活动列表服务，合并在途的刷新能把它带回去。"""
        api = busy_states.build(self)
        api._desktop_window.window = SimpleNamespace(evaluate_js=lambda js: None)
        api._activity_list.request_id = "rid-1"
        api._events.emit("activities", {"items": [{"id": "act-1"}]})
        api._coord.listing = True
        self.addCleanup(setattr, api._coord, "listing", False)
        got = api.list_activities("rid-2")
        self.assertEqual((got["skipped"], got["request_id"], got.get("result")),
                         ("已经在拉活动列表", "rid-1", {"items": [{"id": "act-1"}], "request_id": "rid-1"}))

    def test_real_api_replays_the_last_check_result_to_a_merged_check(self):
        """真实接线：推给窗口的登录检查结论补上在途请求 ID、记进登录服务，合并在途的检查能把它带回去。"""
        api = busy_states.build(self)
        api._desktop_window.window = SimpleNamespace(evaluate_js=lambda js: None)
        api._login_recovery.check_request_id = "rid-c"
        api._events.emit("check", {"state": "valid"})
        api._coord.checking = True
        self.addCleanup(setattr, api._coord, "checking", False)
        got = api.check("rid-2")
        self.assertEqual((got["skipped"], got["request_id"], got.get("result")),
                         ("已在检查登录态", "rid-c", {"state": "valid", "request_id": "rid-c"}))


class EventLogTests(unittest.TestCase):
    """日志出口：演示模式不写；学校时间取不到就退回本机时间；时间戳后接与 worker 同源的事件行。"""

    def _log(self, *, demo=False, school_time=lambda: "2026-12-09 10:00:00"):
        lines = []
        ports = {"demo": lambda: demo, "school_time": school_time,
                 "local_time": lambda: "LOCAL", "append_line": lines.append}
        return event_log.EventLog(ports), lines

    def test_writes_stamped_line_falls_back_and_stays_silent_in_demo(self):
        log, lines = self._log()
        log.write("auto_relogin_backoff", retry_in_s=30)
        self.assertEqual(lines, ["2026-12-09 10:00:00 " + log_events.format_event_line(
            "auto_relogin_backoff", "auto_relogin", level="INFO", fields={"retry_in_s": 30})])

        def broken():
            raise RuntimeError("clock unavailable")

        fallback, fallback_lines = self._log(school_time=broken)
        fallback.write("version_sweep", level="WARN", failed=2)
        self.assertEqual(fallback_lines, ["LOCAL " + log_events.format_event_line(
            "version_sweep", "auto_relogin", level="WARN", fields={"failed": 2})])

        demo, demo_lines = self._log(demo=True)
        demo.write("auto_relogin_backoff")
        self.assertEqual(demo_lines, [], "演示模式完全离线，不写日志")


class LoginServiceTests(unittest.TestCase):
    def test_build_check_event_carries_frozen_fields(self):
        state = {"session_present": True, "session_expired": False,
                 "hours_left": 12.5, "saved_at": "2026-10-29 08:00:00",
                 "estimated_expires_at": 1793016000.0}
        result, clock, payload = login_service.build_check_event(
            state, 1, "[X] 登录态已失效 code:4001\n请重新登录", "")
        self.assertEqual(result, "expired")
        self.assertEqual(payload["hint"], "login")
        self.assertEqual(payload["hours_left"], 12.5)
        self.assertTrue(payload["session_present"])
        self.assertFalse(payload["session_expired"])
        self.assertEqual(payload["clock"]["state"], "unknown")

    def test_done_result_login_only_needs_exit_code(self):
        self.assertEqual(login_service.done_result("login", 0, ["无关行"]), (True, ""))
        ok, reason = login_service.done_result("login", 3, ["[X] 没登录"])
        self.assertFalse(ok)
        self.assertEqual(reason, "没登录")


class PlanRulesTests(unittest.TestCase):
    def test_normalize_rejects_duplicate_ids(self):
        items = [{"id": "a1"}, {"id": "a1"}]
        normalized, error = plan_rules.normalize_plan_items(items, {"a1": {"id": "a1"}}, 0)
        self.assertIsNone(normalized)
        self.assertEqual(error["errors"][0]["kind"], "duplicate_id")

    def test_merge_keeps_local_confirm_within_window(self):
        prev = {"a1": {"signed": True, "signed_source": "plan_success",
                       "signed_confirmed_at": 100.0}}
        merged = plan_rules.merge_list_activities(
            [{"id": "a1", "signed": False}], prev, now=160.0, window_s=120.0)
        self.assertTrue(merged[0]["signed"])
        self.assertTrue(merged[0]["sync_pending"])

    def test_merge_drops_local_confirm_after_window(self):
        prev = {"a1": {"signed": True, "signed_source": "plan_success",
                       "signed_confirmed_at": 100.0}}
        merged = plan_rules.merge_list_activities(
            [{"id": "a1", "signed": False}], prev, now=300.0, window_s=120.0)
        self.assertFalse(merged[0]["signed"])

    def test_fallback_exit_without_done_line_keeps_attempts_seen(self):
        """worker 无终态行自然退出：进度行已见的提交次数必须保留（不归零）。

        与取消分支、supervised 分支同一口径：发过几次就如实记几次，
        界面的「已提交 N 次」不得在收尾时消失。
        """
        spec = TaskSpec("t1", "a1", "测试活动", "2026-10-25 10:00:00",
                        "2026-10-25 12:00:00", "2026-10-25 13:00:00")
        result = plan_rules.classify_task_stop(
            spec, 2, ["[i] 第 1 次提交：已发起", "[i] 第 2 次提交：已发起",
                      "[X] 没抢到：名额已满"],
            canceled=False, supervised_fired=False, stop={}, attempts_seen=2,
            epoch_of=lambda text: 0.0)
        self.assertEqual(result["attempts"], 2)

    def test_annotate_reserved_conflict_passthrough_returns_same_object(self):
        """无有效占位、非 dict 载荷或错误未命中占位时，必须原样返回同一个对象。"""
        unmatched = {
            "ok": False, "text": "原提示",
            "errors": [
                "non-dict",
                {"kind": "signed_activity_overlap",
                 "signed": {"activity_id": "s1", "name": "已报活动"},
                 "overlaps": [{"signed": {"activity_id": "s2", "name": "另一已报"}}]},
                {"kind": "signed_activity_time_unknown",
                 "activities": [{"activity_id": "s3", "name": "缺时间"}]},
            ],
        }
        cases = [
            ("空占位列表", {"ok": False, "errors": []}, []),
            ("占位行仅含空编号与非dict", unmatched, ["bad", {}, {"id": ""}, {"activity_id": ""}]),
            ("载荷不是dict_None", None, [{"id": "r1"}]),
            ("载荷不是dict_列表", ["raw"], [{"id": "r1"}]),
            ("错误均未命中占位", unmatched, [{"id": "r9"}, {"activity_id": "r10"}]),
        ]
        for label, payload, reserved in cases:
            with self.subTest(case=label):
                got = plan_rules.annotate_reserved_conflict(payload, reserved)
                self.assertIs(got, payload)

    def test_annotate_reserved_conflict_marks_hits_without_mutating_input(self):
        """命中占位时按错误类型打 reserved=True、改写提示句，且不原地修改入参。"""
        cases = [
            ("signed命中且缺overlaps补空列表",
             {"ok": False, "text": "原提示",
              "errors": [{"kind": "signed_activity_overlap",
                          "signed": {"activity_id": "r1", "name": "占位甲"}}]},
             [{"id": "r1"}],
             "和规则已选的「占位甲」撞时间：先在列表或计划栏里撤掉它",
             lambda out: (
                 self.assertTrue(out["errors"][0]["signed"]["reserved"]),
                 self.assertEqual(out["errors"][0]["overlaps"], []))),
            ("overlaps里的signed命中",
             {"ok": False, "text": "原提示",
              "errors": [{"kind": "signed_activity_overlap",
                          "signed": {"activity_id": "s1", "name": "普通已报"},
                          "overlaps": ["keep-raw",
                                       {"signed": {"activity_id": "s1", "name": "普通已报"}},
                                       {"signed": {"activity_id": "r2", "name": "占位乙"}}]}]},
             [{"activity_id": "r2"}],
             "和规则已选的「占位乙」撞时间：先在列表或计划栏里撤掉它",
             lambda out: (
                 self.assertNotIn("reserved", out["errors"][0]["signed"]),
                 self.assertEqual(out["errors"][0]["overlaps"][0], "keep-raw"),
                 self.assertNotIn("reserved", out["errors"][0]["overlaps"][1]["signed"]),
                 self.assertTrue(out["errors"][0]["overlaps"][2]["signed"]["reserved"]))),
            ("time_unknown的activities命中",
             {"ok": False, "text": "原提示",
              "errors": [{"kind": "signed_activity_time_unknown",
                          "activities": [{"activity_id": "s1", "name": "普通"},
                                         {"activity_id": "r3", "name": "占位丙"}]}]},
             [{"id": "r3"}],
             "和规则已选的「占位丙」撞时间：先在列表或计划栏里撤掉它",
             lambda out: (
                 self.assertNotIn("reserved", out["errors"][0]["activities"][0]),
                 self.assertTrue(out["errors"][0]["activities"][1]["reserved"]))),
        ]
        for label, payload, reserved, expect_text, check in cases:
            with self.subTest(case=label):
                before = json.dumps(payload, sort_keys=True, ensure_ascii=False)
                out = plan_rules.annotate_reserved_conflict(payload, reserved)
                self.assertIsNot(out, payload)
                self.assertEqual(out["text"], expect_text)
                check(out)
                self.assertEqual(json.dumps(payload, sort_keys=True, ensure_ascii=False), before)

    def test_annotate_reserved_conflict_first_hit_name_and_empty_name_fallback(self):
        """多处命中只取首个名称、名称为空回退「活动」，且忽略空编号与非 dict 占位行。"""
        cases = [
            ("多处命中只取第一个名字",
             {"ok": False, "text": "原提示",
              "errors": [
                  {"kind": "signed_activity_overlap",
                   "signed": {"activity_id": "r1", "name": "首场"},
                   "overlaps": [{"signed": {"activity_id": "r2", "name": "次场"}}]},
                  {"kind": "signed_activity_time_unknown",
                   "activities": [{"activity_id": "r3", "name": "第三场"}]}]},
             ["bad", {"id": ""}, {"id": "r1"}, {"activity_id": "r2"}, {"id": "r3"}],
             "和规则已选的「首场」撞时间：先在列表或计划栏里撤掉它"),
            ("命中名字为空回退活动",
             {"ok": False, "text": "原提示",
              "errors": [{"kind": "signed_activity_time_unknown",
                          "activities": [{"activity_id": "r4", "name": ""}]}]},
             [None, {"activity_id": ""}, {"activity_id": "r4"}],
             "和规则已选的「活动」撞时间：先在列表或计划栏里撤掉它"),
        ]
        for label, payload, reserved, expect_text in cases:
            with self.subTest(case=label):
                out = plan_rules.annotate_reserved_conflict(payload, reserved)
                self.assertEqual(out["text"], expect_text)


class FakePhoneService:
    """手机监听的内存替身：只记「用什么参数开、用什么语义关」。"""

    def __init__(self):
        self.start_calls = []
        self.stop_calls = []
        self.running = False
        self.live = False
        self.paired = 0

    def paired_count(self):
        return self.paired

    def has_live_session(self):
        return self.live

    def link_status(self):
        if not self.running:
            return {"link": "off", "last_contact_ago_s": None}
        return {"link": "waiting", "last_contact_ago_s": None}

    def start(self, host="127.0.0.1", port=0, public_host="", public_scheme="http",
              persistent_device=False):
        self.start_calls.append({"host": host, "public_host": public_host,
                                 "persistent_device": persistent_device})
        self.running = True
        return {"ok": True, "address": "http://%s:8765/" % host}

    def is_running(self):
        return self.running

    def address(self):
        return "http://100.64.0.9:8765/" if self.running else ""

    def current_pair_code(self):
        return "123456" if self.running else ""

    def pair_code_status(self):
        return {"code": self.current_pair_code(), "expires_in": 300,
                "seq": 1, "reason": "started"}

    def record_event(self, kind, payload):
        self.events = getattr(self, "events", [])
        self.events.append((kind, payload))

    def stop(self, revoke_devices=True):
        self.stop_calls.append({"revoke_devices": revoke_devices})
        self.running = False
        return {"ok": True}

    def shutdown(self, preserve_devices=True):
        self.stop_calls.append({"preserve_devices": preserve_devices})
        self.running = False
        return {"ok": True}

    def set_public_url(self, url=""):
        self.public_url = str(url or "")


class FakeCloudflareTunnel:
    """CloudflareTunnel 的内存替身：exited 只报一次，之后只能读到 stopped。

    真实的 status() 读到已经退出的子进程后就把句柄和地址清掉，下一次只剩 stopped；
    替身照抄这个语义，测试才能证明「退出提示得自己存下来」。
    """

    def __init__(self, executable="C:/pkg/bin/cloudflared.exe", state="stopped",
                 public_url="https://old.trycloudflare.com"):
        self.executable = executable
        self.state = state
        self.public_url = public_url
        self.status_calls = 0
        self.stop_calls = 0
        self.start_calls = []
        self.start_result = {"ok": True, "url": "https://fresh.trycloudflare.com"}
        # H1：非 None 时 stop() 按它返回（模拟进程停不下来），状态与地址保持不变
        self.stop_result = None

    def status(self):
        self.status_calls += 1
        if self.state == "exited":
            self.state = "stopped"
            self.public_url = ""
            return {"running": False, "public_url": "", "state": "exited",
                    "error": "tunnel_exited",
                    "text": "Cloudflare 隧道已退出，重新开启会得到新地址。",
                    "temporary": True, "restart_requires_pairing": True}
        if self.state == "running":
            return {"running": True, "public_url": self.public_url,
                    "state": "running", "temporary": True,
                    "restart_requires_pairing": True}
        return {"running": False, "public_url": "", "state": "stopped",
                "temporary": True, "restart_requires_pairing": True}

    def start(self, local_url, timeout_s=20.0):
        self.start_calls.append(str(local_url))
        if not self.executable:
            return {"ok": False, "error": "cloudflared_missing"}
        self.state = "running"
        self.public_url = str(self.start_result.get("url") or "")
        return dict(self.start_result)

    def stop(self):
        self.stop_calls += 1
        if self.stop_result is not None:
            return dict(self.stop_result)
        self.state = "stopped"
        self.public_url = ""
        return {"ok": True}


class PhoneChannelPreferenceTests(unittest.TestCase):
    """通道偏好 × 探测结果矩阵：只恢复 Tailscale，绝不自动开 Cloudflare。"""

    def setUp(self):
        import json
        import shutil
        import tempfile
        from unittest import mock

        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app
        self.json = json
        tmp = tempfile.mkdtemp(prefix="campus-phone-prefs-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.prefs_path = Path(tmp) / "ui.json"
        for patch in (
            mock.patch.object(local_app, "PREFS", self.prefs_path),
            mock.patch.object(local_app, "DEMO", True),
            mock.patch.object(local_app, "DEVICE_FILE", Path(tmp) / "devices.json"),
            # 功能是否已安装不是本类要测的边界，按已安装处理
            mock.patch.object(local_app._advanced_features, "feature_ready",
                              lambda *a, **k: True),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.emit_spy = PortSpy()
        self.clock = OverridableClock(local_app._UnavailableClock())
        self.api = stop_auto_relogin_on_cleanup(
            self, local_app.Api(clock=self.clock, emit=self.emit_spy))
        self.api._phone = FakePhoneService()

    def _tray_starts(self, ok):
        """托盘图标替身：start() 按 ok 回答能不能建起来；通知与停止什么都不做。"""
        tray = SimpleNamespace(start=lambda: ok, notify=lambda *a: None, stop=lambda: None)
        patch = mock.patch.object(self.local_app, "make_tray_icon", lambda **kwargs: tray)
        patch.start()
        self.addCleanup(patch.stop)

    def _connect_tailscale(self, *, available=True, error="", state="connected"):
        from unittest import mock

        self.api._endpoint = {"available": available, "error": error, "state": state,
                              "bind_host": "100.64.0.9" if available else "",
                              "addresses": ["100.64.0.9"] if available else [],
                              "magicdns": "pc.tail.ts.net" if available else "",
                              "public_host": "pc.tail.ts.net" if available else "",
                              "text": "已找到 Tailscale 远程地址" if available else "没装"}
        patch = mock.patch.object(self.local_app._tunnel_manager, "tailscale_endpoint",
                                  lambda *a, **k: dict(self.api._endpoint))
        patch.start()
        self.addCleanup(patch.stop)

    def _prefs_block(self):
        data = self.json.loads(self.prefs_path.read_text(encoding="utf-8"))
        return data.get("phone_access", {})

    # ---------- 关窗三选 ----------
    def test_close_action_defaults_to_ask(self):
        resolve = self.local_app.resolve_close_action
        self.assertEqual(resolve({}, False), "ask")
        self.assertEqual(resolve({"window": {"close_action": "minimize"}}, False), "minimize")
        self.assertEqual(resolve({"window": {"close_action": "exit"}}, False), "exit")
        self.assertEqual(resolve({"window": {"close_action": "hide"}}, False), "hide")
        # 脏值按 ask，不要照着一个不认识的词去关窗
        self.assertEqual(resolve({"window": {"close_action": "nuke"}}, False), "ask")
        self.assertEqual(resolve({"window": "broken"}, False), "ask")
        # 计划在跑时必须先问，哪怕用户勾过「以后都这样」
        self.assertEqual(resolve({"window": {"close_action": "exit"}}, True), "ask")

    def test_plan_active_for_close_tracks_running_plan(self):
        class _Plan:
            def __init__(self, status):
                self.status = status

            def published_status(self):
                return self.status

        self.assertFalse(self.api.plan_active_for_close())
        self.api._plan_manager.plan = _Plan("running")
        self.assertTrue(self.api.plan_active_for_close())
        self.api._plan_manager.plan = _Plan("ready")
        self.assertTrue(self.api.plan_active_for_close())
        self.api._plan_manager.plan = _Plan("done")
        self.assertFalse(self.api.plan_active_for_close())

    def test_request_close_rejects_unknown_action(self):
        result = self.api.request_window_close("launch_missiles")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "bad_action")

    def test_request_close_remembers_choice_and_minimizes(self):
        window = mock.Mock()
        window.minimize = mock.Mock()
        window.destroy = mock.Mock()
        self.api._desktop_window.window = window
        result = self.api.request_window_close("remember_minimize")
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["remembered"])
        window.minimize.assert_called_once()
        window.destroy.assert_not_called()
        self.assertEqual(self.json.loads(self.prefs_path.read_text(encoding="utf-8"))
                         ["window"]["close_action"], "minimize")
        # 记住之后：下一次点 X 直接最小化，不再问
        self.assertEqual(self.local_app.resolve_close_action(
            self.local_app.load_prefs(), False), "minimize")

    def test_request_close_remembers_hide_and_keeps_running(self):
        """「隐藏到后台」：窗口 hide 掉、记住偏好、绝不 destroy（进程要继续跑）。"""
        window = mock.Mock()
        window.hide = mock.Mock()
        window.minimize = mock.Mock()
        window.destroy = mock.Mock()
        self.api._desktop_window.window = window
        # 托盘建不起来也不能算保存失败：手机页还连着，照样能从手机叫回界面
        self._tray_starts(False)
        self.api._phone.live = True
        result = self.api.request_window_close("remember_hide")
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["remembered"])
        self.assertTrue(result.get("hidden"))
        self.assertFalse(result.get("tray"), "托盘没建起来要如实告诉界面")
        window.hide.assert_called_once()
        window.destroy.assert_not_called()
        window.minimize.assert_not_called()
        self.assertTrue(self.api._desktop_window.close_approved is False,
                        "隐藏不是退出，关闭标记必须保持 False")
        self.assertEqual(self.json.loads(self.prefs_path.read_text(encoding="utf-8"))
                         ["window"]["close_action"], "hide")
        # 记住之后：下一次点 X 直接隐藏，不再问
        self.assertEqual(self.local_app.resolve_close_action(
            self.local_app.load_prefs(), False), "hide")

    def test_hide_is_refused_when_nothing_can_call_the_window_back(self):
        """托盘没有、手机也没连着：藏起来就再也叫不回来，宁可不藏。"""
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(False)
        self.api._phone.live = False
        result = self.api.hide_window()
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"], "hide_unavailable")
        window.hide.assert_not_called()
        self.assertNotIn("hidden", result, "没隐藏就不要回一个「已隐藏」的字段")

    def test_remembered_hide_is_refused_the_same_way(self):
        """记住偏好只省一次询问，不改「能不能藏」：门禁照样先过。"""
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(False)
        result = self.api.request_window_close("remember_hide")
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"], "hide_unavailable")
        window.hide.assert_not_called()
        self.assertFalse(self.api._desktop_window.close_approved, "拒绝隐藏不是退出")
        self.assertFalse(self.prefs_path.exists(),
                         "隐藏没成功就不能把「以后都隐藏」写进偏好")

    def test_refused_hide_keeps_the_previous_preference(self):
        """用户本来记的是最小化：这次隐藏被拒，不能顺手把偏好改成 hide。"""
        self.prefs_path.write_text(
            self.json.dumps({"window": {"close_action": "minimize"}}),
            encoding="utf-8")
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(False)
        result = self.api.request_window_close("remember_hide")
        self.assertFalse(result["ok"], result)
        self.assertEqual(self._prefs_block_window().get("close_action"), "minimize")

    def test_hide_succeeds_even_when_the_preference_cannot_be_saved(self):
        """已经藏起来了就别再翻回来：只是这次没记住，要说清楚。"""
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(True)
        with mock.patch.object(self.local_app, "update_prefs", lambda *a, **k: False):
            result = self.api.request_window_close("remember_hide")
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["hidden"])
        self.assertFalse(result["remembered"], "没写成功就不能说记住了")
        self.assertTrue(result["text"], "要告诉用户这次没记住")
        window.hide.assert_called_once()

    def _prefs_block_window(self):
        """只读 window 段；文件不存在时返回空 dict。"""
        if not self.prefs_path.exists():
            return {}
        data = self.json.loads(self.prefs_path.read_text(encoding="utf-8"))
        return data.get("window", {})

    def test_tray_alone_is_enough_to_hide(self):
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(True)
        self.api._phone.live = False
        result = self.api.hide_window()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["hidden"])
        window.hide.assert_called_once()

    def test_request_close_exit_marks_approved_before_destroy(self):
        seen = {}
        api = self.api

        class _Window:
            def minimize(self):
                raise AssertionError("exit 不该走最小化")

            def destroy(self):
                seen["approved"] = api._desktop_window.close_approved

        self.api._desktop_window.window = _Window()
        result = self.api.request_window_close("exit")
        self.assertTrue(result["ok"], result)
        self.assertTrue(seen.get("approved"), "必须先把关闭标记置位，closing 才会放行")

    def test_ask_window_close_pushes_the_dialog_event(self):
        events = []
        self.emit_spy.target = lambda kind, payload: events.append((kind, dict(payload)))
        result = self.api.ask_window_close()
        self.assertTrue(result["ok"])
        self.assertEqual(events[0][0], "window_close_ask")
        self.assertEqual(events[0][1]["default_action"], "ask")

    # ---------- 关窗问询的计划负担（BE1）与隐藏通知（BE2，c3-dialogs-gap） ----------
    class _PlanStub:
        """PlanCoordinator 的只读替身：_close_plan_burden 只读 snapshot()，不新造状态。"""

        def __init__(self, tasks):
            self.tasks = tasks

        def snapshot(self):
            return {"plan_id": "p-stub", "status": "running", "tasks": self.tasks}

    def test_close_burden_counts_waiting_and_formats_next_batch(self):
        """BE1：waiting_count 只数 queued/waiting；next_batch_at 是最近一批的北京时间 HH:MM:SS。"""
        self.api._plan_manager.plan = self._PlanStub([
            {"task_id": "t1", "status": "waiting", "sign_start": "2026-11-08 14:30:00"},
            {"task_id": "t2", "status": "queued", "sign_start": "2026-11-09 09:00:00"},
            {"task_id": "t3", "status": "success", "sign_start": "2026-11-08 10:00:00"},
            {"task_id": "t4", "status": "submitting", "sign_start": "2026-11-08 10:00:00"},
        ])
        with self.clock.override(ready=True):
            burden = self.api._close_plan_burden()
        self.assertEqual(burden["waiting_count"], 2, "已终态与正在提交的都不算「还没提交」")
        self.assertEqual(burden["next_batch_at"], "14:30:00")

    def test_close_burden_empty_without_clock_or_batch(self):
        """BE1：钟不可用、批次时刻读不到、没有计划——next_batch_at 一律空串。"""
        self.api._plan_manager.plan = self._PlanStub([
            {"task_id": "t1", "status": "waiting", "sign_start": "不是时间"},
        ])
        with self.clock.override(ready=False):
            self.assertEqual(self.api._close_plan_burden(),
                             {"waiting_count": 1, "next_batch_at": ""})
        with self.clock.override(ready=True):
            self.assertEqual(self.api._close_plan_burden(),
                             {"waiting_count": 1, "next_batch_at": ""})
        self.api._plan_manager.plan = None
        self.assertEqual(self.api._close_plan_burden(),
                         {"waiting_count": 0, "next_batch_at": ""})

    def test_ask_window_close_keeps_old_fields_and_adds_burden(self):
        """BE1 只增不改：旧字段原样在场，waiting_count/next_batch_at 随载荷出去。"""
        events = []
        self.emit_spy.target = lambda kind, payload: events.append((kind, dict(payload)))
        self._tray_starts(False)
        self.api._plan_manager.plan = self._PlanStub([
            {"task_id": "t1", "status": "waiting", "sign_start": "2026-11-08 14:30:00"},
        ])
        with self.clock.override(ready=True):
            result = self.api.ask_window_close()
        self.assertTrue(result["ok"])
        self.assertEqual(events[0][0], "window_close_ask")
        payload = events[0][1]
        # 旧字段与旧结论不回归（只补不删）
        self.assertEqual(payload["default_action"], "ask")
        for key in ("plan_running", "tray_ok", "phone_running", "phone_live"):
            self.assertIn(key, payload)
        self.assertEqual(payload["waiting_count"], 1)
        self.assertEqual(payload["next_batch_at"], "14:30:00")

    def test_hide_window_notifies_the_tray_once(self):
        """BE2：隐藏成功恰弹一次托盘通知，标题与正文逐字（CW10）。"""
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(True)
        notifies = []

        class _Tray:
            def notify(self, title, text):
                notifies.append((title, text))

        self.api._desktop_window.tray = _Tray()
        result = self.api.hide_window()
        self.assertTrue(result["ok"], result)
        self.assertEqual(notifies, [("窗口已隐藏，工具在后台运行",
                                     "报名计划照常运行。点右下角托盘图标回来，"
                                     "也可以在手机页点“显示电脑窗口”。")])

    def test_hide_window_without_tray_skips_the_notice(self):
        """BE2：托盘没建起来（_tray 为 None）不弹也不抛，隐藏照常成功。"""
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(False)
        self.api._phone.live = True
        self.api._desktop_window.tray = None
        result = self.api.hide_window()
        self.assertTrue(result["ok"], result)
        self.assertFalse(result["tray"], "托盘没建起来要如实告诉界面")

    def test_hide_window_survives_a_failing_tray_notify(self):
        """BE2：notify 抛错只吞掉，不影响隐藏结果与返回值。"""
        window = mock.Mock()
        window.hide = mock.Mock()
        self.api._desktop_window.window = window
        self._tray_starts(True)

        class _BadTray:
            def notify(self, title, text):
                raise RuntimeError("tray gone")

        self.api._desktop_window.tray = _BadTray()
        result = self.api.hide_window()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["hidden"])
        window.hide.assert_called_once()

    def test_tailscale_preference_records_autostart(self):
        result = self.api.set_phone_access_preferences("tailscale")
        self.assertTrue(result["ok"])
        self.assertEqual(result["preferred_channel"], "tailscale")
        self.assertTrue(result["tailscale_autostart"])
        self.assertEqual(self._prefs_block()["preferred_channel"], "tailscale")

    def test_tailscale_restore_starts_persistent_entry(self):
        self.api.set_phone_access_preferences("tailscale")
        self._connect_tailscale()
        result = self.api.restore_phone_access()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result.get("restored"))
        self.assertEqual(len(self.api._phone.start_calls), 1)
        call = self.api._phone.start_calls[0]
        self.assertEqual(call["host"], "100.64.0.9", "必须绑 Tailscale 地址而不是回环")
        self.assertEqual(call["public_host"], "pc.tail.ts.net", "优先 MagicDNS 固定名")
        self.assertTrue(call["persistent_device"], "Tailscale 才允许设备信任")

    def test_missing_tailscale_blocks_restore(self):
        self.api.set_phone_access_preferences("tailscale")
        self._connect_tailscale(available=False, error="tailscale_missing", state="missing")
        result = self.api.restore_phone_access()
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "tailscale_missing")
        self.assertEqual(self.api._phone.start_calls, [], "没装就不该尝试监听")

    def test_cloudflare_preference_never_autostarts(self):
        result = self.api.set_phone_access_preferences("cloudflare")
        self.assertTrue(result["ok"])
        self.assertFalse(result["tailscale_autostart"])
        self._connect_tailscale()
        restored = self.api.restore_phone_access()
        self.assertFalse(restored["ok"])
        self.assertEqual(restored["error"], "not_configured")
        self.assertEqual(self.api._phone.start_calls, [])

    def test_manual_close_clears_autostart_but_keeps_channel(self):
        self.api.set_phone_access_preferences("tailscale")
        self.api._phone.running = True
        self.api._stop_phone_access()
        block = self._prefs_block()
        self.assertEqual(block["preferred_channel"], "tailscale")
        self.assertFalse(block["tailscale_autostart"], "手动关闭后不再自动恢复")
        self.assertTrue(self.api._phone.stop_calls[-1]["revoke_devices"],
                        "手动关闭必须撤销设备信任")

    def _stuck_cloudflare_phone(self):
        """H1：Cloudflare 通道在跑，但隧道进程停不下来（stop 返回 tunnel_stop_failed）。"""
        tunnel = FakeCloudflareTunnel(state="running")
        tunnel.stop_result = {"ok": False, "error": "tunnel_stop_failed",
                              "text": "Cloudflare 隧道仍在运行，请重试关闭。"}
        self._cloudflare_phone(tunnel)
        events = []
        self.emit_spy.target = lambda kind, payload: events.append((kind, payload))
        return tunnel, events

    def test_stop_phone_access_reports_a_tunnel_that_would_not_stop(self):
        """H1：隧道没停下，不能写「手机访问已关闭」，要把失败结果交给界面并留一条运行记录；手机入口仍照常关掉。"""
        tunnel, events = self._stuck_cloudflare_phone()
        result = self.api.stop_phone_access()
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"], "tunnel_stop_failed")
        self.assertTrue(result.get("text"), "界面要有一句能显示的原因")
        self.assertEqual(result["text"], "手机入口已停止，但 Cloudflare 隧道没能关闭，请重试关闭。")
        logs = [payload for kind, payload in events if kind == "log"]
        self.assertNotIn("手机访问已关闭", logs, "隧道还在就不能说已关闭")
        self.assertIn("Cloudflare 隧道没能关闭，请重试", logs)
        self.assertIn(result["text"], logs, "运行记录写的是同一句如实说明")
        self.assertEqual(tunnel.stop_calls, 1)
        # 隧道停不下也要关手机入口并撤销会话，隧道后面没有东西可转发
        self.assertTrue(self.api._phone.stop_calls[-1]["revoke_devices"])
        self.assertFalse(self.api._phone.running)
        self.assertEqual(self.api._phone_controller.channel, "")
        # 重试安全：phone.stop 幂等，隧道再停一次成功后照常写已关闭
        tunnel.stop_result = None
        again = self.api.stop_phone_access()
        self.assertTrue(again["ok"], again)
        self.assertEqual(tunnel.stop_calls, 2)
        self.assertIn(("log", "手机访问已关闭"), events)

    def test_stop_phone_access_still_closes_normally_when_the_tunnel_stops(self):
        """H1 守卫：隧道正常停下时仍写「手机访问已关闭」，结果沿用 phone.stop 的返回。"""
        tunnel = FakeCloudflareTunnel(state="running")
        self._cloudflare_phone(tunnel)
        events = []
        self.emit_spy.target = lambda kind, payload: events.append((kind, payload))
        result = self.api.stop_phone_access()
        self.assertTrue(result["ok"], result)
        self.assertIn(("log", "手机访问已关闭"), events)
        self.assertEqual(self.api._phone_controller.channel, "")

    def test_component_swap_is_refused_while_the_tunnel_would_not_stop(self):
        """H1：换包前隧道停不下，抛出组件占用错误且不继续换包（单包与成组两个入口）。"""
        from unittest import mock

        tunnel, _events = self._stuck_cloudflare_phone()
        packages = self.local_app._component_packages
        with mock.patch.object(packages, "install") as install,                 mock.patch.object(packages, "commit_artifact_group") as commit:
            with self.assertRaises(packages.PackageError) as raised:
                self.api._install_downloaded_component("a.zip", "phone_control")
            self.assertEqual(raised.exception.args[0], "component_in_use")
            with self.assertRaises(packages.PackageError) as raised:
                self.api._commit_downloaded_component_group("phone_control", [])
            self.assertEqual(raised.exception.args[0], "component_in_use")
            install.assert_not_called()
            commit.assert_not_called()
        self.assertEqual(tunnel.stop_calls, 2)

    def test_component_swap_clears_the_phone_channel_once_the_tunnel_stops(self):
        """换包前隧道正常停下：关掉手机入口并清空通道，界面不再显示已不存在的 Cloudflare 通道。"""
        from unittest import mock

        self._cloudflare_phone(FakeCloudflareTunnel(state="running"))
        packages = self.local_app._component_packages
        with mock.patch.object(packages, "install"):
            self.api._install_downloaded_component("a.zip", "phone_control")
        self.assertEqual(self.api._phone_controller.channel, "")

    def test_bad_channel_is_rejected_without_writing(self):
        result = self.api.set_phone_access_preferences("lan")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "bad_channel")
        self.assertFalse(self.prefs_path.exists(), "非法通道不得落盘")

    # ---------- Cloudflare 生命周期对账 ----------

    def _cloudflare_phone(self, tunnel):
        """把 Api 摆成「Cloudflare 通道正在跑」的样子，隧道换成注入的替身。"""
        self.api._cloudflare = tunnel
        self.api._phone_controller.channel = "cloudflare"
        self.api._phone.running = True
        self.api._phone.live = True
        # Tailscale 探测会真的起子进程：这里固定成不可用
        self._connect_tailscale(available=False, error="tailscale_missing",
                                state="missing")

    def test_cloudflare_exit_is_reconciled_on_the_first_state_read(self):
        tunnel = FakeCloudflareTunnel(state="exited")
        self._cloudflare_phone(tunnel)
        state = self.api.phone_access_state()
        self.assertFalse(state["running"], "隧道没了就不能还说自己开着")
        self.assertEqual(state["address"], "", "旧地址已经不可能连上了")
        self.assertEqual(state["qr"], "", "不能把旧二维码留在界面上")
        self.assertEqual(state["channel"], "")
        self.assertFalse(self.api._phone.running, "手机服务必须停下，不能再占着端口")
        self.assertEqual(len(self.api._phone.stop_calls), 1)
        self.assertTrue(self.api._phone.stop_calls[0]["revoke_devices"],
                        "通道失效要撤销当前会话，不能让旧 cookie 继续可用")
        cloudflare = state["advanced"]["channels"]["cloudflare"]
        self.assertEqual(cloudflare["state"], "exited")
        self.assertEqual(cloudflare["error"], "tunnel_exited")
        self.assertTrue(cloudflare["text"], "至少要说清发生了什么")
        self.assertTrue(cloudflare["available"],
                        "组件还在，通道仍可重新开启；只是这次进程退出了")

    def test_the_exit_notice_is_not_downgraded_to_available(self):
        tunnel = FakeCloudflareTunnel(state="exited")
        self._cloudflare_phone(tunnel)
        first = self.api.phone_access_state()["advanced"]["channels"]["cloudflare"]
        second = self.api.phone_access_state()["advanced"]["channels"]["cloudflare"]
        self.assertEqual(first["state"], "exited")
        self.assertEqual(second["state"], "exited",
                         "第二次读到的 stopped 不能把退出提示降级成可用")
        self.assertEqual(second["error"], "tunnel_exited")
        self.assertGreaterEqual(tunnel.status_calls, 2, "确认真的读了不止一次")
        # 用户手动关掉通道后才收起提示
        self.api.stop_phone_access()
        third = self.api.phone_access_state()["advanced"]["channels"]["cloudflare"]
        self.assertEqual(third["state"], "available")
        self.assertEqual(third["error"], "")

    def test_cloudflare_start_is_refused_without_a_verified_component(self):
        tunnel = FakeCloudflareTunnel(executable="C:/stale/bin/cloudflared.exe")
        self.api._cloudflare = tunnel
        self._connect_tailscale(available=False, error="", state="")
        with mock.patch.object(self.local_app._tunnel_manager, "resolve_cloudflared",
                               lambda **kwargs: ""):
            result = self.api.start_phone_access("cloudflare")
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"], "cloudflared_missing")
        self.assertEqual(tunnel.executable, "",
                         "校验失败必须先清掉启动时缓存的旧路径")
        self.assertEqual(self.api._phone.start_calls, [],
                         "组件不可用时不能先把手机服务开起来")
        self.assertEqual(tunnel.start_calls, [])

    def test_cloudflare_start_uses_the_freshly_verified_path(self):
        tunnel = FakeCloudflareTunnel(executable="")
        self.api._cloudflare = tunnel
        self._connect_tailscale(available=False, error="", state="")
        verified = "D:/app/data/advanced/phone_control/bin/cloudflared.exe"
        with mock.patch.object(self.local_app._tunnel_manager, "resolve_cloudflared",
                               lambda **kwargs: verified):
            result = self.api.start_phone_access("cloudflare")
        self.assertTrue(result["ok"], result)
        self.assertEqual(tunnel.executable, verified,
                         "启动时用的必须是刚刚校验过的路径")
        self.assertEqual(tunnel.start_calls, ["http://100.64.0.9:8765/"])

    def test_a_successful_cloudflare_start_clears_the_exit_notice(self):
        tunnel = FakeCloudflareTunnel(state="exited")
        self._cloudflare_phone(tunnel)
        self.api.phone_access_state()  # 先把退出提示存下来
        self.assertEqual(self.api._phone_controller.exit_notice["state"], "exited")
        with mock.patch.object(self.local_app._tunnel_manager, "resolve_cloudflared",
                               lambda **kwargs: tunnel.executable):
            result = self.api.start_phone_access("cloudflare")
        self.assertTrue(result["ok"], result)
        self.assertIsNone(self.api._phone_controller.exit_notice,
                          "重新开启成功后旧提示必须清掉")
        after = self.api.phone_access_state()["advanced"]["channels"]["cloudflare"]
        self.assertEqual(after["state"], "running")

    def test_state_carries_features_channels_and_active_channel(self):
        """三份状态必须各归各：能力、通道、当前跑的哪条，前端不许自己推导。"""
        tunnel = FakeCloudflareTunnel(state="available")
        self._cloudflare_phone(tunnel)
        self.api._phone.running = False
        state = self.api.phone_access_state()
        self.assertIn("phone_control", state["features"])
        self.assertIn("tailscale", state["channels"])
        self.assertIn("cloudflare", state["channels"])
        self.assertEqual(state["active_channel"], "cloudflare",
                         "当前通道单独给，不能靠 running 猜")
        self.assertFalse(state["running"])

    def test_switching_channel_while_running_is_rejected(self):
        """换通道必须先关旧的：不自动切、不悄悄把旧通道停掉。"""
        tunnel = FakeCloudflareTunnel(state="running")
        self._cloudflare_phone(tunnel)
        self._connect_tailscale(available=True)
        result = self.api.start_phone_access("tailscale")
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"], "other_channel_running")
        self.assertEqual(self.api._phone_controller.channel, "cloudflare", "旧通道不许被顶掉")
        self.assertEqual(len(self.api._phone.stop_calls), 0)

    def test_second_cloudflare_start_says_it_is_starting(self):
        tunnel = FakeCloudflareTunnel(executable="D:/bin/cloudflared.exe")
        self.api._cloudflare = tunnel
        self.api._phone_controller.starting = True
        self._connect_tailscale(available=False, error="", state="")
        result = self.api.start_phone_access("cloudflare")
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"], "cloudflare_starting")
        self.assertEqual(tunnel.start_calls, [], "正在启动时不能再叠一条隧道")


class AdvancedComponentDialogTests(unittest.TestCase):
    """对话框的「选文件 → 自检 → 安装」三步：选错要说清是什么，源码版不吞组件包。"""

    def setUp(self):
        import shutil
        import tempfile

        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app
        tmp = tempfile.mkdtemp(prefix="campus-component-dialog-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.dir = Path(tmp)
        for patch in (
            mock.patch.object(local_app, "PREFS", self.dir / "ui.json"),
            mock.patch.object(local_app, "DEVICE_FILE", self.dir / "devices.json"),
            mock.patch.object(local_app, "DEMO", True),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.api = stop_auto_relogin_on_cleanup(self, local_app.Api())
        self.api._phone = FakePhoneService()
        self.addCleanup(self.api.shutdown)

    def _file(self, name, data=b"MZfake"):
        path = self.dir / name
        path.write_bytes(data)
        return path

    def test_download_is_refused_in_source_builds(self):
        """源码版没有组件概念：点「下载组件包」应直接说清，而不是悄悄去下载。"""
        result = self.api.download_advanced_feature("phone_control")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "source_build")

    def test_failed_download_reports_reason_and_releases_busy(self):
        """查组件清单就失败：那一行写明原因，高级操作的占用也放开，用户能再点一次。"""
        def inline(*_args, target=None, args=(), **_kwargs):
            return mock.Mock(start=lambda: target(*args))

        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(self.local_app._update_check, "_fetch_bytes",
                                  side_effect=ValueError), \
                mock.patch.object(self.local_app.threading, "Thread", side_effect=inline):
            result = self.api.download_advanced_feature("phone_control")
        self.assertTrue(result["ok"], result)
        row = self.api.advanced_features_state()["features"]["phone_control"]
        self.assertFalse(row.get("busy"))
        self.assertEqual(row["download"]["error_code"], "manifest_invalid")

    def test_download_rejects_unknown_feature(self):
        result = self.api.download_advanced_feature("segno")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "bad_feature")

    def test_ocr_download_is_a_known_feature(self):
        """验证码识别也能一键下载：源码版同样直说不需要，而不是报「未知功能」。"""
        result = self.api.download_advanced_feature("relogin_ocr")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "source_build")

    def test_cancel_without_task_says_nothing_to_cancel(self):
        result = self.api.cancel_advanced_feature_download("phone_control")
        self.assertTrue(result["ok"])
        self.assertIn("没有", result["text"])

    def test_state_exposes_download_snapshot_for_both_components(self):
        """两个组件都能一键下载（f9442ad 起验证码识别也有下载事务）。

        旧断言认为 ddddocr 走已装依赖、不需要下载，组件包上线后不再成立；
        新断言改成两行都带 download 快照、状态值取自同一集合。
        """
        state = self.api.advanced_features_state()
        for key in ("phone_control", "relogin_ocr"):
            with self.subTest(feature=key):
                feature = state["features"][key]
                self.assertIn("download", feature)
                self.assertIn(feature["download"]["state"],
                              {"available", "installed", "missing", "cancelled", "failed",
                               "downloading", "verifying", "removing"})

    def _version_text(self, text):
        return mock.patch.object(
            self.local_app._component_packages, "cloudflared_version_text",
            lambda _path: text)

    def test_a_tailscale_exe_is_named_as_tailscale(self):
        exe = self._file("tailscale.exe")
        with self._version_text("tailscale v1.80.0  tailscale is a mesh VPN"):
            info = self.api.inspect_advanced_component("phone_control", str(exe))
        self.assertFalse(info["ok"])
        self.assertEqual(info["kind"], "tailscale")
        self.assertIn("Tailscale", info["text"])

    def test_the_right_cloudflared_passes_the_read_only_check(self):
        exe = self._file("cloudflared.exe")
        with self._version_text("cloudflared version 2026.10.7 (built 2026-10-30T09:43 UTC)"):
            info = self.api.inspect_advanced_component("phone_control", str(exe))
        self.assertTrue(info["ok"])
        self.assertEqual(info["kind"], "cloudflared")

    def test_choosing_a_cloudflared_installs_it_and_refreshes_the_channel(self):
        exe = self._file("cloudflared.exe")
        version = "cloudflared version 2026.10.7 (built 2026-10-30T09:43 UTC)"
        seen = {}

        def fake_install(source, **kwargs):
            seen["source"] = str(source)
            return {"ok": True, "text": "cloudflared 已收好。"}

        def fake_resolve(**kwargs):
            seen["resolve"] = True
            return "D:/store/cloudflared.exe"

        with self._version_text(version),                 mock.patch.object(self.local_app._component_packages,
                                  "install_cloudflared", fake_install),                 mock.patch.object(self.local_app._tunnel_manager,
                                  "resolve_cloudflared", fake_resolve):
            result = self.api.install_advanced_feature("phone_control", str(exe))

        self.assertTrue(result["ok"])
        self.assertEqual(seen["source"], str(exe))
        self.assertTrue(seen.get("resolve"), "装好之后要重新解析通道用的路径")
        self.assertEqual(self.api._cloudflare.executable, "D:/store/cloudflared.exe")
        prefs = self.local_app.load_prefs()
        self.assertTrue((prefs.get("advanced_features") or {}).get("phone_control"))

    def test_a_component_zip_is_refused_in_a_source_build(self):
        # 清单版本要跟当前程序一致：这条用例验的是「源码版不收组件包」，
        # 写死旧版本会先撞上版本不符的分支，验不到本意
        current = self.local_app.APP_VERSION
        archive = self.dir / ("phone_control-%s-windows-x64.zip" % current)
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr("manifest.json", json.dumps({
                "schema": 1, "feature": "phone_control", "platform": "windows-x64",
                "entry": "feature-helper.exe", "version": current,
                "files": {"feature-helper.exe": "0" * 64,
                          "bin/cloudflared.exe": "0" * 64},
                "cloudflared": {"version": self.local_app._component_packages.CLOUDFLARED_VERSION,
                                "sha256": "0" * 64},
            }))
        result = self.api.install_advanced_feature("phone_control", str(archive))
        # 源码版走的是已装好的 Python 依赖：组件包对它没用，必须说人话而不是装上去
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "source_build")
        # 裸 cloudflared.exe 的入口已从界面去掉：提示不能再指向它，也不能指向 PATH 之类走不通的路
        self.assertNotIn("选择 cloudflared.exe", result["text"])
        self.assertIn("发布版", result["text"])

    def test_pick_dialog_offers_only_zip_for_both_features(self):
        """手机控制和验证码识别的选择框一致：只列组件包 ZIP；打不开时不指向只读输入框。"""
        class _Window:
            def __init__(self):
                self.types = []
                self.fail = False

            def create_file_dialog(self, *_args, file_types=(), **_kwargs):
                if self.fail:
                    raise RuntimeError("no dialog")
                self.types.append(tuple(file_types))
                return None

        window = _Window()
        self.api._desktop_window.window = window
        for key in ("phone_control", "relogin_ocr"):
            self.api.pick_advanced_component(key)
        self.assertEqual(window.types, [("组件包 (*.zip)",)] * 2)
        window.fail = True
        result = self.api.pick_advanced_component("phone_control")
        self.assertEqual(result["error"], "dialog_unavailable")
        self.assertNotIn("手动填写", result["text"])
        self.assertIn("导入已下载的组件包", result["text"])

    def test_an_exe_for_the_ocr_feature_is_told_to_pick_a_zip(self):
        exe = self._file("ocr.exe")
        info = self.api.inspect_advanced_component("relogin_ocr", str(exe))
        self.assertFalse(info["ok"])
        self.assertEqual(info["kind"], "not_zip")


class AdvancedBackendFieldsTests(unittest.TestCase):
    """设置抽屉要的四个后端字段（settings-gap B1–B4）：启用、位置、已连接计数、暂存账号。

    全部替身：偏好和数据目录在临时目录，系统打开文件夹的调用被替换，不连学校、
    不碰真实凭据。重点是路径与密码「只走该走的口子」。
    """

    def setUp(self):
        import shutil

        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app
        tmp = tempfile.mkdtemp(prefix="campus-backend-fields-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.dir = Path(tmp)
        self.data = self.dir / "data"
        self.data.mkdir()
        for patch in (
            mock.patch.object(local_app, "PREFS", self.dir / "ui.json"),
            mock.patch.object(local_app, "DEVICE_FILE", self.dir / "devices.json"),
            mock.patch.object(local_app, "DATA_DIR", self.data),
            mock.patch.object(local_app, "DEMO", True),
            # 组件装没装只看依赖能否导入：按需要在各用例里改，默认「没装」
            mock.patch.object(local_app._advanced_features, "module_available",
                              lambda _module: False),
            mock.patch.object(local_app._tunnel_manager, "tailscale_endpoint",
                              lambda *a, **k: {"available": False, "error": "tailscale_missing",
                                               "state": "missing", "text": "没装"}),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.api = stop_auto_relogin_on_cleanup(self, local_app.Api())
        self.api._phone = FakePhoneService()
        self.addCleanup(self.api.shutdown)

    def _installed(self, installed=True):
        patch = mock.patch.object(self.local_app._advanced_features, "module_available",
                                  lambda _module: installed)
        patch.start()
        self.addCleanup(patch.stop)

    def _enabled_in_prefs(self):
        return dict(self.local_app.load_prefs().get("advanced_features") or {})

    def test_remove_stops_phone_under_maintenance_locks_and_clears_notice(self):
        observed = []
        self.api._phone_controller.exit_notice = {"state": "exited"}

        def stop():
            observed.append((self.api._credential_lock.locked(), self.api._phone_access_lock.locked()))
            return {"ok": True}

        with mock.patch.object(self.api, "_stop_phone_access", side_effect=stop):
            result = self.api.remove_advanced_feature("phone_control")
        self.assertTrue(result["ok"])
        self.assertEqual(observed, [(True, True)])
        self.assertIsNone(self.api._phone_controller.exit_notice)

    # ---------- B2 enable_advanced_feature ----------
    def test_enable_turns_on_both_known_components_once_installed(self):
        self._installed(True)
        for key in ("phone_control", "relogin_ocr"):
            with self.subTest(feature=key):
                self.assertFalse(self._enabled_in_prefs().get(key, False), "起点是没启用")
                result = self.api.enable_advanced_feature(key)
                self.assertTrue(result["ok"], result)
                self.assertTrue(self._enabled_in_prefs().get(key))
                row = self.api.advanced_features_state()["features"][key]
                self.assertTrue(row["enabled"])
                self.assertTrue(row["ready"])

    def test_enable_refuses_unknown_key_and_changes_nothing(self):
        self._installed(True)
        for key in ("segno", "", "../phone_control"):
            with self.subTest(key=key):
                result = self.api.enable_advanced_feature(key)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "bad_feature")
        self.assertEqual(self._enabled_in_prefs(), {}, "未知键不得写进偏好")

    def test_enable_refuses_when_component_is_not_installed(self):
        self._installed(False)
        for key in ("phone_control", "relogin_ocr"):
            with self.subTest(feature=key):
                result = self.api.enable_advanced_feature(key)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "not_available")
        self.assertEqual(self._enabled_in_prefs(), {}, "没装好就不能启用，偏好一个字不改")

    def test_enabling_ocr_resets_auto_relogin_but_phone_control_does_not(self):
        self._installed(True)
        with mock.patch.object(self.api._auto_relogin, "reset") as reset:
            self.api.enable_advanced_feature("phone_control")
            self.assertEqual(reset.call_count, 0)
            self.api.enable_advanced_feature("relogin_ocr")
            self.assertEqual(reset.call_count, 1, "启用识别后自动登录要从头开始")

    # ---------- B3 组件位置：只给电脑端 ----------
    def test_location_points_into_the_data_dir_advanced_folder(self):
        for key in ("phone_control", "relogin_ocr"):
            with self.subTest(feature=key):
                info = self.api.advanced_component_location(key)
                self.assertTrue(info["ok"], info)
                expected = (self.data / "advanced" / key).resolve()
                self.assertEqual(Path(info["path"]), expected)
                self.assertEqual(info["short"], "…\\advanced\\" + key)
                self.assertNotIn(self.dir.name, info["short"], "省略形式不带真实目录")
                self.assertFalse(info["exists"], "还没装时目录不存在")
        (self.data / "advanced" / "relogin_ocr").mkdir(parents=True)
        self.assertTrue(self.api.advanced_component_location("relogin_ocr")["exists"])

    def test_location_refuses_unknown_key(self):
        for key in ("segno", "", "..", "phone_control/.."):
            with self.subTest(key=key):
                result = self.api.advanced_component_location(key)
                self.assertFalse(result["ok"])
                self.assertNotIn("path", result)

    def test_open_dir_prefers_component_then_parent_then_refuses(self):
        advanced = self.data / "advanced"
        opened = []
        with mock.patch.object(self.local_app.os, "startfile",
                               lambda path: opened.append(path), create=True):
            gone = self.api.open_advanced_component_dir("phone_control")
            self.assertFalse(gone["ok"], "两级都不存在要如实说")
            self.assertEqual(opened, [])
            advanced.mkdir()
            parent = self.api.open_advanced_component_dir("phone_control")
            self.assertTrue(parent["ok"])
            self.assertEqual(parent["opened"], "parent")
            (advanced / "phone_control").mkdir()
            own = self.api.open_advanced_component_dir("phone_control")
            self.assertEqual(own["opened"], "component")
            self.assertEqual(Path(opened[-1]), (advanced / "phone_control").resolve())
            self.assertFalse(self.api.open_advanced_component_dir("segno")["ok"])
            self.assertEqual(len(opened), 2, "未知键不得触发打开")
        for reply in (gone, parent, own):
            self.assertNotIn("path", reply, "打开接口的回执也不带路径")

    def test_open_dir_reports_a_system_failure_instead_of_raising(self):
        (self.data / "advanced" / "phone_control").mkdir(parents=True)

        def boom(_path):
            raise OSError("no shell")

        with mock.patch.object(self.local_app.os, "startfile", boom, create=True):
            result = self.api.open_advanced_component_dir("phone_control")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "open_failed")

    def test_no_component_path_leaks_into_state_or_phone_snapshot(self):
        """路径只能走 advanced_component_location：状态快照和手机快照里一个字都不许有。"""
        (self.data / "advanced" / "phone_control").mkdir(parents=True)
        info = self.api.advanced_component_location("phone_control")
        self.assertTrue(info["ok"])
        escaped = json.dumps(info["path"])[1:-1]
        snapshots = {
            "advanced_features_state": self.api.advanced_features_state(),
            "phone_access_state": self.api.phone_access_state(),
            "phone_raw_state": self.api._phone_raw_state(),
        }
        for name, snapshot in snapshots.items():
            with self.subTest(snapshot=name):
                text = json.dumps(snapshot, ensure_ascii=False)
                self.assertNotIn(self.dir.name, text, "临时数据目录的名字出现在快照里了")
                self.assertNotIn(info["path"], text)
                self.assertNotIn(escaped, text)
                self.assertNotIn("…\\advanced", text)

    def test_migration_record_stays_out_of_the_phone_snapshot(self):
        """BE3：迁移结果只给桌面横幅与运行记录，手机快照不得多出 migration 字段。"""
        with mock.patch.object(self.local_app, "migration_record",
                               lambda: {"moved": 3, "login_failed": False}):
            snapshot = self.api._phone_raw_state()
        self.assertNotIn("migration", snapshot,
                         "迁移字段不进手机快照（手机页没有这条横幅）")

    # ---------- B4 staged / staged_hint ----------
    def test_staged_reports_a_masked_hint_and_never_the_password(self):
        credential = self.api.advanced_features_state()["credential"]
        self.assertIs(credential["staged"], False)
        self.assertEqual(credential["staged_hint"], "")
        self.assertTrue(self.api._relay.prepare("demo-user-42", "pw-secret-xyz")["ok"])
        state = self.api.advanced_features_state()
        credential = state["credential"]
        self.assertIs(credential["staged"], True)
        self.assertEqual(credential["staged_hint"], "de****42")
        dump = json.dumps(state, ensure_ascii=False) + json.dumps(
            self.api.phone_access_state(), ensure_ascii=False)
        self.assertNotIn("pw-secret-xyz", dump)
        self.assertNotIn("demo-user-42", dump, "账号只给打码形式")
        self.api._relay.clear_staged()
        credential = self.api.advanced_features_state()["credential"]
        self.assertIs(credential["staged"], False)
        self.assertEqual(credential["staged_hint"], "")

    # ---------- B1 paired_count 透出 ----------
    def test_phone_access_state_carries_the_paired_count(self):
        self.assertEqual(self.api.phone_access_state()["paired_count"], 0)
        self.api._phone.paired = 2
        self.assertEqual(self.api.phone_access_state()["paired_count"], 2)

    # ---------- fe-phone：live_session（审核决定 A4，设备 cookie 恢复的手机也算已连接）----------
    def test_live_session_is_a_bool_and_false_while_phone_access_is_stopped(self):
        phone = self.api._phone
        phone.running = False
        phone.live = True            # 替身故意不清会话：停着时也必须报假
        self.assertIs(self.api.phone_access_state()["live_session"], False,
                      "手机访问停着时不能说有会话")
        phone.running = True
        phone.live = False
        self.assertIs(self.api.phone_access_state()["live_session"], False)
        phone.live = True
        self.assertIs(self.api.phone_access_state()["live_session"], True,
                      "只给布尔，不给 token 或 cookie")
        phone.running = False
        self.assertIs(self.api.phone_access_state()["live_session"], False)

    # ---------- 后端补字段：连接状态透出（值来自手机服务本身）----------
    def test_phone_access_state_carries_the_link_fields_from_the_service(self):
        self.api._phone.running = True
        state = self.api.phone_access_state()
        self.assertEqual(state["link"], "waiting")
        self.assertIsNone(state["last_contact_ago_s"])
        self.api._phone.running = False
        self.assertEqual(self.api.phone_access_state()["link"], "off")


class WindowCloseHandlingTests(unittest.TestCase):
    """closing 回调跑在 UI 主线程：界面动作必须 defer，不能在主线程里 evaluate_js。

    直接在主线程调 evaluate_js 会抢 pywebview 的内部锁，窗口变「未响应」
    （pywebview#1699；真机复现见 2026-10-31 关窗三选卡死）。
    """

    def _app(self):
        """import app 需要把 local/ 插进 sys.path；解析失败按既有惯例 skip。"""
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 仅在缺依赖的环境触发
            self.skipTest("local/app.py 无法导入：%s" % exc)
        return local_app

    class _Window:
        def __init__(self):
            self.minimized = 0

        def minimize(self):
            self.minimized += 1

    class _Api:
        def __init__(self, plan_running=False):
            self._desktop_window = SimpleNamespace(close_approved=False)
            self._plan_running = plan_running
            self.asked = 0

        def plan_active_for_close(self):
            return self._plan_running

        def ask_window_close(self):
            self.asked += 1
            return {"ok": True}

        def hide_window(self):
            self.hidden = getattr(self, "hidden", 0) + 1
            return {"ok": True, "hidden": True}

    def _handle(self, prefs, *, plan_running=False):
        """跑一次判定，返回 (放行?, 被 defer 的动作名列表, api, window)。"""
        local_app = self._app()
        api = self._Api(plan_running=plan_running)
        window = self._Window()
        queued = []

        def _defer(callback, delay=None):
            # 记下「谁被推迟了」，但**不执行**——执行时机属于工作线程，不在本断言范围
            queued.append(getattr(callback, "__name__", "callable"))

        with mock.patch.object(local_app, "load_prefs", lambda: {"window": prefs}):
            allowed = local_app.handle_window_close(api, window, defer=_defer)
        return allowed, queued, api, window

    def test_ask_is_deferred_instead_of_talking_to_the_ui_thread(self):
        allowed, queued, api, window = self._handle({})
        self.assertFalse(allowed, "默认必须取消这次关闭")
        self.assertEqual(queued, ["ask_window_close"], "弹三选必须 defer 出主线程")
        self.assertEqual(api.asked, 0, "主线程里绝不能直接推事件给界面")
        self.assertEqual(window.minimized, 0)

    def test_remembered_exit_passes_through(self):
        allowed, queued, api, _ = self._handle({"close_action": "exit"})
        self.assertTrue(allowed)
        self.assertEqual(queued, [])
        self.assertTrue(api._desktop_window.close_approved, "退出要先置放行标记，否则又会被自己的守卫拦下")

    def test_remembered_minimize_is_deferred_too(self):
        allowed, queued, api, window = self._handle({"close_action": "minimize"})
        self.assertFalse(allowed)
        self.assertEqual(queued, ["minimize"])
        self.assertEqual(window.minimized, 0, "最小化也要挪出主线程")

    def test_plan_running_forces_the_question_even_when_exit_is_remembered(self):
        allowed, queued, _, _ = self._handle({"close_action": "exit"}, plan_running=True)
        self.assertFalse(allowed)
        self.assertEqual(queued, ["ask_window_close"])

    def test_approved_close_lets_the_window_go(self):
        local_app = self._app()
        api = self._Api()
        api._desktop_window.close_approved = True
        queued = []
        allowed = local_app.handle_window_close(api, self._Window(), defer=queued.append)
        self.assertTrue(allowed)
        self.assertEqual(queued, [])

    def test_remembered_hide_is_deferred_instead_of_run_on_the_main_thread(self):
        """「隐藏到后台」和最小化一样要挪出主线程：hide 也是窗口操作。"""
        allowed, queued, _, window = self._handle({"close_action": "hide"})
        self.assertFalse(allowed, "隐藏＝取消这次关闭，进程要继续跑")
        self.assertEqual(queued, ["hide_window"])
        self.assertEqual(window.minimized, 0)


class FakeRelay:
    """LoginRelayService 的替身：只提供状态投影、预备与开始这三件事。"""

    def __init__(self, state=None):
        self.state_value = dict(state or {"ready": False, "state": "idle"})
        self.begin_calls = []
        self.prepared_value = True

    def state(self):
        return dict(self.state_value)

    def prepared(self):
        return self.prepared_value

    def prepare(self, user, secret):
        self.prepared_value = True
        return {"ok": True}

    def begin(self, **kwargs):
        self.begin_calls.append(dict(kwargs))
        return {"ok": True, "flow_id": "f-phone-1", "state": "starting"}


class FakeAutoRelogin:
    """AutoReloginMonitor 的替身：只回一个 snapshot。"""

    def __init__(self, failures=0, inflight=False, retry_in=0):
        self.value = {"state": "idle", "inflight": inflight,
                      "failures": failures, "retry_in": retry_in}

    def snapshot(self):
        return dict(self.value)

    def stop(self):
        self.value["inflight"] = False


class PhoneReloginTakeoverTests(unittest.TestCase):
    """电脑自己认图时，手机不该同时看到验证码；连续失败才把图交出去。"""

    def setUp(self):
        import shutil
        import tempfile

        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app
        tmp = tempfile.mkdtemp(prefix="campus-phone-takeover-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.ocr = True
        self.ocr_patch = mock.patch.object(
            local_app._advanced_features, "feature_ready",
            lambda *a, **k: self.ocr)
        for patch in (
            mock.patch.object(local_app, "PREFS", Path(tmp) / "ui.json"),
            mock.patch.object(local_app, "DEVICE_FILE", Path(tmp) / "devices.json"),
            mock.patch.object(local_app, "DEMO", True),
            self.ocr_patch,
        ):
            patch.start()
            self.addCleanup(patch.stop)
        # 条款门禁放行：DEMO 为 True 时真实门禁本来就放行，_allow_begin 关掉 DEMO 后也要放行
        self.api = stop_auto_relogin_on_cleanup(
            self, local_app.Api(terms_gate=lambda *a, **k: None))
        self.api._phone = FakePhoneService()
        self.addCleanup(self.api.shutdown)

    def _tunnel_state(self, **over):
        state = {"ready": True, "state": "waiting_code", "flow_id": "f1",
                 "challenge_id": "chg-1",
                 "image": "data:image/png;base64,iVBORw0KGgo=",
                 "expires_in": None, "attempts": 0, "max_attempts": 0,
                 "safe_error": "", "submit_pending": False, "origin": "auto",
                 "live": True}
        state.update(over)
        return state

    def _view(self, relay=None, auto=None):
        self.api._relay = relay or FakeRelay(self._tunnel_state())
        self.api._auto_relogin = auto or FakeAutoRelogin(inflight=True)
        return self.api._phone_relay_view()

    def test_the_captcha_stays_on_the_computer_while_it_is_still_trying(self):
        view = self._view()
        self.assertEqual(view["image"], "", "电脑还在认图，图不该发给手机")
        self.assertEqual(view["challenge_id"], "")
        self.assertEqual(view["mode"], "auto")
        self.assertTrue(view["retrying"])

    def test_three_wrong_reads_hand_the_captcha_to_the_phone(self):
        view = self._view(relay=FakeRelay(self._tunnel_state(attempts=3)))
        self.assertTrue(view["image"].startswith("data:image/png;base64,"))
        self.assertEqual(view["challenge_id"], "chg-1")
        self.assertEqual(view["mode"], "manual")
        self.assertEqual(view["attempts"], 3)

    def test_three_failed_rounds_hand_it_over_even_with_few_attempts(self):
        view = self._view(auto=FakeAutoRelogin(failures=3, retry_in=120))
        self.assertEqual(view["mode"], "manual")
        self.assertEqual(view["auto_failures"], 3)
        self.assertEqual(view["retry_in"], 120)

    def test_without_ocr_the_phone_gets_the_captcha_at_once(self):
        self.ocr = False
        view = self._view()
        self.assertTrue(view["image"].startswith("data:image/png;base64,"))
        self.assertEqual(view["mode"], "manual")

    def test_phone_state_carries_the_projection(self):
        self.api._relay = FakeRelay(self._tunnel_state())
        self.api._auto_relogin = FakeAutoRelogin(inflight=True)
        relay = self.api._phone_raw_state()["login_relay"]
        self.assertEqual(relay["mode"], "auto")
        self.assertEqual(relay["image"], "")

    # ---------- 历史快照不许冒充「这一场」 ----------
    def test_history_attempts_do_not_lock_the_phone_into_manual(self):
        view = self._view(relay=FakeRelay(
            self._tunnel_state(attempts=3, live=False)))
        self.assertEqual(view["mode"], "auto",
                         "上一场剩下的 attempts 不该把手机永久推进人工模式")
        self.assertEqual(view["image"], "")
        self.assertFalse(view["live"])

    def test_a_finished_flow_is_not_live_on_the_phone(self):
        self.api._relay = FakeRelay(self._tunnel_state(state="success", live=False))
        self.api._auto_relogin = FakeAutoRelogin()
        relay = self.api._phone_raw_state()["login_relay"]
        self.assertFalse(relay["live"], "已经结束的那一场不是「这一次还在跑」")

    # ---------- 手机点「重登」不能变成第二场 ----------
    def _allow_begin(self):
        patch = mock.patch.object(self.local_app, "DEMO", False)
        patch.start()
        self.addCleanup(patch.stop)

    def test_begin_does_not_open_a_second_flow_while_auto_is_running(self):
        self._allow_begin()
        relay = FakeRelay(self._tunnel_state(state="verifying"))
        self.api._relay = relay
        self.api._auto_relogin = FakeAutoRelogin(inflight=True)
        result = self.api.phone_relogin_begin()
        self.assertTrue(result["ok"])
        self.assertEqual(result["mode"], "auto")
        self.assertEqual(relay.begin_calls, [], "已经在跑就不该再起一个 worker")

    def test_begin_kicks_a_computer_attempt_when_nothing_is_running(self):
        self._allow_begin()
        self.api._relay = FakeRelay({"ready": False, "state": "idle"})
        self.api._auto_relogin = FakeAutoRelogin()
        started = []
        # 落点在 application.login.relogin_entry：Api 上只剩转发，替身要打在服务上
        self.api._relogin_entry._begin_auto_relogin = \
            lambda: started.append(1) or {"ok": True}
        result = self.api.phone_relogin_begin()
        self.assertTrue(result["ok"])
        self.assertEqual(result["mode"], "auto")
        self.assertEqual(started, [1])

    def test_begin_still_opens_a_phone_flow_when_ocr_is_missing(self):
        self._allow_begin()
        self.ocr = False
        relay = FakeRelay({"ready": False, "state": "idle"})
        self.api._relay = relay
        self.api._auto_relogin = FakeAutoRelogin()
        result = self.api.phone_relogin_begin()
        self.assertTrue(result["ok"])
        self.assertEqual(len(relay.begin_calls), 1)
        self.assertNotIn("origin", relay.begin_calls[0],
                         "手机人工场沿用默认来源 phone")

    def test_begin_ignores_a_leftover_flow_from_the_previous_round(self):
        self._allow_begin()
        relay = FakeRelay(self._tunnel_state(state="waiting_code", live=False))
        self.api._relay = relay
        self.api._auto_relogin = FakeAutoRelogin()
        started = []
        # 落点在 application.login.relogin_entry：Api 上只剩转发，替身要打在服务上
        self.api._relogin_entry._begin_auto_relogin = \
            lambda: started.append(1) or {"ok": True}
        result = self.api.phone_relogin_begin()
        self.assertTrue(result["ok"])
        self.assertEqual(result["mode"], "auto")
        self.assertEqual(started, [1],
                         "历史快照不算「正在跑」，点重登应该真的开一场")

    # ---------- 重登成功要刷新桌面登录状态 ----------
    def test_a_successful_relogin_refreshes_the_desktop_state(self):
        fired = threading.Event()
        self.api.check = lambda request_id="": fired.set()
        self.api._anchor_login_success("auto_ocr")
        self.assertTrue(fired.wait(2.0), "重登成功后必须触发一次登录检查")

    def test_a_check_that_arrives_mid_flight_runs_once_more(self):
        calls = []
        gate = threading.Event()

        def inner():
            calls.append(1)
            if len(calls) == 1:
                gate.wait(5.0)   # 第一轮故意占住槽位，制造「在途」

        self.api._do_check_inner = inner
        try:
            self.api.check("r-1")
            for _ in range(500):
                with self.api._lock:
                    running = self.api._coord.checking
                if running:
                    break
                time.sleep(0.01)
            skipped = self.api.check("r-2")
            self.assertEqual(skipped.get("skipped"), "已在检查登录态")
            gate.set()
            for _ in range(500):
                if len(calls) >= 2 and not self.api._coord.checking:
                    break
                time.sleep(0.01)
        finally:
            gate.set()
        self.assertGreaterEqual(len(calls), 2,
                                "被去重吃掉的那次刷新不能就这么丢了")


class AdvancedComponentServiceTests(unittest.TestCase):
    """手机控制组件下载事务：单飞、可取消、校验不过就不装、失败不动旧组件。"""

    ASSET = {"name": "campus-activity-watch-phone-control-v1.2.3-win-x64.zip",
             "url": "https://github.com/x/y/releases/download/v1.2.3/a.zip",
             "bytes": 2048, "sha256": "a" * 64}

    def _service(self, **overrides):
        from application.components import advanced_component_service as svc
        state = {"installed": False, "installs": [], "hooks": [], "removed": 0,
                 "gate": threading.Event()}
        state["gate"].set()

        def status(feature, root=None):
            return {"available": state["installed"], "source": "imported",
                    "error": "", "version": "1.2.3" if state["installed"] else ""}

        def download(url, *, name, expect_bytes, expect_sha256, root=None,
                     progress=None, cancel=None):
            if progress:
                progress(1024, 2048)
            state["gate"].wait(2)
            if cancel is not None and cancel():
                return {"ok": False, "error_code": "cancelled", "text": "已取消"}
            if state.get("download_result"):
                return state["download_result"]
            return {"ok": True, "path": str(Path(state["tmp"]) / name),
                    "bytes": 2048, "sha256": "a" * 64}

        def inspect(archive, key):
            if state.get("inspect_result"):
                return state["inspect_result"]
            return {"ok": True, "kind": "component", "feature": "phone_control",
                    "version": "1.2.3", "cloudflared": "2026.10.7", "text": "已识别"}

        def install(archive, key, *, root=None):
            state["installs"].append((str(archive), key))
            state["installed"] = True

        def remover(key, *, root=None):
            state["removed"] += 1
            state["installed"] = False

        # 包操作、资产描述与 cloudflared 版本由组合根注入（服务层不再 import
        # infrastructure）；用例沿用 infrastructure 的真实实现，行为与拆分前一致。
        from infrastructure.components import component_packages as packages
        options = dict(root=None, asset_resolver=lambda v: {"ok": True, "asset": self.ASSET},
                       download=download, inspect=inspect, install=install,
                       status=status, remover=remover,
                       version=packages.version,
                       inspect_artifact=packages.inspect_artifact,
                       find_cached_artifact=packages.find_cached_artifact,
                       cache_artifact=packages.cache_artifact,
                       commit_artifact_group=packages.commit_artifact_group,
                       artifacts=packages.ARTIFACTS,
                       cloudflared_version=packages.CLOUDFLARED_VERSION,
                       on_installed=lambda v: state["hooks"].append(v))
        options.update(overrides)
        return svc.AdvancedComponentService(**options), state

    def _wait(self, service, expected, timeout=3.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            snap = service.snapshot()
            if snap["state"] == expected:
                return snap
            time.sleep(0.01)
        return service.snapshot()

    def test_start_downloads_verifies_then_installs(self):
        service, state = self._service()
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-component-")
        started = service.start()
        self.assertTrue(started["ok"])
        snap = self._wait(service, "installed")
        self.assertEqual(snap["state"], "installed")
        self.assertEqual(len(state["installs"]), 1)
        self.assertEqual(state["hooks"], ["1.2.3"])
        self.assertIn("1.2.3", snap["text"])

    def test_split_assets_download_and_install_as_one_feature_transaction(self):
        assets = [dict(self.ASSET, artifact_id="relogin_ocr_runtime",
                       name="runtime.zip"),
                  dict(self.ASSET, artifact_id="relogin_ocr_model",
                       name="model.zip")]
        commits = []
        def cache_artifact(archive, artifact_id, **kwargs):
            state["installs"].append((str(archive), artifact_id))
            return {"artifact_id": artifact_id, "version": "1.2.3"}
        def commit_artifact_group(feature, artifacts, **kwargs):
            commits.append((feature, [item["artifact_id"] for item in artifacts]))
            state["installed"] = True
            return {"ok": True}
        service, state = self._service(
            feature="relogin_ocr",
            asset_resolver=lambda _version: {"ok": True, "assets": assets},
            inspect_artifact=lambda archive, artifact_id: {
                "ok": True, "artifact_id": artifact_id, "version": "1.2.3"},
            find_cached_artifact=lambda asset, **kwargs: None,
            cache_artifact=cache_artifact,
            commit_artifact_group=commit_artifact_group,
        )
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-artifacts-")
        self.assertTrue(service.start()["ok"])
        snap = self._wait(service, "installed")
        self.assertEqual(snap["state"], "installed")
        self.assertEqual([item[1] for item in state["installs"]],
                         ["relogin_ocr_runtime", "relogin_ocr_model"])
        self.assertEqual(commits, [("relogin_ocr", ["relogin_ocr_runtime", "relogin_ocr_model"])])

    def _split_package(self, directory, artifact_id, name, marker):
        from infrastructure.components import component_packages as packages
        spec = packages.ARTIFACTS[artifact_id]
        if spec["role"] == "model":
            files = {"models/common.onnx": marker, "models/common_old.onnx": marker,
                     "models/charsets-beta.json": b"{}", "models/charsets-old.json": b"{}"}
        else:
            files = {spec["entry"]: marker}
        manifest = {"schema": 2, "artifact_id": artifact_id, "feature": spec["feature"],
                    "role": spec["role"], "protocol": 1, "asset_version": "1.2.2",
                    "compatibility_id": "campus-activity-1", "entry": spec["entry"],
                    "requires": [], "files": {path: hashlib.sha256(raw).hexdigest()
                                               for path, raw in files.items()}}
        archive = directory / (name + ".zip")
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr("manifest.json", json.dumps(manifest))
            for path, raw in files.items():
                package.writestr(path, raw)
        metadata = {"artifact_id": artifact_id, "name": archive.name,
                    "url": "https://example.invalid/" + archive.name,
                    "bytes": archive.stat().st_size, "sha256": packages.sha256(archive),
                    "content_sha256": packages.artifact_content_sha256(manifest),
                    "compatibility_id": manifest["compatibility_id"]}
        return archive, metadata

    def test_split_second_download_failure_preserves_current_group(self):
        from application.components import advanced_component_service as svc
        from infrastructure.components import component_packages as packages
        temp = tempfile.TemporaryDirectory(prefix="component-group-failure-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        runtime_id, model_id = "relogin_ocr_runtime", "relogin_ocr_model"
        old_runtime, _ = self._split_package(root, runtime_id, "old-runtime", b"old-runtime")
        old_model, _ = self._split_package(root, model_id, "old-model", b"old-model")
        new_runtime, runtime_meta = self._split_package(root, runtime_id, "new-runtime", b"new-runtime")
        _, model_meta = self._split_package(root, model_id, "new-model", b"new-model")
        with mock.patch.object(packages, "_helper", return_value={"ok": True}), \
                mock.patch.object(packages, "supported", return_value=True):
            packages.install_artifact(old_runtime, runtime_id, root=root)
            packages.install_artifact(old_model, model_id, root=root)
            before = packages.feature_status("relogin_ocr", root=root)
            calls = []
            def download(url, *, name, **kwargs):
                calls.append(name)
                if name == model_meta["name"]:
                    return {"ok": False, "error_code": "network_error", "text": "模拟断流"}
                folder = root / "download"
                folder.mkdir()
                path = folder / name
                shutil.copy2(new_runtime, path)
                return {"ok": True, "path": str(path)}
            service = svc.AdvancedComponentService(
                feature="relogin_ocr", root=root, version=lambda: "1.2.2", download=download,
                asset_resolver=lambda version: {"ok": True, "assets": [runtime_meta, model_meta]},
                inspect=packages.inspect_archive, install=packages.install,
                status=packages.feature_status, remover=packages.remove,
                inspect_artifact=packages.inspect_artifact,
                find_cached_artifact=packages.find_cached_artifact,
                cache_artifact=packages.cache_artifact,
                commit_artifact_group=packages.commit_artifact_group,
                artifacts=packages.ARTIFACTS,
                cloudflared_version=packages.CLOUDFLARED_VERSION)
            service._run()
            self.assertEqual(service._state, "failed")
            self.assertTrue(before["available"])
            self.assertEqual((packages.artifact_dir(runtime_id, root=root) /
                              "feature-helper.exe").read_bytes(), b"old-runtime")
            self.assertTrue(packages.feature_status("relogin_ocr", root=root)["available"])

    def test_split_identical_installed_assets_download_zero_bytes(self):
        from application.components import advanced_component_service as svc
        from infrastructure.components import component_packages as packages
        temp = tempfile.TemporaryDirectory(prefix="component-group-reuse-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        assets = []
        with mock.patch.object(packages, "_helper", return_value={"ok": True}), \
                mock.patch.object(packages, "supported", return_value=True):
            for artifact_id in ("relogin_ocr_runtime", "relogin_ocr_model"):
                archive, metadata = self._split_package(root, artifact_id, artifact_id, b"same")
                packages.install_artifact(archive, artifact_id, root=root)
                assets.append(metadata)
            download = mock.Mock(side_effect=AssertionError("相同资产不应下载"))
            service = svc.AdvancedComponentService(
                feature="relogin_ocr", root=root, version=lambda: "1.2.2", download=download,
                asset_resolver=lambda version: {"ok": True, "assets": assets},
                inspect=packages.inspect_archive, install=packages.install,
                status=packages.feature_status, remover=packages.remove,
                inspect_artifact=packages.inspect_artifact,
                find_cached_artifact=packages.find_cached_artifact,
                cache_artifact=packages.cache_artifact,
                commit_artifact_group=packages.commit_artifact_group,
                artifacts=packages.ARTIFACTS,
                cloudflared_version=packages.CLOUDFLARED_VERSION)
            service._run()
            download.assert_not_called()
            self.assertEqual(service._state, "installed")
            self.assertEqual(service.snapshot()["total_bytes"], 0)

    def test_split_cancel_after_preparation_never_commits_group(self):
        assets = [dict(self.ASSET, artifact_id="relogin_ocr_runtime", name="runtime.zip"),
                  dict(self.ASSET, artifact_id="relogin_ocr_model", name="model.zip")]
        committed = mock.Mock()
        def cache_artifact(archive, artifact_id, **kwargs):
            self.assertTrue(service.cancel()["ok"])
            return {"artifact_id": artifact_id, "version": "1.2.3"}
        service, state = self._service(
            feature="relogin_ocr", asset_resolver=lambda version: {"ok": True, "assets": assets},
            find_cached_artifact=lambda asset, **kwargs: None,
            inspect_artifact=lambda archive, artifact_id: {"ok": True, "version": "1.2.3"},
            cache_artifact=cache_artifact, commit_artifact_group=committed)
        with tempfile.TemporaryDirectory(prefix="component-group-cancel-") as tmp:
            state["tmp"] = tmp
            service._run()
        self.assertEqual(service._state, "cancelled")
        committed.assert_not_called()
        self.assertEqual(state["hooks"], [])

    def test_split_runtime_change_reuses_installed_model(self):
        from application.components import advanced_component_service as svc
        from infrastructure.components import component_packages as packages
        temp = tempfile.TemporaryDirectory(prefix="component-model-reuse-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        runtime_id, model_id = "relogin_ocr_runtime", "relogin_ocr_model"
        old_runtime, _ = self._split_package(root, runtime_id, "old-runtime", b"old-runtime")
        model, model_meta = self._split_package(root, model_id, "model", b"same-model")
        new_runtime, runtime_meta = self._split_package(root, runtime_id, "new-runtime", b"new-runtime")
        with mock.patch.object(packages, "_helper", return_value={"ok": True}), \
                mock.patch.object(packages, "supported", return_value=True):
            packages.install_artifact(old_runtime, runtime_id, root=root)
            packages.install_artifact(model, model_id, root=root)
            downloaded = []
            def download(url, *, name, **kwargs):
                downloaded.append(name)
                folder = root / "download"
                folder.mkdir()
                path = folder / name
                shutil.copy2(new_runtime, path)
                return {"ok": True, "path": str(path)}
            service = svc.AdvancedComponentService(
                feature="relogin_ocr", root=root, version=lambda: "1.2.2", download=download,
                asset_resolver=lambda version: {"ok": True, "assets": [runtime_meta, model_meta]},
                inspect=packages.inspect_archive, install=packages.install,
                status=packages.feature_status, remover=packages.remove,
                inspect_artifact=packages.inspect_artifact,
                find_cached_artifact=packages.find_cached_artifact,
                cache_artifact=packages.cache_artifact,
                commit_artifact_group=packages.commit_artifact_group,
                artifacts=packages.ARTIFACTS,
                cloudflared_version=packages.CLOUDFLARED_VERSION)
            service._run()
            self.assertEqual(service._state, "installed")
            self.assertEqual(downloaded, [new_runtime.name])
            self.assertEqual(service.snapshot()["total_bytes"], runtime_meta["bytes"])

    def test_asset_404_reports_not_published_not_network(self):
        """I3：清单列了组件、资产文件却没传（下载 404）时报 not_published，
        文案不能落成「GitHub 暂时无法响应」这类网络类说法；其他 HTTP 错误保持 http_error。"""
        for status, expected in ((404, "not_published"), (500, "http_error")):
            with self.subTest(status=status):
                def download(url, *, name, status=status, **kwargs):
                    return {"ok": False, "error_code": "http_error", "http_status": status,
                            "text": "下载地址暂时无法响应，请稍后重试。"}
                service, state = self._service(feature="phone_control", download=download)
                with tempfile.TemporaryDirectory(prefix="component-404-") as tmp:
                    state["tmp"] = tmp
                    service._run()
                self.assertEqual(service._state, "failed")
                self.assertEqual(service.snapshot()["error_code"], expected)
                self.assertEqual(state["installs"], [], "资产没下到，不得安装")

    def test_split_network_failure_does_not_fall_back_to_single_package(self):
        """缺陷 6：拆分资产网络失败时就停在 failed，不许偷偷改下单体包。"""
        assets = [dict(self.ASSET, artifact_id="relogin_ocr_runtime", name="runtime.zip"),
                  dict(self.ASSET, artifact_id="relogin_ocr_model", name="model.zip")]
        downloads = []

        def download(url, *, name, **kwargs):
            downloads.append(name)
            if name == "runtime.zip":
                return {"ok": False, "error_code": "timeout", "text": "下载超时"}
            return {"ok": True, "path": str(Path(state["tmp"]) / name)}

        service, state = self._service(
            feature="relogin_ocr",
            asset_resolver=lambda _version: {"ok": True, "assets": assets,
                                             "asset": dict(self.ASSET, name="legacy.zip")},
            find_cached_artifact=lambda asset, **kwargs: None,
            inspect_artifact=lambda archive, artifact_id: {
                "ok": True, "artifact_id": artifact_id, "version": "1.2.3"},
            cache_artifact=lambda archive, artifact_id, **kwargs: {
                "artifact_id": artifact_id, "version": "1.2.3"},
            commit_artifact_group=lambda *_args, **_kwargs: {"ok": True},
            download=download)
        with tempfile.TemporaryDirectory(prefix="component-split-network-") as tmp:
            state["tmp"] = tmp
            service._run()
        self.assertEqual(downloads, ["runtime.zip"], "网络失败后不得改下单体包")
        self.assertEqual(service._state, "failed")
        self.assertEqual(service.snapshot()["error_code"], "timeout")
        self.assertEqual(state["installs"], [])

    def test_split_integrity_failure_falls_back_to_single_package(self):
        """拆分资产校验不过时仍允许回退，回退前要说清换成了完整组件包。"""
        assets = [dict(self.ASSET, artifact_id="phone_control_runtime", name="runtime.zip"),
                  dict(self.ASSET, artifact_id="phone_control_cloudflared",
                       name="cloudflared.zip")]
        downloads = []
        texts = []

        def download(url, *, name, **kwargs):
            downloads.append(name)
            if name == "legacy.zip":
                texts.append(service.snapshot()["text"])
            return {"ok": True, "path": str(Path(state["tmp"]) / name)}

        service, state = self._service(
            asset_resolver=lambda _version: {"ok": True, "assets": assets,
                                             "asset": dict(self.ASSET, name="legacy.zip")},
            find_cached_artifact=lambda asset, **kwargs: None,
            inspect_artifact=lambda archive, artifact_id: {
                "ok": False, "kind": "content_mismatch", "artifact_id": artifact_id,
                "text": "内容与清单不符"},
            cache_artifact=lambda archive, artifact_id, **kwargs: {
                "artifact_id": artifact_id, "version": "1.2.3"},
            commit_artifact_group=lambda *_args, **_kwargs: {"ok": True},
            download=download)
        with tempfile.TemporaryDirectory(prefix="component-split-integrity-") as tmp:
            state["tmp"] = tmp
            service._run()
        self.assertEqual(downloads, ["runtime.zip", "legacy.zip"])
        self.assertTrue(texts and "拆分资产校验不过" in texts[0])
        self.assertEqual(service._state, "installed")
        self.assertEqual([item[1] for item in state["installs"]], ["phone_control"])

    def test_second_click_while_downloading_is_busy(self):
        service, state = self._service()
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-component-")
        state["gate"].clear()
        self.assertTrue(service.start()["ok"])
        second = service.start()
        self.assertFalse(second["ok"])
        self.assertEqual(second["error"], "busy")
        state["gate"].set()
        self._wait(service, "installed")

    def test_cancel_reports_cancelled_without_installing(self):
        service, state = self._service()
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-component-")
        state["gate"].clear()
        service.start()
        service.cancel()
        state["gate"].set()
        snap = self._wait(service, "cancelled")
        self.assertEqual(snap["state"], "cancelled")
        self.assertEqual(state["installs"], [], "取消后绝不能安装")

    def test_bad_component_is_not_installed(self):
        service, state = self._service()
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-component-")
        state["inspect_result"] = {"ok": False, "kind": "bad_manifest",
                                   "feature": "phone_control", "text": "清单不合法"}
        service.start()
        snap = self._wait(service, "failed")
        self.assertEqual(snap["error_code"], "bad_manifest")
        self.assertEqual(state["installs"], [])

    def test_ocr_service_installs_its_own_feature(self):
        service, state = self._service(feature="relogin_ocr")
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-component-")
        state["inspect_result"] = {"ok": True, "kind": "component", "feature": "relogin_ocr",
                                   "version": "1.2.3", "text": "已识别"}
        service.start()
        snap = self._wait(service, "installed")
        self.assertEqual(snap["state"], "installed")
        self.assertEqual(state["installs"][0][1], "relogin_ocr", "装的是验证码识别，不是手机控制")

    def test_ocr_service_rejects_phone_package(self):
        service, state = self._service(feature="relogin_ocr")
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-component-")
        service.start()     # 默认 inspect 回的是 phone_control 包
        snap = self._wait(service, "failed")
        self.assertEqual(snap["error_code"], "wrong_feature")
        self.assertIn("验证码识别", snap["text"])
        self.assertEqual(state["installs"], [])

    def test_cloudflared_version_mismatch_is_rejected(self):
        service, state = self._service()
        import tempfile
        state["tmp"] = tempfile.mkdtemp(prefix="advanced-component-")
        state["inspect_result"] = {"ok": True, "kind": "component",
                                   "feature": "phone_control", "version": "1.2.3",
                                   "cloudflared": "2020.1.1", "text": "已识别"}
        service.start()
        snap = self._wait(service, "failed")
        self.assertEqual(snap["error_code"], "cloudflared_version")

    def test_remove_marks_missing(self):
        service, state = self._service()
        state["installed"] = True
        result = service.remove()
        self.assertTrue(result["ok"])
        self.assertEqual(state["removed"], 1)
        self.assertEqual(service.snapshot()["state"], "available")

    def test_snapshot_reports_available_when_nothing_installed(self):
        service, _state = self._service()
        self.assertEqual(service.snapshot()["state"], "available")

    def test_no_release_asset_means_no_download(self):
        service, state = self._service(
            asset_resolver=lambda v: {"ok": False, "error": "no_component",
                                      "text": "这个版本没有发布组件包。"})
        service.start()
        snap = self._wait(service, "failed")
        # 发布页上没有这个版本统一报 not_published，界面靠它说「发布页上还没有…」
        self.assertEqual(snap["error_code"], "not_published")
        self.assertEqual(state["installs"], [])

    def test_imported_component_clears_the_download_failure_bar(self):
        """导入装好之后红条要收：快照以磁盘为准，不能停在 failed 继续报旧原因。"""
        service, state = self._service(
            asset_resolver=lambda v: {"ok": False, "error": "no_component",
                                      "text": "这个版本没有发布组件包。"})
        service.start()
        self.assertEqual(self._wait(service, "failed")["state"], "failed")
        state["installed"] = True  # 用户改用「导入已下载的组件包」装好了
        snap = service.snapshot()
        self.assertEqual(snap["state"], "installed")
        self.assertEqual(snap["error_code"], "")

    def test_cancel_during_verification_keeps_existing_component(self):
        entered, release = threading.Event(), threading.Event()
        def inspect(archive, key):
            entered.set()
            release.wait(2)
            return {"ok": True, "feature": "phone_control", "version": "1.2.3"}
        service, state = self._service(inspect=inspect)
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            state["tmp"] = directory
            service.start()
            self.assertTrue(entered.wait(2))
            try:
                self.assertTrue(service.cancel()["ok"])
            finally:
                release.set()
                service._thread.join(3)
        self.assertEqual(state["installs"], [])
        self.assertEqual(service.snapshot()["state"], "cancelled")

    def test_cancel_after_install_commit_is_refused(self):
        entered, release = threading.Event(), threading.Event()
        def install(*args, **kwargs):
            entered.set()
            release.wait(2)
            state["installed"] = True
        service, state = self._service(install=install)
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            state["tmp"] = directory
            service.start()
            self.assertTrue(entered.wait(2))
            try:
                result = service.cancel()
            finally:
                release.set()
                service._thread.join(3)
        self.assertFalse(result["ok"])
        self.assertEqual(service.snapshot()["state"], "installed")

    def test_thread_start_window_cannot_admit_second_transaction(self):
        from application.components import advanced_component_service as svc
        service, _state = self._service()
        replies = []
        class DelayedThread:
            def __init__(self, **kwargs):
                pass
            def is_alive(self):
                return False
            def start(self):
                if not replies:
                    replies.append(None)
                    replies[0] = service.start()
        with mock.patch.object(svc.threading, "Thread", DelayedThread):
            service.start()
        self.assertFalse(replies[0]["ok"])

    def test_removal_excludes_download_start(self):
        entered, release = threading.Event(), threading.Event()
        def remover(*args, **kwargs):
            entered.set()
            release.wait(2)
        service, state = self._service(remover=remover)
        state["tmp"] = "unused"
        worker = threading.Thread(target=service.remove)
        worker.start()
        self.assertTrue(entered.wait(2))
        try:
            result = service.start()
        finally:
            release.set()
            worker.join(3)
            if service._thread is not None:
                service._thread.join(3)
        self.assertFalse(result["ok"])


class PlanDoneNoticeTests(unittest.TestCase):
    """后台结束的系统通知：计数只写不为 0 的，名额已满、待核对单列。"""

    def test_counts_skip_zero_and_split_full_and_pending(self):
        from application.plan import plan_service

        title, text = plan_service.plan_done_notice([
            {"status": "success"}, {"status": "already_signed"},
            {"status": "failed", "stop_reason": "full"},
            {"status": "failed", "stop_reason": "unconfirmed"},
            {"status": "failed", "stop_reason": "login_invalid"},
        ])
        self.assertEqual(title, "报名计划部分完成")
        self.assertEqual(text, "2 场成功，1 场待核对，1 场名额已满，1 场没成功")

    def test_all_success_says_done(self):
        from application.plan import plan_service

        # 标题改三态（GL02，照原型 toastTitle）：全部成功由「已结束」改为「报名计划完成」
        self.assertEqual(plan_service.plan_done_notice([{"status": "success"}]),
                         ("报名计划完成", "1 场成功"))
        self.assertEqual(plan_service.plan_done_notice(
            [{"status": "success"}, {"status": "already_signed"}])[0], "报名计划完成")

    def test_partial_success_says_partly_done(self):
        from application.plan import plan_service

        title, text = plan_service.plan_done_notice(
            [{"status": "success"}, {"status": "failed", "stop_reason": "full"}])
        self.assertEqual(title, "报名计划部分完成")
        self.assertEqual(text, "1 场成功，1 场名额已满")

    def test_none_success_says_ended(self):
        from application.plan import plan_service

        # 旧标题「报名计划已结束」改为「报名计划结束」（GL02）；没有场次也算一场都没成功
        title, text = plan_service.plan_done_notice([{"status": "failed", "stop_reason": "full"}])
        self.assertEqual(title, "报名计划结束")
        self.assertEqual(text, "1 场名额已满", "为 0 的项不写")
        self.assertEqual(plan_service.plan_done_notice([]), ("报名计划结束", "这次计划没有场次。"))

    def test_tray_notify_without_icon_returns_false(self):
        from infrastructure.desktop import tray_icon

        self.assertFalse(tray_icon.TrayIcon().notify("标题", "正文"),
                         "托盘没起来时返回 False，不抛异常")

    def test_tray_stop_posts_dispose_and_joins_with_bounded_timeout(self):
        import types
        from infrastructure.desktop import tray_icon

        posted, joins = [], []
        tray = tray_icon.TrayIcon()
        tray._form = types.SimpleNamespace(BeginInvoke=lambda action: posted.append(action))
        tray._thread = types.SimpleNamespace(join=lambda timeout=None: joins.append(timeout))
        with mock.patch.dict(sys.modules, {"System": types.SimpleNamespace(Action=lambda fn: fn)}):
            tray.stop()
        self.assertEqual(len(posted), 1, "应投递一次清理动作回托盘线程")
        self.assertEqual(len(joins), 1, "主线程停托盘必须等托盘线程收尾")
        self.assertLessEqual(joins[0], 2.0, "等待上限不得超过 2 秒，不能卡住退出")
        self.assertGreater(joins[0], 0.0)

    def test_tray_stop_on_tray_thread_does_not_join_itself(self):
        import types
        from infrastructure.desktop import tray_icon

        posted, joins = [], []
        tray = tray_icon.TrayIcon()
        tray._form = types.SimpleNamespace(BeginInvoke=lambda action: posted.append(action))

        class _CurrentThreadStub:
            def join(self, timeout=None):
                joins.append(timeout)

        stub = _CurrentThreadStub()
        tray._thread = stub
        with mock.patch.dict(sys.modules, {"System": types.SimpleNamespace(Action=lambda fn: fn)}), \
                mock.patch.object(tray_icon.threading, "current_thread", return_value=stub):
            tray.stop()
        self.assertEqual(len(posted), 1)
        self.assertEqual(joins, [], "在托盘线程自身调 stop 不得 join 自己")

    def test_tray_stop_does_not_wait_when_begin_invoke_fails(self):
        import types
        from infrastructure.desktop import tray_icon

        joins = []
        tray = tray_icon.TrayIcon()

        def _boom(_action):
            raise RuntimeError("handle gone")

        tray._form = types.SimpleNamespace(BeginInvoke=_boom)
        tray._thread = types.SimpleNamespace(join=lambda timeout=None: joins.append(timeout))
        with mock.patch.dict(sys.modules, {"System": types.SimpleNamespace(Action=lambda fn: fn)}):
            tray.stop()
        self.assertEqual(joins, [], "BeginInvoke 投递失败时不得傻等")


class SavePrefsWriteFailureTests(unittest.TestCase):
    """保存偏好撞上写不进去（Windows 文件占用）：如实返回失败，绝不把异常抛给界面。"""

    def test_save_prefs_turns_a_denied_write_into_a_failure_result(self):
        try:
            import app as local_app
        except Exception as exc:   # pragma: no cover - 环境缺依赖时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        import types

        tmp = tempfile.TemporaryDirectory(prefix="campus-save-prefs-")
        self.addCleanup(tmp.cleanup)
        prefs_path = Path(tmp.name) / "ui.json"

        def denied(_path, _prefs):
            raise PermissionError(5, "拒绝访问")

        dummy = types.SimpleNamespace()   # save_prefs 只把 patch 交给 update_prefs
        with mock.patch.object(local_app, "PREFS", prefs_path), \
                mock.patch.object(local_app, "_atomic_write_prefs", denied):
            got = local_app.Api.save_prefs(dummy, {"probe": True})
        self.assertFalse(got["ok"], "写不进去不能让界面以为保存成功")
        self.assertEqual(got["error"], "prefs_busy")
        self.assertFalse(prefs_path.exists(), "失败时不得留下半个偏好文件")

    def test_save_prefs_keeps_the_file_when_current_prefs_cannot_be_read(self):
        """读不到当前偏好（文件被占着）：整次放弃，返回失败，文件一个字节都不变。

        读的替身打在文件读取这一层（Path.read_text 只对这一个路径抛），不打在
        app 的读函数名上——打名字的话，把 update_prefs 改回宽松读（读不到就返回
        空字典再合并写回）测不出来，而那正是会冲掉整份偏好的那条路。
        """
        try:
            import app as local_app
        except Exception as exc:   # pragma: no cover - 环境缺依赖时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        import types

        tmp = tempfile.TemporaryDirectory(prefix="campus-save-prefs-read-")
        self.addCleanup(tmp.cleanup)
        prefs_path = Path(tmp.name) / "ui.json"
        prefs_path.write_text(json.dumps({
            "terms_version": "2026-11-03-r4",
            "terms_accepted_at": "2026-11-20 09:00:00",
            "filter": {"q": "讲座", "status": "all"},
        }, ensure_ascii=False), encoding="utf-8")
        before = prefs_path.read_bytes()
        real_read_text = Path.read_text

        def denied(path_self, *args, **kwargs):
            if Path(path_self) == prefs_path:
                raise PermissionError(5, "拒绝访问")
            return real_read_text(path_self, *args, **kwargs)

        dummy = types.SimpleNamespace()   # save_prefs 只把 patch 交给 update_prefs
        with mock.patch.object(local_app, "PREFS", prefs_path), \
                mock.patch.object(Path, "read_text", denied):
            got = local_app.Api.save_prefs(dummy, {"close_action": "hide"})
        self.assertFalse(got["ok"], "读不到当前偏好不能让界面以为保存成功")
        self.assertEqual(got["error"], "prefs_busy")
        self.assertEqual(prefs_path.read_bytes(), before,
                         "读不到当前偏好时绝不拿空字典合并写回，条款同意与筛选都不能丢")



class FeishuWebhookSettingsTests(unittest.TestCase):
    """飞书提醒地址：合并写 config.json 只动 feishu_webhook；读不出就拒绝保存，绝不覆盖。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="campus-feishu-hook-")
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / "config.json"
        self.other = {"site": {"base": "https://example.test"}, "window": {"w": 1280}}

    @staticmethod
    def _read(path):
        return Path(path).read_text(encoding="utf-8")

    @staticmethod
    def _write(path, data):
        Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _seed(self, hook):
        data = dict(self.other)
        if hook is not None:
            data["feishu_webhook"] = hook
        self.config.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_save_keeps_every_other_key(self):
        self._seed("https://example.test/old")
        got = feishu_settings.save(self.config, "  https://example.test/hook/1  ",
                                   read=self._read, write=self._write)
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["url"], "https://example.test/hook/1", "两端空白不能带进配置")
        data = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(data["feishu_webhook"], "https://example.test/hook/1")
        for key, value in self.other.items():
            self.assertEqual(data[key], value, "保存飞书地址不能动 %s" % key)

    def test_empty_address_clears_only_the_webhook(self):
        self._seed("https://example.test/old")
        got = feishu_settings.save(self.config, "   ", read=self._read, write=self._write)
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["url"], "")
        data = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertNotIn("feishu_webhook", data, "清空地址等于关掉提醒")
        for key, value in self.other.items():
            self.assertEqual(data[key], value)

    def test_http_address_is_refused_without_touching_the_file(self):
        self._seed("https://example.test/old")
        before = self.config.read_bytes()
        got = feishu_settings.save(self.config, "http://example.test/hook",
                                   read=self._read, write=self._write)
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "bad_url")
        self.assertIn("https://", got["text"])
        self.assertEqual(self.config.read_bytes(), before, "地址不合法时一个字节都不写")

    def test_unreadable_config_is_refused_and_left_alone(self):
        self._seed("https://example.test/old")
        before = self.config.read_bytes()

        def denied(_path):
            raise PermissionError(5, "拒绝访问")

        got = feishu_settings.save(self.config, "https://example.test/hook/2",
                                   read=denied, write=self._write)
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "config_unreadable")
        self.assertEqual(self.config.read_bytes(), before,
                         "读不出配置时绝不拿空字典合并写回，站点地址不能丢")

    def test_broken_json_is_refused_and_left_alone(self):
        self.config.write_text("{not json", encoding="utf-8")
        before = self.config.read_bytes()
        got = feishu_settings.save(self.config, "https://example.test/hook/3",
                                   read=self._read, write=self._write)
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "config_unreadable")
        self.assertEqual(self.config.read_bytes(), before)

    def test_missing_config_is_created_with_only_the_webhook(self):
        got = feishu_settings.save(self.config, "https://example.test/hook/4",
                                   read=self._read, write=self._write)
        self.assertTrue(got["ok"], got)
        data = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(data, {"feishu_webhook": "https://example.test/hook/4"})

    def test_test_message_posts_to_the_webhook_adapter(self):
        seen = []

        def post(url, body):
            seen.append((url, body.decode("utf-8")))
            return '{"code": 0, "msg": "success"}'

        got = feishu_settings.test_message("https://example.test/hook/5", post=post)
        self.assertTrue(got["ok"], got)
        self.assertEqual(seen[0][0], "https://example.test/hook/5")
        self.assertIn("测试消息", seen[0][1])

    def test_test_message_accepts_status_code_zero(self):
        got = feishu_settings.test_message(
            "https://example.test/hook/5b",
            post=lambda _url, _body: '{"StatusCode": 0, "StatusMessage": "success"}',
        )
        self.assertTrue(got["ok"], got)

    def test_test_message_rejects_nonzero_business_code_without_url(self):
        long_msg = "Key Words Not Found\n\x00" + "字" * 120
        reply = json.dumps({"code": 19024, "msg": long_msg}, ensure_ascii=False)
        got = feishu_settings.test_message(
            "https://example.test/hook/5c",
            post=lambda _url, _body: reply,
        )
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "rejected")
        self.assertIn("19024", got["text"])
        self.assertNotIn("\n", got["text"])
        self.assertNotIn("example.test", got["text"])
        self.assertLessEqual(len(got["text"].split("：", 1)[1]), 80)

    def test_test_message_rejects_non_json_reply(self):
        got = feishu_settings.test_message(
            "https://example.test/hook/5d",
            post=lambda _url, _body: "<html>502 Bad Gateway</html>",
        )
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "bad_reply")
        self.assertNotIn("example.test", got["text"])

    def test_test_message_failure_explains_without_echoing_the_address(self):
        def post(_url, _body):
            raise OSError("连接被重置")

        got = feishu_settings.test_message("https://example.test/hook/6", post=post)
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "send_failed")
        self.assertIn("OSError", got["text"], "说清失败类别，才查得下去")
        self.assertNotIn("example.test", got["text"], "失败文案不回显地址")


class FeishuWebhookApiTests(unittest.TestCase):
    """两个薄 Api：前端只认 {ok, url/text} 这一份返回结构。"""

    def setUp(self):
        try:
            import app as local_app
        except Exception as exc:   # pragma: no cover - 环境缺依赖时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app
        tmp = tempfile.TemporaryDirectory(prefix="campus-feishu-api-")
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / "config.json"

    def test_save_api_returns_url_and_keeps_other_keys(self):
        self.config.write_text(json.dumps({"site": {"base": "https://example.test"}},
                                          ensure_ascii=False), encoding="utf-8")
        api = busy_states.build(self)
        with mock.patch.object(self.local_app, "CONFIG_FILE", self.config):
            got = api.save_feishu_webhook("https://example.test/hook/7")
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["url"], "https://example.test/hook/7")
        self.assertIn("已保存", got["text"])
        data = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(data["site"], {"base": "https://example.test"})
        self.assertEqual(data["feishu_webhook"], "https://example.test/hook/7")

    def test_test_api_forwards_to_the_injected_adapter(self):
        calls = []
        api = busy_states.build(self)
        def fake_post(url, body, timeout=10.0):
            calls.append((url, body))
            return '{"code": 0}'

        with mock.patch.object(self.local_app._feishu_webhook_post, "post_json",
                               fake_post):
            got = api.test_feishu_webhook("https://example.test/hook/8")
        self.assertTrue(got["ok"], got)
        self.assertEqual(calls[0][0], "https://example.test/hook/8")


class FrontReadyTraceTests(unittest.TestCase):
    """前端握手回 ok；设了 CAMPUS_TRACE 才往那份文件记一笔，供排查启动卡住。"""

    def test_front_ready_writes_trace_when_asked(self):
        tmp = tempfile.TemporaryDirectory(prefix="campus-front-ready-")
        self.addCleanup(tmp.cleanup)
        trace = Path(tmp.name) / "trace.log"
        api = busy_states.build(self)
        with mock.patch.dict("os.environ", {"CAMPUS_TRACE": str(trace)}):
            self.assertEqual(api.front_ready(), {"ok": True})
        self.assertEqual(trace.read_text(encoding="utf-8"), "front_ready\n")


class FeishuConfigLocationTests(unittest.TestCase):
    """飞书地址的位置：冻结态在数据目录，旧位置的地址启动时迁过来，目标已有合法地址就不动。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="campus-feishu-loc-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    @staticmethod
    def _read(path):
        return Path(path).read_text(encoding="utf-8")

    @staticmethod
    def _write(path, data):
        Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _put(self, path, data):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._write(path, data)
        return path

    def test_config_file_path_frozen_lives_in_data_dir(self):
        from infrastructure.stores import runtime_paths
        data = self.root / "data"
        here = self.root / "app"
        self.assertEqual(runtime_paths.config_file_path(frozen=True, here=here, data_dir=data),
                         data / "config.json")
        self.assertEqual(runtime_paths.config_file_path(frozen=False, here=here, data_dir=data),
                         here / "config.json")

    def test_legacy_candidates_newest_version_first_then_install_root(self):
        from infrastructure.stores import runtime_paths
        versions = self.root / "versions"
        for name in ("1.3.0", "1.10.0", "1.3.1", ".staging-x"):
            (versions / name).mkdir(parents=True, exist_ok=True)
        here = versions / "1.3.1"
        self.assertEqual(runtime_paths.legacy_config_candidates(here), [
            here / "config.json",
            versions / "1.10.0" / "config.json",
            versions / "1.3.0" / "config.json",
            self.root / "config.json",
        ])

    def test_legacy_candidates_outside_versions_is_only_the_run_dir(self):
        from infrastructure.stores import runtime_paths
        here = self.root / "app"
        self.assertEqual(runtime_paths.legacy_config_candidates(here), [here / "config.json"])

    def test_migrate_keeps_existing_valid_target_address(self):
        target = self._put(self.root / "data" / "config.json",
                           {"feishu_webhook": "https://example.test/new"})
        old = self._put(self.root / "old" / "config.json",
                        {"feishu_webhook": "https://example.test/old"})
        got = feishu_settings.migrate_legacy(target, [old], read=self._read, write=self._write)
        self.assertIsNone(got)
        self.assertEqual(json.loads(self._read(target)),
                         {"feishu_webhook": "https://example.test/new"})

    def test_migrate_takes_first_valid_candidate_and_keeps_other_keys(self):
        target = self._put(self.root / "data" / "config.json",
                           {"site": {"base": "https://example.test"}})
        bad_json = self.root / "a" / "config.json"
        bad_json.parent.mkdir(parents=True, exist_ok=True)
        bad_json.write_text("{not json", encoding="utf-8")
        plain = self._put(self.root / "b" / "config.json",
                          {"feishu_webhook": "http://example.test/plain"})
        good = self._put(self.root / "c" / "config.json",
                         {"feishu_webhook": "https://example.test/good", "window": {"w": 1}})
        later = self._put(self.root / "d" / "config.json",
                          {"feishu_webhook": "https://example.test/later"})
        candidates = [self.root / "missing" / "config.json", bad_json, plain, good, later]
        got = feishu_settings.migrate_legacy(target, candidates, read=self._read, write=self._write)
        self.assertTrue(got["ok"], got)
        self.assertEqual(json.loads(self._read(target)),
                         {"site": {"base": "https://example.test"},
                          "feishu_webhook": "https://example.test/good"})
        self.assertEqual(json.loads(self._read(good)),
                         {"feishu_webhook": "https://example.test/good", "window": {"w": 1}},
                         "旧文件只读，不改写")

    def test_migrate_refuses_to_overwrite_unreadable_target(self):
        target = self.root / "data" / "config.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("{broken", encoding="utf-8")
        old = self._put(self.root / "old" / "config.json",
                        {"feishu_webhook": "https://example.test/old"})
        got = feishu_settings.migrate_legacy(target, [old], read=self._read, write=self._write)
        self.assertFalse(got["ok"], got)
        self.assertEqual(got["error"], "config_unreadable")
        self.assertEqual(target.read_text(encoding="utf-8"), "{broken")

    def test_migrate_without_any_candidate_returns_none_and_writes_nothing(self):
        target = self.root / "data" / "config.json"
        got = feishu_settings.migrate_legacy(target, [self.root / "x" / "config.json"],
                                             read=self._read, write=self._write)
        self.assertIsNone(got)
        self.assertFalse(target.exists())

    def _app(self):
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 仅在缺依赖的环境触发
            self.skipTest("local/app.py 无法导入：%s" % exc)
        return local_app

    def test_standalone_exe_layout_migrates_before_returning_no_thread(self):
        local_app = self._app()
        here = self.root / "app"
        self._put(here / "config.json", {"feishu_webhook": "https://example.test/from-exe"})
        data_dir = self.root / "data"
        with mock.patch.object(local_app, "DATA_DIR", data_dir):
            thread = local_app.sweep_versions_in_background(
                frozen=True, here=here, version="1.3.1", sweep=mock.Mock())
        self.assertIsNone(thread, "独立 EXE 没有版本目录可清理")
        self.assertEqual(json.loads(self._read(data_dir / "config.json")),
                         {"feishu_webhook": "https://example.test/from-exe"})

    def test_migration_error_is_logged_and_cleanup_still_runs(self):
        local_app = self._app()
        logged = []
        sweep = mock.Mock(return_value={"removed": [], "failed": []})
        with mock.patch.object(local_app, "DATA_DIR", self.root / "data"), \
                mock.patch.object(local_app._feishu_settings, "migrate_legacy",
                                  side_effect=RuntimeError("boom")):
            thread = local_app.sweep_versions_in_background(
                frozen=True, here=self.root / "versions" / "1.3.1", version="1.3.1",
                sweep=sweep, log=lambda **fields: logged.append(fields))
        thread.join(5)
        self.assertEqual(logged, [{"error": "RuntimeError"}])
        sweep.assert_called_once()


class LoginExpiredPushTransportTests(unittest.TestCase):
    """失效推送经注入端口发送：应用层不自己联网，端口失败只记一行日志。"""

    HOOK = "https://hook.invalid/opaque"

    def _run(self, port_failure=None):
        from application.login.login_recovery import LoginRecovery

        sent, logs = [], []
        done = threading.Event()

        def post_json(url, body):
            try:
                sent.append((url, body))
                if port_failure is not None:
                    raise port_failure
            finally:
                done.set()

        service = LoginRecovery(coordination=None, lock=threading.Lock(),
                                ports={"post_json": post_json})
        service.push_expired(webhook=self.HOOK,
                             emit=lambda kind, payload: logs.append(payload))
        self.assertTrue(done.wait(2.0), "推送没有走注入端口")
        return sent, logs

    def test_push_goes_through_the_injected_port_without_account_fields(self):
        sent, logs = self._run()
        self.assertEqual(len(sent), 1, "只发一次，不重试")
        url, body = sent[0]
        self.assertEqual(url, self.HOOK)
        text = body.decode("utf-8")
        payload = json.loads(text)
        self.assertEqual(payload["msg_type"], "interactive")
        self.assertIn("登录已失效", json.dumps(payload, ensure_ascii=False))
        for banned in ("username", "password", "token", "student"):
            self.assertNotIn(banned, text, "推送体不得带账号或登录信息")
        self.assertTrue(any("已推送到飞书" in str(item) for item in logs))

    def test_port_failure_only_logs_the_exception_type(self):
        sent, logs = self._run(port_failure=TimeoutError("timeout"))
        self.assertEqual(len(sent), 1)
        self.assertTrue(any("飞书推送失败：TimeoutError" in str(item) for item in logs),
                        "端口失败只记类型，不冒异常、不把内容写进日志")


class LoginExpiredPushTests(unittest.TestCase):
    """登录失效推飞书：本次运行里有效过、之后变成失效才推，同一次失效只推一次。"""

    def _note(self):
        import types
        from application.login.login_recovery import LoginRecovery

        api = types.SimpleNamespace(pushes=[])
        service = LoginRecovery(coordination=None, lock=threading.Lock(), ports={
            "push_expired": lambda: api.pushes.append(1),
            "silent_state": lambda: (False, ""),
            "log_event": lambda *args, **kwargs: None,
        })
        return service.note_conclusion, api

    def test_push_once_after_valid_then_expired(self):
        note, api = self._note()
        note("expired")
        self.assertEqual(api.pushes, [], "启动时就失效（没校验成功过）不推")
        note("valid")
        note("expired")
        note("expired")
        note("unknown")
        self.assertEqual(api.pushes, [1], "同一次失效只推一次")
        note("valid")
        note("expired")
        self.assertEqual(api.pushes, [1, 1], "重新有效后再失效，再推一次")

    def test_push_text_has_no_account_fields(self):
        import ast

        # 推送体在 application.login.login_recovery（「推不推」的判定本来就在那里）
        tree = ast.parse((LOCAL / "application" / "login" / "login_recovery.py").read_text(encoding="utf-8"))
        node = next(item for item in ast.walk(tree)
                    if isinstance(item, ast.FunctionDef) and item.name == "push_expired")
        source = ast.unparse(node)
        for banned in ("username", "student", "token", "CREDENTIAL_FILE", "SESSION_FILE"):
            self.assertNotIn(banned, source, "飞书消息不得带账号或登录信息")
        self.assertIn("回电脑或手机上重新登录", source)


class _OnceSink:
    """登录进程 stdin 替身：只在内存里记下发的行，绝不落盘。"""

    def __init__(self):
        self.written = []

    def write(self, text):
        self.written.append(str(text))

    def flush(self):
        pass


class _OncePipe:
    """登录进程 stdout 替身：测试推一行它吐一行，close 才给 EOF。"""

    def __init__(self):
        import queue
        self._q = queue.Queue()

    def __iter__(self):
        return self

    def __next__(self):
        item = self._q.get()
        if item is None:
            raise StopIteration
        return item

    def push(self, line):
        self._q.put(line + "\n")

    def close(self):
        self._q.put(None)


class _OnceWorker:
    def __init__(self):
        self.stdin = _OnceSink()
        self.stdout = _OncePipe()

    def terminate(self):
        self.stdout.close()


class _FakeCredentialStore:
    """本机加密凭据的内存替身：记下有没有写过，绝不碰 DPAPI 和磁盘。"""

    def __init__(self):
        self.doc = None
        self.bad = False
        self.saves = 0

    @staticmethod
    def _protect(raw):
        return raw

    def has_credentials(self, _path):
        return bool(self.doc)

    def load(self, _path):
        if not self.doc:
            raise ValueError("没有保存的账号")
        return dict(self.doc)

    def stored_username(self, path):
        return self.load(path)["username"]

    def is_bad(self, _path):
        return self.bad

    def mark_bad(self, _path):
        self.bad = True

    def clear_bad(self, _path):
        self.bad = False

    def save(self, _path, username, password):
        self.saves += 1
        self.doc = {"username": str(username), "password": str(password)}
        self.bad = False

    def clear(self, _path):
        self.doc = None
        self.bad = False
        return True


class OnceCredentialAutoReloginTests(unittest.TestCase):
    """冲突 5（settings-gap CR20）：只用这一次的账号密码在这次运行里也能自动登录。

    学校、验证码识别、登录进程和本机加密存储全部替身；账号密码都是虚构的。
    """

    ONCE_USER = "once-user-77"
    ONCE_PASS = "once-pw-fictional-9"
    SAVED_USER = "saved-user-01"
    SAVED_PASS = "saved-pw-fictional-3"

    def setUp(self):
        import shutil

        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app
        tmp = tempfile.mkdtemp(prefix="campus-once-autologin-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.dir = Path(tmp)
        self.data = self.dir / "data"
        self.data.mkdir()
        self.store = _FakeCredentialStore()
        self.ocr = True
        self.worker_commands = []
        for patch in (
            mock.patch.object(local_app, "PREFS", self.dir / "ui.json"),
            mock.patch.object(local_app, "DEVICE_FILE", self.dir / "devices.json"),
            mock.patch.object(local_app, "DATA_DIR", self.data),
            mock.patch.object(local_app, "CREDENTIAL_FILE", self.data / "cred.json"),
            mock.patch.object(local_app, "LOG_FILE", self.data / "grab.log"),
            mock.patch.object(local_app, "ensure_data_dir", lambda: self.data),
            mock.patch.object(local_app, "_credential_store", self.store),
            mock.patch.object(local_app, "_CREDENTIAL_STORE_OK", None),
            mock.patch.object(local_app, "worker_command",
                              lambda *args: ["fake-worker"] + list(args)),
            mock.patch.object(local_app, "DEMO", True),
            mock.patch.object(local_app._advanced_features, "feature_ready",
                              lambda *a, **k: self.ocr),
            mock.patch.object(local_app._advanced_features, "module_available",
                              lambda _module: False),
            mock.patch.object(local_app._tunnel_manager, "tailscale_endpoint",
                              lambda *a, **k: {"available": False, "error": "tailscale_missing",
                                               "state": "missing", "text": "没装"}),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.events = []
        self.api = stop_auto_relogin_on_cleanup(self, local_app.Api(
            emit=lambda kind, payload: self.events.append((kind, payload)),
            terms_gate=lambda: None))
        self.api._phone = FakePhoneService()
        self.addCleanup(self.api.shutdown)
        # 构造完才放开 DEMO：自动登录在演示模式下一律没资格。这个补丁最后登记、
        # 最先收回，shutdown 时 DEMO 已回到 True，不写任何生命周期记录
        demo = mock.patch.object(local_app, "DEMO", False)
        demo.start()
        self.addCleanup(demo.stop)
        self.workers = []
        self._wire_relay(self.api._relay)

    def _wire_relay(self, relay):
        relay._emit = self.api._emit

        def spawn(_args):
            worker = _OnceWorker()
            self.workers.append(worker)
            return worker
        relay._spawn = spawn

    def _stage_once(self):
        result = self.api.prepare_phone_relogin(self.ONCE_USER, self.ONCE_PASS, save=False)
        self.assertTrue(result["ok"], result)

    def _save(self):
        self.store.doc = {"username": self.SAVED_USER, "password": self.SAVED_PASS}

    def _sent_credentials(self):
        self.assertTrue(self.workers, "应该已经起了一个登录进程")
        first = json.loads(self.workers[-1].stdin.written[0])
        self.assertEqual(first["kind"], "credentials")
        return first

    def _wait(self, predicate, what):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.02)
        self.fail("等不到：%s" % what)

    def _fail_with_bad_password(self, flow_id):
        worker = self.workers[-1]
        worker.stdout.push("[login] " + json.dumps(
            {"kind": "failed", "flow_id": flow_id, "error": "bad_password"}))
        worker.stdout.close()
        self._wait(lambda: not self.api._relay.state()["live"], "这一场结束")
        self._wait(lambda: self.api._login_recovery.once_creds_rejected, "收尾回调记下密码不对")

    # ---------- 资格 ----------
    def test_only_this_run_with_ocr_enabled_is_eligible(self):
        self.assertFalse(self.api._auto_relogin_eligible(), "什么账号都没有时没资格")
        self._stage_once()
        self.assertTrue(self.api._auto_relogin_eligible(),
                        "只用这一次的账号 + 识别已启用，就和保存过一样能自动登录")
        self.assertEqual(self.api._relogin_wait_s(), self.local_app.RELOGIN_WAIT_S,
                         "电脑能自己登录，报名进程就该等它")

    def test_only_this_run_without_ocr_is_not_eligible(self):
        self.ocr = False
        self._stage_once()
        self.assertFalse(self.api._auto_relogin_eligible(), "识别没启用这一条不放宽")
        self.assertEqual(self.api._relogin_wait_s(), 0.0)

    def test_saved_copy_staged_for_the_phone_is_not_a_this_run_credential(self):
        self._save()
        self.assertTrue(self.api.prepare_phone_relogin()["ok"], "不带输入时暂存的是保存的账号")
        self.store.doc = None
        self.assertTrue(self.api._relay.has_staged())
        self.assertFalse(self.api._auto_relogin_eligible(),
                         "暂存区里保存账号的副本不算「只用这一次」（be-fields A3）")

    # ---------- 取哪一份 ----------
    def test_only_this_run_is_used_when_nothing_is_saved(self):
        self._stage_once()
        result = self.api._begin_auto_relogin_once()
        self.assertTrue(result["ok"], result)
        sent = self._sent_credentials()
        self.assertEqual(sent["username"], self.ONCE_USER)
        self.assertEqual(sent["password"], self.ONCE_PASS)
        self.assertEqual(self.api._login_recovery.relay_creds_source, "typed")
        self.assertEqual(self.store.saves, 0, "只用这一次的账号不落盘")
        self.api._relay.cancel()

    def test_saved_credential_wins_when_both_are_present(self):
        self._stage_once()
        self._save()
        self.assertTrue(self.api._auto_relogin_eligible())
        result = self.api._begin_auto_relogin_once()
        self.assertTrue(result["ok"], result)
        sent = self._sent_credentials()
        self.assertEqual(sent["username"], self.SAVED_USER, "两者都有时以保存的为准")
        self.assertEqual(sent["password"], self.SAVED_PASS)
        self.assertEqual(self.api._login_recovery.relay_creds_source, "saved")
        self.api._relay.cancel()

    # ---------- 学校说密码错 ----------
    def test_wrong_password_pauses_and_clears_the_this_run_credential(self):
        self._stage_once()
        result = self.api._begin_auto_relogin_once()
        self.assertTrue(result["ok"], result)
        self._fail_with_bad_password(result["flow_id"])
        self.assertFalse(self.api._relay.has_staged(), "内存里那份被清掉，绝不再试")
        self.assertFalse(self.store.bad, "没有保存的账号，不在磁盘上留暂停标记")
        self.assertTrue(self.api._auto_relogin_paused(), "进入「暂停到更新密码」")
        self.assertFalse(self.api._auto_relogin_eligible())
        self.assertEqual(self.api._relogin_wait_s(), 0.0)
        self.assertEqual(self.api._begin_auto_relogin_once()["error"], "bad_password")
        spawned = len(self.workers)
        self.api._auto_relogin.observe_check("expired")
        self.api._auto_relogin.request_recover()
        self.api._auto_relogin.tick()
        self.assertEqual(self.api._auto_relogin.snapshot()["state"], "paused")
        self.assertEqual(len(self.workers), spawned, "暂停时不再起登录进程")
        # 用户输入新的账号密码才解除
        self._stage_once()
        self.assertFalse(self.api._auto_relogin_paused())
        self.assertTrue(self.api._auto_relogin_eligible())

    def test_saving_a_new_password_also_lifts_the_pause(self):
        self._stage_once()
        result = self.api._begin_auto_relogin_once()
        self._fail_with_bad_password(result["flow_id"])
        self.assertTrue(self.api._auto_relogin_paused())
        with mock.patch.object(self.local_app, "_credential_store_available", lambda: True):
            self.assertTrue(self.api.save_relogin_credentials(
                self.SAVED_USER, self.SAVED_PASS)["ok"])
        self.assertFalse(self.api._auto_relogin_paused())
        self.assertTrue(self.api._auto_relogin_eligible())

    # ---------- 进程退出 / 中继服务重建 ----------
    def test_eligibility_disappears_when_the_relay_goes_away(self):
        from application.login.login_relay_service import LoginRelayService

        self._stage_once()
        self.assertTrue(self.api._auto_relogin_eligible())
        old = self.api._relay
        rebuilt = LoginRelayService(spawn=lambda _args: _OnceWorker(), now=time.monotonic)
        self.addCleanup(rebuilt.shutdown)
        self.api._relay = rebuilt
        old.shutdown()
        self.assertEqual(self.api._login_recovery.relay_creds_source, "typed", "来源标签还在，账号已经没了")
        self.assertFalse(self.api._auto_relogin_eligible(), "中继服务重建后资格消失")
        self.api._relay = old
        self.assertFalse(old.has_staged(), "关闭收尾清掉了暂存")
        self.assertFalse(self.api._auto_relogin_eligible(), "程序退出（shutdown）后资格消失")

    # ---------- 不落盘、不进日志、不进快照 ----------
    def test_password_never_reaches_logs_snapshots_or_disk(self):
        self._stage_once()
        self.assertTrue(self.api._auto_relogin_eligible())
        result = self.api._begin_auto_relogin()
        self.assertTrue(result["ok"], result)
        live = [self.api.advanced_features_state(), self.api.phone_access_state(),
                self.api._phone_raw_state(), self.api._auto_relogin.snapshot()]
        self._fail_with_bad_password(result["flow_id"])
        after = [self.api.advanced_features_state(), self.api.phone_access_state(),
                 self.api._phone_raw_state(), self.api._auto_relogin.snapshot()]
        dump = json.dumps(live + after + [list(self.events)], ensure_ascii=False, default=str)
        self.assertNotIn(self.ONCE_PASS, dump, "快照与界面事件里出现了密码")
        self.assertNotIn(self.ONCE_USER, dump, "快照与界面事件里只许出现打码账号")
        log = self.data / "grab.log"
        self.assertTrue(log.is_file(), "自动登录的发起与失败应该写了日志行")
        log_text = log.read_text(encoding="utf-8")
        self.assertIn("auto_relogin_started", log_text)
        self.assertNotIn(self.ONCE_PASS, log_text)
        self.assertNotIn(self.ONCE_USER, log_text)
        self.assertEqual(self.store.saves, 0, "只用这一次的账号没有写进加密存储")
        for item in self.dir.rglob("*"):
            if item.is_file():
                self.assertNotIn(self.ONCE_PASS, item.read_text(encoding="utf-8", errors="replace"),
                                 "临时目录里的文件出现了密码")


class PhonePcListErrorTests(unittest.TestCase):
    """BE2/EX05：手机快照的 pc_list_error（电脑侧最近一次拉活动列表失败）。

    正常为 None；失败带固定安全短语与北京 HH:MM（不放堆栈/路径/账号）；
    成功刷新即清空；worker 的原始输出与异常文本不得透传进快照。
    """

    def setUp(self):
        import shutil

        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app
        tmp = tempfile.mkdtemp(prefix="campus-pclist-err-")
        self.addCleanup(shutil.rmtree, tmp, True)
        data = Path(tmp) / "data"
        data.mkdir()
        for patch in (
            mock.patch.object(local_app, "PREFS", Path(tmp) / "ui.json"),
            mock.patch.object(local_app, "DATA_DIR", data),
            mock.patch.object(local_app, "DEMO", True),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.api = stop_auto_relogin_on_cleanup(self, local_app.Api())
        self.api._phone = FakePhoneService()

    # ---------- 正常态 ----------
    def test_snapshot_has_null_pc_list_error_by_default(self):
        raw = self.api._phone_raw_state()
        self.assertIsNone(raw["pc_list_error"],
                          "没失败过：pc_list_error 必须是 null（纯增量字段，旧字段不动）")

    # ---------- 失败态 ----------
    def test_failure_records_short_reason_and_beijing_hhmm(self):
        self.api._note_pc_list_error("活动列表没能加载")
        raw = self.api._phone_raw_state()
        error = raw["pc_list_error"]
        self.assertIsNotNone(error)
        self.assertEqual(error["reason"], "活动列表没能加载")
        self.assertRegex(error["at"], r"^\d{2}:\d{2}$",
                         "时刻必须是北京 HH:MM（school_time_text 口径）")

    def test_error_at_prefers_the_last_successful_refresh_time(self):
        """R-P3-4：pc_list_error.at 优先取最后一次成功刷新的时刻——原型句
        「现在显示的是 {HH:MM} 更新的列表」说的是手机正在展示的那份列表
        （来自最后一次成功刷新），不是失败发生的时刻；从没成功过才退失败时刻。
        时钟钉在两个相差一小时的时刻上，避免 HH:MM 粒度下两刻同分导致断言失真。"""
        moment = {"now": 1700000000.0}          # 北京 2023-11-15 06:13
        real_text = self.local_app.school_time_text
        patch = mock.patch.object(
            self.local_app, "school_time_text",
            lambda epoch=None, now_fn=None: real_text(moment["now"] if epoch is None else epoch))
        patch.start()
        self.addCleanup(patch.stop)
        self.api._do_list_inner()          # DEMO：走成功分支，记下成功时刻
        ok_at = self.api._activity_list.pc_list_ok_at
        self.assertRegex(ok_at, r"^\d{2}:\d{2}$", "成功时刻也是北京 HH:MM")
        moment["now"] = 1700000000.0 + 3600   # 一小时后才失败
        self.api._note_pc_list_error("活动列表没能加载")
        error = self.api._phone_raw_state()["pc_list_error"]
        self.assertIsNotNone(error)
        self.assertEqual(error["at"], ok_at,
                         "at 取最后一次成功刷新的时刻，不是失败时刻")
        # 再次成功：错误清空，成功时刻随刷新推进到新的 HH:MM
        self.api._do_list_inner()
        self.assertIsNone(self.api._phone_raw_state()["pc_list_error"])
        self.assertNotEqual(self.api._activity_list.pc_list_ok_at, ok_at,
                            "成功时刻随刷新推进（不是停在第一次）")

    def test_worker_output_and_exceptions_never_reach_the_field(self):
        """失败原因只许固定短语：带路径/账号样子的字符串即使被调用方塞进来，
        也不该由这里负责透传——钉住「原因来自常量表」这一层。"""
        self.api._note_pc_list_error("活动列表没能加载")
        raw = self.api._phone_raw_state()
        self.assertEqual(raw["pc_list_error"],
                         {"reason": "活动列表没能加载", "at": raw["pc_list_error"]["at"]})
        # 投影后仍只这两个键，值是短语与时刻
        from domain.phone.phone_rules import project_state
        projected = project_state(self.api._phone_raw_state())
        self.assertEqual(set(projected["pc_list_error"].keys()), {"reason", "at"})

    # ---------- 成功清空 ----------
    def test_successful_list_refresh_clears_the_error(self):
        self.api._note_pc_list_error("活动列表没能加载")
        self.assertIsNotNone(self.api._phone_raw_state()["pc_list_error"])
        self.api._do_list_inner()          # DEMO：走成功分支并清空
        self.assertIsNone(self.api._phone_raw_state()["pc_list_error"],
                          "成功刷新后必须清空，手机不再亮「列表没加载」")

    def test_demo_snapshot_keeps_other_fields_unchanged(self):
        """纯增量：pc_list_error 进来后，activities/login/busy 等旧键照旧。"""
        raw = self.api._phone_raw_state()
        self.assertIn("activities", raw)
        self.assertIn("login", raw)
        self.assertIn("busy", raw)
        self.assertIn("business_clock", raw)
        self.assertIn("pc_list_error", raw)


class PhoneLoginRecoveringTests(unittest.TestCase):
    """手机快照的 login.recovering：学校判失效且电脑正在静默自动重登时才为真。"""

    def setUp(self):
        import shutil

        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        tmp = tempfile.mkdtemp(prefix="campus-phone-recovering-")
        self.addCleanup(shutil.rmtree, tmp, True)
        data = Path(tmp) / "data"
        data.mkdir()
        for patch in (
            mock.patch.object(local_app, "PREFS", Path(tmp) / "ui.json"),
            mock.patch.object(local_app, "DATA_DIR", data),
            mock.patch.object(local_app, "DEMO", True),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.api = stop_auto_relogin_on_cleanup(self, local_app.Api())
        self.api._phone = FakePhoneService()

    def test_recovering_follows_the_last_school_check_and_silent_state(self):
        self.api._login_recovery.last_check = {"result": "expired", "checked_at": time.time()}
        with mock.patch.object(self.api, "_silent_relogin_state", return_value=(True, "")):
            login = self.api._phone_raw_state()["login"]
        self.assertEqual(login["last_check_state"], "expired")
        self.assertIs(login["recovering"], True)
        with mock.patch.object(self.api, "_silent_relogin_state",
                               return_value=(False, "retry_pending")):
            self.assertIs(self.api._phone_raw_state()["login"]["recovering"], False)

    def test_no_recovering_when_the_school_did_not_say_expired(self):
        self.api._login_recovery.last_check = {"result": "valid", "checked_at": time.time()}
        with mock.patch.object(self.api, "_silent_relogin_state",
                               side_effect=AssertionError("valid 时不该去读恢复条件")):
            login = self.api._phone_raw_state()["login"]
        self.assertNotIn("recovering", login)


class VersionSwitchLaunchTests(unittest.TestCase):
    """C1：版本目录切换的启动器拉起后，主程序自己走现有退出路径，界面不停在「启动中…」。

    全部替身：不真的起进程、不真的关窗口；Api 经 stop_auto_relogin_on_cleanup 收线程。
    """

    def _app(self):
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 仅在缺依赖的环境触发
            self.skipTest("local/app.py 无法导入：%s" % exc)
        return local_app

    def _api(self, local_app):
        from fixtures.business_clock import TestWallClock
        api = stop_auto_relogin_on_cleanup(self, local_app.Api(clock=TestWallClock(),
                                                               emit=mock.Mock()))
        api._updates._update_result = {"state": "ready_to_restart", "latest_version": "1.2.2",
                              "request_id": "rid-update"}
        api._updates._update_staging_path = "D:/versions/.staging-rid-update"
        return api

    def _launch(self, local_app, api, *, popen):
        """在「冻结 + 启动器存在」的替身环境里调一次 update_launch，返回 (结果, 被推迟的动作)。"""
        scheduled = []
        with tempfile.TemporaryDirectory() as name:
            launcher = Path(name) / "update-launcher.exe"
            launcher.write_bytes(b"launcher")
            paths = {"root": Path("D:/versions"), "current_file": Path("D:/current.json"),
                     "base_dir": Path("D:/versions/1.2.1")}
            with mock.patch.object(local_app.sys, "frozen", True, create=True), \
                    mock.patch.object(local_app, "version_switch_available", return_value=True):
                with mock.patch.object(local_app, "resolve_update_launcher_path",
                                       return_value=launcher):
                    with mock.patch.object(local_app, "update_version_paths",
                                           return_value=paths):
                        with mock.patch.object(local_app.subprocess, "Popen", popen):
                            with mock.patch.object(
                                    local_app, "defer_close_action",
                                    lambda callback, delay=0.25: scheduled.append((callback, delay))):
                                result = api.update_launch("rid-update")
        return result, scheduled

    def test_launcher_started_publishes_started_text_and_schedules_exit(self):
        local_app = self._app()
        api = self._api(local_app)
        popen = mock.Mock()
        result, scheduled = self._launch(local_app, api, popen=popen)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["text"].startswith("更新启动器已启动"), result["text"])
        popen.assert_called_once()
        payloads = [call.args[1] for call in api._emit.call_args_list
                    if call.args[0] == "update"]
        self.assertEqual(payloads[-1]["state"], "launching")
        self.assertTrue(payloads[-1]["text"].startswith("更新启动器已启动"), payloads[-1])
        self.assertEqual(len(scheduled), 1, "启动器拉起后必须安排一次退出")
        callback, delay = scheduled[0]
        self.assertTrue(0.5 <= delay <= 3.0, "留约 1 秒让界面先收到文案")
        api.request_window_close = mock.Mock(return_value={"ok": True})
        callback()
        api.request_window_close.assert_called_once_with("exit")

    def test_launcher_failure_does_not_schedule_exit(self):
        local_app = self._app()
        api = self._api(local_app)
        result, scheduled = self._launch(
            local_app, api, popen=mock.Mock(side_effect=OSError("denied")))
        self.assertFalse(result["ok"])
        self.assertEqual(scheduled, [], "启动器没起来时不能关掉主程序")
        payloads = [call.args[1] for call in api._emit.call_args_list
                    if call.args[0] == "update"]
        self.assertEqual(payloads[-1]["state"], "failed")


class VersionSweepWiringTests(unittest.TestCase):
    """D3：冻结态且正从 versions/<当前版本>/ 运行时，启动后后台清理一次版本目录。"""

    def _app(self):
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 仅在缺依赖的环境触发
            self.skipTest("local/app.py 无法导入：%s" % exc)
        return local_app

    def test_not_frozen_or_not_in_version_dir_does_nothing(self):
        local_app = self._app()
        sweep = mock.Mock()
        for frozen, here in ((False, Path("D:/p/versions/1.2.2")),
                             (True, Path("D:/p/app")),
                             (True, Path("D:/p/versions/9.9.9"))):
            with self.subTest(frozen=frozen, here=str(here)):
                thread = local_app.sweep_versions_in_background(
                    frozen=frozen, here=here, version="1.2.2", sweep=sweep)
                self.assertIsNone(thread)
        sweep.assert_not_called()

    def test_frozen_version_dir_sweeps_once_and_keeps_running_dir(self):
        local_app = self._app()
        calls = []

        def sweep(root, **options):
            calls.append((root, options))
            return {"removed": [], "failed": []}

        thread = local_app.sweep_versions_in_background(
            frozen=True, here=Path("D:/p/versions/1.2.2"), version="1.2.2", sweep=sweep)
        thread.join(5)
        self.assertEqual(len(calls), 1)
        root, options = calls[0]
        self.assertEqual(Path(root), Path("D:/p/versions"))
        self.assertEqual(Path(options["current_file"]), Path("D:/p/current.json"))
        self.assertEqual(Path(options["keep_dir"]), Path("D:/p/versions/1.2.2"))

    def test_sweep_exception_is_logged_not_raised(self):
        local_app = self._app()
        logged = []

        def sweep(root, **options):
            raise RuntimeError("boom")

        thread = local_app.sweep_versions_in_background(
            frozen=True, here=Path("D:/p/versions/1.2.2"), version="1.2.2",
            sweep=sweep, log=lambda **fields: logged.append(fields))
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(logged, [{"error": "RuntimeError"}])

    def test_undeletable_entries_are_logged_as_a_count_only(self):
        """日志只带数量，不带目录名或路径（经 Api._log_event 落 grab.log）。"""
        local_app = self._app()
        logged = []
        thread = local_app.sweep_versions_in_background(
            frozen=True, here=Path("D:/p/versions/1.2.2"), version="1.2.2",
            sweep=lambda root, **options: {"removed": [], "failed": ["0.9.0", ".old-x"]},
            log=lambda **fields: logged.append(fields))
        thread.join(5)
        self.assertEqual(logged, [{"failed": 2}])


class VersionSwitchSelectionTests(unittest.TestCase):
    """C3：只有能走版本目录切换的环境才下载版本目录包，否则直接走完整安装器。

    独立 EXE、源码态、缺 update-launcher、不在 versions/<当前版本>/ 下运行时，
    旧代码仍下载版本目录包并 stage，之后 update_launch 又拒绝切换，用户走进死胡同。
    """

    NAME = "campus-activity-watch-installer-v1.2.2-win-x64.exe"
    BASE = "https://example.invalid/releases/download/v1.2.2/"

    def _app(self):
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 仅在缺依赖的环境触发
            self.skipTest("local/app.py 无法导入：%s" % exc)
        return local_app

    def _download(self, local_app, *, switch_available, payload_effect=None):
        """跑一次更新下载的线程任务，返回 (api, 安装器下载替身, 版本包下载替身)。"""
        from fixtures.business_clock import TestWallClock
        api = stop_auto_relogin_on_cleanup(self, local_app.Api(clock=TestWallClock(),
                                                               emit=mock.Mock()))
        target = {"version": "1.2.2",
                  "files": [{"path": "a.exe", "bytes": 1, "sha256": "aa" * 32}],
                  "target_manifest_sha256": "00" * 32}
        installer = {"name": self.NAME, "url": self.BASE + self.NAME,
                     "bytes": 1024, "sha256": "ab" * 32,
                     "full": {"name": "payload.zip", "url": self.BASE + "payload.zip",
                              "bytes": 4, "sha256": "cd" * 32,
                              "target_version": "1.2.2", "target_manifest": target}}
        api._updates._update_installer = installer
        api._updates._update_result = {"request_id": "check-1", "state": "available",
                              "latest_version": "1.2.2", "installer": installer}
        installer_path = str(Path(tempfile.gettempdir()).resolve() / "campus-update-x" / self.NAME)
        with mock.patch.object(local_app, "version_switch_available",
                               return_value=switch_available):
            with mock.patch.object(local_app.updater, "download_installer", return_value={
                    "ok": True, "path": installer_path, "bytes": 1024,
                    "sha256": "ab" * 32}) as installer_download:
                with mock.patch.object(
                        local_app.updater, "download_payload",
                        side_effect=payload_effect
                        or AssertionError("不应下载版本目录包")) as payload_download:
                    api._update_actions.run_download("dl-1", installer)
        return api, installer_download, payload_download

    def test_unavailable_environment_downloads_installer_only(self):
        local_app = self._app()
        api, installer_download, payload_download = self._download(
            local_app, switch_available=False)
        payload_download.assert_not_called()
        installer_download.assert_called_once()
        self.assertEqual(api._updates._update_result["state"], "ready_to_install")

    def test_switch_environment_still_downloads_version_payload(self):
        local_app = self._app()
        # 用「用户取消」结束版本包下载：这条用例只看选路，不走后续 stage
        api, installer_download, payload_download = self._download(
            local_app, switch_available=True,
            payload_effect=lambda *args, **kwargs: {
                "ok": False, "error_code": "cancelled", "text": "已取消"})
        payload_download.assert_called_once()
        installer_download.assert_not_called()

    def _available(self, local_app, *, frozen, here, launcher_exists):
        with tempfile.TemporaryDirectory() as name:
            launcher = Path(name) / "update-launcher.exe"
            if launcher_exists:
                launcher.write_bytes(b"launcher")
            return local_app.version_switch_available(
                frozen=frozen, here=Path(here), version="1.2.2", launcher=launcher)

    def test_source_state_is_unavailable(self):
        local_app = self._app()
        self.assertFalse(self._available(
            local_app, frozen=False, here="D:/p/versions/1.2.2", launcher_exists=True))

    def test_missing_launcher_is_unavailable(self):
        local_app = self._app()
        self.assertFalse(self._available(
            local_app, frozen=True, here="D:/p/versions/1.2.2", launcher_exists=False))

    def test_not_running_from_version_dir_is_unavailable(self):
        local_app = self._app()
        for here in ("D:/p/app", "D:/p/versions/9.9.9"):
            with self.subTest(here=here):
                self.assertFalse(self._available(
                    local_app, frozen=True, here=here, launcher_exists=True))

    def test_frozen_version_dir_with_launcher_is_available(self):
        local_app = self._app()
        self.assertTrue(self._available(
            local_app, frozen=True, here="D:/p/versions/1.2.2", launcher_exists=True))


class WindowVisibilityTests(unittest.TestCase):
    """window_visibility：界面自动刷新列表前问后端「窗口是不是藏到托盘了」。

    pywebview 隐藏窗口时 document.hidden 是否为真无法离线验证，所以界面同时问后端
    的 _window_hidden；这个接口只读、只回一个布尔，不带别的字段。
    """

    def setUp(self):
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        tmp = tempfile.mkdtemp(prefix="campus-window-visibility-")
        self.addCleanup(shutil.rmtree, tmp, True)
        for patch in (
            mock.patch.object(local_app, "PREFS", Path(tmp) / "ui.json"),
            mock.patch.object(local_app, "DEMO", True),
            mock.patch.object(local_app, "DEVICE_FILE", Path(tmp) / "devices.json"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.api = stop_auto_relogin_on_cleanup(self, local_app.Api())

    def test_reports_hidden_true_when_window_is_in_the_tray(self):
        self.api._desktop_window.hidden = True
        self.assertEqual(self.api.window_visibility(), {"hidden": True})

    def test_reports_hidden_false_when_window_is_shown(self):
        self.api._desktop_window.hidden = False
        self.assertEqual(self.api.window_visibility(), {"hidden": False})

    def test_returns_only_the_hidden_key(self):
        self.api._desktop_window.hidden = True
        self.assertEqual(set(self.api.window_visibility()), {"hidden"})


class DesktopWindowMemoryTests(unittest.TestCase):
    """隐藏时把 WebView2 的内存占用目标降一档、叫回来调回（决策 021 第 10 条）。

    端口由组合根注入，application 层只让这一档跟着隐藏与叫回走：调不动就吞掉，
    绝不影响隐藏和叫回本身。
    """

    def _window(self, memory):
        from application.coordination import Coordinator
        from application.desktop.desktop_window import DesktopWindow
        coord = Coordinator(plan_state=lambda: "")
        logs = []
        fake = type("Window", (), {"hide": lambda self: None, "show": lambda self: None,
                                   "restore": lambda self: None})()
        tray = SimpleNamespace(start=lambda: True, notify=lambda *a: None, stop=lambda: None)
        ports = {"tray_factory": lambda **kwargs: tray, "phone_live": lambda: True,
                 "log": logs.append, "webview_memory": memory}
        win = DesktopWindow(lock=coord.lock, coordination=coord, ports=ports)
        win.window = fake
        return win, logs

    def test_hiding_lowers_the_level_and_waking_restores_it(self):
        levels = []

        def memory(low):
            levels.append(low)
            return True

        win, _logs = self._window(memory)
        win.mark_hidden_launch()
        self.assertTrue(win.hide_window()["ok"])
        self.assertTrue(win.show_window()["ok"])
        self.assertEqual(levels, [True, True, False],
                         "后台启动降档、隐藏降档、叫回调回")

    def test_a_broken_port_never_blocks_hiding_or_waking(self):
        calls = []

        def broken(low):
            calls.append(low)
            raise OSError("拿不到 WebView2")

        win, logs = self._window(broken)
        self.assertTrue(win.hide_window()["ok"])
        self.assertTrue(win.show_window()["ok"])
        self.assertTrue(win.mark_hidden_launch()["ok"])
        self.assertEqual(calls, [True, False, True], "每次都试，不因抛错跳过")
        self.assertEqual(len([line for line in logs if "内存" in line]), 1,
                         "调不动只记一次日志，不每次隐藏都刷")


class VersionDownloadFlowTests(unittest.TestCase):
    """U1/U2：版本目录更新的取消口径，以及推给界面的失败文案不带本机路径。"""

    VERSION_BASE = "1.2.1"

    def _installer(self):
        manifest = {"version": "1.2.2", "files": []}
        return {
            "name": "setup.exe", "url": "https://example.invalid/setup.exe",
            "bytes": 10, "sha256": "ab" * 32,
            "full": {"name": "full.zip", "url": "https://example.invalid/full.zip",
                     "bytes": 10, "sha256": "cd" * 32, "target_version": "1.2.2",
                     "target_manifest": manifest},
            "deltas": [{"name": "delta.zip", "url": "https://example.invalid/delta.zip",
                        "bytes": 5, "sha256": "ef" * 32, "target_version": "1.2.2",
                        "base_version": self.VERSION_BASE, "target_manifest": manifest}],
        }

    def _run(self, *, stage_update, download_delta, download_full, fallback=None,
             cleanup=None, installer=None):
        state = FakeState()
        state._update_staging_path = ""
        published = []
        tmp = Path(tempfile.gettempdir()).resolve() / "campus-version-flow"
        update_service.run_version_download(
            state, "req-v", installer or self._installer(),
            download=download_full,
            publish=lambda payload, finished: published.append((payload, finished)),
            current_version=self.VERSION_BASE, latest_url="https://example.invalid/latest",
            stage_update=stage_update, base_dir=tmp / "base",
            staging_dir=tmp / ".staging-req-v",
            target_manifest={"version": "1.2.2", "files": []},
            target_version="1.2.2", download_delta=download_delta,
            download_full=download_full, cleanup_download=cleanup,
            download_installer_fallback=fallback)
        return state, published

    def test_cancel_during_full_download_after_delta_failure_is_cancelled(self):
        """增量应用失败改下完整包，用户此时取消：回到 available/cancelled，不改走安装器兜底。"""
        delta_path = str(Path(tempfile.gettempdir()).resolve() / "campus-version-flow" / "delta.zip")
        cleaned, fallbacks = [], []

        def fallback(url, **kwargs):
            fallbacks.append(url)
            return {"ok": False, "error_code": "cancelled", "text": "已取消"}

        state, published = self._run(
            stage_update=lambda *a, **k: {"ok": False, "error_code": "apply_failed",
                                          "text": "bad"},
            download_delta=lambda url, **k: {"ok": True, "path": delta_path},
            download_full=lambda url, **k: {"ok": False, "error_code": "cancelled",
                                            "text": "已取消"},
            fallback=fallback, cleanup=cleaned.append)
        final, finished = published[-1]
        self.assertTrue(finished)
        self.assertEqual(final["state"], "available", final)
        self.assertEqual(final["error_code"], "cancelled")
        self.assertEqual(fallbacks, [], "取消之后不能再去下载完整安装器")
        self.assertEqual(cleaned, [delta_path], "半成品增量包要清理")

    def test_stage_failure_text_pushed_to_ui_carries_no_local_path(self):
        """staging 抛出带路径的异常时，界面只拿到固定中文句子，细节只进运行记录。"""
        from infrastructure.update import updater
        installer = self._installer()
        installer.pop("deltas")
        missing = Path(tempfile.gettempdir()).resolve() / "campus-secret-dir" / "full.zip"
        state, published = self._run(
            stage_update=updater.stage_update,
            download_delta=None,
            download_full=lambda url, **k: {"ok": True, "path": str(missing)},
            installer=installer)
        final, _ = published[-1]
        self.assertEqual(final["state"], "failed", final)
        self.assertEqual(final["error_code"], "apply_failed")
        self.assertNotIn("campus-secret-dir", final["text"])
        for separator in ("/", chr(92)):
            self.assertNotIn(separator, final["text"])
        logs = [payload for kind, payload in state.events if kind == "log"]
        self.assertTrue(any("FileNotFoundError" in str(item) for item in logs), logs)


class UpdateCheckLogTests(unittest.TestCase):
    def test_skipped_manifest_entries_are_recorded_in_the_run_log(self):
        """U6：清单里被跳过的未用项写一条运行记录，但不进推给界面的结论。"""
        state = FakeState()
        update_service.run_check(
            state, "req-s", fetch=lambda v: {"state": "current", "latest_version": v,
                                             "manifest_skipped": ["future-tool-notes.txt"]},
            current_version="1.2.2", latest_url="https://example.invalid/latest")
        logs = [payload for kind, payload in state.events if kind == "log"]
        self.assertTrue(any("future-tool-notes.txt" in str(item) for item in logs), state.events)
        updates = [payload for kind, payload in state.events if kind == "update"]
        self.assertNotIn("manifest_skipped", updates[-1])


class UpdateStagingProtectionTests(unittest.TestCase):
    """U3/U10：app.Api 上与更新暂存、受管进程树有关的回归。"""

    def setUp(self):
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.app = local_app
        tmp = tempfile.mkdtemp(prefix="campus-update-staging-")
        self.addCleanup(shutil.rmtree, tmp, True)
        for patch in (
            mock.patch.object(local_app, "PREFS", Path(tmp) / "ui.json"),
            mock.patch.object(local_app, "DEMO", True),
            mock.patch.object(local_app, "DEVICE_FILE", Path(tmp) / "devices.json"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.api = stop_auto_relogin_on_cleanup(self, local_app.Api(emit=mock.Mock()))

    def test_check_update_keeps_staging_while_launcher_is_waiting(self):
        """U3：启动器正等主程序退出（state=launching）时再点检查更新，不能删它要切换的 staging。"""
        staging = str(Path(tempfile.gettempdir()).resolve() / "campus-launching" / ".staging-rid")
        self.api._updates._update_staging_path = staging
        self.api._updates._update_result = {"state": "launching", "request_id": "rid-launch",
                                   "latest_version": "1.2.3"}
        with mock.patch.object(self.app.updater, "cleanup_staging") as cleanup, \
                mock.patch.object(self.app.threading, "Thread") as thread:
            result = self.api.check_update("request-again")
        cleanup.assert_not_called()
        thread.assert_not_called()
        self.assertEqual(self.api._updates._update_staging_path, staging)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result.get("skipped"), result)
        self.assertFalse(self.api._updates._updating)

    def test_stop_with_exited_worker_tree_answers_no_running_task(self):
        """U10：受管树对应的进程早已退出，stop 不能再回「已请求停止」，并要清掉旧树。"""
        tree = mock.Mock()
        tree.proc.poll.return_value = 0
        self.api._coord.proc = tree.proc
        self.api._coord.proc_tree = tree
        result = self.api.stop()
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["text"], "当前没有在跑的任务")
        self.assertIsNone(self.api._coord.proc_tree)
        self.assertIsNone(self.api._coord.proc)

    def test_stop_still_terminates_a_live_worker_tree(self):
        tree = mock.Mock()
        tree.proc.poll.return_value = None
        tree.terminate.return_value = True
        self.api._coord.proc = tree.proc
        self.api._coord.proc_tree = tree
        self.assertEqual(self.api.stop(), {"ok": True})
        tree.terminate.assert_called_once_with()
        self.api._emit.assert_any_call("log", "已请求停止")

    def test_stop_prefers_the_running_plan(self):
        """有计划时「停止」停的是计划（按它的 plan_id），不去碰单个 worker 的树。"""
        plan = mock.Mock(plan_id="p9")
        self.api._plan_manager.plan = plan
        self.addCleanup(setattr, self.api._plan_manager, "plan", None)
        tree = mock.Mock()
        tree.proc.poll.return_value = None
        self.api._coord.proc_tree = tree
        self.addCleanup(setattr, self.api._coord, "proc_tree", None)
        self.assertEqual(self.api.stop(), {"ok": True, "text": "已停止计划"})
        plan.stop.assert_called_once_with()
        tree.terminate.assert_not_called()

    def test_stop_kills_a_bare_worker_process(self):
        """没有受管树、只登记了进程时按整棵进程树终止，并告诉界面已请求停止。"""
        proc = mock.Mock()
        proc.poll.return_value = None
        self.api._coord.proc = proc
        self.addCleanup(setattr, self.api._coord, "proc", None)
        with mock.patch.object(self.app, "_kill_tree") as kill:
            self.assertEqual(self.api.stop(), {"ok": True})
        kill.assert_called_once_with(proc)
        self.api._emit.assert_any_call("log", "已请求停止")

    def test_stop_with_nothing_alive_kills_nothing(self):
        proc = mock.Mock()
        proc.poll.return_value = 0
        self.api._coord.proc = proc
        self.addCleanup(setattr, self.api._coord, "proc", None)
        with mock.patch.object(self.app, "_kill_tree") as kill:
            self.assertEqual(self.api.stop(), {"ok": False, "text": "当前没有在跑的任务"})
        kill.assert_not_called()

    def test_stop_with_an_exited_relay_tree_drops_the_relay_slot_too(self):
        """中继的树已经退出：清协调对象与登录恢复两处引用，再收走残留后代并关句柄。"""
        tree = mock.Mock()
        tree.proc.poll.return_value = 0
        self.api._coord.proc = tree.proc
        self.api._coord.proc_tree = tree
        self.api._login_recovery.relay_proc_tree = tree
        self.addCleanup(setattr, self.api._login_recovery, "relay_proc_tree", None)
        self.assertFalse(self.api.stop()["ok"])
        self.assertIsNone(self.api._login_recovery.relay_proc_tree)
        tree.terminate.assert_called_once_with()
        tree.close.assert_called_once_with()

    def test_relay_finish_drops_its_tree_even_if_process_has_not_exited_yet(self):
        """U10：中继刚 terminate、进程还没退时，收尾也要清掉并关闭这一场的树。"""
        tree = mock.Mock()
        tree.proc.poll.return_value = None
        with mock.patch.object(self.app, "worker_problem", return_value=""), \
                mock.patch.object(self.app, "spawn_owned", return_value=tree):
            self.api._spawn_relay_worker(["relay-worker"])
        self.assertIs(self.api._coord.proc_tree, tree)
        self.api._relay = mock.Mock()
        self.api._relay.state.return_value = {}
        self.api._relay_finished()
        self.assertIsNone(self.api._coord.proc_tree)
        tree.close.assert_called_once_with()


class ComponentAutoUpdateTests(unittest.TestCase):
    """主程序升级后：启用过且只是版本旧的组件自动换新，未启用的不动。"""

    def setUp(self):
        try:
            import app as local_app
        except Exception as exc:  # pragma: no cover - 环境缺 pywebview 时跳过
            self.skipTest("无法导入 local/app.py：%s" % exc)
        self.local_app = local_app

    def rows(self, *, relogin="outdated", phone="outdated", enabled=True):
        return {
            "relogin_ocr": {"enabled": enabled, "status": relogin},
            "phone_control": {"enabled": enabled, "status": phone},
        }

    def run_update(self, rows, download, wait_idle=None, *, frozen=True, demo=False):
        events = []

        def log(text):
            events.append(("log", text))

        attempted = self.local_app.auto_update_outdated_components(
            frozen=frozen, demo=demo, prefs={}, state_of=lambda _p: rows,
            download=download, wait_idle=wait_idle, log=log)
        return attempted, events

    def test_enabled_outdated_components_update_in_order_without_overlap(self):
        events = []
        running = {"now": False}

        def download(key):
            self.assertFalse(running["now"], "上一项还没结束就开始了下一项")
            running["now"] = True
            events.append(("download", key))
            return {"ok": True}

        def wait_idle(key):
            events.append(("wait", key))
            running["now"] = False
            return "installed"

        attempted, logs = self.run_update(self.rows(), download, wait_idle)
        self.assertEqual(attempted, ["relogin_ocr", "phone_control"],
                         "先验证码识别再手机控制：远程入口最后才恢复")
        self.assertEqual([e[1] for e in events if e[0] == "download"],
                         ["relogin_ocr", "phone_control"])
        self.assertEqual([e[1] for e in events if e[0] == "wait"],
                         ["relogin_ocr", "phone_control"])
        joined = "\n".join(text for kind, text in logs if kind == "log")
        for forbidden in ("\\", "C:", "Users"):
            self.assertNotIn(forbidden, joined, "运行记录不能写本机路径")

    def test_not_enabled_or_not_outdated_is_left_alone(self):
        calls = []
        attempted, _ = self.run_update(
            self.rows(phone="missing", enabled=False),
            lambda key: calls.append(key) or {"ok": True})
        self.assertEqual(attempted, [])
        self.assertEqual(calls, [], "用户没启用过的组件不自动下载")

    def test_source_mode_and_demo_do_not_trigger(self):
        calls = []
        for frozen, demo in ((False, False), (True, True)):
            attempted, _ = self.run_update(
                self.rows(), lambda key: calls.append(key) or {"ok": True},
                frozen=frozen, demo=demo)
            self.assertEqual(attempted, [])
        self.assertEqual(calls, [], "源码态和演示模式不做真实下载")

    def test_busy_is_logged_and_left_for_manual_update(self):
        calls = []

        def download(key):
            calls.append(key)
            return {"ok": False, "error": "busy"}

        attempted, logs = self.run_update(self.rows(), download)
        self.assertEqual(attempted, ["relogin_ocr", "phone_control"], "忙也要各自记一笔")
        self.assertEqual(calls, ["relogin_ocr", "phone_control"])
        joined = "\n".join(text for kind, text in logs if kind == "log")
        self.assertIn("更新组件", joined, "要告诉用户去哪儿补装")

    def test_failure_is_tried_once_per_start(self):
        calls = []

        def download(key):
            calls.append(key)
            return {"ok": False, "error": "download_failed"}

        attempted, _ = self.run_update(self.rows(phone="missing"), download)
        self.assertEqual(attempted, ["relogin_ocr"])
        self.assertEqual(calls, ["relogin_ocr"], "每次启动最多试一次，不重试")

    def test_thin_shell_logs_exact_order_via_application_module(self):
        from application.components import component_auto_update
        attempted, logs = self.run_update(
            self.rows(), lambda _key: {"ok": True}, wait_idle=lambda _key: "installed")
        self.assertEqual(attempted, list(self.local_app.AUTO_UPDATE_FEATURES))
        self.assertEqual(
            [text for kind, text in logs if kind == "log"],
            ["验证码识别组件需要随主程序更新，开始自动更新。", "验证码识别组件已更新。",
             "手机控制组件需要随主程序更新，开始自动更新。", "手机控制组件已更新。"])
        direct = component_auto_update.run(
            features=("relogin_ocr",), title=lambda k: "识别",
            frozen=True, demo=False, prefs={}, state_of=lambda _p: self.rows(),
            download=lambda _k: {"ok": True})
        self.assertEqual(direct, ["relogin_ocr"])


class DownloadPlanAndCheckTests(unittest.TestCase):
    """实际下载类型与字节数推算，以及 run_check 写入 download 结论。"""

    def _installer(self, *, with_full=True, with_manifest=True, with_delta=True):
        full = {"name": "full.zip", "url": "https://example.invalid/full.zip", "bytes": 4096}
        if with_manifest:
            full["target_manifest"] = {"version": "1.3.2", "files": []}
        item = {"name": "setup.exe", "url": "https://example.invalid/setup.exe", "bytes": 8192}
        if with_full:
            item["full"] = full
        if with_delta:
            item["deltas"] = [{
                "name": "delta.zip", "url": "https://example.invalid/delta.zip",
                "base_version": "1.3.1", "bytes": 1024,
            }]
        return item

    def test_download_plan_table(self):
        from application.desktop.update_version_download import download_plan
        cases = (
            ("no_installer", None, False, None),
            ("no_url", {"name": "setup.exe", "bytes": 10}, True, None),
            ("switch_off", self._installer(), False, {"kind": "installer", "bytes": 8192}),
            ("delta_match", self._installer(), True, {"kind": "delta", "bytes": 1024}),
            ("delta_miss_full", self._installer(with_delta=False), True, {"kind": "full", "bytes": 4096}),
            ("missing_manifest", self._installer(with_manifest=False), True, {"kind": "installer", "bytes": 8192}),
        )
        for label, installer, switch_ok, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(download_plan(installer, "1.3.1", switch_ok), expected)

    def test_run_check_attaches_download_plan_for_each_switch_probe(self):
        installer = self._installer()
        cases = (
            ("true", lambda: True, {"kind": "delta", "bytes": 1024}),
            ("raises", lambda: (_ for _ in ()).throw(RuntimeError("boom")), {"kind": "installer", "bytes": 8192}),
            ("omitted", None, {"kind": "installer", "bytes": 8192}),
        )
        for label, probe, expected in cases:
            with self.subTest(label=label):
                state = FakeState()
                kwargs = {"switch_available": probe} if probe is not None else {}
                update_service.run_check(
                    state, "req-" + label,
                    fetch=lambda _v: {"state": "available", "latest_version": "1.3.2", "installer": dict(installer)},
                    current_version="1.3.1", latest_url="https://example.invalid/latest", **kwargs)
                self.assertEqual(state._update_result["download"], expected)


class _FakeRunningPlan:
    """运行中计划的替身：只提供追加用例要读的状态、快照与 add_tasks。"""

    def __init__(self, tasks=None, status="running"):
        self.plan_id = "plan-running"
        self._status = status
        self._tasks = [dict(task) for task in (tasks or [])]
        self.received = []
        self.add_ok = True

    def published_status(self):
        return self._status

    def snapshot(self):
        return {"status": self._status, "tasks": [dict(task) for task in self._tasks]}

    def add_tasks(self, specs):
        if not self.add_ok:
            return False
        self.received.extend(specs)
        return True


class _GrowingPlan(_FakeRunningPlan):
    """追加成功后快照跟着长：逐场追加时后一场的冲突检查要看得见前一场。"""

    def add_tasks(self, specs):
        ok = super().add_tasks(specs)
        if ok:
            for spec in specs:
                self._tasks.append({"task_id": spec.task_id, "activity_id": spec.activity_id,
                                    "name": spec.name, "sign_start": spec.sign_start,
                                    "sign_end": spec.sign_end, "act_start": spec.act_start,
                                    "act_end": spec.act_end, "status": "waiting"})
        return ok


class PlanAppendServiceTests(unittest.TestCase):
    """append_to_running_plan：七种结论，全部用假 ports，不起真实 worker。"""

    NOW = 1793100000.0

    def _activity(self, aid, act_start="2026-10-23 14:00:00",
                  act_end="2026-10-23 15:00:00"):
        return {"id": aid, "name": aid, "sign_start": "2026-10-23 10:00:00",
                "sign_end": "2099-01-02 09:00:00", "act_start": act_start,
                "act_end": act_end, "signed": False}

    def _task(self, aid, **override):
        task = {"task_id": "task-01-" + aid, "activity_id": aid, "name": aid,
                "sign_start": "2026-10-23 10:00:00", "sign_end": "2099-01-02 09:00:00",
                "act_start": "2026-10-23 12:00:00", "act_end": "2026-10-23 13:00:00",
                "status": "waiting", "retry_for_s": 600, "max_attempts": 3, "headed": True}
        task.update(override)
        return task

    def _admission(self, plan=None, *, closing=False, demo=False, clock_ready=True,
                   login="valid", activities=None, terms=None):
        from application.plan.plan_admission import PlanAdmission
        import signup_plan as plan_module
        coordination = type("Coord", (), {"closing": closing, "checking": False})()
        activity_list = type("ActivityList", (), {"activities": dict(activities or {})})()
        login_state = type("Login", (), {"last_check": {"result": login}})()
        ports = {
            "terms_gate": lambda: terms, "demo": lambda: demo,
            "clock_ready": lambda: clock_ready, "clock_now": lambda: self.NOW,
            "worker_problem": lambda: None, "worker_problem_text": lambda problem: problem,
            "classify": lambda *args: plan_module.classify_signup_mode(*args),
            "validate": lambda *args, **kwargs: plan_module.validate_plan(*args, **kwargs),
            "task_spec": lambda *args, **kwargs: plan_module.TaskSpec.from_activity(*args, **kwargs),
        }
        admission = PlanAdmission(lock=threading.RLock(), coordination=coordination,
                                  activity_list=activity_list, login=login_state, ports=ports)
        admission.plan = plan
        return admission

    def test_no_running_plan_and_rejected_add(self):
        from application.plan import plan_append
        cases = [None, _FakeRunningPlan(status="completed"), _FakeRunningPlan(status="stopped")]
        for plan in cases:
            with self.subTest(status=getattr(plan, "_status", None)):
                got = plan_append.append_to_running_plan(self._admission(plan), [{"id": "a2"}])
                self.assertFalse(got["ok"])
                self.assertEqual(got["error"], "no_running_plan")
        plan = _FakeRunningPlan(tasks=[self._task("a1")])
        plan.add_ok = False
        admission = self._admission(plan, activities={"a2": self._activity("a2")})
        got = plan_append.append_to_running_plan(admission, [{"id": "a2"}])
        self.assertEqual(got["error"], "no_running_plan", "收尾同时发生的追加必须被拒")

    def test_closing_clock_and_login_gates(self):
        from application.plan import plan_append
        activities = {"a2": self._activity("a2")}
        plan = _FakeRunningPlan(tasks=[self._task("a1")])
        got = plan_append.append_to_running_plan(
            self._admission(plan, closing=True, activities=activities), [{"id": "a2"}])
        self.assertEqual(got["error"], "closing")
        got = plan_append.append_to_running_plan(
            self._admission(plan, clock_ready=False, activities=activities), [{"id": "a2"}])
        self.assertEqual(got["error"], "clock")
        got = plan_append.append_to_running_plan(
            self._admission(plan, login="expired", activities=activities), [{"id": "a2"}], source="user")
        self.assertFalse(got["ok"])
        self.assertIn("登录", got["text"], "登录门的结论照搬：用户自己追加仍看登录结果")
        # 规则来源不进登录结果门（决策 019 的 2026-12-05 修订）：到点前登录失效时先让
        # 规则场次进计划，报名进程启动时再补登录，失败了还能自动重登。
        rule_plan = _FakeRunningPlan(tasks=[self._task("a1")])
        got = plan_append.append_to_running_plan(
            self._admission(rule_plan, login="expired", activities=activities), [{"id": "a2"}], source="rule")
        self.assertTrue(got["ok"], got)
        demo_plan = _FakeRunningPlan(tasks=[self._task("a1")])
        got = plan_append.append_to_running_plan(
            self._admission(demo_plan, demo=True, clock_ready=False,
                            activities=activities), [{"id": "a2"}])
        self.assertTrue(got["ok"], "演示模式不因时钟没校准而拒绝")

    def test_rule_source_still_blocked_by_worker_problem_and_checking(self):
        from application.plan import plan_append
        activities = {"a2": self._activity("a2")}
        plan = _FakeRunningPlan(tasks=[self._task("a1")])
        admission = self._admission(plan, login="expired", activities=activities)
        admission._ports["worker_problem"] = lambda: "grab-missing"
        admission._ports["worker_problem_text"] = lambda problem: "报名程序缺失"
        got = plan_append.append_to_running_plan(admission, [{"id": "a2"}], source="rule")
        self.assertFalse(got["ok"], "规则来源仍要先拦报名程序缺失")
        self.assertEqual(got["error"], "grab-missing")

        waiting = self._admission(_FakeRunningPlan(tasks=[self._task("a1")]), activities=activities)
        waiting._coord.checking = True
        got = plan_append.append_to_running_plan(waiting, [{"id": "a2"}], source="rule")
        self.assertEqual(got["error"], "checking_login", "正在检查登录时任何来源都等一等")

    def test_append_each_adds_in_order_and_reports_skipped(self):
        from application.plan import plan_append
        plan = _GrowingPlan(tasks=[self._task("a1")])
        activities = {"a2": self._activity("a2"),
                      "a3": self._activity("a3", "2026-10-23 14:30:00", "2026-10-23 15:30:00"),
                      "a4": self._activity("a4", "2026-10-23 16:00:00", "2026-10-23 17:00:00")}
        got = plan_append.append_each(self._admission(plan, activities=activities), ["a2", "a3", "a4"])
        self.assertTrue(got["ok"])
        self.assertEqual(got["added"], ["a2", "a4"],
                         "a3 撞上前一场刚加进去的 a2，之后的 a4 照加")
        self.assertEqual([row["id"] for row in got["skipped"]], ["a3"])
        self.assertEqual(got["skipped"][0]["error"], "conflict")
        self.assertIn("冲突", got["skipped"][0]["text"])

    def test_append_each_empty_and_no_running_plan(self):
        from application.plan import plan_append
        admission = self._admission(_FakeRunningPlan(tasks=[self._task("a1")]),
                                    activities={"a2": self._activity("a2")})
        got = plan_append.append_each(admission, [])
        self.assertEqual(got, {"ok": False, "text": "先至少勾选一场活动", "added": [], "skipped": []})
        none = plan_append.append_each(
            self._admission(None, activities={"a2": self._activity("a2")}), ["a2"])
        self.assertFalse(none["ok"])
        self.assertEqual([row["error"] for row in none["skipped"]], ["no_running_plan"])

    def test_duplicate_and_conflict(self):
        from application.plan import plan_append
        plan = _FakeRunningPlan(tasks=[self._task("a1")])
        got = plan_append.append_to_running_plan(
            self._admission(plan, activities={"a1": self._activity("a1")}), [{"id": "a1"}])
        self.assertEqual(got["error"], "already_in_plan")
        self.assertEqual(got["activity_ids"], ["a1"])

        bad = self._task("a3", act_start="", act_end="", status="waiting")
        plan = _FakeRunningPlan(tasks=[self._task("a1"), bad])
        activities = {"a2": self._activity("a2", "2026-10-23 12:30:00",
                                           "2026-10-23 14:00:00")}
        got = plan_append.append_to_running_plan(
            self._admission(plan, activities=activities), [{"id": "a2"}])
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "conflict")
        ids = set()
        for error in got["errors"]:
            if error["kind"] != "activity_overlap":
                continue
            for conflict in error["conflicts"]:
                ids.update((conflict["left"]["activity_id"],
                            conflict["right"]["activity_id"]))
        self.assertIn("a2", ids)
        self.assertNotIn("activity_time_unknown", [e["kind"] for e in got["errors"]],
                         "原有场次自身的问题不算追加失败")

    def test_success_copies_frozen_policy_and_continues_numbering(self):
        from application.plan import plan_append
        second = self._task("a3", task_id="task-02-a3",
                            act_start="2026-10-23 16:00:00", act_end="2026-10-23 17:00:00")
        plan = _FakeRunningPlan(tasks=[self._task("a1"), second])
        activities = {"a2": self._activity("a2")}
        got = plan_append.append_to_running_plan(
            self._admission(plan, activities=activities), [{"id": "a2"}])
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["plan_id"], "plan-running")
        self.assertEqual(got["added"], ["task-03-a2"], "编号接着现有场次数")
        spec = plan.received[0]
        self.assertEqual(spec.retry_for_s, 600, "沿用运行中计划冻结的重试时长")
        self.assertEqual(spec.max_attempts, 3)
        self.assertTrue(spec.headed)
        self.assertEqual(spec.task_id, "task-03-a2")

    def test_add_tasks_clock_unavailable_returns_clock_error(self):
        from application.plan import plan_append
        from infrastructure.clock.business_clock import ClockUnavailable
        from signup_plan import PlanCoordinator

        state = {"ready": True}
        first = TaskSpec.from_activity(
            self._activity("a1", "2026-10-23 12:00:00", "2026-10-23 13:00:00"),
            "task-01-a1", now=self.NOW)
        plan = PlanCoordinator("p-clock-append", [first], lambda *a: {"status": "success"},
                               lambda *a: None, now=lambda: (_ for _ in ()).throw(ClockUnavailable("lost")))
        admission = self._admission(plan, activities={"a2": self._activity("a2")})
        admission._ports["clock_ready"] = lambda: state["ready"]
        admission._ports["clock_now"] = lambda: (
            state.__setitem__("ready", False) or self.NOW
            if state["ready"] else (_ for _ in ()).throw(ClockUnavailable("lost")))
        got = plan_append.append_to_running_plan(admission, [{"id": "a2"}])
        self.assertFalse(got["ok"])
        self.assertEqual(got["error"], "clock")
        self.assertEqual(got["text"], "北京时间还没有校准，这次没有追加；稍后重试。")


class _FakeKeepAwake:
    def __init__(self):
        self.acquired = []
        self.released = []

    def acquire(self, reason):
        self.acquired.append(reason)

    def release(self, reason):
        self.released.append(reason)


class _FakeWiringPlan:
    """PlanCoordinator 替身：start 只翻状态，plan_done 由用例手动触发。"""

    def __init__(self, plan_id, specs, runner, emit, now=None):
        self.plan_id = plan_id
        self._emit = emit
        self.specs = specs
        self.status = "ready"
        self.started = False

    def published_status(self):
        return self.status

    def snapshot(self):
        return {"status": self.status, "summary": {}, "tasks": []}

    def add_tasks(self, specs):
        return False

    def start(self):
        self.started = True
        self.status = "running"


class KeepAwakeTests(unittest.TestCase):
    def test_reasons_declare_once_and_revoke_on_the_same_thread(self):
        from infrastructure.desktop.keep_awake import (ES_CONTINUOUS,
                                                       ES_SYSTEM_REQUIRED, KeepAwake)
        calls, names = [], []

        def fake(flags):
            calls.append(flags)
            names.append(threading.current_thread().name)
            return 1

        guard = KeepAwake(set_state=fake)
        guard.acquire("plan")
        guard.acquire("plan")
        guard.acquire("auto_join")
        self.assertEqual(guard.active_reasons, ("auto_join", "plan"))
        guard.release("plan")
        guard.release("missing")
        self.assertEqual(guard.active_reasons, ("auto_join",))
        guard.release("auto_join")
        guard.close()
        self.assertEqual(calls, [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS],
                         "重复 acquire 只声明一次；reason 清空才撤销")
        self.assertEqual(set(names), {"keep-awake"}, "声明与撤销必须在同一个守护线程")
        self.assertEqual(guard.active_reasons, ())

    def test_failure_is_recorded_without_raising(self):
        from infrastructure.desktop.keep_awake import KeepAwake

        def broken(flags):
            raise OSError("boom")

        guard = KeepAwake(set_state=broken)
        guard.acquire("plan")
        self.assertIn("boom", guard.last_error)
        self.assertEqual(guard.active_reasons, ("plan",))
        guard.close()


class PlanKeepAwakeTests(unittest.TestCase):
    NOW = 1793100000.0

    def _admission(self, keep, factory, *, demo=False):
        from application.plan.plan_admission import PlanAdmission
        import signup_plan as plan_module
        activity = {"id": "a1", "name": "活动", "sign_start": "2026-10-23 10:00:00",
                    "sign_end": "2099-01-02 09:00:00",
                    "act_start": "2026-10-23 12:00:00", "act_end": "2026-10-23 13:00:00",
                    "signed": False}
        coordination = type("Coord", (), {
            "closing": False, "checking": False,
            "is_busy_locked": lambda self: False})()
        activity_list = type("ActivityList", (), {"activities": {"a1": activity}})()
        login_state = type("Login", (), {"last_check": {"result": "valid"}})()
        ports = {
            "terms_gate": lambda: None, "start_inner": lambda *args: {"ok": False},
            "demo": lambda: demo, "clock_ready": lambda: True,
            "clock_now": lambda: self.NOW,
            "worker_problem": lambda: None, "worker_problem_text": lambda problem: problem,
            "classify": lambda *args: plan_module.classify_signup_mode(*args),
            "validate": lambda *args, **kwargs: plan_module.validate_plan(*args, **kwargs),
            "task_spec": lambda *args, **kwargs: plan_module.TaskSpec.from_activity(*args, **kwargs),
            "coordinator": factory, "run_task": lambda *args: {"status": "success"},
            "spawn_failure": RuntimeError, "closing_error": RuntimeError,
            "confirm_signed": lambda *args: None, "emit": lambda *args: None,
            "notify_done": lambda snapshot: None, "keep_awake": lambda: keep,
        }
        return PlanAdmission(lock=threading.RLock(), coordination=coordination,
                             activity_list=activity_list, login=login_state, ports=ports)

    def test_start_acquires_plan_and_first_done_releases(self):
        keep = _FakeKeepAwake()
        made = {}

        def factory(*args, **kwargs):
            made["plan"] = _FakeWiringPlan(*args, **kwargs)
            return made["plan"]

        admission = self._admission(keep, factory)
        got = admission.start_plan_inner([{"id": "a1"}], False, None)
        self.assertTrue(got["ok"], got)
        self.assertEqual(keep.acquired, ["plan"], "计划开始成功后申请一次")
        plan = made["plan"]
        done = {"plan_id": plan.plan_id, "status": "completed", "summary": {}}
        plan._emit("plan_done", done)
        self.assertEqual(keep.released, ["plan"], "本计划第一次收尾撤销一次")
        plan._emit("plan_done", done)
        self.assertEqual(keep.released, ["plan"], "重复终态不得重复撤销")

    def test_failed_start_and_demo_do_not_acquire(self):
        keep = _FakeKeepAwake()

        def broken(*args, **kwargs):
            plan = _FakeWiringPlan(*args, **kwargs)

            def fail():
                raise RuntimeError("boom")

            plan.start = fail
            return plan

        admission = self._admission(keep, broken)
        got = admission.start_plan_inner([{"id": "a1"}], False, None)
        self.assertFalse(got["ok"])
        self.assertEqual(keep.acquired, [], "开始失败不申请")

        demo_keep = _FakeKeepAwake()

        def factory(*args, **kwargs):
            return _FakeWiringPlan(*args, **kwargs)

        admission = self._admission(demo_keep, factory, demo=True)
        got = admission.start_plan_inner([{"id": "a1"}], False, None)
        self.assertTrue(got["ok"], got)
        self.assertEqual(demo_keep.acquired, [], "演示模式不申请")


class AutoJoinStoreAndOriginTests(unittest.TestCase):
    """自动加入持久化、来源标记与规则占位测试。"""

    NOW = 1793100000.0

    def test_auto_join_store_limits_and_corrupt_recovery(self):
        from infrastructure.stores import auto_join_store
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "auto_join.json"
            self.assertEqual(auto_join_store.load(path), auto_join_store.empty_record())
            path.write_text("{bad json", encoding="utf-8")
            self.assertEqual(auto_join_store.load(path), auto_join_store.empty_record())
            path.write_text("[]", encoding="utf-8")
            self.assertEqual(auto_join_store.load(path), auto_join_store.empty_record())

            big = {
                "seen": [f"s{i}" for i in range(3010)],
                "picked": [{"id": f"p{i}", "sign_start": "2026-10-23 10:00:00",
                            "name": "秘密"} for i in range(55)],
                "declined": [f"d{i}" for i in range(1005)],
                "daily": {"date": "2026-10-23", "count": 4},
                "extra": "drop-me",
            }
            auto_join_store.save(path, big)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(saved.keys()), {"seen", "picked", "declined", "daily"})
            self.assertEqual(len(saved["seen"]), 3000)
            self.assertEqual(saved["seen"][0], "s10")
            self.assertEqual(len(saved["picked"]), 50)
            self.assertEqual(saved["picked"][0], {"id": "p5", "sign_start": "2026-10-23 10:00:00"})
            self.assertEqual(len(saved["declined"]), 1000)
            self.assertEqual(saved["declined"][0], "d5")

    def _make_adm(self, acts_map, reserved):
        from application.plan import plan_admission
        import signup_plan as plan_module
        coord = type("Coord", (), {"closing": False, "checking": False, "is_busy_locked": lambda self: False})()
        acts = type("ActivityList", (), {"activities": acts_map})()
        login = type("Login", (), {"last_check": {"result": "valid"}})()
        def make_plan(*args, **kwargs):
            p = _FakeWiringPlan(*args, **kwargs)
            p.add_tasks = lambda more: p.specs.extend(more) or True
            p.snapshot = lambda: {"plan_id": p.plan_id, "status": p.status,
                                  "tasks": [s.as_dict() for s in p.specs]}
            return p

        ports = {
            "terms_gate": lambda: None, "demo": lambda: False, "clock_ready": lambda: True,
            "clock_now": lambda: self.NOW, "worker_problem": lambda: None,
            "worker_problem_text": lambda p: p, "classify": plan_module.classify_signup_mode,
            "validate": plan_module.validate_plan, "task_spec": plan_module.TaskSpec.from_activity,
            "coordinator": make_plan, "run_task": lambda *a: {"status": "success"},
            "spawn_failure": RuntimeError, "closing_error": RuntimeError,
            "confirm_signed": lambda *a: None, "emit": lambda *a: None,
            "notify_done": lambda s: None, "keep_awake": _FakeKeepAwake,
            "reserved_rows": reserved,
        }
        adm = plan_admission.PlanAdmission(
            lock=threading.RLock(), coordination=coord, activity_list=acts, login=login, ports=ports)
        ports["start_inner"] = adm.start_plan_inner
        return adm

    def _row(self, aid, name, act_s, act_e):
        return {"id": aid, "name": name, "sign_start": "2026-10-23 10:00:00",
                "sign_end": "2099-01-02 09:00:00", "act_start": act_s, "act_end": act_e, "signed": False}

    def test_append_origin_and_reserved_occupancy(self):
        from application.plan import plan_append
        a2 = self._row("a2", "规则占位", "2026-10-23 14:00:00", "2026-10-23 15:00:00")
        a3 = self._row("a3", "撞占位", "2026-10-23 14:30:00", "2026-10-23 15:30:00")
        a4 = self._row("a4", "手动追加", "2026-10-23 16:00:00", "2026-10-23 17:00:00")
        adm = self._make_adm({"a2": a2, "a3": a3, "a4": a4},
                             lambda ex=(): ([] if "a2" in set(ex) else [a2]))
        blocked = adm.start_plan([{"id": "a3"}], False, None, source="phone")
        self.assertFalse(blocked["ok"])
        self.assertIn("和规则已选的「规则占位」撞时间", blocked["text"])
        self.assertTrue(blocked["errors"][0]["signed"]["reserved"])

        started = adm.start_plan([{"id": "a2"}], False, None, source="rule")
        self.assertTrue(started["ok"], started)
        self.assertEqual(adm.plan_sources[started["plan_id"]], "rule")
        self.assertEqual(adm.plan.specs[0].origin, "rule")

        clash_append = plan_append.append_to_running_plan(adm, [{"id": "a3"}], source="user")
        self.assertFalse(clash_append["ok"])
        appended = plan_append.append_to_running_plan(adm, [{"id": "a4"}], source="user")
        self.assertTrue(appended["ok"], appended)
        self.assertEqual(appended["tasks"], [{"task_id": "task-02-a4", "activity_id": "a4"}])
        self.assertEqual(adm.plan.specs[1].origin, "user_append")


class AutoJoinServiceTests(unittest.TestCase):
    NOW = datetime.strptime("2026-10-23 09:00:00", "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=timezone(timedelta(hours=8))).timestamp()

    def _row(self, aid, sign_s="2026-10-23 12:00:00", act_s="2026-10-23 14:00:00",
             act_e="2026-10-23 15:00:00", **kw):
        row = {"id": aid, "name": "活动-" + aid, "type": "思想成长", "points": "1",
               "cancel_allowed": True, "sign_start": sign_s, "sign_end": "2026-10-23 13:00:00",
               "act_start": act_s, "act_end": act_e, "signed": False}
        row.update(kw)
        return row

    def _harness(self, *, prefs=None, record=None, acts=None, feishu="", now=None, demo=False,
                 cred=True, ocr=True, clock_ok=True, terms=True, runtime=None,
                 append_res=None, start_res=None, hooks=None, check_lock=True):
        from application.plan.auto_join import AutoJoinService
        from signup_plan import validate_plan
        state = {
            "prefs": dict(prefs or {}), "record": dict(record or {"seen": [], "picked": [], "declined": [], "daily": {"date": "", "count": 0}}),
            "acts": dict(acts or {}), "now": self.NOW if now is None else now, "mono": 100.0,
            "events": [], "tray": [], "feishu": [], "list_calls": 0, "append_calls": [], "start_calls": [],
            "saves": 0, "runtime": dict(runtime or {"login_result": "valid", "relogin_ready": True, "relogin_paused": False}),
            "relogin_calls": 0,
            "demo": demo, "cred": cred, "ocr": ocr, "clock_ok": clock_ok, "terms": terms, "feishu_url": feishu,
        }
        ka = _FakeKeepAwake()
        svc_ref = {}
        hook_map = dict(hooks or {})

        def wrap(name, fn):
            def _inner(*a, **kw):
                svc = svc_ref.get("svc")
                if check_lock and svc is not None and svc._lock.locked():
                    raise AssertionError("持有 AutoJoinService._lock 期间调用了端口")
                hook = hook_map.get(name)
                if callable(hook):
                    hook()
                return fn(*a, **kw)
            return _inner

        raw_ports = {
            "load_prefs": lambda: dict(state["prefs"]),
            "update_prefs": lambda p: state["prefs"].update(p) or True,
            "load_record": lambda: dict(state["record"]),
            "save_record": lambda r: (state["record"].clear(), state["record"].update(r), state.__setitem__("saves", state["saves"] + 1)),
            "demo": lambda: state["demo"], "terms_ok": lambda: state["terms"],
            "credentials_saved": lambda: state["cred"], "ocr_ready": lambda: state["ocr"],
            "clock_ready": lambda: state["clock_ok"], "clock_now": lambda: state["now"],
            "feishu_webhook": lambda: state["feishu_url"], "keep_awake": lambda: ka,
            "validate": validate_plan, "activities": lambda: {k: dict(v) for k, v in state["acts"].items()},
            "emit": lambda k, p: state["events"].append((k, p)),
            "notify_if_hidden": lambda t, x: state["tray"].append((t, x)),
            "post_json": lambda u, b: state["feishu"].append((u, b, threading.get_ident())) or "{}",
            "list_now": lambda: state.__setitem__("list_calls", state["list_calls"] + 1),
            "plan_snapshot": lambda _p=None: state["runtime"].get("plan_snapshot"),
            "append_plan": lambda items, source="rule": state["append_calls"].append((items, source)) or (append_res if append_res is not None else {"ok": True}),
            "start_plan": lambda items, h, rp, rid, source="rule": state["start_calls"].append((items, h, rp, rid, source)) or (start_res if start_res is not None else {"ok": True, "plan_id": "p-rule"}),
            "runtime_facts": lambda: dict(state["runtime"]),
            "request_relogin": lambda: state.__setitem__(
                "relogin_calls", state["relogin_calls"] + 1) or True,
            "now_mono": lambda: state["mono"],
        }
        ports = {k: (v if k == "validate" else wrap(k, v)) for k, v in raw_ports.items()}
        svc = AutoJoinService(ports=ports)
        self.addCleanup(svc.close)
        svc_ref["svc"] = svc
        return svc, state, ka

    def test_settings_gates_confirm_prereq_demo_and_confirm_drop(self):
        svc, st, ka = self._harness(acts={"old": self._row("old")}, terms=False)
        demo_svc, _, _ = self._harness(demo=True)
        self.assertEqual(demo_svc.set_settings({"enabled": True})["error"], "demo")

        prereq = svc.set_settings({"enabled": True, "types": ["就业创业"]})
        self.assertEqual(prereq["error"], "prereq")
        self.assertEqual(prereq["missing"], ["terms"])
        self.assertEqual(st["prefs"]["auto_join"]["types"], ["就业创业"])

        st["terms"] = True
        need_confirm = svc.set_settings({"enabled": True, "types": ["思想成长"]})
        self.assertEqual(need_confirm["error"], "confirm")

        ok = svc.set_settings({"enabled": True, "types": ["思想成长"], "confirmed": True})
        self.assertTrue(ok["ok"])
        self.assertEqual(ka.acquired, ["auto_join"])
        self.assertIn("old", st["record"]["seen"])

        p1 = self._row("p1")
        st["acts"]["p1"] = p1
        svc.on_list([st["acts"]["old"], p1])
        svc.run_once()
        need_drop = svc.set_settings({"enabled": False})
        self.assertEqual(need_drop["error"], "confirm_drop")
        self.assertEqual(need_drop["count"], 1)

        off = svc.set_settings({"enabled": False, "confirm_drop": True})
        self.assertTrue(off["ok"])
        self.assertEqual(st["record"]["picked"], [])
        self.assertEqual(ka.released, ["auto_join"])

    def test_empty_cache_baseline_pending_skips_first_list(self):
        svc, st, _ = self._harness(prefs={"auto_join": {"enabled": False, "types": ["思想成长"], "confirmed_at": "2026-10-22"}})
        svc.set_settings({"enabled": True, "types": ["思想成长"]})
        r1 = self._row("a1")
        st["acts"]["a1"] = r1
        svc.on_list([r1])
        svc.run_once()
        self.assertEqual(st["record"]["seen"], ["a1"])
        self.assertEqual(st["record"]["picked"], [])

        r2 = self._row("a2")
        st["acts"]["a2"] = r2
        svc.on_list([r1, r2])
        svc.run_once()
        self.assertEqual([p["id"] for p in st["record"]["picked"]], ["a2"])
        self.assertEqual(st["start_calls"], [])

    def test_enter_then_login_followup(self):
        """规则场次先进计划、再按登录状态补登录（决策 019 的 2026-12-05 修订）。"""
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        r1 = self._row("a1", sign_s="2026-10-23 10:00:00")
        rec = {"seen": ["a1"], "picked": [{"id": "a1", "sign_start": r1["sign_start"]}],
               "declined": [], "daily": {"date": "2026-10-23", "count": 1}}
        snap = {"plan_id": "p1", "status": "running", "tasks": []}
        cases = (
            ("valid", {"login_result": "valid", "relogin_ready": True, "relogin_paused": False}, 0, 0),
            ("relogin", {"login_result": "expired", "relogin_ready": True, "relogin_paused": False}, 1, 0),
            ("paused", {"login_result": "expired", "relogin_ready": True, "relogin_paused": True}, 0, 1),
            ("cannot", {"login_result": "expired", "relogin_ready": False, "relogin_paused": False}, 0, 1),
        )
        for label, runtime, relogin_calls, notice_count in cases:
            with self.subTest(label=label):
                svc, st, _ = self._harness(
                    prefs={"auto_join": cfg}, record=rec, acts={"a1": r1}, now=self.NOW + 3000,
                    runtime=dict(runtime, plan_snapshot=snap))
                svc.run_once()
                self.assertEqual(st["relogin_calls"], relogin_calls, label)
                notices = svc.state()["notices"]
                self.assertEqual(len(notices), notice_count, label)
                if label == "relogin":
                    logs = [p for k, p in st["events"] if k == "log"]
                    self.assertIn("登录已失效，已发起自动登录", logs)
                if notice_count:
                    self.assertEqual(notices[0]["kind"], "login_needed")
                    self.assertEqual(notices[0]["reason"], "login")
                    self.assertIn("已放进报名计划", notices[0]["text"])
                    self.assertEqual(len(st["tray"]), 1, "窗口隐藏时走系统通知")
                    self.assertTrue(
                        [p for k, p in st["events"] if k == "auto_join" and (p or {}).get("notice")])

    def test_t600_batch_start_append_retry_and_missed(self):
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        r1 = self._row("a1", sign_s="2026-10-23 10:00:00")
        r2 = self._row("a2", sign_s="2026-10-23 10:00:00", act_s="2026-10-23 16:00:00", act_e="2026-10-23 17:00:00")
        rec = {"seen": ["a1", "a2"], "picked": [{"id": "a1", "sign_start": r1["sign_start"]}, {"id": "a2", "sign_start": r2["sign_start"]}], "declined": [], "daily": {"date": "2026-10-23", "count": 2}}
        svc, st, _ = self._harness(prefs={"auto_join": cfg}, record=rec, acts={"a1": r1, "a2": r2},
                                  now=self.NOW + 3000, start_res={"ok": False, "text": "忙碌"})
        svc.run_once()
        self.assertEqual(len(st["record"]["picked"]), 2)
        self.assertEqual(svc.state()["picked"][0]["last_error"], "忙碌")
        svc.run_once()
        logs = [p for k, p in st["events"] if k == "log"]
        self.assertEqual(logs, [])

        svc2, st2, _ = self._harness(prefs={"auto_join": cfg}, record=rec, acts={"a1": r1, "a2": r2},
                                    now=self.NOW + 3000)
        svc2.run_once()
        self.assertEqual(len(st2["start_calls"]), 1)
        items, headed, _rp, rid, source = st2["start_calls"][0]
        self.assertFalse(headed)
        self.assertEqual(source, "rule")
        self.assertTrue(rid.startswith("rule-"))
        self.assertEqual([x["id"] for x in items], ["a1", "a2"])
        self.assertEqual(st2["record"]["picked"], [])
        self.assertEqual(st2["tray"], [])
        self.assertEqual(st2["feishu"], [])

    def test_append_when_running_and_post_restart_missed(self):
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        r1 = self._row("a1", sign_s="2026-10-23 10:00:00")
        rec = {"seen": ["a1"], "picked": [{"id": "a1", "sign_start": r1["sign_start"]}], "declined": [], "daily": {"date": "2026-10-23", "count": 1}}
        svc, st, _ = self._harness(prefs={"auto_join": cfg}, record=rec, acts={"a1": r1},
                                  now=self.NOW + 3000, runtime={"plan_snapshot": {"plan_id": "p1", "status": "running", "tasks": []}})
        svc.run_once()
        self.assertEqual(st["append_calls"], [([{"id": "a1"}], "rule")])

        rec_late = {"seen": ["a1"], "picked": [{"id": "a1", "sign_start": "2026-10-23 08:50:00"}], "declined": [], "daily": {"date": "2026-10-23", "count": 0}}
        svc_late, st_late, _ = self._harness(prefs={"auto_join": cfg}, record=rec_late, acts={"a1": r1})
        svc_late.run_once()
        self.assertEqual(st_late["record"]["picked"], [])
        self.assertEqual(st_late["start_calls"], [])
        notices = [p["notice"] for k, p in st_late["events"] if k == "auto_join" and p.get("notice")]
        self.assertEqual(notices[0]["kind"], "missed")

    def test_recheck_editing_pause_reserved_rows_and_daily_rollover(self):
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        r_gone = self._row("g1", sign_s="2026-10-23 12:00:00")
        r_signed = self._row("s1", sign_s="2026-10-23 13:00:00", act_s="2026-10-23 16:00:00", act_e="2026-10-23 17:00:00", signed=True)
        r_keep = self._row("k1", sign_s="2026-10-23 10:00:00", act_s="2026-10-23 18:00:00", act_e="2026-10-23 19:00:00")
        rec = {"seen": ["g1", "s1", "k1"], "picked": [{"id": "g1", "sign_start": r_gone["sign_start"]}, {"id": "s1", "sign_start": r_signed["sign_start"]}, {"id": "k1", "sign_start": r_keep["sign_start"]}], "declined": [], "daily": {"date": "2026-10-22", "count": 4}}
        svc, st, _ = self._harness(prefs={"auto_join": cfg}, record=rec, acts={"g1": r_gone, "s1": r_signed, "k1": r_keep}, now=self.NOW + 3200)
        self.assertEqual(svc.state()["today"], 0)
        self.assertEqual([r["id"] for r in svc.reserved_rows({"g1", "s1"})], ["k1"])

        svc.editing(True)
        r_new = self._row("n1", sign_s="2026-10-23 15:00:00", act_s="2026-10-23 20:00:00", act_e="2026-10-23 21:00:00")
        st["acts"]["n1"] = r_new
        svc.on_list([r_signed, r_keep, r_new])
        svc.run_once()
        self.assertEqual(st["start_calls"], [])
        self.assertEqual([p["id"] for p in st["record"]["picked"]], ["k1"])
        kinds = [p["notice"]["kind"] for k, p in st["events"] if k == "auto_join" and p.get("notice")]
        self.assertEqual(kinds, ["dropped"])

        st["mono"] += 1801.0
        svc.run_once()
        self.assertEqual(len(st["start_calls"]), 1)
        self.assertEqual([p["id"] for p in st["record"]["picked"]], ["n1"])

    def test_notices_feishu_async_tray_unpick_cancel_refresh_and_keep_awake(self):
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        r1 = self._row("a1")
        svc, st, ka = self._harness(prefs={"auto_join": cfg}, acts={"a1": r1}, feishu="https://open.feishu.cn/hook/x",
                                  runtime={"login_result": "valid", "relogin_ready": True, "relogin_paused": False,
                                           "plan_snapshot": {"plan_id": "p1", "tasks": [
                                               {"task_id": "t-rule", "activity_id": "rx", "origin": "rule", "status": "running",
                                                "sign_start": "2026-10-23 12:00:00",
                                                "act_start": "2026-10-23 18:00:00", "act_end": "2026-10-23 19:00:00"},
                                               {"task_id": "t-user", "activity_id": "ux", "origin": "", "status": "running",
                                                "sign_start": "2026-10-23 12:00:00",
                                                "act_start": "2026-10-23 20:00:00", "act_end": "2026-10-23 21:00:00"},
                                           ]}})
        svc.start()
        self.assertEqual(ka.acquired, ["auto_join"])
        caller_tid = threading.get_ident()
        svc.on_list([r1])
        for _ in range(60):
            if st["feishu"] and st["record"]["picked"]:
                break
            time.sleep(0.02)
        self.assertEqual(len(st["feishu"]), 1)
        self.assertNotEqual(st["feishu"][0][2], caller_tid)
        self.assertEqual(len(st["tray"]), 1)
        svc.close()
        self.assertEqual(ka.released, ["auto_join"])

        svc.unpick("a1")
        self.assertIn("a1", st["record"]["declined"])
        svc.note_cancel("p1", "t-user")
        self.assertNotIn("ux", st["record"]["declined"])
        svc.note_cancel("p1", "t-rule")
        self.assertIn("rx", st["record"]["declined"])

        st["mono"] += 599.0
        svc.run_once()
        self.assertEqual(st["list_calls"], 0)
        st["mono"] += 2.0
        svc.run_once()
        svc.run_once()
        self.assertEqual(st["list_calls"], 1)

    def test_activity_list_after_list_and_desktop_notify_if_hidden(self):
        from application.activity.activity_list_service import ActivityListService
        from application.coordination import Coordinator
        from application.desktop.desktop_window import DesktopWindow
        after_calls = []
        coord = Coordinator(plan_state=lambda: "")
        svc = ActivityListService(coordination=coord, lock=coord.lock, sync_window=lambda: 120, ports={
            "terms_gate": lambda _r="": None, "do_list": lambda: svc.do_list_inner(),
            "do_list_inner": lambda: svc.do_list_inner(), "after_list": lambda items: after_calls.append((coord.listing, items)),
            "closing_error": RuntimeError, "component_error": lambda _e: "", "worker_problem": lambda _c: "",
            "note_error": lambda _r: None, "emit": lambda *_a: None, "clock_text": lambda: "10:00",
            "school_time_text": lambda: "2026-10-23 10:00:00", "clock_now": lambda: 1.0,
            "demo": lambda: True, "demo_items": lambda: [{"id": "d1"}],
        })
        coord.listing = True
        svc.do_list()
        self.assertEqual(after_calls, [(False, [{"id": "d1"}])])

        trays = []
        fake_tray = type("T", (), {"start": lambda s: True, "notify": lambda s, t, x: trays.append((t, x))})()
        win = DesktopWindow(lock=coord.lock, coordination=coord, ports={"tray_factory": lambda **_kw: fake_tray})
        win.notify_if_hidden("A", "B")
        self.assertEqual(trays, [])
        win.minimized = True
        win.notify_if_hidden("A", "B")
        self.assertEqual(trays, [("A", "B")])

    def test_feishu_posts_off_caller_thread(self):
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        r1 = self._row("a1")
        svc, st, _ = self._harness(prefs={"auto_join": cfg}, acts={"a1": r1}, feishu="https://open.feishu.cn/hook/y")
        caller_tid = threading.get_ident()
        svc.on_list([r1])
        svc.run_once()
        for _ in range(50):
            if st["feishu"]:
                break
            time.sleep(0.02)
        self.assertEqual(len(st["feishu"]), 1)
        self.assertNotEqual(st["feishu"][0][2], caller_tid)

    def test_new_list_arriving_mid_run_is_not_dropped(self):
        """处理上一份列表期间新到达的列表不得被无条件清空。"""
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        old = self._row("old", type="就业创业")
        fresh = self._row("n1")
        fired = [0]
        svc_box = {}

        def on_activities():
            if fired[0] == 0:
                fired[0] = 1
                svc_box["svc"].on_list([old, fresh])

        svc, _, _ = self._harness(
            prefs={"auto_join": cfg}, acts={"old": old, "n1": fresh},
            hooks={"activities": on_activities})
        svc_box["svc"] = svc
        svc.on_list([old])
        svc.run_once()
        svc.run_once()
        self.assertEqual([p["id"] for p in svc.state()["picked"]], ["n1"])

    def test_disabled_rule_does_not_enter_plan(self):
        """规则开关关闭后，已到进计划时刻的残留已选不得进计划；开着时照常进。"""
        r1 = self._row("a1", sign_s="2026-10-23 10:00:00")
        rec_off = {"seen": ["a1"], "picked": [{"id": "a1", "sign_start": r1["sign_start"]}],
                   "declined": [], "daily": {"date": "2026-10-23", "count": 1}}
        cfg_off = {"enabled": False, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        svc_off, st_off, _ = self._harness(
            prefs={"auto_join": cfg_off}, record=rec_off, acts={"a1": r1}, now=self.NOW + 3000)
        svc_off.run_once()
        self.assertEqual(st_off["append_calls"], [])
        self.assertEqual(st_off["start_calls"], [])

        rec_on = {"seen": ["a1"], "picked": [{"id": "a1", "sign_start": r1["sign_start"]}],
                  "declined": [], "daily": {"date": "2026-10-23", "count": 1}}
        cfg_on = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        svc_on, st_on, _ = self._harness(
            prefs={"auto_join": cfg_on}, record=rec_on, acts={"a1": r1}, now=self.NOW + 3000)
        svc_on.run_once()
        self.assertEqual(len(st_on["start_calls"]), 1)

    def test_unpicked_before_submit_is_not_submitted(self):
        """到点准备提交前被用户撤掉的场次，不得继续提交进计划。"""
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        r1 = self._row("a1", sign_s="2026-10-23 10:00:00")
        rec = {"seen": ["a1"], "picked": [{"id": "a1", "sign_start": r1["sign_start"]}],
               "declined": [], "daily": {"date": "2026-10-23", "count": 1}}
        fired = [0]
        svc_box = {}

        def on_runtime_facts():
            if fired[0] == 0:
                fired[0] = 1
                svc_box["svc"].unpick("a1")

        svc, st, _ = self._harness(
            prefs={"auto_join": cfg}, record=rec, acts={"a1": r1}, now=self.NOW + 3000,
            hooks={"runtime_facts": on_runtime_facts})
        svc_box["svc"] = svc
        svc.run_once()
        self.assertEqual(fired[0], 1)
        self.assertEqual(st["start_calls"], [])
        self.assertEqual(st["append_calls"], [])

    def test_concurrent_unpick_saves_do_not_overwrite_newer_record(self):
        """并发撤掉不同场次时，较早开始的落盘不得覆盖后一次修改后的记录。"""
        cfg = {"enabled": True, "types": ["思想成长"], "confirmed_at": "2026-10-22"}
        rx, ry = self._row("x"), self._row("y")
        rec = {"seen": ["x", "y"],
               "picked": [{"id": "x", "sign_start": rx["sign_start"]},
                          {"id": "y", "sign_start": ry["sign_start"]}],
               "declined": [], "daily": {"date": "2026-10-23", "count": 2}}
        a_saving, release_a = threading.Event(), threading.Event()
        save_calls = [0]

        def on_save():
            if save_calls[0] == 0:
                save_calls[0] = 1
                a_saving.set()
                release_a.wait(5.0)

        svc, st, _ = self._harness(
            prefs={"auto_join": cfg}, record=rec, acts={"x": rx, "y": ry},
            hooks={"save_record": on_save}, check_lock=False)
        errors = []

        def run(aid):
            try:
                svc.unpick(aid)
            except BaseException as exc:
                errors.append(exc)

        ta = threading.Thread(target=run, args=("x",))
        tb = threading.Thread(target=run, args=("y",))
        ta.start()
        try:
            self.assertTrue(a_saving.wait(5.0), "线程 A 未进入保存端口")
            tb.start()
            tb.join(0.5)
        finally:
            release_a.set()
        ta.join(5.0)
        tb.join(5.0)
        self.assertEqual(errors, [])
        self.assertFalse(ta.is_alive() or tb.is_alive())
        picked_ids = {p["id"] for p in st["record"]["picked"]}
        self.assertNotIn("x", picked_ids)
        self.assertNotIn("y", picked_ids)




def _score_ports(**overrides):
    """成绩查询服务的端口替身：默认全部放行，用例只换要考的那一个。"""
    ports = {
        "terms_gate": lambda: None,
        "demo": lambda: False,
        "demo_score": lambda: {"ok": True, "term": "演示学期"},
        "closing": lambda: False,
        "cancelling": lambda: False,
        "plan_soon": lambda: False,
        "worker_problem": lambda: "",
        "problem_text": lambda code: "人话：" + code,
        "component_error": lambda exc: "component_x",
        "diagnose_problem": lambda code: None,
        "emit": lambda kind, payload: None,
        "run_worker": lambda args: {"stdout": '{"ok": true, "term": "2026-2027 第一学期"}\n'},
        "clock_text": lambda: "14:20",
        "closing_error": RuntimeError,
    }
    ports.update(overrides)
    return ports


class ScoreServiceContractTests(unittest.TestCase):
    """成绩查询用例：前置拒绝、演示、单飞与 worker 结果解析，全部经端口。"""

    def test_terms_gate_blocks_before_any_worker(self):
        gate = {"ok": False, "error": "terms_required", "text": "先同意条款"}
        service = score_service.ScoreService(_score_ports(
            terms_gate=lambda: dict(gate),
            run_worker=lambda args: self.fail("条款没同意不得起 worker")))
        self.assertEqual(service.query(""), gate)

    def test_demo_returns_sample_without_worker(self):
        service = score_service.ScoreService(_score_ports(
            demo=lambda: True, demo_score=lambda: {"ok": True, "term": "演示学期", "report": {}},
            run_worker=lambda args: self.fail("演示模式不起 worker")))
        got = service.query("")
        self.assertIs(got["ok"], True)
        self.assertEqual(got["term"], "演示学期")

    def test_second_query_is_busy_while_first_runs(self):
        started, release = threading.Event(), threading.Event()

        def run_worker(args):
            started.set()
            self.assertTrue(release.wait(5), "第一次查询没结束，测试不能继续")
            return {"stdout": '{"ok": true}\n'}

        service = score_service.ScoreService(_score_ports(run_worker=run_worker))
        box = {}
        worker = threading.Thread(target=lambda: box.update(first=service.query()))
        worker.start()
        try:
            self.assertTrue(started.wait(5), "第一次查询没起来")
            self.assertEqual(service.query()["error"], "busy")
            self.assertIn("等这次查完", service.query()["text"])
        finally:
            release.set()
            worker.join(5)
        self.assertIs(box["first"]["ok"], True)

    def test_refusals_come_before_the_worker(self):
        cases = [
            ({"closing": lambda: True}, "closing", "关闭"),
            ({"cancelling": lambda: True}, "busy", "取消报名"),
            ({"plan_soon": lambda: True}, "plan_soon", "快开抢"),
        ]
        for overrides, error, word in cases:
            with self.subTest(error=error):
                overrides["run_worker"] = lambda args: self.fail("前置拒绝不得起 worker")
                got = score_service.ScoreService(_score_ports(**overrides)).query("")
                self.assertEqual(got["error"], error)
                self.assertIn(word, got["text"])

    def test_success_passes_term_and_adds_query_time(self):
        calls = []

        def run_worker(args):
            calls.append(args)
            return {"stdout": 'log line\n{"ok": true, "term": "2025-2026 第二学期"}\n'}

        service = score_service.ScoreService(_score_ports(run_worker=run_worker))
        got = service.query("2025-2026 第二学期")
        self.assertEqual(calls, [["score", "--json", "--term", "2025-2026 第二学期"]])
        self.assertEqual(got["term"], "2025-2026 第二学期")
        self.assertEqual(got["queried_at"], "14:20", "查询时刻只由时钟端口提供")

    def test_worker_output_without_json_is_humanised(self):
        got = score_service.ScoreService(_score_ports(
            run_worker=lambda args: {"stdout": "只有日志\n"})).query("")
        self.assertIs(got["ok"], False)
        self.assertEqual(got["error"], "worker")
        self.assertIn("没有返回可用的结果", got["text"])

    def test_worker_problem_is_diagnosed_with_its_human_text(self):
        diagnosed, logs = [], []
        got = score_service.ScoreService(_score_ports(
            worker_problem=lambda: "login",
            diagnose_problem=diagnosed.append,
            emit=lambda kind, payload: logs.append((kind, payload)),
            run_worker=lambda args: self.fail("组件有问题不起 worker"))).query("")
        self.assertEqual(got, {"ok": False, "error": "login", "text": "人话：login"})
        self.assertEqual(diagnosed, ["login"])

    def test_worker_crash_reports_component_error(self):
        logs = []

        def run_worker(args):
            raise OSError("boom")

        got = score_service.ScoreService(_score_ports(
            run_worker=run_worker, emit=lambda kind, payload: logs.append(payload))).query("")
        self.assertEqual(got["error"], "component_x")
        self.assertEqual(got["text"], "人话：component_x")
        self.assertTrue(any("[X] 组件诊断 component_x" in line for line in logs))

    def test_closing_error_mid_query_is_closing(self):
        def run_worker(args):
            raise RuntimeError("closing")

        got = score_service.ScoreService(_score_ports(run_worker=run_worker)).query("")
        self.assertEqual(got["error"], "closing")


class ScoreBridgeContractTests(unittest.TestCase):
    """App 桥接薄转发：演示模式给同一份假成绩，手机快照里没有成绩。

    真实模式的用例同样走 Api 的真实接线，只换两处边界：进程边界（worker_command 与
    _run）和时钟边界（_clock_now）。起 worker 的命令原先没经 worker_command，
    真实模式点「我的二课」只会得到组件缺失；这三条盯的就是那条边界。
    """

    # 学校口径的固定时刻（东八区 09:05），不读本机墙钟
    NOW = datetime(2026, 12, 1, 9, 5, tzinfo=time_contract.SCHOOL_TZ).timestamp()

    def _api(self, **kwargs):
        import app as local_app
        return local_app, stop_auto_relogin_on_cleanup(self, local_app.Api(**kwargs))

    def _real_mode(self, run_worker, plan=None):
        """真实模式：接线照旧，只把进程与时钟两处边界换成替身。"""
        import app as local_app
        clock = OverridableClock(local_app._UnavailableClock(), now=self.NOW)
        local_app, api = self._api(terms_gate=lambda *args, **kwargs: None, clock=clock,
                                   run_worker=run_worker)
        for patch in (
            mock.patch.object(local_app, "DEMO", False),
            mock.patch.object(local_app, "worker_problem", lambda: ""),
            mock.patch.object(local_app, "worker_command",
                              lambda *args: ["fake-worker"] + list(args)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        if plan is not None:
            api._plan_manager.plan = plan
        return api

    def test_second_classroom_returns_demo_payload(self):
        local_app, api = self._api()
        with mock.patch.object(local_app, "DEMO", True):
            got = api.second_classroom("")
        self.assertIs(got["ok"], True)
        self.assertEqual(got["term"], "2026-2027 第一学期")
        self.assertEqual(len(got["report"]["categories"]), 8)

    def test_phone_snapshot_has_no_score_keys(self):
        _local_app, api = self._api()
        raw = json.dumps(api.phone_access_state(), ensure_ascii=False).lower()
        for banned in ("score", "grade", "成绩", "二课"):
            self.assertNotIn(banned, raw, "手机快照不得带成绩相关的键")

    def test_second_classroom_real_mode_runs_worker_command(self):
        seen = []

        def run_worker(args, timeout):
            seen.append((args, timeout))
            return {"stdout": '{"ok": true, "term": "2026-2027 第一学期"}\n'}

        api = self._real_mode(run_worker)
        got = api.second_classroom("2026-2027 第一学期")
        self.assertIs(got["ok"], True)
        self.assertEqual(seen, [([
            "fake-worker", "score", "--json", "--term", "2026-2027 第一学期"], 90)])

    def test_second_classroom_waits_when_plan_opens_soon(self):
        plan = mock.Mock()
        plan.snapshot.return_value = {
            "status": "ready",
            "tasks": [{"status": "pending",
                       "sign_start": time_contract.school_time_text(self.NOW + 120)}],
        }
        api = self._real_mode(lambda *args: self.fail("快开抢时不得起 worker"), plan=plan)
        got = api.second_classroom("")
        self.assertEqual(got["error"], "plan_soon")
        self.assertIn("快开抢", got["text"])

    def test_second_classroom_stamps_query_time(self):
        api = self._real_mode(
            lambda args, timeout: {"stdout": '{"ok": true, "term": "2026-2027 第一学期"}\n'})
        got = api.second_classroom("")
        self.assertEqual(got["queried_at"], "09:05")


class ProcessBoundaryCommandTests(unittest.TestCase):
    """进程边界上起的确实是 worker：只换 app.spawn_owned 这一层。

    「我的二课」与取消报名一度绕过 worker_command 自己拼命令，契约用例又把起进程
    整段换成了替身，于是真实模式必现「程序组件缺失」而一直没人发现。这里只把最外层
    起进程换成替身，worker_command、Api 的 worker 出口与 WorkerService 都走真实接线，核对替身
    收到的 argv 与 worker_command 的输出逐字相等——守的是边界，不是中间层的调用链。
    """

    # 学校口径的固定时刻（东八区 09:05），不读本机墙钟
    NOW = datetime(2026, 12, 1, 9, 5, tzinfo=time_contract.SCHOOL_TZ).timestamp()
    # 一行合法 JSON，成绩与取消两条链都解析得了
    WORKER_LINE = {"ok": True, "term": "2026-2027 第一学期", "kind": "cancelled"}

    def _real_mode(self):
        import app as local_app
        clock = OverridableClock(local_app._UnavailableClock(), now=self.NOW)
        api = stop_auto_relogin_on_cleanup(
            self, local_app.Api(terms_gate=lambda *args, **kwargs: None, clock=clock))
        seen = []

        def spawn(args, **kwargs):
            seen.append(list(args))
            tree = mock.Mock()
            tree.proc.communicate.return_value = (json.dumps(self.WORKER_LINE), "")
            tree.proc.returncode = 0
            return tree

        for patch in (
            mock.patch.object(local_app, "DEMO", False),
            mock.patch.object(local_app, "worker_problem", lambda: None),
            mock.patch.object(local_app, "spawn_owned", spawn),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        return local_app, api, seen

    def test_second_classroom_spawns_worker_command(self):
        local_app, api, seen = self._real_mode()
        got = api.second_classroom("")
        self.assertIs(got["ok"], True)
        self.assertEqual([local_app.worker_command("score", "--json")], seen)

    def test_cancel_signup_spawns_worker_command(self):
        local_app, api, seen = self._real_mode()
        api._activity_list.activities["act-signed"] = {"id": "act-signed", "signed": True}
        got = api.cancel_signup("act-signed")
        self.assertEqual(got["kind"], "cancelled")
        self.assertEqual(
            [local_app.worker_command("cancel", "--id", "act-signed", "--json")], seen)


AUTOSTART_EXE = r"C:\Program Files\TianSoft\app.exe"
AUTOSTART_NOW = unfinished_plan.school_epoch("2026-11-30 12:00:00")
AUTOSTART_PLAN = {"plan_id": "p1", "status": "running", "tasks": [
    {"task_id": "t1", "activity_id": "a1", "name": "讲座", "status": "pending",
     "sign_start": "2026-12-01 10:00:00"},
    {"task_id": "t2", "activity_id": "a2", "name": "已报", "status": "success",
     "sign_start": "2026-11-01 10:00:00"},
    {"task_id": "t4", "activity_id": "a4", "name": "没时间", "status": "pending",
     "sign_start": ""},
]}


def _autostart_ports(*, mode="installed", entry="", prefs=None, record=None, exists=True):
    """自动启动服务的替身端口：启动项与偏好在内存里，托盘与飞书只记调用。"""
    state = {"entry": entry, "prefs": dict(prefs or {}), "record": dict(record or {}),
             "notified": [], "posts": [], "writes": 0, "deletes": 0}

    def _write(command):
        state["writes"] += 1
        state["entry"] = str(command)
        return True

    ports = {
        "mode": lambda: mode, "exe_path": lambda: AUTOSTART_EXE,
        "entry_read": lambda: state["entry"], "entry_write": _write,
        "entry_delete": lambda: state.update(entry="", deletes=state["deletes"] + 1) or True,
        "path_exists": lambda path: exists,
        "load_prefs": lambda: dict(state["prefs"]),
        "save_prefs": lambda patch: state["prefs"].update(patch) or True,
        "record_load": lambda: dict(state["record"]),
        "record_save": lambda record: state.update(record=dict(record)) or True,
        "record_clear": lambda: state.update(record={}) or True,
        "close_quality": lambda: "abnormal", "now": lambda: AUTOSTART_NOW,
        "notify_if_hidden": lambda title, text: state["notified"].append(
            (title, text)) or True,
        "display_name": lambda: "Admit",
        "feishu_webhook": lambda: "https://hook.example.test/notify",
        "post_json": lambda url, body: state["posts"].append((url, body)) or True,
    }
    return state, ports


class AutostartFeishuWiringTests(unittest.TestCase):
    """后台启动藏窗后的「没跑完」提醒：飞书那条要按已编码的 JSON 发到真实适配器。"""

    def test_hidden_startup_posts_encoded_json_to_feishu(self):
        api = busy_states.build(self)
        local_app = sys.modules["app"]
        record = Path(local_app.DATA_DIR) / wiring_autostart.RECORD_FILE_NAME
        self.assertTrue(unfinished_plan_store.save(record, {"rows": [
            {"id": "1", "name": "示例活动", "sign_start": int(time.time()) + 86400}]}))
        lifecycle = mock.Mock()
        lifecycle.snapshot.return_value = {"close_quality": "abnormal"}
        posts = []
        with mock.patch.object(local_app, "get_lifecycle", return_value=lifecycle), \
                mock.patch.object(local_app, "_feishu_webhook",
                                  return_value="https://hook.example.test/notify"), \
                mock.patch.object(local_app._feishu_webhook_post, "post_json",
                                  lambda url, body: posts.append((url, body)) or "{}"):
            self.assertTrue(api._autostart.after_window_hidden())
        url, body = posts[0]
        self.assertEqual(url, "https://hook.example.test/notify")
        self.assertIsInstance(body, bytes, "飞书适配器按 bytes 发请求，传字典会在 urllib 里抛错")
        sent = json.loads(body.decode("utf-8"))
        self.assertEqual(sent["msg_type"], "text")
        self.assertIn("1 场", sent["content"]["text"])


class AutostartRuleTests(unittest.TestCase):
    """启动项与后台启动的纯规则：入口命令、状态表、条款门。"""

    def test_entry_command_quotes_the_full_program_path(self):
        command = autostart_rules.entry_command(AUTOSTART_EXE)
        self.assertEqual(command, '"%s" --background' % AUTOSTART_EXE)
        self.assertEqual(autostart_rules.entry_target(command), AUTOSTART_EXE)

    def test_entry_status_table(self):
        table = [
            # (启动项, 形态, 目标文件在不在, 期望状态)
            ("", "installed", False, "off"),
            ('"%s" --background' % AUTOSTART_EXE, "installed", True, "ok"),
            ('"D:\\other\\app.exe" --background', "installed", True, "moved"),
            ('"D:\\other\\tool.exe" --background', "installed", True, "rewrite"),
            ('"D:\\other\\app.exe" --background', "standalone", True, "moved"),
            ('"D:\\other\\app.exe" --background', "standalone", False, "moved"),
            ("anything", "source", True, "unsupported"),
        ]
        for entry, mode, exists, expected in table:
            with self.subTest(entry=entry, mode=mode, exists=exists):
                self.assertEqual(autostart_rules.entry_status(
                    entry=entry, exe_path=AUTOSTART_EXE, mode=mode, exists=exists),
                    expected)

    def test_launch_mode_needs_background_flag_and_accepted_terms(self):
        self.assertTrue(autostart_rules.launch_mode(["app.exe", "--background"],
                                                    terms_ok=True))
        self.assertFalse(autostart_rules.launch_mode(["app.exe", "--background"],
                                                     terms_ok=False))
        self.assertFalse(autostart_rules.launch_mode(["app.exe"], terms_ok=True))
        self.assertFalse(autostart_rules.launch_mode(None, terms_ok=True))

    def test_hand_over_only_when_versions_differ(self):
        self.assertTrue(autostart_rules.should_hand_over("1.4.1", "1.4.2"))
        self.assertFalse(autostart_rules.should_hand_over("1.4.2", "1.4.2"))
        self.assertFalse(autostart_rules.should_hand_over("", "1.4.2"))
        self.assertFalse(autostart_rules.should_hand_over("1.4.1", ""))


class UnfinishedPlanTests(unittest.TestCase):
    """没跑完的计划记录：只留还没开放的场次，关得干净就不提醒。"""

    def test_rows_keep_open_pending_tasks_sorted_by_open_time(self):
        rows = unfinished_plan.rows_to_record(AUTOSTART_PLAN)
        self.assertEqual([row["id"] for row in rows], ["a1"])
        self.assertEqual(unfinished_plan.open_text(rows[0]["sign_start"]), "12-01 10:00")

    def test_rows_fall_back_to_task_id_without_activity_id(self):
        snapshot = {"tasks": [{"task_id": "t9", "name": "没编号", "status": "pending",
                              "sign_start": "2026-12-03 08:30:00"}]}
        self.assertEqual([row["id"] for row in unfinished_plan.rows_to_record(snapshot)],
                         ["t9"])

    def test_reminder_rows_skip_clean_close_and_dismissed(self):
        rows = unfinished_plan.rows_to_record(AUTOSTART_PLAN)
        self.assertEqual(len(unfinished_plan.reminder_rows({"rows": rows}, "abnormal",
                                                           AUTOSTART_NOW)), 1)
        self.assertEqual(unfinished_plan.reminder_rows({"rows": rows}, "clean",
                                                       AUTOSTART_NOW), [])
        self.assertEqual(unfinished_plan.reminder_rows(
            {"rows": rows, "dismissed": True}, "abnormal", AUTOSTART_NOW), [])
        self.assertEqual(unfinished_plan.reminder_rows(None, "abnormal", AUTOSTART_NOW), [])

    def test_reminder_rows_drop_rounds_already_open(self):
        rows = unfinished_plan.rows_to_record(AUTOSTART_PLAN)
        later = unfinished_plan.school_epoch("2026-12-02 00:00:00")
        self.assertEqual(unfinished_plan.reminder_rows({"rows": rows}, "abnormal", later),
                         [])

    def test_store_round_trip_tolerates_broken_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan_unfinished.json"
            self.assertEqual(unfinished_plan_store.load(path)["rows"], [])
            path.write_text("{坏掉的", encoding="utf-8")
            self.assertEqual(unfinished_plan_store.load(path)["rows"], [])
            rows = unfinished_plan.rows_to_record(AUTOSTART_PLAN)
            self.assertTrue(unfinished_plan_store.save(path, {"rows": rows}))
            self.assertEqual(unfinished_plan_store.load(path)["rows"], rows)
            self.assertTrue(unfinished_plan_store.clear(path))
            self.assertFalse(path.exists())


class AutostartServiceTests(unittest.TestCase):
    """设置项读写与提醒：只经端口，运行在内存里。"""

    def test_first_switch_on_needs_confirmation(self):
        state, ports = _autostart_ports()
        service = autostart_service.AutostartService(ports)
        self.assertEqual(service.set_enabled(True), {"need_confirm": True})
        self.assertEqual(state["entry"], "")
        self.assertFalse(service.state()["enabled"])

    def test_confirmed_switch_writes_entry_and_off_removes_it(self):
        state, ports = _autostart_ports()
        service = autostart_service.AutostartService(ports)
        opened = service.set_enabled(True, confirmed=True)
        self.assertTrue(opened["ok"])
        self.assertEqual(state["entry"], autostart_rules.entry_command(AUTOSTART_EXE))
        self.assertTrue(state["prefs"]["autostart"]["confirmed_at"])
        self.assertEqual(service.state(), {"enabled": True, "status": "ok",
                                           "mode": "installed", "feishu": True})
        self.assertTrue(service.set_enabled(False)["ok"])
        self.assertEqual(state["entry"], "")
        self.assertFalse(service.state()["enabled"])

    def test_moved_entry_warns_and_fix_rewrites(self):
        state, ports = _autostart_ports(
            entry='"D:\\other\\app.exe" --background',
            prefs={"autostart": {"enabled": True}})
        service = autostart_service.AutostartService(ports)
        self.assertEqual(service.state()["status"], "moved")
        self.assertTrue(service.fix_entry()["ok"])
        self.assertEqual(state["entry"], autostart_rules.entry_command(AUTOSTART_EXE))

    def test_startup_rewrites_only_when_switch_is_on(self):
        state, ports = _autostart_ports(entry='"D:\\other\\tool.exe" --background')
        service = autostart_service.AutostartService(ports)
        self.assertEqual(service.on_startup(), "")
        self.assertEqual(state["entry"], '"D:\\other\\tool.exe" --background')

    def test_startup_rewrites_a_wrong_entry_when_enabled(self):
        state, ports = _autostart_ports(
            entry='"D:\\other\\tool.exe" --background',
            prefs={"autostart": {"enabled": True}})
        service = autostart_service.AutostartService(ports)
        self.assertEqual(service.on_startup(), "rewrite")
        self.assertEqual(state["entry"], autostart_rules.entry_command(AUTOSTART_EXE))

    def test_source_mode_refuses_the_switch(self):
        _, ports = _autostart_ports(mode="source")
        service = autostart_service.AutostartService(ports)
        self.assertEqual(service.set_enabled(True, confirmed=True),
                         {"ok": False, "text": "源码运行时不支持"})
        self.assertEqual(service.fix_entry(), {"ok": False, "text": "源码运行时不支持"})
        self.assertEqual(service.state()["status"], "unsupported")
        self.assertFalse(service.state()["enabled"])

    def test_notice_survives_a_clock_that_is_not_ready(self):
        def _unavailable():
            raise RuntimeError("正在获取北京时间")

        _, ports = _autostart_ports(
            record={"rows": unfinished_plan.rows_to_record(AUTOSTART_PLAN)})
        ports["now"] = _unavailable
        service = autostart_service.AutostartService(ports)
        self.assertEqual(service.notice()["count"], 0)
        self.assertFalse(service.after_window_hidden())

    def test_plan_events_fill_and_clear_the_record(self):
        state, ports = _autostart_ports()
        service = autostart_service.AutostartService(ports)
        service.observe_plan("plan", AUTOSTART_PLAN)
        self.assertEqual(len(state["record"]["rows"]), 1)
        notice = service.notice()
        self.assertEqual(notice["count"], 1)
        self.assertEqual(notice["rows"][0]["open_text"], "12-01 10:00")
        service.observe_plan("plan_done", {"status": "done"})
        self.assertEqual(state["record"], {})

    def test_dismiss_clears_the_record(self):
        state, ports = _autostart_ports()
        service = autostart_service.AutostartService(ports)
        service.observe_plan("plan", AUTOSTART_PLAN)
        self.assertEqual(service.dismiss(), {"cleared": True})
        self.assertEqual(state["record"], {})
        self.assertEqual(service.notice()["count"], 0)

    def test_hidden_startup_notifies_once_with_tray_and_feishu(self):
        state, ports = _autostart_ports()
        service = autostart_service.AutostartService(ports)
        service.observe_plan("plan", AUTOSTART_PLAN)
        self.assertTrue(service.after_window_hidden())
        self.assertEqual(state["notified"][0][0], "Admit")
        self.assertIn("1 场", state["notified"][0][1])
        self.assertEqual(state["posts"][0][0], "https://hook.example.test/notify")
        self.assertTrue(state["record"]["notified"])
        self.assertFalse(service.after_window_hidden())

    def test_hidden_startup_stays_silent_after_clean_close(self):
        state, ports = _autostart_ports(record={"rows": unfinished_plan.rows_to_record(
            AUTOSTART_PLAN)})
        ports["close_quality"] = lambda: "clean"
        service = autostart_service.AutostartService(ports)
        self.assertFalse(service.after_window_hidden())
        self.assertEqual(state["notified"], [])


class _FakeDesktopWindowState:
    """登录失效通知只用到这两个字段与方法。"""

    def __init__(self, hidden=False, minimized=False):
        self.hidden = hidden
        self.minimized = minimized
        self.notified = []

    def is_away(self):
        return self.hidden or self.minimized

    def notify_if_hidden(self, title, text):
        self.notified.append((title, text))


class LoginExpiredNoticeTests(unittest.TestCase):
    """登录失效通知：托盘只限后台，飞书不论前后台统一走橙色卡片且同段只推一次。"""

    def _api(self, posts_log=None, done=None, **kwargs):
        from application.login.login_recovery import LoginRecovery

        sent = posts_log if posts_log is not None else []
        def post_json(url, body):
            sent.append((url, body))
            if done is not None:
                done.set()

        recovery = LoginRecovery(coordination=None, lock=threading.Lock(),
                                 ports={"post_json": post_json})
        return SimpleNamespace(_desktop_window=_FakeDesktopWindowState(**kwargs),
                               _login_recovery=recovery)

    def _ns(self, webhook="https://hook.example.test/notify"):
        posts = []
        done = threading.Event()
        def post_json(url, body):
            posts.append((url, body))
            done.set()
        ns = SimpleNamespace(
            _feishu_webhook=lambda: webhook,
            _feishu_webhook_post=SimpleNamespace(post_json=post_json))
        return ns, posts, done

    def test_hidden_window_gets_one_tray_notice_and_one_feishu_message(self):
        ns, posts, done = self._ns()
        api = self._api(posts_log=posts, done=done, hidden=True)
        wiring_login.notify_login_expired(api, ns)
        self.assertTrue(done.wait(2.0), "飞书卡片未发出")
        self.assertEqual(api._desktop_window.notified, [
            ("登录已失效", "自动登录也没成功，规则选中的活动到点会报不上。")])
        self.assertEqual(posts[0][0], "https://hook.example.test/notify")
        card = json.loads(posts[0][1].decode("utf-8"))
        self.assertEqual(card["msg_type"], "interactive")
        self.assertEqual(card["card"]["header"]["template"], "orange")
        self.assertIn("登录已失效", json.dumps(card, ensure_ascii=False))

    def test_visible_window_skips_tray_but_pushes_feishu_card(self):
        ns, posts, done = self._ns()
        api = self._api(posts_log=posts, done=done, hidden=False)
        wiring_login.notify_login_expired(api, ns)
        self.assertTrue(done.wait(2.0), "窗口在眼前时飞书仍要推一条")
        self.assertEqual(api._desktop_window.notified, [], "窗口在眼前不弹托盘")
        self.assertEqual(len(posts), 1)
        card = json.loads(posts[0][1].decode("utf-8"))
        self.assertEqual(card["msg_type"], "interactive")

    def test_minimized_window_counts_as_away(self):
        ns, posts, _done = self._ns(webhook="")
        api = self._api(posts_log=posts, minimized=True)
        wiring_login.notify_login_expired(api, ns)
        self.assertEqual(len(api._desktop_window.notified), 1)
        self.assertEqual(posts, [], "没配飞书就不发")

    def test_same_expired_round_second_call_does_not_push_again(self):
        ns, posts, done = self._ns()
        api = self._api(posts_log=posts, done=done, hidden=True)
        wiring_login.notify_login_expired(api, ns)
        self.assertTrue(done.wait(2.0))
        done.clear()
        wiring_login.notify_login_expired(api, ns)
        self.assertFalse(done.wait(0.1), "同一段失效第二次调用不得再推飞书")
        self.assertEqual(len(posts), 1)


TERMS_VERSION = "2026-11-30-r8"   # 条款版本（与 app.TERMS_VERSION 同值）：启动判定只比字符串


class StartupBackgroundTests(unittest.TestCase):
    """后台启动的第二份与版本转交：两个判断都要不惊动用户。"""

    def test_background_second_instance_exits_without_hand_over(self):
        guard = mock.Mock()
        with mock.patch.object(sys, "argv", ["app.exe", "--background"]):
            self.assertEqual(startup_background.second_instance(guard), 0)
        guard.close.assert_called_once()
        guard.hand_over.assert_not_called()

    def test_normal_second_instance_hands_over_to_the_first_one(self):
        guard = mock.Mock()
        guard.hand_over.return_value = 0
        with mock.patch.object(sys, "argv", ["app.exe"]):
            self.assertEqual(startup_background.second_instance(guard), 0)
        guard.hand_over.assert_called_once()
        guard.close.assert_not_called()

    def test_bootstrap_checks_the_entry_on_every_start(self):
        api = mock.Mock()
        startup_background.bootstrap(api, False)
        api._autostart.on_startup.assert_called_once()
        api._autostart.after_window_hidden.assert_not_called()
        api._desktop_window.mark_hidden_launch.assert_not_called()

    def test_bootstrap_marks_hidden_launch_and_notifies_when_background(self):
        api = mock.Mock()
        startup_background.bootstrap(api, True)
        api._desktop_window.mark_hidden_launch.assert_called_once()
        api._autostart.on_startup.assert_called_once()
        api._autostart.after_window_hidden.assert_called_once()

    def test_prepare_launch_hides_only_on_a_background_start(self):
        api = mock.Mock()
        ns = mock.Mock()
        ns.DEMO = False
        ns.TERMS_VERSION = TERMS_VERSION
        ns.load_prefs.return_value = {"terms_version": TERMS_VERSION}
        with mock.patch.object(sys, "argv", ["app.exe", "--background"]), \
                mock.patch.object(sys, "frozen", False, create=True):
            self.assertTrue(startup_background.prepare_launch(api, ns))
        with mock.patch.object(sys, "argv", ["app.exe"]), \
                mock.patch.object(sys, "frozen", False, create=True):
            self.assertFalse(startup_background.prepare_launch(api, ns))

    def test_prepare_launch_never_hides_in_demo(self):
        api = mock.Mock()
        ns = mock.Mock()
        ns.DEMO = True
        with mock.patch.object(sys, "argv", ["app.exe", "--background"]), \
                mock.patch.object(sys, "frozen", False, create=True):
            self.assertFalse(startup_background.prepare_launch(api, ns))

    def test_background_start_shows_window_until_terms_accepted(self):
        """条款没同意不隐藏：后台启动不能替用户点同意，得把窗口露出来。"""
        api = mock.Mock()
        ns = mock.Mock()
        ns.DEMO = False
        ns.TERMS_VERSION = TERMS_VERSION
        ns.load_prefs.return_value = {"terms_version": "2026-11-01-r7"}
        with mock.patch.object(sys, "argv", ["app.exe", "--background"]):
            self.assertFalse(startup_background.prepare_launch(api, ns))

    def test_terms_read_failure_shows_the_window(self):
        api = mock.Mock()
        ns = mock.Mock()
        ns.DEMO = False
        ns.TERMS_VERSION = TERMS_VERSION
        ns.load_prefs.side_effect = OSError("读不到偏好")
        with mock.patch.object(sys, "argv", ["app.exe", "--background"]):
            self.assertFalse(startup_background.prepare_launch(api, ns))

    def test_own_guard_keeps_the_first_place_and_registers_cleanup(self):
        guard = mock.Mock()
        ns = mock.Mock()
        with mock.patch.object(startup_background, "_hand_over_target", return_value=None):
            kept, code = startup_background.own_guard(guard, ns)
        self.assertIsNone(code, "不用转交时留在自己手里")
        self.assertIs(kept, guard)
        ns.atexit.register.assert_called_once_with(guard.close)

    def test_own_guard_without_a_guard_stays_unguarded(self):
        ns = mock.Mock()
        kept, code = startup_background.own_guard(None, ns)
        self.assertEqual((kept, code), (None, None), "守卫坏了照常启动")

    def test_own_guard_frees_the_lock_before_spawning_the_current_version(self):
        """先放开锁再拉起新进程：锁还握着的话，新进程会把自己当第二份静默退出。"""
        order = []
        guard = mock.Mock()
        guard.close.side_effect = lambda: order.append("close")
        ns = mock.Mock()
        ns.atexit.register = lambda fn: order.append("atexit")
        with mock.patch.object(startup_background, "_hand_over_target",
                               return_value="C:/app/当前版本.exe"), \
                mock.patch.object(startup_background.subprocess, "Popen",
                                  side_effect=lambda *a, **k: order.append("popen")):
            kept, code = startup_background.own_guard(guard, ns)
        self.assertEqual(code, 0, "交出去以后这一份要正常退出")
        self.assertIs(kept, guard)
        self.assertEqual(order, ["close", "popen"], "顺序：先放锁、再拉起")

    def test_own_guard_retakes_the_lock_when_the_spawn_fails(self):
        guard = mock.Mock()
        fresh = mock.Mock()
        fresh.acquire.return_value = single_instance.FIRST
        ns = mock.Mock()
        with mock.patch.object(startup_background, "_hand_over_target",
                               return_value="C:/app/当前版本.exe"), \
                mock.patch.object(startup_background.subprocess, "Popen",
                                  side_effect=OSError("起不来")), \
                mock.patch.object(startup_background, "new_guard", return_value=fresh):
            kept, code = startup_background.own_guard(guard, ns)
        self.assertIsNone(code, "拉不起来就照常启动")
        self.assertIs(kept, fresh)
        fresh.acquire.assert_called_once()
        ns.atexit.register.assert_called_once_with(fresh.close)

    def test_own_guard_gives_up_when_another_copy_took_the_lock_meanwhile(self):
        """放开锁到拉起之间又开了一份：拿不回锁就按第二份处理，不再起窗口。"""
        guard = mock.Mock()
        fresh = mock.Mock()
        fresh.acquire.return_value = single_instance.SECOND
        fresh.hand_over.return_value = 0
        ns = mock.Mock()
        with mock.patch.object(startup_background, "_hand_over_target",
                               return_value="C:/app/当前版本.exe"), \
                mock.patch.object(startup_background.subprocess, "Popen",
                                  side_effect=OSError("起不来")), \
                mock.patch.object(startup_background, "new_guard", return_value=fresh), \
                mock.patch.object(sys, "argv", ["app.exe"]):
            kept, code = startup_background.own_guard(guard, ns)
        self.assertEqual(code, 0)
        self.assertIs(kept, fresh)
        fresh.hand_over.assert_called_once()

    def test_clear_unfinished_clears_the_record_even_if_it_fails(self):
        autostart = mock.Mock()
        startup_background.clear_unfinished(autostart)
        autostart.clear.assert_called_once()
        autostart.clear.side_effect = OSError("busy")
        startup_background.clear_unfinished(autostart)   # 清不掉也不能拦住退出

    def test_hand_over_target_is_the_current_version_exe_from_current_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "versions"
            current = {"version": "1.4.2"}
            current_file = Path(tmp) / "current.json"
            current_file.write_text(json.dumps(current), encoding="utf-8")
            exe = root / "1.4.2" / Path(sys.executable).name
            exe.parent.mkdir(parents=True)
            exe.write_text("", encoding="utf-8")
            ns = mock.Mock()
            ns.DEMO = False
            ns.APP_VERSION = "1.4.1"
            ns.TERMS_VERSION = TERMS_VERSION
            ns.load_prefs.return_value = {"terms_version": TERMS_VERSION}
            ns.update_version_paths.return_value = {
                "root": root, "current_file": current_file, "base_dir": root / "1.4.1"}
            with mock.patch.object(sys, "argv", ["app.exe", "--background"]), \
                    mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(startup_background.wiring_autostart,
                                      "program_mode", return_value="installed"):
                self.assertEqual(startup_background._hand_over_target(ns), str(exe))
                ns.APP_VERSION = "1.4.2"
                self.assertIsNone(startup_background._hand_over_target(ns),
                                  "已经在跑当前版本就不再转交")

    def test_hand_over_target_needs_an_installed_background_start(self):
        ns = mock.Mock()
        ns.DEMO = False
        ns.TERMS_VERSION = TERMS_VERSION
        ns.load_prefs.return_value = {"terms_version": TERMS_VERSION}
        with mock.patch.object(sys, "argv", ["app.exe"]), \
                mock.patch.object(startup_background.wiring_autostart,
                                  "program_mode", return_value="installed"):
            self.assertIsNone(startup_background._hand_over_target(ns),
                              "正常启动（不隐藏）不做版本转交")


class DiagnosticServiceTests(unittest.TestCase):
    def test_sanitizer_masks_host_secrets_and_user_paths(self):
        raw = ("host=campus.example.edu url=https://open.feishu.cn/open-apis/bot/v2/hook/sec-123 "
               "Bearer abc.def token=tok999 C:\\Users\\Alice\\AppData\\Local\\Admit xh=20260001")
        cleaned = diagnostic_sanitizer.sanitize_text(raw, school_host="campus.example.edu")
        for secret in ("campus.example.edu", "sec-123", "abc.def", "tok999", "Alice", "20260001"):
            self.assertNotIn(secret, cleaned)
        self.assertIn("<SCHOOL_HOST>", cleaned)
        self.assertIn("<USER>", cleaned)

    def test_export_writes_sanitized_zip_and_skips_credential_contents(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            ui_file = data_dir / "ui.json"
            ui_file.write_text(json.dumps({
                "feishu_webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/hook-xyz",
                "student_no": "2026999999", "theme": "hall",
            }), encoding="utf-8")
            log_file = data_dir / "grab.log"
            log_file.write_text("2026-12-03 GET https://school.test.edu/api?token=secret77\n",
                                encoding="utf-8")
            cred_file = data_dir / "session.json"
            cred_file.write_text('{"token":"NEVER_EXPORT_SESSION_TOKEN"}', encoding="utf-8")
            opened = []
            svc = diagnostic_service.DiagnosticService(ports={
                "data_dir": lambda: data_dir, "log_file": lambda: log_file,
                "ui_state_file": lambda: ui_file,
                "login_files": lambda: (("session.json", cred_file),),
                "app_version": lambda: "1.4.1", "mode": lambda: "installed",
                "site_configured": lambda: True, "school_host": lambda: "school.test.edu",
                "clock_payload": lambda: {"state": "ready", "offset_ms": 12},
                "contract_warnings": lambda: ["listActivity.bmzt 类型异常"],
                "now_stamp": lambda: "20261203-165000", "open_dir": opened.append,
            })
            res = svc.export()
            self.assertTrue(res["ok"], res)
            self.assertTrue(opened)
            with zipfile.ZipFile(res["path"], "r") as zf:
                names = set(zf.namelist())
                self.assertEqual(names, {"summary.json", "ui-sanitized.json", "grab-sanitized.log"})
                blob = "".join(zf.read(n).decode("utf-8") for n in names)
                for secret in ("NEVER_EXPORT_SESSION_TOKEN", "hook-xyz", "2026999999",
                               "secret77", "school.test.edu"):
                    self.assertNotIn(secret, blob)
                summary = json.loads(zf.read("summary.json").decode("utf-8"))
                self.assertTrue(summary["login_files"]["session.json"]["exists"])
                self.assertEqual(summary["contract_warnings"], ["listActivity.bmzt 类型异常"])

    def test_wiring_desktop_school_host_reads_site_target_base_url(self):
        from composition import wiring_desktop

        with mock.patch.object(wiring_desktop.site_target, "CONFIGURED", True), \
                mock.patch.object(wiring_desktop.site_target, "BASE_URL", "https://portal.demo.edu:8443/app"):
            self.assertEqual(wiring_desktop._school_host(), "portal.demo.edu")
        with mock.patch.object(wiring_desktop.site_target, "CONFIGURED", False):
            self.assertEqual(wiring_desktop._school_host(), "")


def _schedule_worker_stdout(owner="o1", failed=(), weeks=(15,)):
    body = {"ok": True, "owner": owner, "current_week": 15, "failed": list(failed), "weeks": {
        str(w): {"term": "2026-2027-1", "week": w, "classes": [
            {"name": "数据库实验", "day": 4, "first": 7, "last": 10, "room": "实训B204", "teacher": "赵老师"}]}
        for w in weeks}}
    return {"stdout": json.dumps(body, ensure_ascii=False) + "\n"}


def _schedule_ports(**overrides):
    """课表服务的端口替身：本机记录放在字典里，今天是第 15 周的周三。"""
    box = {"record": {}, "saved": []}
    ports = {
        "terms_gate": lambda: None, "configured": lambda: True, "demo": lambda: False,
        "closing": lambda: False, "cancelling": lambda: False, "plan_soon": lambda: False,
        "worker_problem": lambda: "", "problem_text": lambda code: "人话：" + code,
        "component_error": lambda exc: "component_x", "emit": lambda kind, payload: None,
        "run_worker": lambda args: _schedule_worker_stdout(),
        "school_now": lambda: (datetime(2026, 12, 16).date(), "18:05"),
        "load_record": lambda: box["record"],
        "save_record": lambda record: (box["saved"].append(record), box.update(record=record)),
    }
    ports.update(overrides)
    return ports, box


class ScheduleServiceContractTests(unittest.TestCase):
    """课表用例（决策 023）：查到就并进本机记录；查不到、被拒时照样把本机记录给界面。"""

    def test_success_saves_record_and_returns_dated_view(self):
        seen = []
        ports, box = _schedule_ports(run_worker=lambda args: (seen.append(args), _schedule_worker_stdout())[1])
        got = schedule_service.ScheduleService(ports).query([16, True, 99, 17])
        self.assertEqual(seen, [["schedule", "--json", "--week", "16", "--week", "17"]])
        self.assertEqual((got["ok"], got["error"], got["current_week"]), (True, "", 15))
        thursday = got["weeks"]["15"]["days"]["2026-12-17"][0]
        self.assertEqual((thursday["start"], thursday["end"], thursday["teacher"]), ("16:00", "20:10", "赵老师"))
        self.assertEqual(box["saved"][0]["anchor"], {"week": 15, "monday": "2026-12-14"})
        self.assertEqual(got["weeks"]["15"]["fetched_at"], "12-16 18:05")

    def test_failures_keep_showing_the_stored_record(self):
        ports, box = _schedule_ports()
        service = schedule_service.ScheduleService(ports)
        service.query()
        cases = [
            ({"run_worker": lambda args: {"stdout": '{"ok": false, "error": "network", "text": "连不上"}'}},
             "network"),
            ({"run_worker": lambda args: {"stdout": "garbage"}}, "worker"),
            ({"run_worker": lambda args: _schedule_worker_stdout(failed=[16])}, "partial"),
            ({"plan_soon": lambda: True}, "plan_soon"),
            ({"closing": lambda: True}, "closing"),
            ({"school_now": lambda: None}, "clock"),
        ]
        for overrides, error in cases:
            with self.subTest(error=error):
                again, _box = _schedule_ports(**overrides)
                again["load_record"] = lambda: box["record"]
                got = schedule_service.ScheduleService(again).query()
                self.assertEqual(got["error"], error)
                self.assertFalse(got["ok"], "出错或被拒时 ok 必须为 False")
                self.assertTrue(got["has_record"], "查不到也给上次存的")

    def test_refusals_without_record_or_address_never_run_worker(self):
        no_run = {"run_worker": lambda args: self.fail("不该起 worker")}
        gate = {"ok": False, "error": "terms_required", "text": "先同意条款"}
        ports, _box = _schedule_ports(terms_gate=lambda: dict(gate), **no_run)
        self.assertEqual(schedule_service.ScheduleService(ports).query(), gate)
        ports, _box = _schedule_ports(configured=lambda: False, **no_run)
        got = schedule_service.ScheduleService(ports).cached()
        self.assertEqual((got["ok"], got["error"], got["configured"]), (False, "unconfigured", False))
        ports, _box = _schedule_ports(plan_soon=lambda: True, **no_run)
        got = schedule_service.ScheduleService(ports).query()
        self.assertEqual((got["ok"], got["has_record"]), (False, False))

    def test_cached_reads_record_without_worker(self):
        ports, box = _schedule_ports()
        schedule_service.ScheduleService(ports).query()
        ports2, _box = _schedule_ports(run_worker=lambda args: self.fail("cached 不联网"))
        ports2["load_record"] = lambda: box["record"]
        got = schedule_service.ScheduleService(ports2).cached()
        self.assertEqual((got["ok"], sorted(got["weeks"])), (True, ["15"]))

    def test_store_round_trip_ignores_broken_files(self):
        from infrastructure.stores import schedule_store
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schedule.json"
            self.assertEqual(schedule_store.load(path), {})
            path.write_text("{bad", encoding="utf-8")
            self.assertEqual(schedule_store.load(path), {})
            weeks = {str(w): {"classes": []} for w in range(1, 23)}
            weeks["١"] = {"classes": []}
            schedule_store.save(path, {"owner": "o", "term": "t", "anchor": {"week": 1, "monday": "m"},
                                       "weeks": weeks})
            got = schedule_store.load(path)
            self.assertEqual(sorted(got["weeks"], key=int), [str(w) for w in range(1, 23)])
            self.assertNotIn("١", got["weeks"], "非 ASCII 数字周次键必须丢掉")

    def test_week_args_dedup_and_merge_rejects_bad_worker_payload(self):
        seen = []
        ports, box = _schedule_ports(run_worker=lambda args: (seen.append(args), _schedule_worker_stdout())[1])
        svc = schedule_service.ScheduleService(ports)
        svc.query([16, 16, 17, 18])
        self.assertEqual(seen, [["schedule", "--json", "--week", "16", "--week", "17"]])
        saved_before = len(box["saved"])
        for bad_week in (True, 0, 23, "15", None):
            with self.subTest(current_week=bad_week):
                bad_body = {"ok": True, "owner": "o1", "current_week": bad_week, "weeks": {}, "failed": []}
                bad_ports, _ = _schedule_ports(
                    run_worker=lambda _a, b=bad_body: {"stdout": json.dumps(b) + "\n"})
                bad_ports["load_record"] = lambda: box["record"]
                bad_ports["save_record"] = lambda _r: self.fail("非法 current_week 不得落盘")
                got = schedule_service.ScheduleService(bad_ports).query()
                self.assertEqual((got["ok"], got["error"], got["has_record"]), (False, "worker", True))
        self.assertEqual(len(box["saved"]), saved_before)
        mixed = {"ok": True, "owner": "o1", "current_week": 15, "weeks": "bad", "failed": [True, 16]}
        p_mixed, _ = _schedule_ports(run_worker=lambda _a: {"stdout": json.dumps(mixed) + "\n"})
        got_mixed = schedule_service.ScheduleService(p_mixed).query()
        self.assertEqual((got_mixed["ok"], got_mixed["error"]), (False, "partial"))
        self.assertIn("16", got_mixed["text"])
        self.assertNotIn("True", got_mixed["text"])

    def test_single_clock_read_per_query_and_demo_without_clock(self):
        calls = []

        def _now():
            calls.append(1)
            return datetime(2026, 12, 16).date(), "18:05"

        ports, _ = _schedule_ports(school_now=_now)
        got = schedule_service.ScheduleService(ports).query()
        self.assertEqual((got["ok"], len(calls)), (True, 1), "单次查询只读一次时钟")
        calls.clear()
        ports["school_now"] = lambda: (calls.append(1), None)[1]
        got_no_clock = schedule_service.ScheduleService(ports).query()
        self.assertEqual((got_no_clock["error"], len(calls)), ("clock", 1), "时钟不可用也不二次读时钟")
        ports["demo"] = lambda: True
        got_demo = schedule_service.ScheduleService(ports).cached()
        self.assertEqual((got_demo["ok"], got_demo["current_week"]), (True, 15))


class ScheduleBridgeContractTests(unittest.TestCase):
    """课表桥接薄转发：演示模式给演示课表；真实模式只换进程、时钟与记录文件三处边界。"""

    NOW = datetime(2026, 12, 16, 9, 5, tzinfo=time_contract.SCHOOL_TZ).timestamp()

    def _api(self, run_worker=None):
        import app as local_app
        from infrastructure.school import site_target
        clock = OverridableClock(local_app._UnavailableClock(), now=self.NOW)
        api = stop_auto_relogin_on_cleanup(self, local_app.Api(
            terms_gate=lambda *args, **kwargs: None, clock=clock, run_worker=run_worker))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.object(local_app, "SCHEDULE_FILE", Path(tmp.name) / "schedule.json"),
                      mock.patch.object(local_app, "worker_problem", lambda: ""),
                      mock.patch.object(local_app, "worker_command", lambda *args: ["fake-worker"] + list(args)),
                      mock.patch.object(site_target, "TIMETABLE_CONFIGURED", True)):
            patch.start()
            self.addCleanup(patch.stop)
        return local_app, api

    def test_demo_returns_demo_weeks_without_worker(self):
        local_app, api = self._api(lambda *args: self.fail("演示模式不起 worker"))
        with mock.patch.object(local_app, "DEMO", True):
            got = api.schedule_query([16])
        self.assertEqual((got["ok"], got["current_week"], sorted(got["weeks"])), (True, 15, ["15", "16"]))
        self.assertTrue(any(c["teacher"] == "欧阳老师" for day in got["weeks"]["15"]["days"].values()
                            for c in day))

    def test_real_mode_runs_worker_and_cached_reads_file(self):
        seen = []

        def run_worker(args, timeout):
            seen.append((args, timeout))
            return _schedule_worker_stdout()
        local_app, api = self._api(run_worker)
        with mock.patch.object(local_app, "DEMO", False):
            got = api.schedule_query([16])
            again = api.schedule_cached()
        self.assertEqual(seen, [(["fake-worker", "schedule", "--json", "--week", "16"], 60)])
        self.assertEqual((got["ok"], got["current_week"]), (True, 15))
        self.assertEqual(again["weeks"], got["weeks"], "存下来的就是界面拿到的")


if __name__ == "__main__":
    unittest.main()
