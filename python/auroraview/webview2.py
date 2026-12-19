"""Configure a portable WebView2 bundle before creating a view in UE or Python.

Only the Python standard library is imported. Windows PowerShell is shared with
the standalone release scripts, so deployment does not require the native core.
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import sys
import sysconfig
from importlib import import_module
from pathlib import Path
from typing import Any, Dict, Optional

RUNTIME_DIR_ENV = "WEBVIEW2_BROWSER_EXECUTABLE_FOLDER"
SCRIPT = Path(__file__).parent / "_scripts" / "setup_webview2.ps1"


class SetupError(RuntimeError):
    """A bundle failed validation, repair, or environment configuration."""


def startup_diagnostic(retry: bool = False) -> Optional[Dict[str, Any]]:
    """Return the shared startup diagnostic for a host-owned recovery UI.

    Success returns ``None``. This never displays a dialog or downloads a new
    installer. Existing configured offline recovery is attempted by the core.
    Retry by calling this function with ``retry=True`` after the user repairs
    the Runtime; that path only probes and never runs the installer again.
    """
    if sys.platform != "win32":
        return None
    try:
        native = import_module("auroraview._core")
        diagnostic = native.win_webview2_runtime_diagnostic(retry)
    except (ImportError, AttributeError) as exc:
        raise SetupError(
            "The installed native module does not expose WebView2 diagnostics"
        ) from exc
    return json.loads(diagnostic) if diagnostic is not None else None


def _architecture() -> str:
    if struct.calcsize("P") == 4:
        return "x86"
    # Use the interpreter build target, including x64 Python emulated on ARM64.
    return "arm64" if "arm64" in sysconfig.get_platform().lower() else "x64"


def _run(
    mode: str,
    bundle_dir: Optional[str],
    runtime_dir: Optional[str],
    source: Optional[str],
    persist: bool,
) -> Dict[str, Any]:
    if sys.platform != "win32":
        raise SetupError("WebView2 setup is only available on Windows")
    if not SCRIPT.is_file():
        raise SetupError("WebView2 setup script is missing from the AuroraView package")
    system_root = os.environ.get("SystemRoot")
    if not system_root:
        raise SetupError("SystemRoot is required to locate Windows PowerShell")
    executable = Path(system_root) / "System32/WindowsPowerShell/v1.0/powershell.exe"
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
        "-Architecture",
        _architecture(),
        "-Json",
    ]
    for key, value in [
        ("-BundleDir", bundle_dir),
        ("-RuntimeDir", runtime_dir),
        ("-Source", source),
    ]:
        if value is not None:
            args.extend([key, str(Path(value).resolve())])
    if not persist:
        args.append("-ProcessOnly")
    environment = os.environ.copy()
    environment.pop("PSModulePath", None)
    try:
        result = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env=environment,
        )
        report = json.loads(result.stdout.decode("utf-8-sig"))
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        raise SetupError("Cannot run WebView2 setup: {}".format(exc)) from exc
    if result.returncode and not (mode == "Check" and result.returncode == 2):
        raise SetupError("; ".join(report.get("errors", ["WebView2 setup failed"])))
    return report


def check(bundle_dir: Optional[str] = None, runtime_dir: Optional[str] = None) -> Dict[str, Any]:
    """Inspect file hashes and bridge architecture without modifying configuration."""
    return _run("Check", bundle_dir, runtime_dir, None, False)


def setup(
    bundle_dir: Optional[str] = None,
    runtime_dir: Optional[str] = None,
    repair: bool = False,
    source: Optional[str] = None,
    persist: bool = False,
) -> Dict[str, Any]:
    """Validate a bundle, prepare its ACL, and configure this Python process.

    ``repair=True`` restores damaged files from an intact offline source or the
    release's pinned Microsoft CAB. ``persist=True`` also configures future user
    processes. Call before AuroraView/WebView2 is first initialized in the host.
    """
    report = _run("Fix" if repair else "Setup", bundle_dir, runtime_dir, source, persist)
    if not report.get("ready"):
        raise SetupError("; ".join(report.get("errors", ["Runtime is not ready"])))
    os.environ[RUNTIME_DIR_ENV] = report["runtime_dir"]
    return report


def main() -> int:
    """Command-line setup for Python installations; release bundles also ship CMD."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "setup", "fix"])
    parser.add_argument("--bundle-dir")
    parser.add_argument("--runtime-dir")
    parser.add_argument("--source", help="Intact offline runtime directory or release ZIP")
    parser.add_argument(
        "--persist", action="store_true", help="Configure the Windows user environment"
    )
    args = parser.parse_args()
    try:
        if args.action == "check":
            report = check(args.bundle_dir, args.runtime_dir)
        else:
            report = setup(
                args.bundle_dir, args.runtime_dir, args.action == "fix", args.source, args.persist
            )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report["ready"] else 2
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
