# -*- coding: utf-8 -*-
"""一键脱敏诊断包导出服务。

收集版本、环境、独立时钟状态、登录文件元信息（不读内容）、接口自检告警与
脱敏后的界面配置、运行日志，打成 ZIP 写入 `<DATA_DIR>/diagnostics/`。

@author Env0i
"""
from __future__ import annotations

import json
import os
import platform
import sys
import zipfile
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any, TypedDict

from domain.desktop import diagnostic_sanitizer as sanitizer


def _safe_file_meta(path: Path) -> dict:
    try:
        st = Path(path).stat()
        return {"exists": True, "bytes": int(st.st_size)}
    except OSError:
        return {"exists": False, "bytes": 0}


def _read_sanitized_ui(path: Path, *, school_host: str) -> tuple[str, str]:
    """返回 (归档文件名, 脱敏后的内容)；文件不存在返回 ("", "")。"""
    p = Path(path)
    if not p.is_file():
        return "", ""
    raw = p.read_text(encoding="utf-8", errors="replace")
    try:
        data = json.loads(raw)
        cleaned = sanitizer.sanitize_mapping(data, school_host=school_host)
        return "ui-sanitized.json", json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n"
    except Exception:
        return "ui-sanitized.txt", sanitizer.sanitize_text(raw, school_host=school_host)


def _read_sanitized_log(path: Path, *, school_host: str, max_lines: int = 1000) -> str:
    p = Path(path)
    if not p.is_file():
        return ""
    raw = p.read_text(encoding="utf-8", errors="replace")
    return sanitizer.redact_tail_lines(raw, school_host=school_host, max_lines=max_lines)


def _safe_stamp(now_stamp_fn) -> str:
    try:
        stamp = str(now_stamp_fn() or "").strip()
        if stamp:
            return stamp
    except Exception:
        pass
    return datetime.now().strftime("%Y%m%d-%H%M%S")


class _DiagnosticPortsBase(TypedDict):
    data_dir: Callable[[], Any]
    log_file: Callable[[], Path]
    ui_state_file: Callable[[], Path]
    login_files: Callable[[], Iterable[tuple[str, Path]]]
    app_version: Callable[[], str]
    mode: Callable[[], str]
    site_configured: Callable[[], bool]
    school_host: Callable[[], str]
    clock_payload: Callable[[], Any]
    contract_warnings: Callable[[], list[Any]]


class DiagnosticPorts(_DiagnosticPortsBase, total=False):
    """诊断包端口表（wiring_desktop.build_diagnostic_service 提供）；now_stamp、open_dir 可缺省，服务按 get 取。"""

    now_stamp: Callable[[], str]
    open_dir: Callable[[Path], object]


class DiagnosticService:
    """生成并导出脱敏诊断压缩包；所有数据路径与状态经 ports 注入。"""

    def __init__(self, ports: DiagnosticPorts) -> None:
        self._ports = ports

    def _build_summary(self, *, school_host: str, stamp: str) -> dict:
        clock = {}
        try:
            clock = dict(self._ports["clock_payload"]() or {})
        except Exception as exc:  # noqa: BLE001 - 诊断收集本身不能因状态读取失败而中止
            clock = {"state": "unknown", "error": type(exc).__name__}
        safe_clock = sanitizer.sanitize_mapping(clock, school_host=school_host)
        files = {}
        for label, fpath in self._ports["login_files"]():
            files[label] = _safe_file_meta(fpath)
        warns = [sanitizer.sanitize_text(w, school_host=school_host)
                 for w in (self._ports["contract_warnings"]() or [])]
        return {
            "generated_at": stamp,
            "app_version": str(self._ports["app_version"]() or ""),
            "mode": str(self._ports["mode"]() or ""),
            "platform": platform.platform(),
            "python_version": sys.version.split()[0],
            "site_configured": bool(self._ports["site_configured"]()),
            "clock": safe_clock,
            "login_files": files,
            "contract_warnings": warns,
        }

    def export(self) -> dict:
        try:
            data_dir = Path(self._ports["data_dir"]())
            diag_dir = data_dir / "diagnostics"
            diag_dir.mkdir(parents=True, exist_ok=True)
            stamp = _safe_stamp(self._ports.get("now_stamp"))
            school_host = str(self._ports["school_host"]() or "")
            zip_path = diag_dir / ("admit-diag-%s.zip" % stamp)
            tmp_path = diag_dir / (".%s.tmp" % zip_path.name)

            summary = self._build_summary(school_host=school_host, stamp=stamp)
            ui_name, ui_body = _read_sanitized_ui(self._ports["ui_state_file"](), school_host=school_host)
            log_body = _read_sanitized_log(self._ports["log_file"](), school_host=school_host)

            with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("summary.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
                if ui_name and ui_body:
                    zf.writestr(ui_name, ui_body)
                if log_body:
                    zf.writestr("grab-sanitized.log", log_body)
            os.replace(tmp_path, zip_path)
            opener = self._ports.get("open_dir")
            if opener is not None:
                try:
                    opener(diag_dir)
                except Exception:
                    pass
            return {"ok": True, "path": str(zip_path), "filename": zip_path.name,
                    "dir": str(diag_dir)}
        except Exception as exc:  # noqa: BLE001 - 导出失败返回可读错误
            return {"ok": False, "error": type(exc).__name__,
                    "text": "诊断包导出失败：%s" % type(exc).__name__}
