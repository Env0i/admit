"""Api 的手机访问与手机重登桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiPhoneMixin：手机受限访问的开关、偏好、Cloudflare 隧道转发与手机
重登入口。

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

from composition import wiring_phone as _wiring_phone
from composition.app_helpers import _app_mod


class ApiPhoneMixin:
    def _phone_actions(self):
        return {
            "list_activities": lambda **kw: self.list_activities(**kw),
            "check": lambda **kw: self.check(**kw),
            "start_plan": lambda **kw: self.start_plan(**kw),
            "start_request_state": lambda **kw: self.start_request_state(**kw),
            "cancel_start_request": lambda **kw: self.cancel_start_request(**kw),
            "stop_plan": lambda **kw: self.stop_plan(**kw),
            "cancel_task": lambda **kw: self.cancel_task(**kw),
            "auto_join_unpick": lambda **kw: self.auto_join_unpick(**kw),
            "save_retry_policy": lambda retry_policy=None: self.save_prefs(prefs={"retry_policy": retry_policy or {}}),
            "show_window": lambda **kw: self.show_window(**kw),
            "phone_relogin_begin": lambda **kw: self.phone_relogin_begin(**kw),
            "phone_relogin_submit": lambda **kw: self.phone_relogin_submit(**kw),
            "phone_relogin_cancel": lambda **kw: self.phone_relogin_cancel(**kw),
        }

    def _make_phone_controller(self):
        return _wiring_phone.build_phone_controller(self, _app_mod())

    def _stop_phone_for_component_locked(self):
        result = self._stop_phone_access()
        self._phone_controller.exit_notice = None
        return result

    def _make_phone_service(self):
        return _wiring_phone.build_phone_service(self, _app_mod())

    def _make_cloudflare_tunnel(self):
        return _wiring_phone.build_cloudflare_tunnel(self, _app_mod())

    def _stop_cloudflare_checked(self) -> bool:
        """停 Cloudflare 隧道并看返回值：没停下写一条运行记录并返回 False（H1）。

        tunnel_manager.stop() 在进程没停下时返回 ok=False（tunnel_stop_failed）；此前四处调用
        都不看，界面照写「手机访问已关闭」，隧道其实还在。只有显式 ok=False 才算失败。
        """
        result = self._cloudflare.stop()
        if isinstance(result, dict) and result.get("ok") is False:
            self._emit("log", "Cloudflare 隧道没能关闭，请重试")
            return False
        return True

    def _phone_relay_view(self) -> dict:
        return self._relogin_entry._phone_relay_view()

    # ---------- 手机受限访问（默认关闭） ----------
    def _phone_raw_state(self) -> dict:
        return self._phone_controller.raw_state()

    def _phone_relogin_setup(self) -> dict:
        return self._phone_controller.relogin_setup()

    def _cloudflare_status_snapshot(self) -> tuple[dict, dict]:
        return self._phone_controller.status_snapshot()

    def _reconcile_cloudflare_lifecycle(self) -> dict:
        return self._phone_controller.reconcile()

    def phone_access_state(self) -> dict:
        return self._phone_controller.snapshot()

    def start_phone_access(self, channel: str='tailscale') -> dict:
        return self._phone_controller.start(channel)

    def _start_phone_access(self, channel: str) -> dict:
        return self._phone_controller.start_locked(channel)

    def _remember_phone_channel(self, channel: str) -> None:
        return self._phone_controller.remember(channel)

    def _forget_phone_autostart(self) -> None:
        return self._phone_controller.forget_autostart()

    def set_phone_access_preferences(self, preferred_channel: str='') -> dict:
        return self._phone_controller.set_preferences(preferred_channel)

    def restore_phone_access(self) -> dict:
        return self._phone_controller.restore()

    def schedule_phone_restore(self, window) -> None:
        return self._phone_controller.schedule_restore(window)

    def stop_phone_access(self) -> dict:
        return self._phone_controller.stop()

    def _stop_phone_access(self) -> dict:
        return self._phone_controller.stop_locked()

    # ---------- 手机重登中继（凭据只在进程内存；入口在 application.login.relogin_entry） ----------
    def prepare_phone_relogin(self, username: str = "", password: str = "",
                              save: bool = False) -> dict:
        return self._relogin_entry.prepare_phone_relogin(username, password, save)

    def phone_relogin_begin(self, username: str = "", password: str = "",
                            save: bool = False) -> dict:
        return self._relogin_entry.phone_relogin_begin(username, password, save)

    def phone_relogin_submit(self, flow_id: str = "", challenge_id: str = "",
                             code: str = "") -> dict:
        return self._relay.submit(flow_id, challenge_id, code)

    def phone_relogin_cancel(self, flow_id: str = "") -> dict:
        return self._relogin_entry.phone_relogin_cancel(flow_id)
