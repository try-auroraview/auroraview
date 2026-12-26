"""Portable deployment contracts, independent of Qt and the native extension."""

import ast
import hashlib
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "webview2_setup_under_test", ROOT / "python/auroraview/webview2.py"
)
API = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(API)
SCRIPT = ROOT / "python/auroraview/_scripts/setup_webview2.ps1"


def make_bundle(root):
    runtime = root / "runtime"
    bridge = runtime / "EBWebView/x64/EmbeddedBrowserWebView.dll"
    bridge.parent.mkdir(parents=True)
    pe = bytearray(70)
    pe[:2] = b"MZ"
    pe[60:64] = struct.pack("<I", 64)
    pe[64:68] = b"PE\0\0"
    pe[68:70] = struct.pack("<H", 0x8664)
    bridge.write_bytes(pe)
    (runtime / "msedgewebview2.exe").write_bytes(b"browser fixture")
    (runtime / "msedge.dll").write_bytes(b"engine fixture")
    files = {
        path.relative_to(runtime).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in runtime.rglob("*")
        if path.is_file()
    }
    manifest = {"schema": 1, "runtime_version": "1.2.3.4", "architecture": "x64", "files": files}
    (root / "webview2-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return runtime


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.environment = mock.patch.dict(os.environ, {"SystemRoot": "C:/Windows"})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.platform = mock.patch.object(API.sys, "platform", "win32")
        self.platform.start()
        self.addCleanup(self.platform.stop)
        self.arch = mock.patch.object(API, "_architecture", return_value="x64")
        self.arch.start()
        self.addCleanup(self.arch.stop)

    def result(self, status=0, **values):
        report = {"ready": True, "runtime_dir": "D:/Tool Dependencies/工具/runtime", "errors": []}
        report.update(values)
        return subprocess.CompletedProcess([], status, json.dumps(report).encode("utf-8"), b"")

    def test_startup_diagnostic_allows_host_owned_recovery(self):
        diagnostic = {
            "kind": "missing",
            "guidance": "Install the Runtime",
            "download_url": "https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download",
        }
        native = mock.Mock()
        native.win_webview2_runtime_diagnostic.side_effect = [json.dumps(diagnostic), None]
        with mock.patch.object(API, "import_module", return_value=native):
            self.assertEqual(API.startup_diagnostic(), diagnostic)
            self.assertIsNone(API.startup_diagnostic(retry=True))
        self.assertEqual(native.win_webview2_runtime_diagnostic.call_count, 2)
        self.assertEqual(
            native.win_webview2_runtime_diagnostic.call_args_list,
            [mock.call(False), mock.call(True)],
        )

    def test_startup_diagnostic_is_silent_outside_windows(self):
        with mock.patch.object(API.sys, "platform", "linux"), mock.patch.object(
            API, "import_module"
        ) as load:
            self.assertIsNone(API.startup_diagnostic())
        load.assert_not_called()

    def test_setup_configures_current_ue_process_after_success(self):
        with mock.patch.object(API.subprocess, "run", return_value=self.result()) as run:
            report = API.setup(bundle_dir="D:/Tool Dependencies", repair=True)
        self.assertEqual(os.environ[API.RUNTIME_DIR_ENV], report["runtime_dir"])
        arguments = run.call_args[0][0]
        self.assertIn("Fix", arguments)
        self.assertIn("-ProcessOnly", arguments)
        self.assertEqual(arguments[arguments.index("-Architecture") + 1], "x64")

    def test_check_reports_missing_files_without_changing_environment(self):
        before = os.environ.get(API.RUNTIME_DIR_ENV)
        with mock.patch.object(
            API.subprocess,
            "run",
            return_value=self.result(2, ready=False, errors=["missing bridge"]),
        ):
            report = API.check(runtime_dir="D:/Runtime")
        self.assertFalse(report["ready"])
        self.assertEqual(os.environ.get(API.RUNTIME_DIR_ENV), before)

    def test_failed_setup_does_not_activate_bad_directory(self):
        before = os.environ.get(API.RUNTIME_DIR_ENV)
        with mock.patch.object(
            API.subprocess,
            "run",
            return_value=self.result(1, ready=False, errors=["missing x64 bridge"]),
        ):
            with self.assertRaisesRegex(API.SetupError, "missing x64 bridge"):
                API.setup(bundle_dir="D:/Bad Bundle")
        self.assertEqual(os.environ.get(API.RUNTIME_DIR_ENV), before)

    def test_persistence_and_offline_source_are_explicit(self):
        with mock.patch.object(API.subprocess, "run", return_value=self.result()) as run:
            API.setup(bundle_dir="D:/Bundle", persist=True, repair=True, source="D:/original.zip")
        arguments = run.call_args[0][0]
        self.assertNotIn("-ProcessOnly", arguments)
        self.assertIn("-Source", arguments)

    def test_timeout_and_invalid_output_have_setup_errors(self):
        for effect in [subprocess.TimeoutExpired("powershell", 300), None]:
            with self.subTest(effect=effect):
                options = (
                    {"side_effect": effect}
                    if effect
                    else {"return_value": subprocess.CompletedProcess([], 1, b"not JSON", b"error")}
                )
                with mock.patch.object(API.subprocess, "run", **options):
                    with self.assertRaises(API.SetupError):
                        API.setup(runtime_dir="D:/Runtime")

    def test_shell_module_path_does_not_leak_into_windows_powershell(self):
        with mock.patch.dict(os.environ, {"PSModulePath": "host-specific PowerShell 7 modules"}):
            with mock.patch.object(API.subprocess, "run", return_value=self.result()) as run:
                API.setup(runtime_dir="D:/Runtime")
            self.assertNotIn("PSModulePath", run.call_args[1]["env"])
            self.assertEqual(os.environ["PSModulePath"], "host-specific PowerShell 7 modules")


class ProcessArchitectureTests(unittest.TestCase):
    def test_python_adapter_keeps_python37_syntax(self):
        # Python 3.7's parser already enforces its native grammar; the version
        # override was introduced in Python 3.8.
        options = {"feature_version": 7} if sys.version_info >= (3, 8) else {}
        ast.parse(
            (ROOT / "python/auroraview/webview2.py").read_text(encoding="utf-8"),
            **options,
        )

    def test_x64_emulation_uses_interpreter_architecture(self):
        with mock.patch.object(API.struct, "calcsize", return_value=8):
            with mock.patch.object(API.sysconfig, "get_platform", return_value="win-amd64"):
                self.assertEqual(API._architecture(), "x64")

    def test_arm64_interpreter_uses_arm64_bridge(self):
        with mock.patch.object(API.struct, "calcsize", return_value=8):
            with mock.patch.object(API.sysconfig, "get_platform", return_value="win-arm64"):
                self.assertEqual(API._architecture(), "arm64")

    def test_32_bit_interpreter_uses_x86_bridge(self):
        with mock.patch.object(API.struct, "calcsize", return_value=4):
            self.assertEqual(API._architecture(), "x86")


@unittest.skipUnless(os.name == "nt", "Windows PowerShell deployment")
class WindowsDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="av-setup-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "工具 runtime's & spaces"
        self.runtime = make_bundle(self.root)

    def invoke(self, mode, source=None):
        executable = (
            Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        )
        args = [
            str(executable),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT),
            "-Mode",
            mode,
            "-BundleDir",
            str(self.root),
            "-Architecture",
            "x64",
            "-ProcessOnly",
            "-Json",
        ]
        if source is not None:
            args.extend(["-Source", str(source)])
        result = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=150,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertTrue(result.stdout, result.stderr.decode("utf-8", "replace"))
        return result.returncode, json.loads(result.stdout.decode("utf-8-sig"))

    def test_setup_validates_and_prepares_permissions_without_user_environment(self):
        status, report = self.invoke("Setup")
        self.assertEqual(status, 0, report)
        self.assertTrue(report["ready"])
        self.assertEqual(report["environment_scope"], "Process")

    def test_check_does_not_configure_environment(self):
        status, report = self.invoke("Check")
        self.assertEqual(status, 0, report)
        self.assertEqual(report["environment_scope"], "unchanged")

    def test_missing_x64_bridge_is_reported(self):
        (self.runtime / "EBWebView/x64/EmbeddedBrowserWebView.dll").unlink()
        status, report = self.invoke("Check")
        self.assertEqual(status, 2, report)
        self.assertTrue(any("EmbeddedBrowserWebView.dll" in error for error in report["errors"]))

    def test_incorrect_bridge_architecture_is_rejected(self):
        bridge = self.runtime / "EBWebView/x64/EmbeddedBrowserWebView.dll"
        data = bytearray(bridge.read_bytes())
        data[68:70] = struct.pack("<H", 0x014C)
        bridge.write_bytes(data)
        status, report = self.invoke("Setup")
        self.assertEqual(status, 1, report)
        self.assertTrue(any("architecture" in error for error in report["errors"]))

    def test_same_size_corruption_is_detected(self):
        (self.runtime / "msedge.dll").write_bytes(b"ENGINE fixture")
        status, report = self.invoke("Check")
        self.assertEqual(status, 2, report)
        self.assertTrue(any("Checksum mismatch" in error for error in report["errors"]))

    def test_offline_directory_repairs_missing_and_corrupted_files(self):
        source = Path(self.temporary.name) / "pristine"
        shutil.copytree(self.root, source)
        (self.runtime / "msedge.dll").write_bytes(b"ENGINE fixture")
        (self.runtime / "EBWebView/x64/EmbeddedBrowserWebView.dll").unlink()
        status, report = self.invoke("Fix", source)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["repaired_files"], 2)
        self.assertEqual(self.invoke("Check")[0], 0)

    def test_offline_zip_can_restore_the_runtime(self):
        archive = Path(self.temporary.name) / "original.zip"
        with zipfile.ZipFile(archive, "w") as output:
            for file in self.root.rglob("*"):
                if file.is_file():
                    output.write(file, file.relative_to(self.root).as_posix())
        (self.runtime / "msedge.dll").unlink()
        status, report = self.invoke("Fix", archive)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["repaired_files"], 1)

    def test_bad_repair_source_does_not_overwrite_destination(self):
        source = Path(self.temporary.name) / "bad source"
        shutil.copytree(self.root, source)
        (source / "runtime/msedge.dll").write_bytes(b"bad source")
        missing = self.runtime / "EBWebView/x64/EmbeddedBrowserWebView.dll"
        missing.unlink()
        status, report = self.invoke("Fix", source)
        self.assertEqual(status, 1, report)
        self.assertFalse(missing.exists())

    def test_zip_traversal_is_rejected(self):
        archive = Path(self.temporary.name) / "bad.zip"
        with zipfile.ZipFile(archive, "w") as output:
            output.writestr("../outside.txt", "bad")
        (self.runtime / "msedge.dll").unlink()
        status, report = self.invoke("Fix", archive)
        self.assertEqual(status, 1, report)
        self.assertFalse((self.root.parent / "outside.txt").exists())

    def test_fix_without_source_does_not_invent_a_download(self):
        (self.runtime / "msedge.dll").unlink()
        status, report = self.invoke("Fix")
        self.assertEqual(status, 1, report)
        self.assertTrue(any("pinned Microsoft" in error for error in report["errors"]))


if __name__ == "__main__":
    unittest.main()
