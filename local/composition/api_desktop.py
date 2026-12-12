"""Api 的桌面外壳、时钟与运行日志桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiDesktopMixin：时钟快照、bootstrap、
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

    def _make_desktop_bootstrap(self):
        return _wiring_desktop.build_desktop_bootstrap(self, _app_mod())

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
        return self._desktop_bootstrap.snapshot()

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
        return self._worker_service.stop_current()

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
