"""Api 的桥接门面：pywebview 暴露给界面的方法与组合根用到的少数私有转发。

Api 本体（构造、被发版与界面测试按源码钉住的几个方法）在 local/app.py；其余桥接
方法都在本类，按计划、登录、手机、组件、桌面分段。每个方法只转发到 Api.__init__
装好的服务（self._服务.方法），业务逻辑一律在 application 层；新增桥接方法放进
对应的段，新服务的接线写进 composition/wiring_*.py。

pywebview 按 dir(obj) 收集公开方法，基类的普通实例方法与 Api 自有方法等价暴露；
因此这里只许普通实例方法，不许公开 @staticmethod、公开内部类或带 __module__ 的
公开类属性，新 property 与内部辅助一律下划线开头。

锁图守卫把本类方法并入 Api 统计，锁等级与冻结表都按 Api 归属比较。

@author Env0i
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from composition.deps import ApiServices

if TYPE_CHECKING:
    from domain.common.contracts import EnableResult, ReloginResult


class ApiFacade(ApiServices):
    # ========== 计划、报名、取消、活动列表与二课查询；忙碌判定 ==========
    def _published_plan_state(self):
        return self._plan_manager.plan.published_status() if self._plan_manager.plan else ""

    def list_activities(self, request_id: str='') -> dict:
        return self._activity_list.list_activities(request_id)

    def _note_pc_list_error(self, reason: str) -> None:
        return self._activity_list.note_error(reason)

    def _do_list(self) -> None:
        return self._activity_list.do_list()

    # ---------- 取消报名（计划 20261107-conflict-cancel，X1–X4） ----------
    # 取消不可撤回：只收当前列表缓存里 signed 为真的单个 id；联网动作在一次性 worker 里做
    # （grab.py cancel），前置条件由 worker 重核；成败只信 worker 的复查结论。
    # 只在电脑端提供：phone_rules.ACTION_PARAMS 不含 cancel_signup（X1）。
    CANCEL_WORKER_TIMEOUT_S = 90

    # 忙碌原因 → 界面可直接显示的一句话（原型 PhStopAsk 同口径的初稿）
    CANCEL_BUSY_TEXT = {
        "plan_running": "计划在运行，先停下来再取消",
        "refreshing": "正在刷新，等它结束再取消",
        "task_running": "有任务在运行（登录或报名），等它结束再取消",
        "cancelling": "正在取消另一场",
        "closing": "程序正在关闭，已取消本次操作",
    }

    def _cancel_busy_reason_locked(self) -> str:
        """取消能不能开始：返回占用原因，空串表示空闲。调用方持 self._lock。

        判定已归 application.coordination.Coordinator（G2），这里只作旧名转发。
        """
        return self._coord.cancel_busy_reason_locked()

    def cancel_signup(self, activity_id: str = "") -> dict:
        return self._signup_cancellation.cancel(activity_id)

    def _cancel_signup_run(self, aid: str) -> dict:
        return self._signup_cancellation.run(aid)

    # ---------- 我的二课 ----------
    def second_classroom(self, term: str = "") -> dict:
        """我的二课：只读查询本人成绩与活动得分，结果只在本次运行里显示。"""
        return self._score.query(term)

    # ---------- 课表 ----------
    def schedule_cached(self) -> dict:
        return self._schedule.cached()

    def schedule_query(self, weeks: list | None = None) -> dict:
        return self._schedule.query(weeks)

    # ---------- 报名结果回写 ----------
    # 学校列表短暂滞后是常态：报名成功后立即刷新仍可能拿到 signed=false。
    # 已确认成功在这段窗口内不被撤销；超过窗口仍为 false 时以学校列表为最终权威
    # （本地不能长期伪造已报名，否则会挡住用户真正需要重报的场次）。
    SIGNED_SYNC_WINDOW_S = 120.0

    def _confirm_signed(self, activity_id: str, status: str) -> bool:
        """worker 终态回写活动缓存；判定与写入都在活动列表服务的 confirm_signed。"""
        return self._activity_list.confirm_signed(activity_id, status, now=self._clock_now)

    def _merge_list_activities(self, items: list[dict]) -> list[dict]:
        return self._activity_list.merge(items)

    def _do_list_inner(self) -> None:
        return self._activity_list.do_list_inner()

    def grab(self, activity_id: str, name: str, at: str = "",
             headed: bool = False) -> dict:
        return self._school_actions.grab(activity_id, name, at, headed)

    START_KEEP = 32

    # 已完成计划的留档上限：重复终态幂等只看这段窗口，足够覆盖迟到回调
    FINISHED_PLAN_KEEP = 32

    def _remember_start(self, request_id: str, state: str, **extra) -> None:
        return self._plan_manager.remember_start(request_id, state, **extra)

    def _start_replay(self, record: dict, request_id: str) -> dict:
        return self._plan_manager.start_replay(record, request_id)

    def start_request_state(self, request_id: str) -> dict:
        return self._plan_manager.start_request_state(request_id)

    def cancel_start_request(self, request_id: str) -> dict:
        return self._plan_manager.cancel_start_request(request_id)

    def start_plan(self, items: list[dict], headed: bool = False,
                   retry_policy: dict | None = None, request_id: str = "",
                   source: str = "desktop") -> dict:
        return self._plan_manager.start_plan(items, headed, retry_policy, request_id, source)

    def _start_plan_inner(self, items: list[dict], headed: bool,
                          retry_policy: dict | None, request_id: str = "") -> dict:
        return self._plan_control.start_inner(items, headed, retry_policy, request_id)

    def cancel_task(self, plan_id: str, task_id: str) -> dict:
        return self._plan_control.cancel_task(plan_id, task_id)

    def auto_join_state(self) -> dict: return self._auto_join.state()

    def set_auto_join(self, settings: dict | None = None) -> dict: return self._auto_join.set_settings(settings)

    def auto_join_editing(self, on: bool = False) -> dict: return self._auto_join.editing(bool(on))

    def auto_join_unpick(self, activity_id: str = "") -> dict: return self._auto_join.unpick(activity_id)

    def append_to_plan(self, activity_id: str = "") -> dict:
        return self._plan_control.append(activity_id)

    def append_many_to_plan(self, activity_ids: list[str] | None = None) -> dict:
        return self._plan_control.append_many(activity_ids)

    def stop_plan(self, plan_id: str) -> dict:
        return self._plan_control.stop_plan(plan_id)

    def _terminate_plan_procs(self) -> None:
        return self._worker_service.terminate_plan_procs()

    # ---------- 窗口外壳（实现在 application.desktop_window） ----------
    # 签名与方法名是界面契约与 main() 的接线点，这里只保留转发；
    # 窗口、托盘与三个标志只在该服务上（api._desktop_window），Api 不再代理旧字段名。
    def plan_active_for_close(self) -> bool:
        return self._desktop_window.plan_active_for_close()

    def _close_plan_burden(self) -> dict:
        return self._desktop_window._close_plan_burden()

    # ---------- 内部 ----------
    def _is_busy_locked(self) -> bool:
        """G1 忙碌判定；调用方持 self._lock。判定已归 Coordinator，这里只转发。

        只读协调器已发布的不可变状态：持 Api 锁时绝不取协调器锁（P2-1）。
        反向路径（协调器 → Api）同样已改为锁外发布，两条边不再成环。
        """
        return self._coord.is_busy_locked()

    def _is_busy(self) -> bool:
        with self._lock:
            return self._is_busy_locked()

    # ========== 条款、登录与检查、重登入口与自动重登门 ==========
    # ---------- 重登入口与自动重登门（实现在 application.login.relogin_entry） ----------
    # 这些名字是 AutoReloginMonitor、手机动作表与谁挡谁矩阵的接线点，这里只保留
    # 三行以内的转发；状态归属与逐条判断见该服务与 domain/login/login_rules 的纯函数。
    def save_relogin_credentials(self, username: str = "", password: str = "") -> ReloginResult:
        return self._relogin_entry.save_relogin_credentials(username, password)

    def clear_relogin_credentials(self) -> ReloginResult:
        return self._relogin_entry.clear_relogin_credentials()

    def _silent_relogin_state(self) -> tuple[bool, str]:
        return self._relogin_entry._silent_relogin_state()

    def _auto_relogin_eligible(self) -> bool:
        return self._relogin_entry._auto_relogin_eligible()

    def _auto_relogin_paused(self) -> bool:
        return self._relogin_entry._auto_relogin_paused()

    def _request_auto_relogin(self) -> None:
        return self._relogin_entry._request_auto_relogin()

    def _relogin_wait_s(self) -> float:
        return self._relogin_entry._relogin_wait_s()

    def _manual_relogin_wanted(self, relay=None) -> bool:
        return self._relogin_entry._manual_relogin_wanted(relay)

    def _begin_auto_relogin(self) -> dict:
        return self._relogin_entry._begin_auto_relogin()

    def _begin_auto_relogin_once(self) -> dict:
        return self._relogin_entry._begin_auto_relogin_once()

    def check(self, request_id: str='') -> dict:
        return self._login_recovery.check(request_id)

    def _do_check(self) -> None:
        return self._login_recovery.do_check()

    def _do_check_inner(self) -> None:
        return self._login_recovery.do_check_inner()

    # ---------- 动作 ----------
    def login(self) -> dict:
        return self._school_actions.login()

    def _commit_pending_save(self) -> None:
        return self._relogin_entry._commit_pending_save()

    def _relogin_late_answer(self) -> "dict | None":
        return self._relogin_entry._relogin_late_answer()

    def _relogin_entry_gate(self) -> "dict | None":
        return self._relogin_entry._relogin_entry_gate()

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

    # ========== 手机受限访问、Cloudflare 隧道与手机重登 ==========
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

    def _stop_phone_for_component_locked(self):
        result = self._stop_phone_access()
        self._phone_controller.exit_notice = None
        return result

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

    def phone_access_state(self) -> dict:
        return self._phone_controller.snapshot()

    def start_phone_access(self, channel: str='tailscale') -> dict:
        return self._phone_controller.start(channel)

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
                              save: bool = False) -> ReloginResult:
        return self._relogin_entry.prepare_phone_relogin(username, password, save)

    def phone_relogin_begin(self, username: str = "", password: str = "",
                            save: bool = False) -> dict:
        return self._relogin_entry.phone_relogin_begin(username, password, save)

    def phone_relogin_submit(self, flow_id: str = "", challenge_id: str = "",
                             code: str = "") -> dict:
        return self._relay.submit(flow_id, challenge_id, code)

    def phone_relogin_cancel(self, flow_id: str = "") -> dict:
        return self._relogin_entry.phone_relogin_cancel(flow_id)

    # ========== 高级功能组件与更新 ==========
    # ---------- 可选高级功能与本机凭据 ------------------------------------
    def _install_downloaded_component(self, archive, key, *, root=None):
        return self._component_actions.replace_downloaded(key, archive, root=root)

    def _commit_downloaded_component_group(self, feature, artifacts, *, root=None):
        return self._component_actions.replace_downloaded(feature, artifacts, root=root, group=True)

    def _component_finished(self, feature: str='') -> None:
        return self._component_actions.finished(feature)

    def _install_downloaded_ocr(self, archive, key, *, root=None):
        return self._component_actions.replace_downloaded_ocr(key, archive, root=root)

    def _commit_downloaded_ocr_group(self, feature, artifacts, *, root=None):
        return self._component_actions.replace_downloaded_ocr(feature, artifacts, root=root, group=True)

    def download_advanced_feature(self, key: str='') -> dict:
        return self._component_actions.download(key)

    def cancel_advanced_feature_download(self, key: str='') -> dict:
        return self._component_actions.cancel_download(key)

    def enable_advanced_feature(self, key: str='') -> EnableResult:
        return self._component_actions.enable(key)

    def advanced_component_location(self, key: str='') -> dict:
        return self._component_actions.location(key)

    def open_advanced_component_dir(self, key: str='') -> dict:
        return self._component_actions.open_location(key)

    def advanced_features_state(self) -> dict:
        return self._component_actions.snapshot()

    def inspect_advanced_component(self, key: str='', path: str='') -> dict:
        return self._component_actions.inspect(key, path)

    def pick_advanced_component(self, key: str='') -> dict:
        return self._component_actions.pick(key)

    def install_advanced_feature(self, key: str='', path: str='') -> dict:
        return self._component_actions.install(key, path)

    def _install_selected_feature(self, key: str, chosen: str='') -> dict:
        return self._component_actions.install_selected(key, chosen)

    def remove_advanced_feature(self, key: str='') -> dict:
        return self._component_actions.remove(key)

    # ---------- 更新（状态与用例在 application.desktop.update_service） ----------
    def _update_is_closing(self) -> bool:
        """读一个布尔值在 CPython 里是原子的；这里不拿 Api 锁，是为了不让「服务锁 → Api 锁」嵌套。"""
        return bool(self._coord.closing)

    def check_update(self, request_id: str) -> dict:
        return self._update_actions.check(request_id)

    def update_download(self, request_id: str) -> dict:
        return self._update_actions.download(request_id)

    def update_cancel(self) -> dict:
        """用户取消下载：只置取消标记，下载线程在下一块之间停下并清理半成品。"""
        return self._updates.cancel()

    def update_launch(self, request_id: str) -> dict:
        return self._update_actions.launch(request_id)

    def schedule_component_auto_update(self, window) -> None:
        return self._component_actions.schedule_auto_update(window)

    def _wait_component_settled(self, key: str, *, timeout: float=1800.0) -> str:
        return self._component_actions.wait_settled(key, timeout=timeout)

    # ========== 时钟、bootstrap、运行日志、窗口与托盘、数据目录与飞书 ==========
    # ---------- 独立北京时间 ----------
    def _clock_now(self) -> float:
        return self._clock_service.now()

    def _clock_ready(self) -> bool:
        return self._clock_service.ready()

    def clock_snapshot(self) -> dict:
        return self._clock_service.snapshot()

    def sync_clock(self) -> dict:
        return self._clock_service.sync()

    def _start_clock_monitor(self) -> None:
        return self._clock_service.start_monitor()

    # ---------- 读数据 ----------
    def bootstrap(self) -> dict:
        return self._desktop_bootstrap.snapshot()

    def front_ready(self) -> dict:
        return self._desktop_bootstrap.front_ready()

    def ask_window_close(self) -> dict:
        return self._desktop_window.ask_window_close()

    def request_window_close(self, action: str = "") -> dict:
        return self._desktop_window.request_window_close(action)

    def hide_window(self) -> dict:
        return self._desktop_window.hide_window()

    def show_window(self) -> dict:
        return self._desktop_window.show_window()

    def window_visibility(self) -> dict:
        return self._desktop_window.window_visibility()

    def _on_window_minimized(self) -> None:
        return self._desktop_window._on_window_minimized()

    def _on_window_restored(self) -> None:
        return self._desktop_window._on_window_restored()

    def _on_second_open(self) -> None:
        return self._desktop_window._on_second_open()

    def shutdown(self) -> None:
        return self._desktop_lifecycle.shutdown()

    def stop(self) -> dict:
        return self._worker_service.stop_current()

    def open_data(self) -> dict:
        return self._desktop_window.open_data()

    def save_feishu_webhook(self, url: str = "") -> dict:
        return self._desktop_window.save_feishu_webhook(url)

    def test_feishu_webhook(self, url: str = "") -> dict:
        return self._desktop_window.test_feishu_webhook(url)

    def _spawn(self, args: list[str], label: str, kind: str = "grab") -> dict:
        return self._worker_service.spawn(args, label, kind)

    def _pump(self, proc, label: str, kind: str = "grab") -> None:
        return self._worker_service.pump(proc, label, kind)

    # ========== 开机自启、没跑完的计划与诊断包 ==========
    def autostart_state(self) -> dict:
        return self._autostart.state()

    def set_autostart(self, on: bool = False, confirmed: bool = False) -> dict:
        return self._autostart.set_enabled(bool(on), bool(confirmed))

    def fix_autostart_entry(self) -> dict:
        return self._autostart.fix_entry()

    def unfinished_plan_notice(self) -> dict:
        return self._autostart.notice()

    def dismiss_unfinished_plan(self) -> dict:
        return self._autostart.dismiss()

    def export_diagnostics(self) -> dict:
        return self._diagnostics.export()
