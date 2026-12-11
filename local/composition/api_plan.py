"""Api 的计划、报名与取消桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiPlanMixin：计划构建、开始/停止/取消、活动列表转发、报名结果回写、
二课查询与忙碌判定。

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

from composition import wiring_activity as _wiring_activity
from composition import wiring_plan as _wiring_plan
from composition import wiring_score as _wiring_score
from composition.app_helpers import _app_mod


class ApiPlanMixin:
    def _published_plan_state(self):
        return self._plan.published_status() if self._plan else ""

    def _make_activity_list(self):
        return _wiring_activity.build_activity_list(self, _app_mod())

    def _make_signup_cancellation(self):
        return _wiring_plan.build_signup_cancellation(self, _app_mod())

    def _make_score_service(self):
        return _wiring_score.build_score_service(self, _app_mod())

    def _make_plan_manager(self):
        return _wiring_plan.build_plan_manager(self, _app_mod())

    def _make_auto_join(self):
        return _wiring_plan.build_auto_join(self, _app_mod())

    def _find_request_id(self, plan_id) -> str:
        """按 plan_id 反查开始请求 ID（只读，不加锁时调用者需保证一致性）。"""
        target = str(plan_id or "")
        if not target:
            return ""
        with self._lock:
            return next((key for key, value in self._start_requests.items()
                         if value.get("plan_id") == target), "")

    def _bootstrap_plan_snapshot(self) -> tuple["dict | None", bool]:
        """锁外取计划快照，再锁内确认归属；返回 (快照, busy)。

        取快照期间计划可能被替换或结束：重读最多三次，最终以 Api 锁内的
        当前计划/终态快照为准，不返回已过期计划。
        """
        for _ in range(3):
            with self._lock:
                plan = self._plan
            if plan is None:
                with self._lock:
                    return self._last_plan, self._is_busy_locked()
            try:
                snapshot = plan.snapshot()
            except Exception:
                snapshot = None
            with self._lock:
                # 只有「这份快照仍属于当前计划」时才连 busy 一起返回：
                # 否则重新读，避免把旧计划的运行态配上新计划的忙态
                if self._plan is plan:
                    return snapshot, self._is_busy_locked()
        with self._lock:
            return self._last_plan, self._is_busy_locked()

    def list_activities(self, request_id: str='') -> dict:
        return self._activity_list.list_activities(request_id)

    def _pc_clock_text(self) -> str:
        return self._activity_list.clock_text()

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

    def _cancel_refusal(self, kind: str, reason: str) -> dict:
        return self._signup_cancellation.refusal(kind, reason)

    def cancel_signup(self, activity_id: str = "") -> dict:
        return self._signup_cancellation.cancel(activity_id)

    def _cancel_signup_run(self, aid: str) -> dict:
        return self._signup_cancellation.run(aid)

    def _after_cancelled(self, aid: str) -> None:
        return self._signup_cancellation.after_cancelled(aid)

    # ---------- 我的二课 ----------
    def second_classroom(self, term: str = "") -> dict:
        """我的二课：只读查询本人成绩与活动得分，结果只在本次运行里显示。"""
        return self._score.query(term)

    # ---------- 报名结果回写 ----------
    # 学校列表短暂滞后是常态：报名成功后立即刷新仍可能拿到 signed=false。
    # 已确认成功在这段窗口内不被撤销；超过窗口仍为 false 时以学校列表为最终权威
    # （本地不能长期伪造已报名，否则会挡住用户真正需要重报的场次）。
    SIGNED_SYNC_WINDOW_S = 120.0

    def _confirm_signed(self, activity_id: str, status: str) -> bool:
        """worker 终态为 success/already_signed 时原子回写活动缓存。

        unconfirmed/failed/canceled/auth_unavailable 一律不写：未知结果不能被
        猜成成功，也不能因为本地停止就撤销学校已确认的事实。
        """
        aid = str(activity_id or "")
        if not aid or status not in {"success", "already_signed"}:
            return False
        try:
            confirmed_at = float(self._clock_now())
        except Exception:
            # 校时不可用时也保留事实，只是同步窗口改由「无截止」处理（见合并）
            confirmed_at = 0.0
        with self._lock:
            item = self._activities.get(aid)
            if not item:
                return False
            item = dict(item)
            item["signed"] = True
            item["signed_source"] = ("plan_success" if status == "success"
                                     else "plan_already_signed")
            item["signed_confirmed_at"] = confirmed_at
            item["sync_pending"] = False
            self._activities[aid] = item
            return True

    def _merge_list_activities(self, items: list[dict]) -> list[dict]:
        return self._activity_list.merge(items)

    def _do_list_inner(self) -> None:
        return self._activity_list.do_list_inner()

    def grab(self, activity_id: str, name: str, at: str = "",
             headed: bool = False) -> dict:
        ns = _app_mod()
        if ns.DEMO:
            # 演示模式绝不起真实 worker：grab 是学校动作，demo 只给离线结论
            # （与计划协调器里的 demo runner 同一口径，不绕过条款门禁）
            return {"ok": False, "demo": True,
                    "text": "演示模式不联网：这里不会真正提交报名。"}
        # 条款门禁：单场报名直接打学校接口，未获授权不起 worker
        gate = self._terms_gate()
        if gate is not None:
            return gate
        args = ns.worker_command("grab", "--activity-id", activity_id, "--name", name)
        if at:
            args += ["--at", at]
        if headed:
            args.append("--headed")
        return self._spawn(args, "等待并抢报名：%s" % name, kind="grab")

    START_KEEP = 32

    # 已完成计划的留档上限：重复终态幂等只看这段窗口，足够覆盖迟到回调
    FINISHED_PLAN_KEEP = 32

    def _prune_finished_plans_locked(self) -> None:
        return self._plan_manager.prune_finished_plans_locked()

    def _protect_start(self, request_id: str) -> bool:
        return self._plan_manager.protect_start(request_id)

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
        res = self._plan_manager.start_plan_inner(items, headed, retry_policy, request_id)
        if isinstance(res, dict) and res.get("ok") and hasattr(self, "_auto_join"):
            self._auto_join.editing(False)
        return res

    def cancel_task(self, plan_id: str, task_id: str) -> dict:
        with self._lock:
            plan = self._plan
        if not plan or plan.plan_id != str(plan_id):
            return {"ok": False, "text": "计划已经结束"}
        ok = plan.cancel_task(str(task_id))
        if ok:
            self._auto_join.note_cancel(str(plan_id), str(task_id))
        return {"ok": ok, "text": "已请求取消这一场" if ok else "这一场已经结束"}

    def auto_join_state(self) -> dict: return self._auto_join.state()

    def set_auto_join(self, settings: dict | None = None) -> dict: return self._auto_join.set_settings(settings)

    def auto_join_editing(self, on: bool = False) -> dict: return self._auto_join.editing(bool(on))

    def auto_join_unpick(self, activity_id: str = "") -> dict: return self._auto_join.unpick(activity_id)

    def append_to_plan(self, activity_id: str = "") -> dict:
        ns = _app_mod()
        return ns._plan_append.append_to_running_plan(self._plan_manager, [{"id": str(activity_id or "")}], source="user")

    def append_many_to_plan(self, activity_ids: list[str] | None = None) -> dict:
        ns = _app_mod()
        return ns._plan_append.append_each(self._plan_manager, list(activity_ids or []), source="user")

    def stop_plan(self, plan_id: str) -> dict:
        with self._lock:
            plan = self._plan
        if not plan or plan.plan_id != str(plan_id):
            return {"ok": False, "text": "当前没有这个计划"}
        # 幂等：重复停止同一个计划也返回 ok。顺序必须是「先置停协调器，
        # 再杀还活着的 worker」——反过来杀，等待中的批次可能在杀完之后
        # 又被拉起来。树终止不等 Playwright 自然超时，确认后立即生效。
        plan.stop()
        self._terminate_plan_procs()
        return {"ok": True, "text": "已停止计划"}

    def _terminate_plan_procs(self) -> None:
        return self._worker_service.terminate_plan_procs()

    # ---------- 窗口外壳（实现在 application.desktop_window） ----------
    # 签名与方法名是界面契约与 main() 的接线点，这里只保留转发；
    # 窗口、托盘与三个标志只在该服务上（api._desktop_window），Api 不再代理旧字段名。
    def plan_active_for_close(self) -> bool:
        return self._desktop_window.plan_active_for_close()

    def _close_plan_burden(self) -> dict:
        return self._desktop_window._close_plan_burden()

    def _plan_source_of(self, plan_id) -> str:
        with self._lock:
            return self._plan_sources.get(str(plan_id or ""), "desktop")

    def _notify_plan_done(self, snapshot) -> None:
        return self._desktop_window._notify_plan_done(snapshot)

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
