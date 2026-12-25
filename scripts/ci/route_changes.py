"""Plan PR and main jobs from the complete Git diff without installing Cargo."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

from scripts.harness_changed import classify_changes, is_documentation, list_changed_files

ROOT = Path(__file__).resolve().parents[2]
LINUX, WINDOWS = "ubuntu-latest", "windows-latest"
WINDOWS_PATHS = (
    "src/platform/windows/",
    "crates/auroraview-core/src/webview2_runtime/windows.rs",
    "python/auroraview/integration/qt/platforms/win.py",
)
# These packages have dedicated feature and test recipes in rust-crates-ci.yml.
ISOLATED = {
    "auroraview-" + name
    for name in (
        "signals",
        "protect",
        "telemetry",
        "plugin-core",
        "plugin-fs",
        "extensions",
        "plugins",
        "core",
        "pack",
        "cli",
    )
}


def changed_files(event: str, payload: dict) -> list[str]:
    """PR changes since the fork point, or every commit in a main push."""
    if event == "pull_request":
        pr = payload["pull_request"]
        base, head, separator = pr["base"]["sha"], pr["head"]["sha"], "..."
    elif event == "push":
        base, head, separator = payload["before"], payload["after"], ".."
    else:
        return []
    if any(not re.fullmatch("[0-9a-f]{40}", sha) or sha == "0" * 40 for sha in (base, head)):
        return []
    # No rename detection: both the removed and the added path must select jobs.
    raw = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "-z", base + separator + head, "--"],
        cwd=ROOT,
    )
    return [name.decode() for name in raw.split(b"\0") if name]


def workspace() -> tuple[dict[str, str], dict[str, set[str]]]:
    """Read local dependencies, including optional, build and target-specific edges."""
    root = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))
    manifests = {"": root}
    for member in root["workspace"]["members"]:
        manifests[member + "/"] = tomllib.loads(
            (ROOT / member / "Cargo.toml").read_text(encoding="utf-8")
        )
    names = {path: manifest["package"]["name"] for path, manifest in manifests.items()}
    consumers = {name: set() for name in names.values()}
    for path, manifest in manifests.items():
        for table in (manifest, *manifest.get("target", {}).values()):
            for group in ("dependencies", "build-dependencies", "dev-dependencies"):
                for key, spec in table.get(group, {}).items():
                    name = spec.get("package", key) if isinstance(spec, dict) else key
                    if name in consumers:
                        consumers[name].add(names[path])
    return names, consumers


def rust_scope(paths: list[str], full: bool) -> tuple[set[str], set[str], set[str]]:
    """Select owners, production consumers and additional directly changed test suites."""
    names, consumers = workspace()
    changed, production = set(), set()
    # The plugin workspace has nested members. Prefer the deepest owning path.
    prefixes = sorted(names, key=len, reverse=True)
    for path in paths:
        prefix = next(p for p in prefixes if path.startswith(p))
        if not prefix and path.startswith("crates/"):
            full = True
            continue
        owner = names[prefix]
        changed.add(owner)
        if not path[len(prefix) :].startswith(("tests/", "benches/", "examples/")):
            production.add(owner)
    # Root coverage, the isolated lanes and native-bindings already run these tests.
    extra = changed - ISOLATED - {"auroraview", "auroraview-ffi", "auroraview-workspace-hack"}
    if full:
        return set(consumers), set(consumers), extra
    pending = list(production)
    while pending:
        for downstream in consumers[pending.pop()] - production:
            production.add(downstream)
            pending.append(downstream)
    return changed | production, production, extra


def python_matrix(platforms: list[str], tests_only: bool) -> dict:
    versions = ["3.11"] if tests_only else ["3.8", "3.9", "3.10", "3.11", "3.12", "3.13"]
    return {
        "include": [
            {"os": os_name, "python-version": version}
            for os_name in platforms
            for version in versions
            if os_name != WINDOWS or version not in ("3.9", "3.10")
        ]
    }


def plan(paths: list[str], event: str = "pull_request") -> dict:
    flags = classify_changes(paths)
    code = [p for p in paths if not is_documentation(p)]
    rust = [
        p
        for p in code
        if p.startswith(("src/", "crates/", "benches/", "tests/rust/"))
        or (p.startswith("tests/") and p.endswith(".rs"))
    ]
    python = [p for p in code if p.startswith(("python/", "tests/")) and p not in rust]
    # Scoped contract workflows cover native bindings and the external skill.
    scoped = (
        "packages/auroraview-sdk/",
        "gallery/",
        "bindings/",
        "packages/auroraview-node/",
        "examples/",
        "skills/auroraview-webview/",
    )
    unknown = [p for p in code if p not in rust and p not in python and not p.startswith(scoped)]
    full = not paths or flags["ci"] or bool(unknown)
    crates, production, extra = rust_scope(rust, full)
    root = full or "auroraview" in production
    cli = full or "auroraview-cli" in production
    sdk = full or flags["sdk"]
    gallery = sdk or flags["gallery"] or any("test_gallery" in p for p in python)
    site = full or any(
        p.startswith(("docs/", "website/", "assets/brand/", "examples/"))
        and (not p.startswith("examples/") or p.endswith(".py"))
        for p in paths
    )
    windows_only = bool(code) and not full and all(p.startswith(WINDOWS_PATHS) for p in code)
    py_source = any(p.startswith("python/") for p in python)
    host_tests = (
        "test_blender_integration.py",
        "test_godot_integration.py",
        "test_openscad_integration.py",
        "test_cross_dcc.py",
    )
    dcc = (
        full
        or (py_source and not windows_only)
        or any(
            p.endswith(host_tests)
            or p.endswith("conftest.py")
            or (p.startswith("examples/") and not p.startswith("examples/native_client/"))
            for p in code
        )
    )
    host = next(
        (
            name
            for name in ("blender", "godot", "openscad")
            if not full and code == [f"tests/python/integration/test_{name}_integration.py"]
        ),
        "all",
    )
    jobs = set()
    if extra:
        jobs.add("quick-checks")
    if crates & ISOLATED:
        jobs.add("rust-crates")
    if dcc:
        jobs.add("dcc")
    if site or (event == "push" and py_source):
        jobs.add("docs-build")
    if event != "push":
        if event == "pull_request":
            jobs.add("commitlint")
        if full or any(p.endswith((".py", ".pyi")) for p in code):
            jobs.add("codeql")
        if full or any(p.endswith(("Cargo.toml", "Cargo.lock")) for p in code):
            jobs.add("audit")
        if crates or python or gallery:
            jobs.add("quick-checks")
        if crates:
            jobs.add("clippy")
        if "auroraview" in crates:
            jobs.add("rust-tests")
        if root or any(p.startswith("benches/") for p in rust):
            jobs.add("benchmark")
        if cli:
            jobs.add("cli-build")
        if sdk:
            jobs.add("sdk-build")
        if gallery:
            jobs.update(("gallery-frontend", "gallery-e2e", "gallery-pack"))
        if root or python or sdk or dcc:
            jobs.add("pre-build")
        if root or py_source or sdk:
            jobs.add("wheel-build")
        if root or (python and host == "all"):
            jobs.add("python-tests")
        if root or py_source or any("dcc_mcp" in p for p in python):
            jobs.add("python37-test")
        if root or py_source or any("qt" in p for p in python):
            jobs.add("qt-tests")

    platforms = [WINDOWS] if windows_only else [LINUX, WINDOWS]
    if "pre-build" in jobs and not jobs & {"python-tests", "wheel-build"}:
        platforms = [LINUX]
    return {
        "jobs": sorted(jobs),
        "crates": sorted(crates),
        "extra_tests": sorted(extra),
        "host": host,
        "platforms": platforms,
        "python_matrix": python_matrix(platforms, not root and not py_source),
        "python": full or bool(python),
        "full": full,
    }


def main() -> None:
    if "GITHUB_EVENT_NAME" not in os.environ:
        print(json.dumps(plan(list_changed_files("origin/main")), indent=2))
        return
    event = os.environ["GITHUB_EVENT_NAME"]
    try:
        paths = changed_files(event, json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(
            f"::warning::Cannot determine changed paths ({type(exc).__name__}), selecting all checks"
        )
        paths = []
    result = plan(paths, event)
    print("Selected jobs:", ", ".join(result["jobs"]) or "repository links only")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        for name, value in result.items():
            encoded = value if isinstance(value, str) else json.dumps(value)
            print(f"{name}={encoded}", file=output)


if __name__ == "__main__":
    main()
