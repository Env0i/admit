"""Api 的组件与更新桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiComponentsMixin：高级功能组件的下载/安装/移除转发，以及更新检查、
下载、取消与启动。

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

from composition import wiring_components as _wiring_components
from composition import wiring_desktop as _wiring_desktop
from composition.app_helpers import _app_mod


class ApiComponentsMixin:
    def _make_component_actions(self):
        return _wiring_components.build_component_actions(self, _app_mod())

    # ---------- __init__ 里直接构造的服务：同样各留一行转发 ----------
    # 并发守卫只认「self._x = self._make_x()」这种写法，所以每个服务都补一个工厂。

    def _make_update_service(self):
        return _wiring_desktop.build_update_service(self, _app_mod())

    def _make_update_actions(self):
        return _wiring_desktop.build_update_actions(self, _app_mod())

    def _make_phone_component_service(self):
        return _wiring_components.build_phone_component_service(self, _app_mod())

    def _make_ocr_component_service(self):
        return _wiring_components.build_ocr_component_service(self, _app_mod())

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

    def _component_service_for(self, key: str):
        return self._component_actions.service_for(key)

    def download_advanced_feature(self, key: str='') -> dict:
        return self._component_actions.download(key)

    def cancel_advanced_feature_download(self, key: str='') -> dict:
        return self._component_actions.cancel_download(key)

    def enable_advanced_feature(self, key: str='') -> dict:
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
