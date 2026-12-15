#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本单一来源与 Release 资产的契约测试（纯静态/临时目录，零外部副作用）。

覆盖：VERSION 格式、app/build_exe/release 三处版本读取、资产命名（正式产品名）、
完整 ZIP 白名单成员、publish 默认关闭与发布门禁、GitHub latest 固定外链、
绿色版清单包含 runtime_paths.py 与 VERSION。
不访问真实 GitHub、不创建 git tag、不上传 Release、不构建 EXE。

运行方式（需用户授权后）：PYTHONPATH=. python -m unittest local.tests.test_lifecycle_release

@author Env0i
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

LOCAL = (Path(__file__).resolve().parents[3] / "local")
ROOT = LOCAL.parent
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


def read(rel: str) -> str:
    path = ROOT / rel
    assert path.exists(), "契约文件缺失：%s" % path
    return path.read_text(encoding="utf-8")


def load_release():
    """把 tools/release/release.py 当模块导入（不执行 main）。"""
    spec = importlib.util.spec_from_file_location("campus_release_for_test",
                                                  ROOT / "tools" / "release" / "release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_component_zip(path: Path, feature: str = "phone_control") -> Path:
    """造一个能过装机校验的组件包（假二进制，清单真实）。

    `publish` 侧要求候选带手机控制和验证码识别两个组件包，装配与核验的测试都得先有合格样本。
    只有手机控制内置 cloudflared。
    """
    import hashlib
    import json as json_mod
    import zipfile as zf_mod
    packages = load_release().component_modules()["component_packages"]
    helper = b"MZfake-feature-helper"
    binary = b"MZfake-cloudflared"
    files = {"feature-helper.exe": hashlib.sha256(helper).hexdigest()}
    if feature == "phone_control":
        files[packages.CLOUDFLARED_NAME] = hashlib.sha256(binary).hexdigest()
    manifest = {
        "schema": 1,
        "feature": feature,
        "version": packages.version(),
        "app_version": packages.version(),
        "target": "win-x64",
        "platform": "windows-x64",
        "entry": "feature-helper.exe",
        "files": files,
    }
    if feature == "phone_control":
        manifest["cloudflared"] = {"version": packages.CLOUDFLARED_VERSION,
                                   "sha256": files[packages.CLOUDFLARED_NAME]}
    path.parent.mkdir(parents=True, exist_ok=True)
    with zf_mod.ZipFile(path, "w") as zf:
        zf.writestr("manifest.json", json_mod.dumps(manifest))
        zf.writestr("feature-helper.exe", helper)
        if feature == "phone_control":
            zf.writestr(packages.CLOUDFLARED_NAME, binary)
    return path


def make_ocr_component_zip(path: Path) -> Path:
    """造一个能过装机校验的验证码识别组件包。"""
    return make_component_zip(path, "relogin_ocr")


class VersionSourceTests(unittest.TestCase):
    """VERSION 文件格式与三处读取口径。"""

    def test_repo_version_file_format(self):
        """格式契约只认 major.minor.patch；当前候选号不硬编码进测试
        （是否为 1.1.0 由最终静态门禁单独核对，升版不再改一组测试镜像）。"""
        text = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(text, r"^\d+\.\d+\.\d+$",
                         "VERSION 只允许 major.minor.patch：%r" % text)

    def test_app_reads_version_from_repo_root(self):
        """源码形态：app.read_version 从仓库根读到同一版本，不写死。"""
        sys.path.insert(0, str(LOCAL))
        try:
            import app as local_app
        except Exception as exc:
            self.skipTest("无法导入 local/app.py：%s" % exc)
        finally:
            sys.path.pop(0)
        expected = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(local_app.APP_VERSION, expected,
                         "APP_VERSION 必须等于 VERSION 文件内容")
        src = read("local/app.py")
        self.assertIn("APP_VERSION = read_version()", src, "版本必须来自 read_version()")
        self.assertIn('"version": APP_VERSION', src, "bootstrap 必须用 APP_VERSION")
        self.assertNotIn('"version": "3.', src, "不得再写死版本字符串")

    def test_release_rejects_bad_version(self):
        """release.read_version：格式非法/缺失直接失败，不产出版本对不上号的资产名。"""
        import tempfile
        rel = load_release()
        with tempfile.TemporaryDirectory() as name:
            bad = Path(name) / "VERSION"
            for body in ("3.1", "v3.1.0", "3.1.0.1", "abc", ""):
                bad.write_text(body, encoding="utf-8")
                with mock.patch.object(rel, "VERSION_FILE", bad):
                    with self.assertRaises(SystemExit, msg="VERSION=%r 必须拒绝" % body):
                        rel.read_version()
            with mock.patch.object(rel, "VERSION_FILE", Path(name) / "nope"):
                with self.assertRaises(SystemExit):
                    rel.read_version()
            bad.write_text("1.2.3\n", encoding="utf-8")
            with mock.patch.object(rel, "VERSION_FILE", bad):
                self.assertEqual(rel.read_version(), "1.2.3")

    def test_build_exe_validates_version_before_build(self):
        """build_exe：构建前读 VERSION 并校验；同一份 VERSION 进冻结资源根。"""
        src = read("local/build/build_exe.py")
        self.assertIn("def read_version", src, "build_exe 必须读 VERSION")
        self.assertIn("--add-data", src, "必须把 VERSION 打进冻结资源")
        self.assertIn('extra_data=[(worker, "."), (VERSION_FILE, ".")]', src,
                      "worker 与根 VERSION 一同以 dest=\".\" 放到资源根（app 按 RESOURCE_ROOT 读）")
        self.assertIn("read_version()", src[src.index("def main("):],
                      "main 流程必须先过版本校验")


class AssetNamingTests(unittest.TestCase):
    """Release 资产命名：英文下载基名 + 版本 + win-x64（R16）。

    v1.1.0 的上传把中文前缀交给 GitHub 规范化过，只能发布后人工改名。
    所以下载名固定 ASCII；中文产品名只用于 Release 标题与说明。
    """

    def setUp(self):
        self.rel = load_release()

    def test_asset_names_are_stable_ascii(self):
        version = "1.2.3"   # 独立合法样本：命名函数契约与当前发行号解耦
        self.assertEqual(self.rel.exe_asset_name(version),
                         "campus-activity-watch-v1.2.3-win-x64.exe")
        self.assertEqual(self.rel.zip_asset_name(version),
                         "campus-activity-watch-v1.2.3-win-x64.zip")
        self.assertEqual(self.rel.installer_asset_name(version),
                         "campus-activity-watch-installer-v1.2.3-win-x64.exe")
        self.assertEqual(self.rel.payload_asset_name(version),
                         "campus-activity-watch-payload-v1.2.3-win-x64.zip")
        self.assertEqual(self.rel.delta_asset_name("1.2.1", version),
                         "campus-activity-watch-delta-v1.2.1-to-v1.2.3-win-x64.zip")
        self.assertEqual(self.rel.tag_of(version), "v1.2.3")
        for name in (self.rel.exe_asset_name(version), self.rel.zip_asset_name(version),
                     self.rel.installer_asset_name(version)):
            self.assertTrue(name.isascii(), "下载名必须是 ASCII：%r" % name)
            self.assertNotIn("校园", name, "中文名交给 Release 标题，不进文件名")

    def test_release_label_keeps_chinese_product_name(self):
        """中文产品名仍用于 Release 标题/说明，不能因为改文件名就丢掉品牌。"""
        self.assertEqual(self.rel.PRODUCT_NAME, "Admit 二课")
        notes = self.rel.release_notes("v1.2.3")
        self.assertIn("campus-activity-watch-installer-v1.2.3-win-x64.exe", notes,
                      "说明里的下载名必须与资产名同源（安装器是推荐形态）")
        self.assertIn("campus-activity-watch-v1.2.3-win-x64.exe", notes,
                      "说明里的下载名必须与资产名同源")
        self.assertIn("campus-activity-watch-v1.2.3-win-x64.zip", notes)

    def test_zip_whitelist_members(self):
        """完整 ZIP 白名单：主 EXE、README、启动说明、LICENSE——worker 已内置进 EXE，
        外置 grab-worker.exe 不再是成员；任何 data/config/log/缓存都不在清单里。"""
        members = set(self.rel.ZIP_MEMBERS)
        self.assertIn("EXE", members)
        for needed in ("README.md", "启动说明.txt", "LICENSE"):
            self.assertIn(needed, members, "ZIP 白名单缺 %s" % needed)
        self.assertNotIn("grab-worker.exe", members,
                         "worker 已内置进主 EXE，ZIP 不再携带外置 worker")
        joined = "、".join(members)
        for banned in ("data", "config", "log", "cache", "__pycache__", "storage_state"):
            self.assertNotIn(banned, joined, "白名单不得包含 %s" % banned)

    def test_launch_note_explains_standalone_exe(self):
        """启动说明必须写清：EXE 独立可用（内置组件）、ZIP 是含说明的分发形式；
        数据位置与系统要求口径不变，不再要求手动配 worker。"""
        note = self.rel.LAUNCH_NOTE
        self.assertIn("独立", note, "启动说明要写明 EXE 独立可用")
        self.assertIn("TianSoftActivityPreRegistration", note, "数据位置说明保留")
        self.assertIn("WebView2", note, "系统要求说明保留")
        self.assertNotIn("同目录", note, "不再要求 worker 与 EXE 同目录使用")


class PublishGateTests(unittest.TestCase):
    """publish 默认关闭；外部发布有 main+干净+人工确认三道门。"""

    def setUp(self):
        self.rel = load_release()

    def test_default_stage_is_read_only_check(self):
        """无参数默认走 check_only：不构建、不打 tag、不上传。"""
        src = read("tools/release/release.py")
        main_src = src[src.index("def main("):]
        self.assertIn("check_only(version)   # 默认与 --check：零副作用", src,
                      "默认阶段必须是只读 check")
        self.assertIn('"--prepare"', main_src, "prepare 必须显式选择")
        self.assertIn('"--publish"', main_src, "publish 必须显式选择")

    def test_publish_requires_clean_main(self):
        """外部发布门禁：分支不是 main / 工作区脏都直接退出。"""
        src = read("tools/release/release.py")
        gate = src[src.index("def source_commit"):src.index("def sha256_of")]
        self.assertIn('!= "main"', gate, "非 main 分支必须拒绝外部发布")
        self.assertIn("dirty", gate, "脏工作区必须拒绝外部发布")

    def test_publish_needs_human_confirmation(self):
        """user-gate：不 --yes 就必须人工输入 yes，其他输入中止且零副作用。"""
        src = read("tools/release/release.py")
        gate = src[src.index("def confirm_publish"):src.index("def do_publish")]
        self.assertIn("input(", gate, "publish 必须有人工确认输入")
        self.assertIn('!= "yes"', gate, "未确认必须中止")
        # 确认在 tag/上传之前
        do = src[src.index("def do_publish"):src.index("def main(")]
        self.assertLess(do.index("confirm_publish"), do.index("ensure_tag"),
                        "确认必须发生在打 tag 之前")

    def test_no_network_in_check_and_prepare(self):
        """check/prepare 阶段不得调用 gh、不得 push tag。"""
        src = read("tools/release/release.py")
        check = src[src.index("def check_only"):src.index("def build_portable")]
        self.assertNotIn("GH", check, "check 阶段不得触碰 gh")
        stage_src = src[src.index("def stage_local_assets"):src.index("def check_only")]
        self.assertNotIn("ensure_tag", stage_src, "prepare 不得打 tag")
        self.assertNotIn('"release", "create"', stage_src, "prepare 不得上传")
        self.assertIn("write_manifest(", stage_src, "prepare 必须写 SHA-256 资产清单（manifest）")


class LatestLinkTests(unittest.TestCase):
    """GitHub latest 固定外链：用户点击触发，启动不自动联网。"""

    def test_constant_url_consistent_everywhere(self):
        url = "https://github.com/Env0i/admit/releases/latest"
        app_src = read("local/app.py")
        self.assertIn('RELEASES_LATEST_URL = "%s"' % url, app_src,
                      "app.py 的外链必须是固定常量")
        self.assertIn("releases/latest", read("README.md"), "根 README 要有 latest 入口")

    def test_open_latest_release_opens_system_browser_only(self):
        """open_latest_release：只打开常量地址；不收任意 URL、不自动调用。"""
        src = read("local/app.py")
        block = src[src.index("def open_latest_release"):src.index("def save_prefs")]
        self.assertIn("os.startfile(RELEASES_LATEST_URL)", block,
                      "必须用系统默认浏览器打开常量地址")
        self.assertNotIn("urllib", block)
        self.assertNotIn("requests", block)


class PortableBundleTests(unittest.TestCase):
    """绿色版清单：runtime_paths.py 与 VERSION 必须带上（历史缺口修复）。"""

    def test_app_files_include_runtime_paths(self):
        src = read("local/build/make_portable.py")
        self.assertIn('"runtime_paths.py"', src,
                      "APP_FILES 必须包含 runtime_paths.py（缺了 app.py 直接 ImportError）")
        self.assertNotIn('"gui-preview.png"', src, "公开仓库已移除预览图，绿色版不应依赖它")
        self.assertIn('out / "VERSION"', src, "根 VERSION 必须复制到应用目录")


    def test_manifest_records_version_commit_and_sha256(self):
        """资产证据：manifest 记录版本、来源分支/commit 与每个文件的 SHA-256/大小。"""
        import hashlib
        import json
        import tempfile
        rel = load_release()
        with tempfile.TemporaryDirectory() as name:
            stage = Path(name)
            f1 = stage / "a.zip"
            f2 = stage / "a.exe"
            f1.write_bytes(b"zip-body")
            f2.write_bytes(b"exe-body")
            path = rel.write_manifest(stage, "1.2.3", "v1.2.3", [f1, f2])
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["version"], "1.2.3")
            self.assertEqual(data["tag"], "v1.2.3")
            self.assertIn("branch", data)
            self.assertIn("commit", data)
            self.assertEqual(data["files"]["a.zip"]["sha256"],
                             hashlib.sha256(b"zip-body").hexdigest())
            self.assertEqual(data["files"]["a.exe"]["bytes"], len(b"exe-body"))

    def test_manifest_records_full_head_and_dirty_flag(self):
        """R1：manifest 记完整 HEAD 与来源是否干净——脏构建只能预览，发布侧据此拒绝。"""
        import json
        import tempfile
        rel = load_release()
        full = "f" * 40
        state = {"branch": "codex/x", "dirty": " M local/app.py", "commit": full[:7], "full": full}
        with tempfile.TemporaryDirectory() as name:
            stage = Path(name)
            f1 = stage / "a.zip"
            f1.write_bytes(b"x")
            data = json.loads(rel.write_manifest(stage, "1.2.3", "v1.2.3", [f1],
                                                 build_state=state).read_text(encoding="utf-8"))
            self.assertEqual(data["commit"], full, "commit 必须是完整 HEAD")
            self.assertTrue(data["source_dirty"], "脏工作区构建必须如实标记")
            clean = dict(state, dirty="")
            data2 = json.loads(rel.write_manifest(stage, "1.2.3", "v1.2.3", [f1],
                                                  build_state=clean).read_text(encoding="utf-8"))
            self.assertFalse(data2["source_dirty"])

    def test_manifest_records_full_payload_and_delta_metadata(self):
        """版本目录完整包与 delta 资产沿用同一份哈希/大小证据。"""
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as name:
            rel = load_release()
            stage = Path(name)
            payload = stage / rel.payload_asset_name("1.2.3")
            payload.write_bytes(b"full-payload")
            delta = stage / rel.delta_asset_name("1.2.1", "1.2.3")
            delta.write_bytes(b"delta-payload")
            target_hash = hashlib.sha256(b"target-manifest").hexdigest()
            manifest = rel.write_manifest(
                stage, "1.2.3", "v1.2.3", [payload, delta],
                build_state={"branch": "main", "dirty": "", "commit": "f" * 7,
                             "full": "f" * 40},
                full_payload=payload,
                base_version="1.2.1",
                target_manifest_sha256=target_hash,
                deltas=[{"name": delta.name, "base_version": "1.2.1",
                          "target_version": "1.2.3", "bytes": delta.stat().st_size,
                          "sha256": rel.sha256_of(delta),
                          "target_manifest_sha256": target_hash}],
            )
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(data["base_version"], "1.2.1")
            self.assertEqual(data["target_manifest_sha256"], target_hash)
            self.assertEqual(data["full_payload"]["name"], payload.name)
            self.assertEqual(data["full_payload"]["sha256"], rel.sha256_of(payload))
            self.assertEqual(data["deltas"][0]["name"], delta.name)
            self.assertEqual(data["deltas"][0]["sha256"], rel.sha256_of(delta))


