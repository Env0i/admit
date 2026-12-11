"""Api 的登录、条款与重登桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiLoginMixin：条款门禁与同意、登录/检查、自动重登门、重登入口转发。

pywebview 按 dir(obj) 收集公开方法，Mixin 继承的普通实例方法与 Api 自有方法
等价暴露；因此这里只许普通实例方法，不许公开 @staticmethod、公开内部类或带
__module__ 的公开类属性，新 property 与内部辅助一律下划线开头。

方法体读 app.py 模块级名字一律经 _app_mod() 在调用时取：写 ns.X，或函数开头
写同名局部。_make_* 保持「return _wiring_x.build_y(self, _app_mod())」的固定
写法，锁图守卫靠它穿透进 wiring 文件追踪端口锁。锁图守卫把本类方法并入 Api
统计，锁等级与冻结表都按 Api 归属比较。

@author Env0i
"""

from __future__ import annotations

from composition import wiring_login as _wiring_login
from composition.app_helpers import _app_mod


class ApiLoginMixin:
    def _make_login_recovery(self):
        return _wiring_login.build_login_recovery(self, _app_mod())

    def _make_relogin_entry(self):
        return _wiring_login.build_relogin_entry(self, _app_mod())

    def _make_relay_service(self):
        self._login_recovery.relay_proc_tree = None
        return _wiring_login.build_relay_service(self, _app_mod())

    def _make_auto_relogin(self):
        return _wiring_login.build_auto_relogin(self, _app_mod())

    def _make_terms_service(self):
        return _wiring_login.build_terms_service(self, _app_mod())

    # ---------- 重登入口与自动重登门（实现在 application.login.relogin_entry） ----------
    # 这些名字是 AutoReloginMonitor、手机动作表与谁挡谁矩阵的接线点，这里只保留
    # 三行以内的转发；状态归属与逐条判断见该服务与 domain/login/login_rules 的纯函数。
    def save_relogin_credentials(self, username: str = "", password: str = "") -> dict:
        return self._relogin_entry.save_relogin_credentials(username, password)

    def clear_relogin_credentials(self) -> dict:
        return self._relogin_entry.clear_relogin_credentials()

    def _silent_relogin_ready(self) -> tuple[bool, str]:
        return self._relogin_entry._silent_relogin_ready()

    def _silent_relogin_state(self) -> tuple[bool, str]:
        return self._relogin_entry._silent_relogin_state()

    def _auto_relogin_eligible(self) -> bool:
        return self._relogin_entry._auto_relogin_eligible()

    def _once_credentials_staged(self) -> bool:
        return self._relogin_entry._once_credentials_staged()

    def _auto_relogin_paused(self) -> bool:
        return self._relogin_entry._auto_relogin_paused()

    def _request_auto_relogin(self) -> None:
        return self._relogin_entry._request_auto_relogin()

    def _relogin_wait_s(self) -> float:
        return self._relogin_entry._relogin_wait_s()

    def _relogin_ocr_ready(self) -> bool:
        return self._relogin_entry._relogin_ocr_ready()

    def _manual_relogin_wanted(self, relay=None) -> bool:
        return self._relogin_entry._manual_relogin_wanted(relay)

    def _begin_auto_relogin(self) -> dict:
        return self._relogin_entry._begin_auto_relogin()

    def _begin_auto_relogin_once(self) -> dict:
        return self._relogin_entry._begin_auto_relogin_once()

    def _classify_captcha(self, image: str) -> str:
        ns = _app_mod()
        prefs = ns.load_prefs()
        if not ns._advanced_features.feature_ready(prefs, ns._advanced_features.RELOGIN_OCR, root=ns.DATA_DIR):
            return ""
        return ns._advanced_features.classify_captcha(image, root=ns.DATA_DIR)

    def check(self, request_id: str='') -> dict:
        return self._login_recovery.check(request_id)

    def _do_check(self) -> None:
        return self._login_recovery.do_check()

    def _note_login_conclusion(self, conclusion: str) -> None:
        return self._login_recovery.note_conclusion(conclusion)

    def _push_login_expired(self) -> None:
        """配了飞书机器人才推；推送体在 LoginRecovery——「推不推」的判定也在那里。"""
        ns = _app_mod()
        return self._login_recovery.push_expired(webhook=ns._feishu_webhook(),
                                                 emit=self._emit)

    def _do_check_inner(self) -> None:
        return self._login_recovery.do_check_inner()

    # ---------- 动作 ----------
    def login(self) -> dict:
        ns = _app_mod()
        if ns.DEMO:
            # 演示模式不打开学校登录页、不写 session（R20）
            return {"ok": False, "demo": True,
                    "text": "演示模式不联网：这里不会打开学校登录页。"
                            "要看真实登录，请不带 --demo 启动。"}
        with self._lock:
            if self._coord.closing:
                # 不带 error 码：前端不得把关闭取消当成组件问题挂横幅
                return {"ok": False, "text": "程序正在关闭，已取消本次登录"}
            if self._plan and self._plan.published_status() in {"running", "ready"}:
                return {"ok": False, "text": "报名计划正在运行，先停止计划再登录"}
        # 条款门禁：登录要打开学校登录页并写回会话，未获授权不起 worker
        gate = self._terms_gate()
        if gate is not None:
            return gate
        return self._spawn(ns.worker_command("login"), "登录", kind="login")

    def _commit_pending_save(self) -> None:
        return self._relogin_entry._commit_pending_save()

    def _relogin_late_answer(self) -> "dict | None":
        return self._relogin_entry._relogin_late_answer()

    def _relogin_entry_gate(self) -> "dict | None":
        return self._relogin_entry._relogin_entry_gate()

    def _relogin_manual_case(self) -> str:
        return self._relogin_entry._relogin_manual_case()

    def _begin_typed_relogin(self, username: str, password: str, save: bool,
                             origin: str) -> dict:
        return self._relogin_entry._begin_typed_relogin(username, password, save, origin)

    # ---------- 电脑上的重新登录（与手机共用一场登录流程） ----------
    def relogin_begin(self, username: str = "", password: str = "", save: bool = False) -> dict:
        return self._relogin_entry.relogin_begin(username, password, save)

    def relogin_submit(self, flow_id: str = "", challenge_id: str = "", code: str = "") -> dict:
        """电脑上输的验证码。"""
        return self._relay.submit(flow_id, challenge_id, code, origin="desktop")

    def relogin_cancel(self, flow_id: str = "") -> dict:
        return self._relogin_entry.relogin_cancel(flow_id)

    def relogin_auto_once(self) -> dict:
        return self._relogin_entry.relogin_auto_once()

    def _spawn_relay_worker(self, args: list[str]):
        return self._worker_service.spawn_relay(args)

    def _relay_finished(self) -> None:
        return self._login_recovery.relay_finished()

    def accept_terms(self, document_version: str = "") -> dict:
        return self._terms.accept(document_version)

    def withdraw_terms(self) -> dict:
        return self._terms.withdraw()

    def _anchor_login_success(self, origin: str = "") -> None:
        return self._relogin_entry._anchor_login_success(origin)
