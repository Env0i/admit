"""Api 的桌面外壳、时钟与运行日志桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiDesktopMixin：运行态字段初始化、时钟快照、bootstrap、
运行日志、窗口/托盘/停止、数据目录与飞书 webhook、内部调试转发。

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

from composition import wiring_desktop as _wiring_desktop
from composition import wiring_plan as _wiring_plan
from composition.app_helpers import _app_mod


class ApiDesktopMixin:
    def _make_worker_service(self):
        return _wiring_plan.build_worker_service(self, _app_mod())

    def _make_desktop_lifecycle(self):
        return _wiring_desktop.build_desktop_lifecycle(self, _app_mod())

    def _make_clock_service(self, clock):
        return _wiring_desktop.build_clock_service(self, _app_mod(), clock)

    def _make_desktop_window(self):
        return _wiring_desktop.build_desktop_window(self, _app_mod())

    def _init_runtime_fields(self, group: str) -> None:
        """按装配阶段初始化一组纯运行态字段，不取锁、不碰 IO、不改服务。

        这些名字在 Api 上是转发 property，赋值实际写到对应服务的同名属性上，
        所以必须在该服务装配之后调用；拆分前它们散落在 __init__ 的各条服务
        赋值之间，这里按域收拢，调用点仍紧贴各自的服务装配。
        """
        if group == "login":
            # 去重期间又被要求刷新的标记：本轮收尾时补查一次，重登成功后的刷新
            # 不能被「已在检查」静默丢掉（只补一次，不排循环）
            self._check_again = False
            # 在途请求 ID：去重跳过时界面才能对上账（R11）
            self._check_request_id = ""
            self._check_last = {"request_id": "", "payload": None}
            # 最近一次 check 的四态结论：start_plan 的放行/拒绝只信它
            self._last_check: dict = {}
            # 最近一次自动登录发起时刻（单调钟）：成功/失败落盘日志时算整轮耗时
            self._auto_relogin_started_at = None
            # 上一次登录真实成功后由谁完成（auto_ocr / phone_manual）：只用于说明文案
            self._last_login_origin = ""
            # 登录失效推飞书：本次运行里校验过有效，之后变成失效才推；同一次失效只推一次
            self._login_seen_valid = False
            self._expiry_pushed = False
            # 同一段失效只落一次 login_expired_detected：检查每 60 秒一轮，不重复刷日志
            self._login_expired_logged = False
            return
        if group == "activity_list":
            self._activities: dict[str, dict] = {}
            # EX05/BE2：电脑侧最近一次拉活动列表失败（安全原因短语 + 北京 HH:MM）。
            # 只进手机快照（_phone_raw_state），不写日志；成功刷新即清空（None）。
            # R-P3-4：另记最后一次成功刷新的时刻——pc_list_error.at 优先用它，
            # 因为文案说的是「手机现在这份列表」的更新时刻，不是失败时刻
            self._pc_list_error: dict | None = None
            self._pc_list_ok_at: str = ""
            self._list_request_id = ""
            self._list_last = {"request_id": "", "payload": None}
            return
        self._phone_channel = ""
        # 隧道异常退出只报一次 exited，之后 status() 读到的就是 stopped：
        # 退出提示必须自己存住，否则同一次状态组装里的第二次读取会把它降级成「可用」。
        # None 表示「没有未收起的退出提示」，用户手动 stop 或成功 start 后清空。
        self._cloudflare_exit_notice: dict | None = None
        # Cloudflare 拉起隧道是一段有网络等待的同步过程：期间再点一次「开启」，
        # 必须明确回「正在启动」，而不是排队后又叠一条隧道。
        self._cloudflare_starting = False

    # ---------- 独立北京时间 ----------
    def _clock_now(self) -> float:
        return self._clock_service.now()

    def _clock_ready(self) -> bool:
        return self._clock_service.ready()

    def _wait_for_list_clock(self) -> float:
        return self._clock_service.wait_for_list()

    def _clock_payload(self) -> dict:
        return self._clock_service.payload()

    def clock_snapshot(self) -> dict:
        return self._clock_service.snapshot()

    def sync_clock(self) -> dict:
        return self._clock_service.sync()

    def _start_clock_monitor(self) -> None:
        return self._clock_service.start_monitor()

    # ---------- 读数据 ----------
    def bootstrap(self) -> dict:
        ns = _app_mod()
        terms_state = ns.terms_state
        prefs = ns.load_prefs()
        login_info, lifecycle_info = self._bootstrap_login_and_lifecycle()
        payload = {
            "version": ns.APP_VERSION,
            "prefs": prefs,
            # 条款同意快照：界面据此决定是否弹条款、是否放行学校网络动作；同意状态本身只存 ui.json（terms_version / terms_accepted_at）
            "terms": terms_state(prefs),
            "business_clock": self._clock_payload(),
            "help": self.help(),
            "advanced_features": self.advanced_features_state(),
            "login": login_info,
            # 生命周期元数据（上一周期关闭时长/质量 + 登录估算）：只作提示，
            # 不参与任何放行/拦截；F5 重载重复调用拿到的是同一份进程级快照
            "lifecycle": lifecycle_info,
            # MG01/MG02（BE3，原型 Main:2146/2147）：本次进程启动时旧数据迁移的
            # 结果，{moved, login_failed} 或 None（没发生迁移）。只给桌面横幅与
            # 运行记录，不进手机快照。
            "migration": ns.migration_record(),
            # demo 标记：界面据此放行演示计划（真实模式仍要求登录校验 valid）
            "demo": ns.DEMO,
            "feishu_webhook": ns._feishu_webhook(),   # 设置里回显；没配或不是 https 为空串
            # 三种重试模式的权威选项与默认值：桌面/手机共用这一份口径
            "retry_options": ns._retry_options_payload(),
        }
        # busy 与计划快照必须在同一「判定点」取：先取协调器快照（锁外），
        # 再回 Api 锁内确认这份快照仍属于当前计划并重新计算 busy。这样既不会
        # 出现「busy=true 但 plan 是上一份终态快照」，也不在持 Api 锁时取
        # 协调器锁（P2-1 锁序）。
        snapshot, busy = self._bootstrap_plan_snapshot()
        with self._lock:
            payload["busy"] = busy
            generation = self._plan_generation
        # 更新状态读服务自己那把锁：四个键与值不变，只是不再由 Api 的锁护着。
        # 它与 busy 本来就没有规则上的联动（busy 来自计划快照，update_check 来自更新链路），
        # 搬家前后都不存在「两个字段必须同一瞬间」的读法。
        payload["update_check"] = self._updates.snapshot()
        if snapshot is not None:
            # 页面重载会丢掉 plan/task 事件：把计划快照一并交给 bootstrap，界面
            # 才能恢复任务列表和「停止」按钮；复制一份再补归属，不改写共享快照。
            boot_plan = dict(snapshot)
            boot_plan["plan_generation"] = generation
            boot_plan.setdefault("source", self._plan_source_of(boot_plan.get("plan_id")))
            boot_plan.setdefault("request_id",
                                 self._find_request_id(boot_plan.get("plan_id")))
            payload["plan"] = boot_plan
        return payload

    def _bootstrap_login_and_lifecycle(self) -> "tuple[dict, dict]":
        """组装 bootstrap 的登录快照与生命周期元数据。

        演示模式完全离线（C07）；真实模式在锁内复制最近一次 check 结论后再补齐
        「上次校验」字段，锁序与拆分前一致：只取 Api 锁，不碰协调器锁。
        """
        ns = _app_mod()
        if ns.DEMO:
            # 演示模式不读 session/storage_state，也不碰真实生命周期文件（C07）
            login_info = {"hours_left": None, "session_present": None,
                          "estimated_expires_at": None, "saved_at": None,
                          "last_check_at": None, "last_check_state": "unknown",
                          "demo": True}
            lifecycle_info = {"close_quality": "unknown", "closed_for_s": None,
                              "last_heartbeat_at": None, "demo": True}
            return login_info, lifecycle_info
        login_info = ns.login_state(self._clock)
        # 上次校验时刻/结论：界面据此显示「上次校验」，不再倒推剩余时间（S3）
        with self._lock:
            last_check = dict(self._last_check)
        login_info.update(ns._last_check_fields(last_check))
        login_info.update(self._auto_relogin.view(expired=last_check.get("result") == "expired"))
        return login_info, ns.get_lifecycle().snapshot()

    def front_ready(self) -> dict:
        # 仅排障：前端 boot 完成时打一声招呼，确认桥接真的通了
        self._trace("front_ready")
        return {"ok": True}

    def ask_window_close(self) -> dict:
        return self._desktop_window.ask_window_close()

    def request_window_close(self, action: str = "") -> dict:
        return self._desktop_window.request_window_close(action)

    def _remember_close_action(self, action: str) -> bool:
        return self._desktop_window._remember_close_action(action)

    def hide_window(self) -> dict:
        return self._desktop_window.hide_window()

    def _notify_window_hidden(self) -> None:
        return self._desktop_window._notify_window_hidden()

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

    def _ensure_tray(self) -> bool:
        return self._desktop_window._ensure_tray()

    def _stop_tray(self) -> None:
        return self._desktop_window._stop_tray()

    def shutdown(self) -> None:
        # 正常收尾都清「没跑完」的记录，不论是不是后台启动；进程被杀或崩溃走不到这里
        ns = _app_mod()
        ns._startup_background.clear_unfinished(self._autostart)
        return self._desktop_lifecycle.shutdown()

    def stop(self) -> dict:
        ns = _app_mod()
        with self._lock:
            plan = self._plan
        if plan:
            return self.stop_plan(plan.plan_id)
        with self._lock:
            proc = self._coord.proc
            tree = self._coord.proc_tree
        if tree is not None and tree.proc.poll() is None:
            tree.terminate()
            self._emit("log", "已请求停止")
            return {"ok": True}
        if tree is not None:
            # 受管树对应的进程早已退出（例如中继刚收尾）：不再回「已请求停止」。
            # 清掉旧树引用，并顺手收走可能残留的后代（Job 句柄关闭即整树结束）。
            with self._lock:
                if self._coord.proc_tree is tree:
                    self._coord.proc_tree = None
                if self._coord.proc is tree.proc:
                    self._coord.proc = None
                if self._relay_proc_tree is tree:
                    self._relay_proc_tree = None
            tree.terminate()
            tree.close()
            return {"ok": False, "text": "当前没有在跑的任务"}
        if proc and proc.poll() is None:
            ns._kill_tree(proc)
            self._emit("log", "已请求停止")
            return {"ok": True}
        return {"ok": False, "text": "当前没有在跑的任务"}

    def open_data(self) -> dict:
        """打开数据目录，并把**真实路径**回给界面。

        只回 {"ok": true} 是不够的：用户最常问的就是「数据到底在哪」，
        窗口一关就又不知道了。路径必须能被看见、能被复制，所以原样回传
        实际解析出来的目录（CAMPUS_DATA_DIR 覆盖过的话也如实反映）。
        """
        ns = _app_mod()
        path = ns.ensure_data_dir()
        ns.os.startfile(str(path))            # noqa: S606 - Windows 桌面工具
        return {"ok": True, "path": str(path)}

    def save_feishu_webhook(self, url: str = "") -> dict:
        """飞书提醒地址：校验与合并写回在 application 层，这里只薄转发读写端口。"""
        ns = _app_mod()
        return ns._feishu_settings.save(ns.CONFIG_FILE, url, read=ns._read_config_text,
                                     write=ns._prefs_store.atomic_write)

    def test_feishu_webhook(self, url: str = "") -> dict:
        """发一条测试消息：走现有 webhook 适配器，结果交给设置里就地显示。"""
        ns = _app_mod()
        return ns._feishu_settings.test_message(url, post=ns._feishu_webhook_post.post_json)

    def _trace(self, msg: str) -> None:
        """调试用：只有设了 CAMPUS_TRACE 才落盘，平时零副作用。"""
        ns = _app_mod()
        path = ns.os.environ.get("CAMPUS_TRACE")
        if not path:
            return
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(str(msg) + "\n")
        except Exception:
            pass

    def _spawn(self, args: list[str], label: str, kind: str = "grab") -> dict:
        return self._worker_service.spawn(args, label, kind)

    def _pump(self, proc, label: str, kind: str = "grab") -> None:
        return self._worker_service.pump(proc, label, kind)
