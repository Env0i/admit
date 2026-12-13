"""更新的三个桌面动作：检查、下载、启动安装，以及两个后台线程任务。

状态与单飞槽位在 UpdateService；这里只把桥接请求接到它的用例上。各端口在调用时
现取 app 模块的名字，测试按 app.X 打的补丁照旧生效。

@author Env0i
"""
from __future__ import annotations

from typing import Any, Callable, TypedDict

from application.desktop import update_service


class UpdateActionPorts(TypedDict):
    thread_factory: Callable[..., Any]
    cleanup_staging: Callable[..., Any]
    update_version_paths: Callable[[], Any]
    current_version: Callable[[], str]
    latest_url: Callable[[], str]
    fetch: Callable[..., Any]
    switch_available: Callable[[], Any]
    stage_update: Callable[..., Any]
    download_payload: Callable[..., Any]
    download_installer: Callable[..., Any]
    cleanup_download: Callable[..., Any]
    # 启动安装要的一组端口：每次启动时现建，里面的值（进程号、工作目录）按当时取
    launch_ports: Callable[[], update_service.LaunchPorts]


class UpdateActions:
    def __init__(self, *, updates: Any, ports: UpdateActionPorts) -> None:
        self._updates = updates
        self._ports = ports

    def check(self, request_id: str) -> dict:
        """只登记轻量后台查询，不在桥接线程等待网络，也不改变报名门禁。"""
        return self._updates.start_check(
            request_id, thread_factory=self._ports["thread_factory"], job=self.run_check,
            cleanup_staging=self._ports["cleanup_staging"],
            update_version_paths=self._ports["update_version_paths"],
            current_version=self._ports["current_version"]())

    def run_check(self, request_id: str) -> None:
        """线程任务：fetch 在这里经端口取，测试按 app.check_latest_release 打的补丁才生效。"""
        update_service.run_check(self._updates, request_id, fetch=self._ports["fetch"],
                                 current_version=self._ports["current_version"](),
                                 latest_url=self._ports["latest_url"](),
                                 switch_available=self._ports["switch_available"])

    def download(self, request_id: str) -> dict:
        """用户确认后启动安装器下载：单飞后台流式下载并校验，事件回推进度与结论。"""
        return self._updates.start_download(request_id, thread_factory=self._ports["thread_factory"],
                                            job=self.run_download)

    def run_download(self, request_id: str, installer: dict) -> None:
        """线程任务：版本路径与下载、落盘端口都经端口取（updater 模块属性即替身缝）。"""
        self._updates.download_job(
            request_id, installer, version_switch_available=self._ports["switch_available"],
            update_version_paths=self._ports["update_version_paths"],
            stage_update=self._ports["stage_update"],
            download_payload=self._ports["download_payload"],
            download_installer=self._ports["download_installer"],
            cleanup_download=self._ports["cleanup_download"],
            current_version=self._ports["current_version"](),
            latest_url=self._ports["latest_url"]())

    def launch(self, request_id: str) -> dict:
        """用户确认后启动已校验的安装器；启动前先回推 launching 状态。

        安装器路径：关闭主程序由调用方控制，这里不退出、不自动重启。
        版本目录切换路径：启动器拉起后主程序约 1 秒自己走「退出」关窗，切换才能继续。
        两条路径失败都不改会话和偏好。
        """
        return self._updates.launch(request_id, self._ports["launch_ports"]())