class ReleaseGuardTests(unittest.TestCase):
    """发版前门禁（2026-11-11 返修 E1/E2）：超限资产与错误基线必须在 prepare 阶段被拦。"""

    MIB = 1024 * 1024

    class _FakeAsset:
        """只带名字和大小的资产替身：不落盘 300 MiB，也不读内容。"""

        def __init__(self, name, size):
            self.name = name
            self._size = size

        def stat(self):
            import types
            return types.SimpleNamespace(st_size=self._size)

    def _state(self):
        return {"branch": "main", "full": "a" * 40, "commit": "a" * 7, "dirty": ""}

    def test_manifest_rejects_asset_over_old_client_limit(self):
        """已发布的 1.2.0/1.2.1 客户端遍历 files 每一项，任何一项超过 300 MiB 整份清单作废。"""
        rel = load_release()
        with tempfile.TemporaryDirectory() as name:
            big = self._FakeAsset("big-installer.exe", 300 * self.MIB + 1)
            with mock.patch.object(rel, "sha256_of", return_value="ab" * 32):
                with self.assertRaises(SystemExit) as refused:
                    rel.write_manifest(Path(name), "1.2.3", "v1.2.3", [big],
                                       build_state=self._state())
            self.assertIn("big-installer.exe", str(refused.exception))
            self.assertFalse((Path(name) / "manifest.json").exists())

    def test_manifest_accepts_asset_exactly_at_limit(self):
        rel = load_release()
        with tempfile.TemporaryDirectory() as name:
            edge = self._FakeAsset("edge.exe", 300 * self.MIB)
            with mock.patch.object(rel, "sha256_of", return_value="ab" * 32):
                path = rel.write_manifest(Path(name), "1.2.3", "v1.2.3", [edge],
                                          build_state=self._state())
            self.assertTrue(path.is_file())

    def _base_with_published_manifest(self, root, *, version="1.2.1", field="top"):
        """造一个历史基线目录和它已发布的 manifest.json 本地副本。"""
        import json
        rel = load_release()
        base = root / "base"
        base.mkdir()
        (base / "keep.txt").write_bytes(b"same")
        (base / "old.txt").write_bytes(b"old")
        digest = rel._target_manifest(base, version)["target_manifest_sha256"]
        published = {"version": version}
        if field == "top":
            published["target_manifest_sha256"] = digest
        else:
            published["full_payload"] = {"target_manifest_sha256": digest}
        manifest = root / "published-manifest.json"
        manifest.write_text(json.dumps(published), encoding="utf-8")
        return rel, base, manifest

    def test_delta_base_without_published_manifest_is_refused(self):
        with tempfile.TemporaryDirectory() as name:
            rel, base, _ = self._base_with_published_manifest(Path(name))
            with self.assertRaises(SystemExit) as refused:
                rel.verify_delta_base(base, "1.2.1", None)
            self.assertIn("--delta-base-manifest", str(refused.exception))

    def test_delta_base_matching_published_manifest_is_accepted(self):
        for field in ("top", "full_payload"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as name:
                rel, base, manifest = self._base_with_published_manifest(
                    Path(name), field=field)
                rel.verify_delta_base(base, "1.2.1", manifest)

    def test_rebuilt_base_with_different_hash_is_refused(self):
        with tempfile.TemporaryDirectory() as name:
            rel, base, manifest = self._base_with_published_manifest(Path(name))
            (base / "old.txt").write_bytes(b"rebuilt-differently")
            with self.assertRaises(SystemExit) as refused:
                rel.verify_delta_base(base, "1.2.1", manifest)
            self.assertIn("1.2.1", str(refused.exception))

    def test_manifest_of_another_version_is_refused(self):
        with tempfile.TemporaryDirectory() as name:
            rel, base, manifest = self._base_with_published_manifest(
                Path(name), version="1.2.0")
            with self.assertRaises(SystemExit):
                rel.verify_delta_base(base, "1.2.1", manifest)

    def test_prepare_refuses_delta_base_without_manifest_before_any_build(self):
        rel = load_release()
        with tempfile.TemporaryDirectory() as name:
            no_build = AssertionError("不应开始构建")
            with mock.patch.object(rel, "build_exe_onefile", side_effect=no_build):
                with mock.patch.object(rel, "build_exe_onedir", side_effect=no_build):
                    with self.assertRaises(SystemExit) as refused:
                        rel.stage_local_assets("1.2.2", with_component=False,
                                               delta_base=Path(name),
                                               delta_base_version="1.2.1")
            self.assertIn("--delta-base-manifest", str(refused.exception))

    def test_cli_passes_delta_base_manifest_to_prepare(self):
        rel = load_release()
        argv = ["release.py", "--prepare", "--delta-base", "base-dir",
                "--delta-base-version", "1.2.1", "--delta-base-manifest", "m.json"]
        with mock.patch.object(sys, "argv", argv):
            with mock.patch.object(rel, "stage_local_assets") as prepared:
                self.assertEqual(rel.main(), 0)
        self.assertEqual(prepared.call_args.kwargs["delta_base_manifest"], "m.json")


class InstallerSourceIntegrationTests(unittest.TestCase):
    """安装器纳入发布流水线：同一份冻结 EXE 派生三资产，manifest 全量记账。

    全程 mock 构建器（不装 Inno、不跑 PyInstaller），只验证 release.py 的
    装配契约：谁把哪个文件喂给安装器、产物落哪、manifest 记了什么。
    """

    VERSION = "1.2.3"

    def test_real_component_bridge_uses_builder_accepted_temporary_directory(self):
        sys.path.insert(0, str(LOCAL / "build"))   # 打包脚本在 local/build/
        try:
            import build_advanced
        finally:
            sys.path.pop(0)
        rel = load_release()
        seen = []
        def run_builder(args):
            directory = build_advanced.output_root(args[args.index("--output-dir") + 1])
            seen.append(directory)
            make_component_zip(directory / "phone_control-build-windows-x64.zip")
        with tempfile.TemporaryDirectory() as name:
            stage = Path(name) / "release"
            stage.mkdir()
            binary = Path(name) / "cloudflared.exe"
            binary.write_bytes(b"MZfixture")
            with mock.patch.object(rel, "run", side_effect=run_builder):
                asset = rel.stage_phone_component(self.VERSION, stage, binary)
            self.assertTrue(asset.is_file())
            self.assertFalse(seen[0].exists())
            self.assertFalse(seen[0].is_relative_to(stage))

    def test_stage_delta_payload_records_real_base_and_target_manifest(self):
        """显式历史 onedir 基线能生成可应用的 delta 资产条目。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            base = root / "base"
            target = root / "target"
            stage = root / "release"
            base.mkdir()
            target.mkdir()
            stage.mkdir()
            (base / "keep.txt").write_bytes(b"same")
            (base / "old.txt").write_bytes(b"old")
            (target / "keep.txt").write_bytes(b"same")
            (target / "new.txt").write_bytes(b"new")
            rel = load_release()
            archive, metadata = rel.stage_delta_payload(
                "1.2.1", "1.2.2", stage, base, target)
            self.assertEqual(archive.name,
                             rel.delta_asset_name("1.2.1", "1.2.2"))
            self.assertEqual(metadata["base_version"], "1.2.1")
            self.assertEqual(metadata["target_version"], "1.2.2")
            self.assertEqual(metadata["bytes"], archive.stat().st_size)
            self.assertEqual(metadata["target_manifest_sha256"],
                             metadata["target_manifest"]["target_manifest_sha256"])
            self.assertTrue(archive.is_file())

    class _FakeBuilder:
        """替身 build_installer：记录被喂的 EXE，吐出约定命名的假安装包。"""
        PRODUCT_NAME = "Admit 二课"

        def __init__(self):
            self.calls = []

        def build(self, exe, out_dir, version=None, iscc=None,
                  payload_dir=None, updater=None):
            from pathlib import Path as _P
            # 暂存目录在装配完成后会被整体删除，字节必须在被喂进来时就读下
            self.calls.append((_P(exe).name, _P(exe).read_bytes(), version,
                               _P(payload_dir) if payload_dir else None,
                               _P(updater) if updater else None))
            out = _P(out_dir)
            out.mkdir(parents=True, exist_ok=True)
            stub = out / ("%s-安装版-%s.exe" % (self.PRODUCT_NAME, version))
            stub.write_bytes(b"installer-stub")
            return stub

    class _FakeComponent:
        """替身 BUILD_COMPONENT：不跑 PyInstaller，只写一份合规组件包。"""

        def __init__(self):
            self.calls = []

        def __call__(self, version, work_dir, cloudflared=None):
            from pathlib import Path as _P
            self.calls.append((version, _P(work_dir).name, str(cloudflared or "")))
            return make_component_zip(_P(work_dir) / "phone_control-build.zip")

    class _FakeOcrComponent:
        """替身 BUILD_OCR_COMPONENT：不跑 PyInstaller，只写一份合规的验证码识别组件包。"""

        def __init__(self):
            self.calls = []

        def __call__(self, version, work_dir):
            from pathlib import Path as _P
            self.calls.append((version, _P(work_dir).name))
            return make_ocr_component_zip(_P(work_dir) / "relogin_ocr-build.zip")

    # 正式构建必须在构建环境注入站点地址（tools/release/release.py site_origin_for_build）。
    # 测试只模拟打包、不连学校，用保留域名占位即可；真实地址绝不进测试。
    FAKE_ORIGIN = "https://school.example.invalid"

    def _site_patches(self, rel, tmp):
        """注入假站点地址，并把生成的 _site_build.py 落到临时目录，不碰工作区 local/。"""
        return (mock.patch.dict(os.environ, {"SCHOOL_ORIGIN": self.FAKE_ORIGIN}),
                mock.patch.object(rel, "SITE_BUILD_MODULE", Path(tmp) / "_site_build.py"))

    def _stage(self, tmp):
        """跑一遍 stage_local_assets（构建与安装器都 mock），返回 (结果, 假构建器)。"""
        rel = load_release()
        env_patch, site_patch = self._site_patches(rel, tmp)
        frozen_body = b"frozen-exe-body-1.2.3"
        out = Path(tmp) / "campus-grab-exe"
        out.mkdir(parents=True)
        (out / "campus-activity-watch.exe").write_bytes(frozen_body)
        onedir = Path(tmp) / "campus-grab-exe-onedir" / self.VERSION
        (onedir / "_internal").mkdir(parents=True)
        (onedir / "campus-activity-watch.exe").write_bytes(frozen_body)
        (onedir / "_internal" / "grab-worker.exe").write_bytes(b"worker")
        (onedir / "update-launcher.exe").write_bytes(b"launcher")
        fake = self._FakeBuilder()
        state = {"branch": "main", "dirty": "", "commit": "f" * 7, "full": "f" * 40}
        with mock.patch.object(rel, "DIST", Path(tmp)), \
                mock.patch.object(rel, "git_state", lambda: state), \
                mock.patch.object(rel, "build_exe_onefile", lambda: out), \
                mock.patch.object(rel, "build_exe_onedir", lambda version: onedir), \
                mock.patch.object(rel, "BUILD_INSTALLER", fake), \
                mock.patch.object(rel, "BUILD_COMPONENT", self._FakeComponent()), \
                mock.patch.object(rel, "BUILD_OCR_COMPONENT", self._FakeOcrComponent()), \
                env_patch, site_patch:
            got = rel.stage_local_assets(self.VERSION)
        return rel, got, fake, frozen_body

    def test_installer_built_from_same_frozen_exe(self):
        """安装器必须吃暂存区里那份冻结 EXE，且与独立 EXE 资产字节一致。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            rel, got, fake, frozen = self._stage(name)
            self.assertEqual(len(fake.calls), 1, "安装器恰构建一次")
            fed_name, fed_bytes, fed_version, fed_payload, fed_updater = fake.calls[0]
            self.assertEqual(fed_version, self.VERSION, "版本必须显式传给安装器")
            self.assertEqual(fed_name, rel.exe_asset_name(self.VERSION),
                             "喂给安装器的必须是暂存区那份冻结 EXE（白名单净地）")
            self.assertEqual(fed_bytes, frozen,
                             "喂给安装器的必须是本次冻结 EXE 的字节")
            self.assertEqual(fed_payload,
                             Path(name) / "campus-grab-exe-onedir" / self.VERSION)
            self.assertEqual(fed_updater, fed_payload / "update-launcher.exe")
            self.assertEqual(fed_bytes, got["exe"].read_bytes(),
                             "独立 EXE 资产与安装器来源必须是同一份字节")
            self.assertEqual(got["installer"].read_bytes(), b"installer-stub")
            self.assertEqual(got["installer"].name, rel.installer_asset_name(self.VERSION),
                             "上传资产统一 ASCII 名（本地中文名只留在构建目录）")

    def test_manifest_records_all_assets_and_payload_metadata(self):
        """manifest 必须记账传统资产、组件包及完整 onedir payload。"""
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            rel, got, _fake, _frozen = self._stage(name)
            data = json.loads(got["manifest"].read_text(encoding="utf-8"))
            stage_dir = got["manifest"].parent
            for key in (rel.zip_asset_name(self.VERSION),
                        rel.exe_asset_name(self.VERSION),
                        rel.installer_asset_name(self.VERSION),
                        rel.payload_asset_name(self.VERSION),
                        rel.component_asset_name(self.VERSION),
                        rel.ocr_component_asset_name(self.VERSION)):
                self.assertIn(key, data["files"],
                              "manifest 缺 %s 的记录" % key)
                self.assertEqual(data["files"][key]["sha256"],
                                 rel.sha256_of(stage_dir / key))
            self.assertFalse(data["source_dirty"], "mock 干净来源必须如实记账")
            self.assertIs(data.get("component_included"), True,
                          "装配了组件包就必须在清单里显式记账")
            self.assertIs(data.get("ocr_component_included"), True,
                          "验证码识别组件包同样要显式记账")
            self.assertEqual(data["full_payload"]["name"],
                             rel.payload_asset_name(self.VERSION))
            self.assertEqual(data["full_payload"]["sha256"],
                             rel.sha256_of(got["payload"]))
            self.assertEqual(data["full_payload"]["target_manifest_sha256"],
                             data["target_manifest_sha256"])
            # 安装器、组件包与 payload 的中间目录不留残骸
            leftovers = sorted(p.name for p in stage_dir.iterdir())
            self.assertEqual(leftovers,
                             sorted([rel.zip_asset_name(self.VERSION),
                                     rel.exe_asset_name(self.VERSION),
                                     rel.installer_asset_name(self.VERSION),
                                     rel.payload_asset_name(self.VERSION),
                                     rel.component_asset_name(self.VERSION),
                                     rel.ocr_component_asset_name(self.VERSION),
                                     "manifest.json"]),
                             "暂存目录不得留下 .installer-build/.zip-root/.component-build 残骸")

    def test_installer_failure_fails_prepare(self):
        """安装器构建失败（如没装 ISCC）：prepare 整体失败，不产出半套资产。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            rel = load_release()
            out = Path(name) / "campus-grab-exe"
            out.mkdir(parents=True)
            (out / "campus-activity-watch.exe").write_bytes(b"frozen")
            onedir = Path(name) / "onedir"
            onedir.mkdir()
            (onedir / "campus-activity-watch.exe").write_bytes(b"frozen")
            state = {"branch": "main", "dirty": "", "commit": "f" * 7, "full": "f" * 40}

            class BrokenBuilder:
                def build(self, *a, **k):
                    raise SystemExit("[iss] 没找到 Inno Setup 编译器（ISCC.exe）")

            with mock.patch.object(rel, "DIST", Path(name)), \
                    mock.patch.object(rel, "git_state", lambda: state), \
                    mock.patch.object(rel, "build_exe_onefile", lambda: out), \
                    mock.patch.object(rel, "build_exe_onedir", lambda version: Path(name) / "onedir"), \
                    mock.patch.object(rel, "BUILD_INSTALLER", BrokenBuilder()):
                with self.assertRaises(SystemExit):
                    rel.stage_local_assets(self.VERSION)


    def test_component_failure_fails_prepare(self):
        """组件包不合规就得整体失败：宁可没候选，也不发一个装不上的包。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            rel = load_release()
            out = Path(name) / "campus-grab-exe"
            out.mkdir(parents=True)
            (out / "campus-activity-watch.exe").write_bytes(b"frozen")
            onedir = Path(name) / "onedir"
            onedir.mkdir()
            (onedir / "campus-activity-watch.exe").write_bytes(b"frozen")
            state = {"branch": "main", "dirty": "", "commit": "f" * 7, "full": "f" * 40}

            class BrokenComponent:
                def __call__(self, version, work_dir, cloudflared=None):
                    bad = Path(work_dir) / "bad.zip"
                    bad.parent.mkdir(parents=True, exist_ok=True)
                    bad.write_bytes(b"not-a-zip")
                    return bad

            env_patch, site_patch = self._site_patches(rel, name)
            with mock.patch.object(rel, "DIST", Path(name)), \
                    mock.patch.object(rel, "git_state", lambda: state), \
                    mock.patch.object(rel, "build_exe_onefile", lambda: out), \
                    mock.patch.object(rel, "build_exe_onedir", lambda version: onedir), \
                    mock.patch.object(rel, "BUILD_INSTALLER", self._FakeBuilder()), \
                    mock.patch.object(rel, "BUILD_COMPONENT", BrokenComponent()), \
                    env_patch, site_patch:
                with self.assertRaises(SystemExit) as refused:
                    rel.stage_local_assets(self.VERSION)
            self.assertIn("组件包", str(refused.exception))
            self.assertFalse(
                (Path(name) / ("release-" + rel.tag_of(self.VERSION)) / "manifest.json").is_file(),
                "组件失败时不得留下可被 publish 误用的候选清单")


class AssetVerificationTests(unittest.TestCase):
    """R1/R2：publish 前逐项核验候选资产；拒绝路径全部在 tag/push/upload 之前。

    全部用临时目录 + 假 ZIP + mock git/gh：不连 GitHub、不跑构建、不读真实登录态。
    """

    VERSION = "1.2.3"   # 独立合法样本，与当前发行号解耦

    def setUp(self):
        self.rel = load_release()

    def _state(self, dirty="", full=None, branch="main"):
        return {"branch": branch, "dirty": dirty,
                "commit": (full or "f" * 40)[:7], "full": full or "f" * 40}

    def _candidate(self, tmp, version=VERSION, dirty="", component=True, ocr=True):
        """在临时 DIST 下搭一份候选：EXE + 四成员白名单 ZIP（内外 EXE 字节一致）
        + 安装器 + 手机控制组件包 + 验证码识别组件包 + 真实 write_manifest。"""
        import zipfile as zf_mod
        stage = Path(tmp) / ("release-" + self.rel.tag_of(version))
        stage.mkdir(parents=True, exist_ok=True)
        exe = stage / self.rel.exe_asset_name(version)
        zp = stage / self.rel.zip_asset_name(version)
        inst = stage / self.rel.installer_asset_name(version)
        exe.write_bytes(b"exe-body")
        inst.write_bytes(b"installer-body")
        with zf_mod.ZipFile(zp, "w") as zf:
            zf.writestr(self.rel.exe_asset_name(version), b"exe-body")   # 内外 EXE 一致
            zf.writestr("README.md", "readme")
            zf.writestr("启动说明.txt", "note")
            zf.writestr("LICENSE", "lic")
        files = [zp, exe, inst]
        component_path = None
        if component:
            component_path = make_component_zip(
                stage / self.rel.component_asset_name(version))
            files.append(component_path)
        ocr_path = None
        if ocr:
            ocr_path = make_ocr_component_zip(stage / self.rel.ocr_component_asset_name(version))
            files.append(ocr_path)
        manifest = self.rel.write_manifest(stage, version, self.rel.tag_of(version),
                                           files, build_state=self._state(dirty),
                                           component_included=component_path is not None,
                                           ocr_component_included=ocr_path is not None)
        return stage, exe, zp, manifest

    def _patched(self, tmp):
        return [mock.patch.object(self.rel, "DIST", Path(tmp)),
                mock.patch.object(self.rel, "git_state", lambda: self._state())]

    def test_verify_accepts_good_candidate(self):
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            try:
                self._candidate(name)
                got = self.rel.verify_release_assets(self.VERSION)
                self.assertEqual(got["exe"].name, self.rel.exe_asset_name(self.VERSION))
                self.assertEqual(got["installer"].name,
                                 self.rel.installer_asset_name(self.VERSION),
                                 "安装器是第三份必验资产，缺了就是候选不完整")
                self.assertEqual(got["manifest"].name, "manifest.json")
                self.assertEqual(got["component"].name,
                                 self.rel.component_asset_name(self.VERSION),
                                 "组件包是第四份必验资产，缺它手机控制就装不上")
                self.assertEqual(got["ocr_component"].name,
                                 self.rel.ocr_component_asset_name(self.VERSION),
                                 "验证码识别组件包是第五份必验资产")
            finally:
                mock.patch.stopall()

    def test_full_payload_is_verified_and_uploaded(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            try:
                stage, _, _, manifest = self._candidate(name)
                payload = stage / "payload.zip"
                payload.write_bytes(b"payload")
                data = json.loads(manifest.read_text(encoding="utf-8"))
                meta = {"bytes": payload.stat().st_size, "sha256": self.rel.sha256_of(payload)}
                data["files"][payload.name] = meta
                data["full_payload"] = dict(meta, name=payload.name, target_version=self.VERSION)
                manifest.write_text(json.dumps(data), encoding="utf-8")
                uploads = []
                with mock.patch.object(self.rel, "source_commit", return_value="f" * 40), \
                     mock.patch.object(self.rel, "confirm_publish"), \
                     mock.patch.object(self.rel, "ensure_tag"), \
                     mock.patch.object(self.rel, "publish", side_effect=lambda tag, assets, clobber: uploads.extend(assets)):
                    self.rel.do_publish(self.rel.tag_of(self.VERSION), True, self.VERSION)
                self.assertEqual(uploads.count(payload), 1)
                payload.unlink()
                with self.assertRaises(SystemExit):
                    self.rel.verify_release_assets(self.VERSION)
                payload.write_bytes(b"payload")
                payload.write_bytes(b"changed")
                with self.assertRaises(SystemExit):
                    self.rel.verify_release_assets(self.VERSION)
                payload.write_bytes(b"payload")
                calls = []
                with mock.patch.object(self.rel, "source_commit", return_value="f" * 40), \
                     mock.patch.object(self.rel, "confirm_publish", side_effect=lambda *a: payload.write_bytes(b"changed")), \
                     mock.patch.object(self.rel, "ensure_tag", side_effect=lambda *a: calls.append("tag")), \
                     mock.patch.object(self.rel, "publish", side_effect=lambda *a: calls.append("upload")):
                    with self.assertRaises(SystemExit):
                        self.rel.do_publish(self.rel.tag_of(self.VERSION), True, self.VERSION)
                self.assertEqual(calls, [])
                payload.write_bytes(b"payload")
                with mock.patch.object(self.rel, "source_commit", return_value="f" * 40), \
                     mock.patch.object(self.rel, "confirm_publish"), \
                     mock.patch.object(self.rel, "ensure_tag", side_effect=lambda *a: payload.write_bytes(b"changed")), \
                     mock.patch.object(self.rel, "publish", side_effect=lambda *a: calls.append("upload")):
                    with self.assertRaises(SystemExit):
                        self.rel.do_publish(self.rel.tag_of(self.VERSION), True, self.VERSION)
                self.assertEqual(calls, [])
            finally:
                mock.patch.stopall()

    def test_manifest_shared_target_fits_legacy_reader_and_rejects_oversize(self):
        import hashlib
        import io
        import json
        import tempfile
        import types
        # 1.2.1 检查器原文存在仓库夹具里，不再依赖 git 历史（浅克隆/源码包里没有它）
        source = (LOCAL / "tests" / "fixtures" / "update_check_v121.py").read_bytes()
        old = types.ModuleType("historical_update_check")
        exec(compile(source, "historical_update_check", "exec"), old.__dict__)
        with tempfile.TemporaryDirectory() as name:
            stage = Path(name)
            installer = stage / self.rel.installer_asset_name(self.VERSION)
            payload = stage / "payload.zip"
            installer.write_bytes(b"installer")
            payload.write_bytes(b"payload")
            entries = [{"path": "lib/item%04d.bin" % i, "bytes": i,
                        "sha256": "ab" * 32} for i in range(400)]
            target = {"version": self.VERSION, "files": entries}
            canonical = json.dumps(target, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")).encode("utf-8")
            target_hash = hashlib.sha256(canonical).hexdigest()
            target["target_manifest_sha256"] = target_hash
            path = self.rel.write_manifest(stage, self.VERSION, "v" + self.VERSION,
                     [installer, payload], build_state=self._state(), full_payload=payload,
                     target_manifest=target, target_manifest_sha256=target_hash,
                     deltas=[{"name": "delta.zip", "target_manifest": target,
                              "target_manifest_sha256": target_hash}])
            raw = path.read_bytes()
            data = json.loads(raw)
            self.assertLessEqual(len(raw), 65536)
            self.assertNotIn("target_manifest", data["full_payload"])
            self.assertNotIn("target_manifest", data["deltas"][0])
            old.urlopen = lambda *args, **kwargs: io.BytesIO(raw)
            result = old.check_latest_release("1.2.1")
            self.assertEqual(result["state"], "available")
            self.assertEqual(result["installer"]["sha256"], self.rel.sha256_of(installer))
            target["files"] = entries * 8
            with self.assertRaises(SystemExit):
                self.rel.write_manifest(stage, self.VERSION, "v" + self.VERSION,
                    [installer], build_state=self._state(), target_manifest=target)

    def _candidate_with_split(self, tmp, content="aa" * 32, compat="compat-1"):
        """在合格候选上追加一份拆分资产：包内真实标识由替身 inspect_artifact 给出。"""
        import json
        stage, exe, zp, manifest = self._candidate(tmp)
        name = "campus-activity-watch-relogin-ocr-model-v%s-win-x64.zip" % self.VERSION
        split = stage / name
        split.write_bytes(b"split-asset-body")
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["files"][name] = {"sha256": self.rel.sha256_of(split),
                               "bytes": split.stat().st_size}
        data["split_assets"] = {"relogin_ocr_model": {
            "artifact_id": "relogin_ocr_model", "name": name,
            "bytes": split.stat().st_size, "sha256": self.rel.sha256_of(split),
            "target_version": self.VERSION,
            "content_sha256": content, "compatibility_id": compat}}
        manifest.write_text(json.dumps(data), encoding="utf-8")
        return name

    def _verify_split(self, packed_content, packed_compat, *, listed_content="aa" * 32,
                      listed_compat="compat-1"):
        import tempfile
        packages = self.rel.component_modules()["component_packages"]
        fake = {"ok": True, "kind": "artifact", "role": "model",
                "content_sha256": packed_content, "compatibility_id": packed_compat}
        with tempfile.TemporaryDirectory() as tmp:
            for p in self._patched(tmp):
                p.start()
            try:
                name = self._candidate_with_split(tmp, listed_content, listed_compat)
                with mock.patch.object(packages, "inspect_artifact", return_value=fake):
                    return name, self.rel.verify_release_assets(self.VERSION)
            finally:
                mock.patch.stopall()

    def test_verify_accepts_split_asset_whose_package_ids_match_the_manifest(self):
        name, got = self._verify_split("aa" * 32, "compat-1")
        self.assertEqual([path.name for path in got["split_assets"]], [name])

    def test_verify_rejects_split_asset_with_other_content_sha256(self):
        """包内 manifest 的 content_sha256 与发布清单不一致：客户端会按清单挑到错的包。"""
        with self.assertRaises(SystemExit) as refused:
            self._verify_split("bb" * 32, "compat-1")
        self.assertIn("content_sha256", str(refused.exception))

    def test_verify_rejects_split_asset_with_other_compatibility_id(self):
        with self.assertRaises(SystemExit) as refused:
            self._verify_split("aa" * 32, "compat-2")
        self.assertIn("compatibility_id", str(refused.exception))

    def test_legacy_reader_replay_does_not_need_git(self):
        """1.2.1 检查器的回放读仓库里的夹具：浅克隆、源码包里没有 git 也能跑。"""
        boom = FileNotFoundError("git")
        with mock.patch.object(subprocess, "check_output", side_effect=boom),                 mock.patch.object(subprocess, "run", side_effect=boom),                 mock.patch.object(subprocess, "Popen", side_effect=boom):
            self.test_manifest_shared_target_fits_legacy_reader_and_rejects_oversize()

    def test_verify_rejects_candidate_without_ocr_component(self):
        """没有验证码识别组件包的候选一律拒绝：缺它设置里「下载并安装」点了没东西。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            try:
                self._candidate(name, ocr=False)
                with self.assertRaises(SystemExit) as refused:
                    self.rel.verify_release_assets(self.VERSION)
                self.assertIn("验证码识别组件包", str(refused.exception))
            finally:
                mock.patch.stopall()

    def test_verify_rejects_candidate_without_component(self):
        """没有组件包的候选一律拒绝：缺它发布出去「安装手机控制」直接不可用。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            try:
                self._candidate(name, component=False)
                with self.assertRaises(SystemExit) as refused:
                    self.rel.verify_release_assets(self.VERSION)
                self.assertIn("手机控制组件包", str(refused.exception))
            finally:
                mock.patch.stopall()

    def test_verify_rejects_each_bad_candidate(self):
        """缺 manifest / 脏来源 / 旧 HEAD / 版本不符 / 哈希错 / 大小错 / 多余成员 / 缺 worker。"""
        import json
        import tempfile
        import zipfile as zf_mod

        def set_dirty(stage, exe, zp, manifest):
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["source_dirty"] = True
            manifest.write_text(json.dumps(data), encoding="utf-8")

        def set_stale_head(stage, exe, zp, manifest):
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["source_dirty"] = False
            data["commit"] = "0" * 40
            manifest.write_text(json.dumps(data), encoding="utf-8")

        def set_wrong_version(stage, exe, zp, manifest):
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["version"] = "9.9.9"
            manifest.write_text(json.dumps(data), encoding="utf-8")

        def tamper_exe(stage, exe, zp, manifest):
            exe.write_bytes(b"tampered")

        def tamper_installer(stage, exe, zp, manifest):
            (stage / self.rel.installer_asset_name(self.VERSION)).write_bytes(b"tampered")

        def drop_installer(stage, exe, zp, manifest):
            (stage / self.rel.installer_asset_name(self.VERSION)).unlink()

        def set_wrong_bytes(stage, exe, zp, manifest):
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["files"][zp.name]["bytes"] = 1
            manifest.write_text(json.dumps(data), encoding="utf-8")

        def rewrite_manifest_for_zip(stage, exe, zp, manifest):
            """改 ZIP 后把 manifest 的大小/哈希同步成新值：让外围校验通过，
            才能真正打到白名单/成员层（复审 FG2 附带发现：旧负例只触发哈希层）。"""
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["files"][zp.name] = {"sha256": self.rel.sha256_of(zp),
                                      "bytes": zp.stat().st_size}
            manifest.write_text(json.dumps(data), encoding="utf-8")

        def add_data_member(stage, exe, zp, manifest):
            with zf_mod.ZipFile(zp, "a") as zf:
                zf.writestr("data/session.json", "{}")
            rewrite_manifest_for_zip(stage, exe, zp, manifest)

        def swap_inner_exe(stage, exe, zp, manifest):
            """ZIP 内主 EXE 与单独 EXE 字节不一致：外围校验同步放行，必须由
            内外一致性检查层拒绝（取代旧「缺 worker」负例——worker 已内置）。"""
            rebuilt = zp.with_name("rebuilt.zip")
            with zf_mod.ZipFile(rebuilt, "w") as zf:
                for member in (self.rel.exe_asset_name(self.VERSION), "README.md",
                               "启动说明.txt", "LICENSE"):
                    zf.writestr(member, b"other-exe-bytes"
                                if member == self.rel.exe_asset_name(self.VERSION) else "x")
            zp.unlink()
            rebuilt.rename(zp)
            rewrite_manifest_for_zip(stage, exe, zp, manifest)

        cases = [("dirty", set_dirty), ("stale-head", set_stale_head),
                 ("wrong-version", set_wrong_version), ("hash", tamper_exe),
                 ("installer-hash", tamper_installer), ("installer-missing", drop_installer),
                 ("size", set_wrong_bytes), ("extra-member", add_data_member),
                 ("inner-exe-mismatch", swap_inner_exe)]
        messages = {"extra-member": "白名单", "inner-exe-mismatch": "ZIP 内主 EXE"}
        for label, mutate in cases:
            with self.subTest(case=label):
                with tempfile.TemporaryDirectory() as name:
                    for p in self._patched(name):
                        p.start()
                    try:
                        stage, exe, zp, manifest = self._candidate(name)
                        mutate(stage, exe, zp, manifest)
                        with self.assertRaises(SystemExit) as caught:
                            self.rel.verify_release_assets(self.VERSION)
                        if label in messages:
                            self.assertIn(messages[label], str(caught.exception),
                                          "%s 负例必须由白名单层拒绝（外围已放行）" % label)
                    finally:
                        mock.patch.stopall()
        # 缺 manifest：连候选目录都没有，同样拒绝（提示显式 --prepare）
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            try:
                with self.assertRaises(SystemExit):
                    self.rel.verify_release_assets(self.VERSION)
            finally:
                mock.patch.stopall()

    def test_source_dirty_must_be_explicit_false(self):
        """source_dirty 只认显式布尔 false：缺失/null/0/"false" 都是来源未知，拒绝。"""
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            try:
                stage, exe, zp, manifest = self._candidate(name)
                for bad in (None, 0, "false", "no"):
                    data = json.loads(manifest.read_text(encoding="utf-8"))
                    if bad is None:
                        data.pop("source_dirty", None)   # 缺失 ≠ false
                    else:
                        data["source_dirty"] = bad
                    manifest.write_text(json.dumps(data), encoding="utf-8")
                    with self.subTest(source_dirty=bad):
                        with self.assertRaises(SystemExit):
                            self.rel.verify_release_assets(self.VERSION)
                # 显式布尔 false：通过
                data = json.loads(manifest.read_text(encoding="utf-8"))
                data["source_dirty"] = False
                manifest.write_text(json.dumps(data), encoding="utf-8")
                got = self.rel.verify_release_assets(self.VERSION)
                self.assertEqual(got["manifest"].name, "manifest.json")
                # manifest 根不是对象同样拒绝
                manifest.write_text("[]", encoding="utf-8")
                with self.assertRaises(SystemExit):
                    self.rel.verify_release_assets(self.VERSION)
            finally:
                mock.patch.stopall()

    def test_do_publish_refuses_before_any_side_effect(self):
        """publish 缺候选/错 tag：拒绝且零副作用——不 tag、不上传、不确认、不自动构建。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            calls = []
            patches = [
                mock.patch.object(self.rel, "source_commit", lambda: "f" * 40),
                mock.patch.object(self.rel, "confirm_publish",
                                  lambda *a, **k: calls.append("confirm")),
                mock.patch.object(self.rel, "ensure_tag",
                                  lambda *a, **k: calls.append("tag")),
                mock.patch.object(self.rel, "publish",
                                  lambda *a, **k: calls.append("upload")),
                mock.patch.object(self.rel, "stage_local_assets",
                                  lambda *a, **k: calls.append("build")),
                mock.patch.object(self.rel, "build_portable",
                                  lambda: calls.append("portable")),
                mock.patch.object(self.rel, "zip_server",
                                  lambda *a, **k: calls.append("server")),
            ]
            for p in patches:
                p.start()
            try:
                # 缺候选：拒绝，且不得自动 --prepare/build
                with self.assertRaises(SystemExit):
                    self.rel.do_publish(self.rel.tag_of(self.VERSION), False, self.VERSION)
                self.assertEqual(calls, [], "缺候选必须零副作用（尤其不得自动构建）")
                # 错 tag（与 VERSION 推导不一致）：在一切副作用之前拒绝
                with self.assertRaises(SystemExit):
                    self.rel.do_publish("v9.9.9", False, self.VERSION)
                self.assertEqual(calls, [])
            finally:
                mock.patch.stopall()

    def test_do_publish_happy_path_uploads_assets_and_manifest(self):
        """核验通过 + 确认后才 tag/上传；上传清单= ZIP + EXE + 安装器 + 组件 + manifest。

        组件必须上传：只上传四项时 Release 里没有 phone_control ZIP，
        用户的一键安装会一直落到「这个版本没有发布手机控制组件」。
        """
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            for p in self._patched(name):
                p.start()
            recorded = {}
            try:
                stage, exe, zp, manifest = self._candidate(name)
                patches = [
                    mock.patch.object(self.rel, "source_commit", lambda: "f" * 40),
                    mock.patch.object(self.rel, "confirm_publish",
                                      lambda tag, yes: recorded.setdefault("confirm", tag)),
                    mock.patch.object(self.rel, "ensure_tag",
                                      lambda tag, commit: recorded.setdefault("tag", (tag, commit))),
                    mock.patch.object(self.rel, "publish",
                                      lambda tag, assets, clobber=False: recorded.setdefault(
                                          "upload", (tag, [a.name for a in assets], clobber))),
                ]
                for p in patches:
                    p.start()
                tag = self.rel.tag_of(self.VERSION)
                self.rel.do_publish(tag, True, self.VERSION)
                self.assertEqual(recorded["confirm"], tag)
                self.assertEqual(recorded["tag"][0], tag)
                self.assertEqual(recorded["tag"][1], "f" * 40,
                                 "tag 必须绑定完整 HEAD")
                expected_upload = [zp.name, exe.name,
                                   self.rel.installer_asset_name(self.VERSION),
                                   self.rel.component_asset_name(self.VERSION),
                                   self.rel.ocr_component_asset_name(self.VERSION),
                                   "manifest.json"]
                self.assertEqual(recorded["upload"][1], expected_upload,
                                 "上传清单=完整 ZIP + 单文件 EXE + 安装器 + 两个组件 + manifest")
                self.assertFalse(recorded["upload"][2], "默认不覆盖已有附件")
            finally:
                mock.patch.stopall()

    def test_positional_tag_never_publishes_alone(self):
        """位置 tag 只是校验输入：与 VERSION 不一致拒绝；一致但没有阶段参数也不发布。"""
        import sys
        import tempfile
        calls = []
        with tempfile.TemporaryDirectory() as name:
            vf = Path(name) / "VERSION"
            vf.write_text(self.VERSION + "\n", encoding="utf-8")
            patches = [
                mock.patch.object(self.rel, "VERSION_FILE", vf),
                mock.patch.object(self.rel, "check_only", lambda v: calls.append("check")),
                mock.patch.object(self.rel, "stage_local_assets", lambda v: calls.append("prepare")),
                mock.patch.object(self.rel, "do_publish", lambda *a, **k: calls.append("publish")),
            ]
            for argv in ([sys.argv[0], "v9.9.9"], [sys.argv[0], self.VERSION]):
                for p in patches:
                    p.start()
                try:
                    with mock.patch.object(sys, "argv", argv):
                        with self.assertRaises(SystemExit):
                            self.rel.main()
                finally:
                    mock.patch.stopall()
                self.assertEqual(calls, [], "位置 tag 不得单独触发任何阶段：%r" % argv)

    def test_stages_are_mutually_exclusive(self):
        """--check/--prepare/--publish 一次只能选一个。"""
        import sys
        calls = []
        patches = [
            mock.patch.object(self.rel, "check_only", lambda v: calls.append("check")),
            mock.patch.object(self.rel, "stage_local_assets", lambda v: calls.append("prepare")),
            mock.patch.object(self.rel, "do_publish", lambda *a, **k: calls.append("publish")),
        ]
        for p in patches:
            p.start()
        try:
            with mock.patch.object(sys, "argv", [sys.argv[0], "--check", "--prepare"]):
                with self.assertRaises(SystemExit):
                    self.rel.main()
            self.assertEqual(calls, [])
        finally:
            mock.patch.stopall()

    def test_existing_release_not_clobbered_by_default(self):
        """已有 Release：默认拒绝覆盖附件；显式 --clobber 才允许替换。"""
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            asset = Path(name) / "a.zip"
            asset.write_bytes(b"x")
            calls = []
            exists = mock.Mock(returncode=0, stdout="", stderr="")
            with mock.patch.object(self.rel, "GH", "gh-fake"), \
                 mock.patch.object(subprocess, "run", mock.Mock(return_value=exists)), \
                 mock.patch.object(self.rel, "run",
                                   lambda cmd, **k: calls.append(cmd) or ""):
                with self.assertRaises(SystemExit):
                    self.rel.publish("v1", [asset])            # 默认拒绝
                self.assertEqual(calls, [], "拒绝时不得有任何上传命令")
                self.rel.publish("v1", [asset], clobber=True)  # 显式覆盖
                self.assertTrue(any("--clobber" in cmd for cmd in calls),
                                "覆盖必须显式带 --clobber")

    def test_release_create_carries_verify_tag(self):
        """gh release create 必须带 --verify-tag：远端缺 tag 时中止，禁止 gh 自动补 tag。"""
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            asset = Path(name) / "a.zip"
            asset.write_bytes(b"x")
            _notes = Path(name) / ".notes-v1.md"
            calls = []
            absent = mock.Mock(returncode=1, stdout="", stderr="not found")
            with mock.patch.object(self.rel, "GH", "gh-fake"), \
                 mock.patch.object(self.rel, "DIST", Path(name)), \
                 mock.patch.object(subprocess, "run", mock.Mock(return_value=absent)), \
                 mock.patch.object(self.rel, "release_notes", lambda tag: "notes\n"), \
                 mock.patch.object(self.rel, "run",
                                   lambda cmd, **k: calls.append(cmd) or ""):
                self.rel.publish("v1", [asset])   # Release 不存在 → create 分支
            create = next(cmd for cmd in calls if "release" in cmd and "create" in cmd)
            self.assertIn("--verify-tag", create, "create 必须带 --verify-tag")


class RemoteTagBindingTests(unittest.TestCase):
    """FG1/FG2：tag 显式绑定已核验提交；origin 事实独立核验；任何不一致写入前拒绝。
    EXTRA-1：ls-remote 必须同时请求精确 tag 与 peeled 两个 pattern。

    全部 mock git/gh，不发起真实远端查询（真实过滤回归见 RealGitFixtureTests，需单独授权）。
    """

    def setUp(self):
        self.rel = load_release()
        self.commit = "f" * 40
        self.other = "0" * 40

    def _tag_cmd_log(self, remote_values, local_listing="", local_revparse=None):
        """mock rel.run：按 git 子命令分发；remote_tag_commit 用 remote_values 序列。"""
        log = []

        def fake_run(cmd, **kwargs):
            log.append(list(cmd))
            if cmd[:2] == ["git", "tag"] and cmd[2] == "-l":
                return local_listing + "\n" if local_listing else ""
            if cmd[:2] == ["git", "rev-parse"] and cmd[2].endswith("^{}"):
                return (local_revparse if local_revparse is not None else self.commit) + "\n"
            return ""
        return log, fake_run

    def test_remote_tag_commit_queries_exact_and_peeled_patterns(self):
        """EXTRA-1：ls-remote 命令必须同时带 <tag> 与 <tag>^{} 两个 pattern——
        mock 不许无视参数直接吐 peeled 行，先核参数再谈解析。"""
        log, fake_run = self._tag_cmd_log([])
        with mock.patch.object(self.rel, "run", fake_run):
            self.rel.remote_tag_commit("v1.1.0")
        ls = next(cmd for cmd in log if cmd[:2] == ["git", "ls-remote"])
        self.assertIn("--tags", ls)
        self.assertIn("v1.1.0", ls, "精确 pattern 必须在")
        self.assertIn("v1.1.0^{}", ls, "peeled pattern 必须在（EXTRA-1 修复点）")
        self.assertLess(ls.index("v1.1.0"), ls.index("v1.1.0^{}"))

    def test_remote_tag_commit_prefers_peeled(self):
        """附注 tag：ls-remote 有 tag 对象行与 ^{} 行，取 peeled 的最终提交。"""
        out = ("%s\trefs/tags/v1.1.0\n%s\trefs/tags/v1.1.0^{}\n"
               % (self.other, self.commit))
        with mock.patch.object(self.rel, "run", lambda cmd, **k: out):
            self.assertEqual(self.rel.remote_tag_commit("v1.1.0"), self.commit)

    def test_remote_tag_commit_lightweight_value(self):
        """轻量 tag：只有一行，值就是提交。"""
        out = "%s\trefs/tags/v1.1.0\n" % self.commit
        with mock.patch.object(self.rel, "run", lambda cmd, **k: out):
            self.assertEqual(self.rel.remote_tag_commit("v1.1.0"), self.commit)

    def test_remote_tag_commit_object_row_only_returns_object_sha(self):
        """旧缺陷场景留证：只有对象行（旧单参数下附注 tag 的真实输出）时解析器取
        轻量回退=对象 SHA，与提交比对会失败——保守拒绝。修复靠参数补全，
        解析器不放宽，本用例锁住该行为不被顺手改坏。"""
        out = "%s\trefs/tags/v1.1.0\n" % self.other
        with mock.patch.object(self.rel, "run", lambda cmd, **k: out):
            self.assertEqual(self.rel.remote_tag_commit("v1.1.0"), self.other)

    def test_remote_tag_commit_missing_is_empty(self):
        """查询成功且 origin 无此 tag：返回空串（不是错误）。"""
        with mock.patch.object(self.rel, "run", lambda cmd, **k: ""):
            self.assertEqual(self.rel.remote_tag_commit("v1.1.0"), "")

    def test_remote_tag_commit_query_failure_rejected(self):
        """ls-remote 命令失败：直接拒绝，不当成「不存在」。"""
        def boom(cmd, **kwargs):
            raise SystemExit("git ls-remote 失败")
        with mock.patch.object(self.rel, "run", boom):
            with self.assertRaises(SystemExit):
                self.rel.remote_tag_commit("v1.1.0")

    def _ensure(self, local_listing="", remote_values=(), local_revparse=None):
        log, fake_run = self._tag_cmd_log([], local_listing, local_revparse)
        with mock.patch.object(self.rel, "run", fake_run), \
             mock.patch.object(self.rel, "remote_tag_commit",
                               mock.Mock(side_effect=list(remote_values))):
            try:
                self.rel.ensure_tag("v1.1.0", self.commit)
                error = None
            except SystemExit as exc:
                error = str(exc)
        return log, error

    def test_ensure_tag_local_right_remote_wrong_rejected(self):
        """本地指向正确、origin 指向别的提交：拒绝，无任何 tag/push 写入。"""
        log, error = self._ensure(local_listing="v1.1.0", remote_values=[self.other])
        self.assertTrue(error and "origin" in error)
        self.assertFalse(any(cmd[1:3] == ["tag", "-a"] for cmd in log), "不得创建 tag")
        self.assertFalse(any(cmd[1:2] == ["push"] for cmd in log), "不得 push")

    def test_ensure_tag_local_wrong_rejected_even_if_remote_right(self):
        """本地 tag 指向别的提交：本地层先拒绝（不重写历史）。"""
        log, error = self._ensure(local_listing="v1.1.0",
                                  local_revparse=self.other, remote_values=[self.commit])
        self.assertTrue(error and "本地" in error)
        self.assertFalse(any(cmd[1:2] == ["push"] for cmd in log))

    def test_ensure_tag_remote_right_reuses_without_write(self):
        """远端已指向本次提交：复用，不创建、不 push。"""
        log, error = self._ensure(local_listing="", remote_values=[self.commit])
        self.assertIsNone(error)
        self.assertFalse(any(cmd[1:3] == ["tag", "-a"] for cmd in log))
        self.assertFalse(any(cmd[1:2] == ["push"] for cmd in log))

    def test_ensure_tag_remote_missing_local_right_pushes_only(self):
        """远端缺失、本地正确：显式 push 已核验 tag，不重建；push 后核验通过。"""
        log, error = self._ensure(local_listing="v1.1.0",
                                  remote_values=["", self.commit])
        self.assertIsNone(error)
        self.assertFalse(any(cmd[1:3] == ["tag", "-a"] for cmd in log),
                         "本地已正确，不得重建 tag")
        self.assertTrue(any(cmd[1:2] == ["push"] and "origin" in cmd for cmd in log))

    def test_ensure_tag_both_missing_creates_bound_and_pushes(self):
        """两边都缺：新附注 tag 显式绑定 expect_commit 后 push（FG1 核心）。"""
        log, error = self._ensure(local_listing="", remote_values=["", self.commit])
        self.assertIsNone(error)
        created = [cmd for cmd in log if cmd[1:3] == ["tag", "-a"]]
        self.assertEqual(len(created), 1, "两边都缺才创建一次")
        self.assertIn(self.commit, created[0],
                      "git tag -a 必须显式传入已核验提交，不靠当前 HEAD 默认值")
        self.assertTrue(any(cmd[1:2] == ["push"] and "origin" in cmd for cmd in log))

    def test_ensure_tag_post_push_verification_failure_rejected(self):
        """push 后再查远端指向不一致：拒绝并提示人工检查。"""
        log, error = self._ensure(local_listing="", remote_values=["", self.other])
        self.assertTrue(error and "push 后" in error)


class ConfirmedSourceRecheckTests(unittest.TestCase):
    """FG1：人工确认等待期间来源/资产变化，必须在 tag/push/upload 之前拒绝。"""

    VERSION = "1.2.3"

    def setUp(self):
        self.rel = load_release()

    def _state(self, dirty="", full=None, branch="main"):
        return {"branch": branch, "dirty": dirty,
                "commit": (full or "f" * 40)[:7], "full": full or "f" * 40}

    def _candidate(self, tmp, version=VERSION):
        import zipfile as zf_mod
        stage = Path(tmp) / ("release-" + self.rel.tag_of(version))
        stage.mkdir(parents=True, exist_ok=True)
        exe = stage / self.rel.exe_asset_name(version)
        zp = stage / self.rel.zip_asset_name(version)
        inst = stage / self.rel.installer_asset_name(version)
        exe.write_bytes(b"exe-body")
        inst.write_bytes(b"installer-body")
        with zf_mod.ZipFile(zp, "w") as zf:
            zf.writestr(self.rel.exe_asset_name(version), b"exe-body")   # 内外 EXE 一致
            zf.writestr("README.md", "readme")
            zf.writestr("启动说明.txt", "note")
            zf.writestr("LICENSE", "lic")
        component = make_component_zip(stage / self.rel.component_asset_name(version))
        ocr = make_ocr_component_zip(stage / self.rel.ocr_component_asset_name(version))
        manifest = self.rel.write_manifest(stage, version, self.rel.tag_of(version),
                                           [zp, exe, inst, component, ocr],
                                           build_state=self._state(),
                                           component_included=True,
                                           ocr_component_included=True)
        return stage, exe, zp, manifest

    def _run_do_publish(self, tmp, source_commits, mutate_after_confirm=None):
        """跑 do_publish（确认+复核 mock 化），返回 (side_effect_calls, SystemExit|None)。

        source_commits：source_commit 的返回序列；mutate_after_confirm 在确认
        返回后、复核前执行（模拟另一执行器在等待期动了工作区/资产）。
        """
        import itertools
        calls = []
        stage, exe, zp, manifest = self._candidate(tmp)
        commits = itertools.cycle(source_commits) if len(source_commits) == 1 else iter(source_commits)

        def fake_source_commit():
            value = next(commits)
            return value

        def fake_confirm(tag, yes):
            if mutate_after_confirm:
                mutate_after_confirm(stage, exe, zp, manifest)

        patches = [
            mock.patch.object(self.rel, "DIST", Path(tmp)),
            mock.patch.object(self.rel, "git_state", lambda: self._state()),
            mock.patch.object(self.rel, "source_commit", fake_source_commit),
            mock.patch.object(self.rel, "confirm_publish", fake_confirm),
            mock.patch.object(self.rel, "ensure_tag",
                              lambda *a, **k: calls.append("tag")),
            mock.patch.object(self.rel, "publish",
                              lambda *a, **k: calls.append("upload")),
        ]
        for p in patches:
            p.start()
        try:
            try:
                self.rel.do_publish(self.rel.tag_of(self.VERSION), True, self.VERSION)
                error = None
            except SystemExit as exc:
                error = str(exc)
        finally:
            mock.patch.stopall()
        return calls, error

    def test_stable_source_publishes(self):
        """确认前后来源/资产一致：正常走完 tag/upload。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            calls, error = self._run_do_publish(name, ["f" * 40])
            self.assertIsNone(error)
            self.assertEqual(calls, ["tag", "upload"])

    def test_head_changed_during_confirmation_rejected(self):
        """确认期间 HEAD 变化（切分支/新提交）：复核拒绝，零 Git 写入。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            calls, error = self._run_do_publish(name, ["f" * 40, "0" * 40])
            self.assertTrue(error and "确认期间 HEAD" in error)
            self.assertEqual(calls, [], "来源变化必须在 tag/upload 前中止")

    def test_source_commit_raises_during_recheck_rejected(self):
        """复核时不再满足干净 main（分支/脏变化）：source_commit 抛错即中止，零 Git 写入。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            state = {"n": 0}

            def flip():
                state["n"] += 1
                if state["n"] == 1:
                    return "f" * 40      # 确认前：干净 main
                raise SystemExit("外部发布必须从 main 运行，当前分支是 other")
            calls = []
            patches = [
                mock.patch.object(self.rel, "DIST", Path(name)),
                mock.patch.object(self.rel, "git_state", lambda: self._state()),
                mock.patch.object(self.rel, "source_commit", flip),
                mock.patch.object(self.rel, "confirm_publish", lambda *a: None),
                mock.patch.object(self.rel, "ensure_tag", lambda *a, **k: calls.append("tag")),
                mock.patch.object(self.rel, "publish", lambda *a, **k: calls.append("upload")),
            ]
            for p in patches:
                p.start()
            try:
                self._candidate(name)
                try:
                    self.rel.do_publish(self.rel.tag_of(self.VERSION), True, self.VERSION)
                    error = None
                except SystemExit as exc:
                    error = str(exc)
            finally:
                mock.patch.stopall()
            self.assertTrue(error and "main" in error, "复核时不再满足干净 main 必须中止")
            self.assertEqual(calls, [], "复核失败必须在 tag/upload 前中止")

    def test_asset_replaced_during_confirmation_rejected(self):
        """确认期间候选资产被替换（EXE 字节变化）：复核拦下，零副作用。

        替换会被复核 verify 的哈希层先拦截（SHA-256 与 manifest 不符），
        到不了指纹比对层——两层殊途同归，断言只锁「拒绝 + 零副作用」。
        """
        import tempfile
        def swap_exe(stage, exe, zp, manifest):
            exe.write_bytes(b"replaced-by-someone-else")
        with tempfile.TemporaryDirectory() as name:
            calls, error = self._run_do_publish(name, ["f" * 40], mutate_after_confirm=swap_exe)
            self.assertTrue(error, "确认期间资产被替换必须拒绝")
            self.assertEqual(calls, [])

    def test_upload_digest_recheck_rejects_replacement(self):
        """tag 之后、上传之前的最后核验：资产被换立即中止上传（tag 已打但不上传）。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            stage, exe, zp, manifest = self._candidate(name)
            calls = []

            def swap_exe_after_tag(*a, **k):
                calls.append("tag")
                exe.write_bytes(b"swapped-after-tag")   # tag 与上传之间被替换
            patches = [
                mock.patch.object(self.rel, "DIST", Path(name)),
                mock.patch.object(self.rel, "git_state", lambda: self._state()),
                mock.patch.object(self.rel, "source_commit", lambda: "f" * 40),
                mock.patch.object(self.rel, "confirm_publish", lambda *a: None),
                mock.patch.object(self.rel, "ensure_tag", swap_exe_after_tag),
                mock.patch.object(self.rel, "publish", lambda *a, **k: calls.append("upload")),
            ]
            for p in patches:
                p.start()
            try:
                try:
                    self.rel.do_publish(self.rel.tag_of(self.VERSION), True, self.VERSION)
                    error = None
                except SystemExit as exc:
                    error = str(exc)
            finally:
                mock.patch.stopall()
            # 替换在哈希层即被拦截（verify 的 SHA-256 比对先于上传指纹比对），殊途同归：
            # 无论命中哪一层，上传都必须中止
            self.assertTrue(error, "上传前必须拦下被替换的资产")
            self.assertEqual(calls, ["tag"], "tag 已打（Git 副作用已发生），但上传必须中止")

    def test_asset_digest_includes_phone_component(self):
        """资产指纹必须含手机控制组件：漏了它，发布前门禁证明不了组件已核验。

        根因是 asset_digest() 只算 zip/exe/installer/manifest 四项，
        组件哈希变化不会让「确认前后指纹一致」这条判断失效。
        """
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            stage, exe, zip_path, manifest = self._candidate(name)
            installer = stage / self.rel.installer_asset_name(self.VERSION)
            component = stage / self.rel.component_asset_name(self.VERSION)
            ocr = stage / self.rel.ocr_component_asset_name(self.VERSION)
            assets = {
                "zip": zip_path,
                "exe": exe,
                "installer": installer,
                "component": component,
                "ocr_component": ocr,
                "manifest": manifest,
            }
            digest = self.rel.asset_digest(assets)
            self.assertEqual(
                set(digest), {"zip", "exe", "installer", "component", "ocr_component", "manifest"}
            )
            self.assertEqual(digest["component"], self.rel.sha256_of(component))
            self.assertEqual(digest["ocr_component"], self.rel.sha256_of(ocr))

    def test_publish_uploads_phone_component_asset(self):
        """发布上传列表必须带组件 ZIP：否则 Release 里没有它，一键安装必然落空。"""
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            captured = []
            stage, _exe, _zip_path, _manifest = self._candidate(name)
            patches = [
                mock.patch.object(self.rel, "DIST", Path(name)),
                mock.patch.object(self.rel, "git_state", lambda: self._state()),
                mock.patch.object(self.rel, "source_commit", lambda: "f" * 40),
                mock.patch.object(self.rel, "confirm_publish", lambda *args: None),
                mock.patch.object(self.rel, "ensure_tag", lambda *args, **kwargs: None),
                mock.patch.object(
                    self.rel,
                    "publish",
                    lambda tag, assets, clobber=False: captured.extend(assets),
                ),
            ]
            for patch in patches:
                patch.start()
            try:
                self.rel.do_publish(self.rel.tag_of(self.VERSION), True, self.VERSION)
            finally:
                mock.patch.stopall()

            names = [Path(path).name for path in captured]
            self.assertIn(self.rel.component_asset_name(self.VERSION), names)
            self.assertIn(self.rel.ocr_component_asset_name(self.VERSION), names)
            self.assertEqual(len(names), 6)


@unittest.skipUnless(
    os.environ.get("CAMPUS_GIT_FIXTURE_AUTH") == "1",
    "真实 Git fixture（临时仓库 init/commit/tag/push/ls-remote）需单独授权："
    "确认后设 CAMPUS_GIT_FIXTURE_AUTH=1 再运行；本轮只定义不执行")
class RealGitFixtureTests(unittest.TestCase):
    """EXTRA-1 的真实过滤回归：本地临时仓库当 origin，验证真实 ls-remote 参数行为。

    绝不写本项目 Git、绝不连接真实 origin：仓库建在 tempfile 里用完即删，
    ls-remote 只指向临时 work 仓库的 file 远端。
    """

    def setUp(self):
        self.rel = load_release()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name).resolve() / "work"
        self.bare = Path(self.tmp.name).resolve() / "origin.git"
        env = dict(os.environ, GIT_AUTHOR_NAME="fixture",
                   GIT_AUTHOR_EMAIL="fixture@example.com",
                   GIT_COMMITTER_NAME="fixture",
                   GIT_COMMITTER_EMAIL="fixture@example.com")

        def git(*args, cwd=None):
            subprocess.run(["git", *args], cwd=str(cwd or self.work), check=True,
                           capture_output=True, text=True, env=env)

        # 裸仓库必须显式传目标目录：不带参数的 init 会把 cwd 本身变成裸仓库
        git("init", "--bare", "-b", "main", self.bare.as_posix(), cwd=self.tmp.name)
        self.work.mkdir(parents=True)   # cwd 必须已存在，CreateProcess 才能启动 git
        git("init", "-b", "main", cwd=self.work)
        (self.work / "f.txt").write_text("fixture", encoding="utf-8")
        git("add", "f.txt")
        git("commit", "-m", "fixture commit")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.work),
                              check=True, capture_output=True, text=True).stdout.strip()
        git("tag", "-a", "v9.9.9", head, "-m", "annotated fixture tag")
        git("tag", "v9.9.8", head)
        git("remote", "add", "origin", self.bare.as_posix())   # git 远端只认正斜杠路径
        git("push", "--quiet", "origin", "main", "v9.9.9", "v9.9.8")
        self.head = head

    def _patched_run(self):
        """只把 remote_tag_commit 构造出的 ls-remote 命令重定向到临时仓库执行；
        其余命令仍走真实 run（release.py 的 cwd 锚在项目根，不能动）。"""
        real_run = self.rel.run

        def fake_run(cmd, **kwargs):
            if cmd[:2] == ["git", "ls-remote"]:
                res = subprocess.run(cmd, cwd=str(self.work), capture_output=True,
                                     text=True, encoding="utf-8", errors="replace")
                if res.returncode != 0:
                    raise SystemExit("fixture ls-remote 失败：%s" % res.stderr[-300:])
                return res.stdout
            return real_run(cmd, **kwargs)
        return fake_run

    def test_annotated_tag_peeled_resolved_from_real_git(self):
        """真实附注 tag：双 pattern 下 peeled 行确实返回，最终提交解析正确。"""
        with mock.patch.object(self.rel, "run", self._patched_run()):
            self.assertEqual(self.rel.remote_tag_commit("v9.9.9"), self.head)

    def test_lightweight_tag_resolved_from_real_git(self):
        """真实轻量 tag：单行值即提交。"""
        with mock.patch.object(self.rel, "run", self._patched_run()):
            self.assertEqual(self.rel.remote_tag_commit("v9.9.8"), self.head)

    def test_missing_tag_is_empty_from_real_git(self):
        """真实查询成功且无此 tag：空串（不是错误）。"""
        with mock.patch.object(self.rel, "run", self._patched_run()):
            self.assertEqual(self.rel.remote_tag_commit("v0.0.0-fixture-nope"), "")


class ReleaseBasesAndDefaultsTests(unittest.TestCase):
    """默认增量与拆分组件开关、历史基线发现与 fetch_base 校验逻辑。"""

    def setUp(self):
        self.rel = load_release()

    def _make_base_cache(self, root: Path, version: str, files: dict[str, bytes]) -> Path:
        base_dir = root / version / "onedir"
        base_dir.mkdir(parents=True)
        for rel, body in files.items():
            p = base_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body)
        tm = self.rel._target_manifest(base_dir, version)
        manifest = {"version": version, "target_manifest_sha256": tm["target_manifest_sha256"]}
        import json as json_mod
        (root / version / "manifest.json").write_text(json_mod.dumps(manifest), encoding="utf-8")
        return base_dir

    def _build_remote_fixture(self, version: str, files: dict[str, bytes], *,
                              zip_members: dict[str, bytes] | None = None,
                              override_target_sha: str | None = None) -> tuple[bytes, bytes, str]:
        import hashlib
        import io
        import json as json_mod
        import zipfile as zf_mod
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            for rel, body in files.items():
                p = src / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(body)
            tm = self.rel._target_manifest(src, version)
        buf = io.BytesIO()
        with zf_mod.ZipFile(buf, "w") as zf:
            for rel, body in (zip_members if zip_members is not None else files).items():
                zf.writestr(rel, body)
        zbytes = buf.getvalue()
        zsha = hashlib.sha256(zbytes).hexdigest()
        name = self.rel.payload_asset_name(version)
        tsha = override_target_sha or tm["target_manifest_sha256"]
        manifest = {
            "version": version,
            "target_manifest_sha256": tsha,
            "full_payload": {"name": name, "bytes": len(zbytes), "sha256": zsha,
                             "target_manifest_sha256": tsha},
            "files": {name: {"bytes": len(zbytes), "sha256": zsha}},
        }
        return json_mod.dumps(manifest).encode("utf-8"), zbytes, tm["target_manifest_sha256"]

    def test_discover_bases_filters_invalid_and_orders_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "delta-bases"
            for ver in ("1.2.3", "1.3.0", "1.3.1", "1.3.2", "1.4.0"):
                self._make_base_cache(cache, ver, {"app.exe": b"v" + ver.encode()})
            (cache / "1.2.9").mkdir(parents=True)
            (cache / "1.2.9" / "manifest.json").write_text("{}", encoding="utf-8")
            (cache / "not-a-ver" / "onedir").mkdir(parents=True)
            (cache / "not-a-ver" / "manifest.json").write_text("{}", encoding="utf-8")
            got = self.rel.discover_bases(cache, "1.3.2")
            self.assertEqual([item[1] for item in got], ["1.3.1", "1.3.0"])

    def test_auto_delta_empty_cache_fails_before_any_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            no_build = AssertionError("空基线缓存不得触发构建")
            with mock.patch.object(self.rel, "DIST", Path(tmp)), \
                    mock.patch.object(self.rel, "build_exe_onefile", side_effect=no_build), \
                    mock.patch.object(self.rel, "build_exe_onedir", side_effect=no_build):
                with self.assertRaises(SystemExit) as ctx:
                    self.rel.stage_local_assets("1.3.2", auto_delta=True)
            self.assertIn("--fetch-base", str(ctx.exception))

    def test_auto_delta_stages_two_bases_newest_first_in_manifest(self):
        import json as json_mod
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            cache = dist / "delta-bases"
            for ver in ("1.2.3", "1.3.0", "1.3.1"):
                self._make_base_cache(cache, ver, {"app.exe": b"old-" + ver.encode()})
            out = dist / "campus-grab-exe"
            out.mkdir()
            (out / "campus-activity-watch.exe").write_bytes(b"new-exe")
            onedir = dist / "onedir" / "1.3.2"
            onedir.mkdir(parents=True)
            (onedir / "campus-activity-watch.exe").write_bytes(b"new-exe")
            (onedir / "update-launcher.exe").write_bytes(b"launcher")
            (onedir / "app.exe").write_bytes(b"new-1.3.2")
            state = {"branch": "main", "dirty": "", "commit": "f" * 7, "full": "f" * 40}
            helper = InstallerSourceIntegrationTests()
            env_patch, site_patch = helper._site_patches(self.rel, tmp)
            with mock.patch.object(self.rel, "DIST", dist), \
                    mock.patch.object(self.rel, "git_state", lambda: state), \
                    mock.patch.object(self.rel, "build_exe_onefile", lambda: out), \
                    mock.patch.object(self.rel, "build_exe_onedir", lambda v: onedir), \
                    mock.patch.object(self.rel, "BUILD_INSTALLER", helper._FakeBuilder()), \
                    mock.patch.object(self.rel, "stage_split_artifacts", return_value=([], None)), \
                    env_patch, site_patch:
                got = self.rel.stage_local_assets(
                    "1.3.2", with_component=False, split_components=True, auto_delta=True)
            data = json_mod.loads(got["manifest"].read_text(encoding="utf-8"))
            self.assertEqual([d["base_version"] for d in data["deltas"]], ["1.3.1", "1.3.0"])
            self.assertEqual(data["base_version"], "1.3.1")

    def test_cli_flags_for_defaults_and_conflicts(self):
        cases = (
            (["release.py", "--prepare"], True, True),
            (["release.py", "--prepare", "--no-split"], False, True),
            (["release.py", "--prepare", "--no-delta"], True, False),
        )
        for argv, exp_split, exp_auto in cases:
            with self.subTest(argv=argv), mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(self.rel, "stage_local_assets") as staged:
                self.assertEqual(self.rel.main(), 0)
                self.assertEqual(staged.call_args.kwargs["split_components"], exp_split)
                self.assertEqual(staged.call_args.kwargs["auto_delta"], exp_auto)
        for bad in (["release.py", "--prepare", "--no-delta", "--delta-base", "d"],
                    ["release.py", "--fetch-base", "1.3.1", "--prepare"]):
            with self.subTest(bad=bad), mock.patch.object(sys, "argv", bad):
                with self.assertRaises(SystemExit):
                    self.rel.main()

    def test_fetch_base_verifies_hash_paths_and_target_manifest(self):
        import io
        m_bytes, z_bytes, _ = self._build_remote_fixture("1.3.1", {"app.exe": b"hello"})

        def make_opener(manifest_raw: bytes, zip_raw: bytes):
            def _open(url: str):
                data = manifest_raw if url.endswith("/manifest.json") else zip_raw
                return io.BytesIO(data)
            return _open

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "delta-bases"
            onedir = self.rel.fetch_base("1.3.1", cache, open_url=make_opener(m_bytes, z_bytes))
            self.assertTrue(onedir.is_dir())
            self.assertTrue((cache / "1.3.1" / "manifest.json").is_file())
            self.rel.verify_delta_base(onedir, "1.3.1", cache / "1.3.1" / "manifest.json")

        _, same_len_tamper, _ = self._build_remote_fixture("1.3.1", {"app.exe": b"hellX"})
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "delta-bases"
            with self.assertRaises(SystemExit) as sha_err:
                self.rel.fetch_base("1.3.1", cache, open_url=make_opener(m_bytes, same_len_tamper))
            self.assertIn("SHA-256", str(sha_err.exception))
            self.assertFalse((cache / "1.3.1" / self.rel.payload_asset_name("1.3.1")).exists())
            self.assertFalse((cache / "1.3.1" / "onedir").exists())

        m_trav, trav_zip, _ = self._build_remote_fixture(
            "1.3.1", {"app.exe": b"hello"}, zip_members={"../x": b"evil"})
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "delta-bases"
            with self.assertRaises(SystemExit) as trav_err:
                self.rel.fetch_base("1.3.1", cache, open_url=make_opener(m_trav, trav_zip))
            self.assertIn("解包校验失败", str(trav_err.exception))
            self.assertFalse((cache / "1.3.1" / "onedir").exists())

        m_bad_tm, z_bad_tm, _ = self._build_remote_fixture(
            "1.3.1", {"app.exe": b"hello"}, override_target_sha="0" * 64)
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "delta-bases"
            with self.assertRaises(SystemExit):
                self.rel.fetch_base("1.3.1", cache, open_url=make_opener(m_bad_tm, z_bad_tm))
            self.assertFalse((cache / "1.3.1" / "onedir").exists())

    def test_fetch_base_default_opener_uses_60s_timeout(self):
        import io
        m_bytes, z_bytes, _ = self._build_remote_fixture("1.3.1", {"app.exe": b"hello"})
        timeouts = []

        def fake_urlopen(url: str, timeout=None):
            timeouts.append((url, timeout))
            return io.BytesIO(m_bytes if url.endswith("/manifest.json") else z_bytes)

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "delta-bases"
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                onedir = self.rel.fetch_base("1.3.1", cache)
            self.assertTrue(onedir.is_dir())
        self.assertEqual(len(timeouts), 2)
        self.assertTrue(all(t == 60 for _, t in timeouts))

    def test_fetch_base_retries_transient_permission_error_on_replace(self):
        import io
        m_bytes, z_bytes, _ = self._build_remote_fixture("1.3.1", {"app.exe": b"hello"})
        real_replace = os.replace
        calls = {"onedir": 0}

        def flaky_replace(src, dst):
            if Path(dst).name == "onedir":
                calls["onedir"] += 1
                if calls["onedir"] <= 2:
                    raise PermissionError(5, "locked")
            return real_replace(src, dst)

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "delta-bases"
            with mock.patch("os.replace", side_effect=flaky_replace), \
                    mock.patch("time.sleep"):
                onedir = self.rel.fetch_base(
                    "1.3.1", cache,
                    open_url=lambda u: io.BytesIO(m_bytes if u.endswith("/manifest.json") else z_bytes))
            self.assertTrue(onedir.is_dir())
            self.assertTrue((cache / "1.3.1" / "manifest.json").is_file())
        self.assertEqual(calls["onedir"], 3)


class LauncherReuseAndManifestLimitTests(unittest.TestCase):
    """启动器指纹沿用与 240 KiB 发布清单上限测试。"""

    def setUp(self):
        self.rel = load_release()

    def _make_base(self, root: Path, ver: str, *, fp: str | None, exe: bytes | None) -> tuple[Path, str, Path]:
        base_dir = root / ver / "onedir"
        base_dir.mkdir(parents=True)
        (base_dir / "app.exe").write_bytes(b"app-" + ver.encode())
        if fp is not None:
            (base_dir / "update-launcher.fingerprint").write_text(fp + "\n", encoding="utf-8")
        if exe is not None:
            (base_dir / "update-launcher.exe").write_bytes(exe)
        tm = self.rel._target_manifest(base_dir, ver)
        manifest = root / ver / "manifest.json"
        import json as json_mod
        manifest.write_text(json_mod.dumps({"version": ver, "target_manifest_sha256": tm["target_manifest_sha256"]}), encoding="utf-8")
        return base_dir, ver, manifest

    def test_reuse_launcher_matrix(self):
        fp_ok = "a" * 64
        fp_other = "b" * 64
        with tempfile.TemporaryDirectory() as name:
            tmp = Path(name)
            b131 = self._make_base(tmp / "both", "1.3.1", fp=fp_ok, exe=b"L131")
            b130 = self._make_base(tmp / "both", "1.3.0", fp=fp_ok, exe=b"L130")
            new_dir = tmp / "new1"
            new_dir.mkdir()
            (new_dir / "update-launcher.fingerprint").write_text(fp_ok + "\n", encoding="utf-8")
            (new_dir / "update-launcher.exe").write_bytes(b"FRESH")
            self.assertEqual(self.rel.reuse_launcher(new_dir, [b131, b130]), "1.3.1")
            self.assertEqual((new_dir / "update-launcher.exe").read_bytes(), b"L131")

            b_bad = self._make_base(tmp / "older", "1.3.1", fp=fp_other, exe=b"BAD")
            (new_dir / "update-launcher.exe").write_bytes(b"FRESH")
            self.assertEqual(self.rel.reuse_launcher(new_dir, [b_bad, b130]), "1.3.0")
            self.assertEqual((new_dir / "update-launcher.exe").read_bytes(), b"L130")

            b_nofp = self._make_base(tmp / "miss", "1.3.1", fp=None, exe=b"NOFP")
            b_noexe = self._make_base(tmp / "miss", "1.3.0", fp=fp_ok, exe=None)
            (new_dir / "update-launcher.exe").write_bytes(b"FRESH")
            self.assertIsNone(self.rel.reuse_launcher(new_dir, [b_bad, b_nofp, b_noexe]))
            self.assertEqual((new_dir / "update-launcher.exe").read_bytes(), b"FRESH")

    def test_stage_local_assets_reuses_launcher_and_keeps_manifest_hash(self):
        import hashlib, json as json_mod
        fp = "c" * 64
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            self._make_base(dist / "delta-bases", "1.3.2", fp=fp, exe=b"REUSED-LAUNCHER")
            out = dist / "campus-grab-exe"
            out.mkdir()
            (out / "campus-activity-watch.exe").write_bytes(b"new-exe")
            onedir = dist / "onedir" / "1.3.3"
            onedir.mkdir(parents=True)
            (onedir / "campus-activity-watch.exe").write_bytes(b"new-exe")
            (onedir / "update-launcher.exe").write_bytes(b"NEWLY-BUILT")
            (onedir / "update-launcher.fingerprint").write_text(fp + "\n", encoding="utf-8")
            state = {"branch": "main", "dirty": "", "commit": "f" * 7, "full": "f" * 40}
            helper = InstallerSourceIntegrationTests()
            env_patch, site_patch = helper._site_patches(self.rel, tmp)
            with mock.patch.object(self.rel, "DIST", dist), mock.patch.object(self.rel, "git_state", lambda: state), \
                    mock.patch.object(self.rel, "build_exe_onefile", lambda: out), \
                    mock.patch.object(self.rel, "build_exe_onedir", lambda v: onedir), \
                    mock.patch.object(self.rel, "BUILD_INSTALLER", helper._FakeBuilder()), \
                    mock.patch.object(self.rel, "stage_split_artifacts", return_value=([], None)), env_patch, site_patch:
                got = self.rel.stage_local_assets("1.3.3", with_component=False, split_components=True, auto_delta=True)
            self.assertEqual((onedir / "update-launcher.exe").read_bytes(), b"REUSED-LAUNCHER")
            data = json_mod.loads(got["manifest"].read_text(encoding="utf-8"))
            entry = next(f for f in data["target_manifest"]["files"] if f["path"] == "update-launcher.exe")
            self.assertEqual(entry["sha256"], hashlib.sha256(b"REUSED-LAUNCHER").hexdigest())

    def test_write_manifest_allows_100kb_and_rejects_over_240kib(self):
        with tempfile.TemporaryDirectory() as name:
            stage = Path(name)
            inst = stage / self.rel.installer_asset_name("1.3.3")
            inst.write_bytes(b"inst")
            state = {"branch": "main", "dirty": "", "commit": "f" * 7, "full": "f" * 40}
            entries_100k = [{"path": "w/f%04d.bin" % i, "bytes": i, "sha256": "ab" * 32} for i in range(950)]
            path = self.rel.write_manifest(stage, "1.3.3", "v1.3.3", [inst], build_state=state,
                                           target_manifest={"version": "1.3.3", "files": entries_100k})
            self.assertGreater(path.stat().st_size, 95 * 1024)
            entries_over = [{"path": "w/f%04d.bin" % i, "bytes": i, "sha256": "ab" * 32} for i in range(2500)]
            with self.assertRaises(SystemExit) as ctx:
                self.rel.write_manifest(stage, "1.3.3", "v1.3.3", [inst], build_state=state,
                                        target_manifest={"version": "1.3.3", "files": entries_over})
            self.assertIn("1.2.2", str(ctx.exception))


def load_update_delta():
    """把 local/infrastructure/update/update_delta.py 当模块导入（造增量夹具用）。"""
    spec = importlib.util.spec_from_file_location(
        "campus_update_delta_for_test",
        LOCAL / "infrastructure" / "update" / "update_delta.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_rehearse_upgrade():
    """把 tools/release/rehearse_upgrade.py 当模块导入（不执行 main）。"""
    spec = importlib.util.spec_from_file_location(
        "campus_rehearse_upgrade_for_test",
        ROOT / "tools" / "release" / "rehearse_upgrade.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UpgradeRehearsalTests(unittest.TestCase):
    """发版前升级演练：某版客户端自己的 stage_update 在等长版本根里应用增量包。

    判定只认程序量出的最长路径，不依赖 LongPathsEnabled=1 时系统不报错。
    三个用例各走一次真实子进程，较慢；基线/目标目录与增量包类级建一次。
    目标里那个相对路径 90 字符的文件：加上 32 字符 staging 名、工作目录名与
    81 字符等长版本根后，旧客户端三层叠拼（282）越限，新客户端短名（192）不越。
    """

    BASE_VERSION = "1.3.2"
    TARGET_VERSION = "1.3.3"

    @classmethod
    def setUpClass(cls):
        cls.rehearse = load_rehearse_upgrade()
        cls.delta_mod = load_update_delta()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        root = Path(cls.tmp.name)
        base = root / "base"
        target = root / "target"
        base.mkdir()
        target.mkdir()
        long_rel = "lib/" + "n" * 82 + ".bin"
        if len(long_rel) != 90:
            raise AssertionError("演练文件的相对路径必须恰好 90 字符：%d" % len(long_rel))
        (base / "app.exe").write_bytes(b"base-body")
        (target / "app.exe").write_bytes(b"target-body")
        (target / long_rel).parent.mkdir(parents=True)
        (target / long_rel).write_bytes(b"target-long-path-body")
        cls.delta = cls.delta_mod.write_delta_zip(
            cls.delta_mod.build_delta(base, target, cls.BASE_VERSION,
                                      cls.TARGET_VERSION),
            root / "delta.zip", target_dir=target)
        cls.base_dir = base
        cls.target_dir = target

    def _run(self, client_ref, work_parent):
        return self.rehearse.run_rehearsal(
            client_ref=client_ref, base_dir=self.base_dir,
            base_version=self.BASE_VERSION, delta=self.delta,
            target_dir=self.target_dir, target_version=self.TARGET_VERSION,
            username_length=20, work_parent=work_parent)

    def test_worktree_client_passes_and_stays_within_path_limit(self):
        """新客户端（独立短名工作目录）在等长根里通过演练，演练根用完即删。"""
        with tempfile.TemporaryDirectory() as work:
            got = self._run("worktree", work)
        self.assertTrue(got["ok"], "worktree 客户端应通过演练：%s" % got["reasons"])
        self.assertLessEqual(got["max_len"], self.rehearse.PATH_LIMIT,
                             "实测最长路径不得越过上限：%s" % got["max_path"])
        self.assertEqual(got["result"].get("mode"), "delta")
        measured = {"open", "os.mkdir", "os.rename", "os.scandir", "shutil.copytree"}
        self.assertLessEqual(measured, set(got["events"]),
                             "审计钩子必须量到真实复制与改名路径：%s" % got["events"])
        self.assertFalse(Path(got["rehearsal_root"]).exists(), "演练目录必须删掉")

    def test_v133_client_staged_names_exceed_path_limit(self):
        """旧客户端把 staging 名与 .stage-/.part- 三层叠拼，等长根里必越限。"""
        with tempfile.TemporaryDirectory() as work:
            got = self._run("v1.3.3", work)
        self.assertFalse(got["ok"], "旧客户端三层叠拼必须判定不通过：%s" % got["reasons"])
        self.assertGreater(got["max_len"], self.rehearse.PATH_LIMIT,
                           "旧客户端实测最长路径必须越限：%s" % got["max_path"])
        self.assertTrue(any("超过上限" in reason for reason in got["reasons"]),
                        "不通过原因必须点名路径超限：%s" % got["reasons"])
        self.assertFalse(Path(got["rehearsal_root"]).exists(), "演练目录必须删掉")

    def test_work_parent_too_long_is_refused_before_any_subprocess(self):
        """等长根放不下时必须可读地拒绝，且不起任何子进程、不悄悄降级。"""
        with tempfile.TemporaryDirectory() as outer:
            parent = Path(outer) / ("q" * 90)
            parent.mkdir()
            with mock.patch.object(subprocess, "run",
                                   side_effect=AssertionError("太长的父目录不得起子进程")):
                with self.assertRaises(SystemExit) as refused:
                    self._run("worktree", parent)
        self.assertIn("太长", str(refused.exception))


if __name__ == "__main__":
    unittest.main()
