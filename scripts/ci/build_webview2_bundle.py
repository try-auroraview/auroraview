"""Pin Microsoft's Fixed Version CAB and build a portable Windows release ZIP.

Acquisition and CAB expansion are maintainer/build operations. The ZIP runs
offline and contains the same setup script used by the Python adapter.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[2]
LOCK = Path(__file__).with_name("webview2-runtime.lock.json")
SCRIPT = ROOT / "python/auroraview/_scripts/setup_webview2.ps1"
CATALOG = "https://developer.microsoft.com/microsoft-edge/api/webview2"
HOST = "msedge.sf.dl.delivery.mp.microsoft.com"
CHUNK = 1024 * 1024


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def download(asset: Dict[str, Any], cache: Path, verify: bool = True) -> Path:
    uri = urllib.parse.urlparse(asset["url"])
    if uri.scheme != "https" or uri.hostname != HOST:
        raise ValueError("The runtime CAB must come directly from Microsoft's HTTPS CDN")
    cache.mkdir(parents=True, exist_ok=True)
    destination = cache / Path(uri.path).name
    if verify and destination.is_file() and sha256(destination) == asset["sha256"]:
        return destination
    descriptor, name = tempfile.mkstemp(prefix="webview2-", suffix=".partial", dir=str(cache))
    partial = Path(name)
    try:
        request = urllib.request.Request(
            asset["url"], headers={"User-Agent": "AuroraView-WebView2"}
        )
        with os.fdopen(descriptor, "wb") as output, urllib.request.urlopen(
            request, timeout=60
        ) as response:
            final = urllib.parse.urlparse(response.geturl())
            if final.scheme != "https" or final.hostname != HOST:
                raise ValueError("Unexpected runtime download redirect")
            total = 0
            for chunk in iter(lambda: response.read(CHUNK), b""):
                total += len(chunk)
                if total > asset.get("size", 1024 * 1024 * 1024):
                    raise ValueError("Runtime download exceeds its pinned size")
                output.write(chunk)
        if verify and (
            partial.stat().st_size != asset["size"] or sha256(partial) != asset["sha256"]
        ):
            raise ValueError("Runtime CAB does not match its pinned SHA256 and size")
        partial.replace(destination)
    finally:
        if partial.exists():
            partial.unlink()
    return destination


def pin(lock_path: Path, cache: Path, version: str, architecture: str) -> None:
    with urllib.request.urlopen(CATALOG, timeout=45) as response:
        releases = json.load(response)
    releases.sort(key=lambda item: tuple(map(int, item["version"].split("."))), reverse=True)
    release = next(item for item in releases if version == "latest" or item["version"] == version)
    asset = dict(next(item for item in release["builds"] if item["architecture"] == architecture))
    print(
        "Acquiring Microsoft WebView2 {} ({})".format(release["version"], architecture), flush=True
    )
    cab = download(asset, cache, verify=False)
    asset.update(size=cab.stat().st_size, sha256=sha256(cab))
    lock_path.write_bytes(
        json_bytes(
            {
                "schema": 1,
                "catalog": CATALOG,
                "runtime_version": release["version"],
                "architecture": architecture,
                "upstream": asset,
            }
        )
    )
    print(lock_path.read_text(encoding="utf-8"))


def run_check(
    runtime: Path,
    architecture: str,
    script: Path = SCRIPT,
    bundle_dir: Optional[Path] = None,
    mode: str = "Check",
) -> None:
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    args = [
        str(powershell),
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        "-Mode",
        mode,
        "-RuntimeDir",
        str(runtime),
        "-Architecture",
        architecture,
        "-ProcessOnly",
        "-Json",
    ]
    if bundle_dir is not None:
        args.extend(["-BundleDir", str(bundle_dir)])
    environment = os.environ.copy()
    environment.pop("PSModulePath", None)
    result = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env=environment,
    )
    if result.returncode:
        raise ValueError(
            "Runtime validation failed: " + result.stdout.decode("utf-8-sig", "replace")
        )


def verify_bundle(path: Path) -> None:
    """Exercise the shipped setup script without modifying the user environment."""
    expected = path.with_suffix(".zip.sha256").read_text(encoding="ascii").split()[0]
    if sha256(path) != expected:
        raise ValueError("Portable ZIP checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="webview2-verify-", dir=str(path.parent)) as temporary:
        root = Path(temporary)
        with zipfile.ZipFile(path) as archive:
            for entry in archive.infolist():
                name = entry.filename.rstrip("/")
                if (
                    not name
                    or "\\" in name
                    or ":" in name
                    or name.startswith("/")
                    or any(part in ("", ".", "..") for part in name.split("/"))
                    or (entry.external_attr >> 16 & 0xF000) == 0xA000
                ):
                    raise ValueError("Unsafe portable ZIP entry: " + name)
            archive.extractall(root)
        manifest = json.loads((root / "webview2-manifest.json").read_text(encoding="utf-8"))
        run_check(root / "runtime", manifest["architecture"], root / "setup.ps1", root, "Setup")


def package_runtime(runtime: Path, lock: Dict[str, Any], version: str, output: Path) -> Path:
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?", version):
        raise ValueError("Invalid AuroraView release version")
    run_check(runtime, lock["architecture"])
    files = sorted(path for path in runtime.rglob("*") if path.is_file())
    if any(path.is_symlink() for path in runtime.rglob("*")):
        raise ValueError("Runtime release bundles cannot contain symbolic links")
    manifest = dict(lock)
    manifest.update(
        release_version=version,
        files={path.relative_to(runtime).as_posix(): sha256(path) for path in files},
    )
    output.mkdir(parents=True, exist_ok=True)
    name = "auroraview-webview2-{}-runtime-{}-windows-{}.zip".format(
        version, lock["runtime_version"], lock["architecture"]
    )
    target = output / name
    readme = """# AuroraView portable WebView2 runtime

Extract the entire ZIP to a local directory. No system installer or Python is needed.

* Run `setup.cmd` once to validate files, grant AppContainer access and set the
  Windows USER environment. Restart already-running editors and launchers.
* Or run `activate.ps1` in PowerShell (`activate.cmd` in cmd.exe), then launch
  your tool from that shell. This changes only that shell's environment.
* Or set WEBVIEW2_BROWSER_EXECUTABLE_FOLDER to the absolute `runtime` directory.
* `fix.cmd` verifies every file and restores damage using the pinned Microsoft
  CAB (requires internet only if files are damaged). For an offline repair:
  `powershell -File setup.ps1 -Mode Fix -Source D:\\Downloads\\original-bundle.zip`
* Read-only diagnosis: `powershell -File setup.ps1 -Mode Check -Json`

In an existing Python tool, disable automatic warmup before importing AuroraView
so setup selects the runtime before WebView2 initializes:

    import os
    os.environ["AURORAVIEW_DISABLE_WARMUP"] = "1"

    from auroraview.webview2 import setup
    setup(bundle_dir=r"D:\\ToolDeps\\WebView2", repair=True)

If the host already initialized WebView2, restart it before changing runtimes.

This archive contains the WebView2 dependency. Install the AuroraView Python
wheel separately as part of your tool/plugin distribution. Fixed Version security
updates are shipped by updating this bundle; Evergreen does not update it.
Microsoft distribution documentation and runtime terms:
https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution
https://developer.microsoft.com/microsoft-edge/webview2/
"""
    additions = {
        "setup.ps1": SCRIPT.read_bytes(),
        "webview2-manifest.json": json_bytes(manifest),
        "README.md": readme.encode("utf-8"),
        "activate.ps1": b"& (Join-Path $PSScriptRoot 'setup.ps1') -Mode Setup -ProcessOnly\r\n",
        "activate.cmd": b'@echo off\r\nset "WEBVIEW2_BROWSER_EXECUTABLE_FOLDER=%~dp0runtime"\r\n',
    }
    for action, mode in [("setup", "Setup"), ("fix", "Fix")]:
        additions[action + ".cmd"] = (
            "@echo off\r\npowershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass "
            '-File "%~dp0setup.ps1" -Mode ' + mode + " %*\r\n"
            'set "av_result=%errorlevel%"\r\npause\r\nexit /b %av_result%\r\n'
        ).encode("ascii")
    descriptor, temporary = tempfile.mkstemp(prefix="webview2-", suffix=".zip", dir=str(output))
    os.close(descriptor)
    staged = Path(temporary)
    try:
        with zipfile.ZipFile(
            staged, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            for path in files:
                archive.write(path, "runtime/" + path.relative_to(runtime).as_posix())
            for relative, contents in sorted(additions.items()):
                info = zipfile.ZipInfo(relative, (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, contents)
        staged.replace(target)
    finally:
        if staged.exists():
            staged.unlink()
    target.with_suffix(".zip.sha256").write_text(
        sha256(target) + "  " + name + "\n", encoding="ascii"
    )
    return target


def build(lock_path: Path, cache: Path, output: Path, version: str) -> Path:
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if lock.get("schema") != 1:
        raise ValueError("Unsupported WebView2 lock schema")
    expected = "Microsoft.WebView2.FixedVersionRuntime.{}.{}.cab".format(
        lock["runtime_version"], lock["architecture"]
    )
    if (
        Path(urllib.parse.urlparse(lock["upstream"]["url"]).path).name != expected
        or lock["upstream"].get("architecture") != lock["architecture"]
        or not re.fullmatch(r"[a-f0-9]{64}", lock["upstream"]["sha256"])
    ):
        raise ValueError("Runtime lock version, architecture, URL and digest must agree")
    cab = download(lock["upstream"], cache)
    with tempfile.TemporaryDirectory(prefix="webview2-expand-", dir=str(cache)) as temporary:
        root = Path(temporary)
        expand = Path(os.environ["SystemRoot"]) / "System32/expand.exe"
        subprocess.run(
            [str(expand), str(cab), "-F:*", str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        candidates = list(root.rglob("msedgewebview2.exe"))
        if len(candidates) != 1:
            raise ValueError("Microsoft CAB must contain exactly one runtime")
        return package_runtime(candidates[0].parent, lock, version, output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["pin", "build", "verify"])
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--lock", type=Path, default=LOCK)
    parser.add_argument(
        "--cache",
        type=Path,
        default=Path(os.environ.get("WEBVIEW2_BUNDLE_CACHE", str(ROOT / "target/webview2-cache"))),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            os.environ.get("WEBVIEW2_BUNDLE_OUTPUT", str(ROOT / "target/webview2-bundles"))
        ),
    )
    parser.add_argument(
        "--version",
        default="latest",
        help="Microsoft version for pin; AuroraView version for build",
    )
    parser.add_argument("--architecture", choices=["x64", "x86", "arm64"], default="x64")
    args = parser.parse_args()
    if args.action == "verify":
        candidates = [args.archive] if args.archive else list(args.output.glob("*.zip"))
        if len(candidates) != 1:
            raise ValueError("Supply exactly one portable ZIP with --archive")
        verify_bundle(candidates[0])
        print("Verified portable runtime setup: " + str(candidates[0]))
    elif args.action == "pin":
        pin(args.lock, args.cache, args.version, args.architecture)
    else:
        if args.version == "latest":
            import tomllib

            args.version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
                "project"
            ]["version"]
        tag = os.environ.get("WEBVIEW2_RELEASE_TAG")
        if tag and tag != "auroraview-v" + args.version:
            raise ValueError("Release tag does not match the checked-out AuroraView version")
        print(build(args.lock, args.cache, args.output, args.version))


if __name__ == "__main__":
    main()
