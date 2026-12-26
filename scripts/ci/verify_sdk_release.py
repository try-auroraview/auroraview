"""Verify the independently published Web SDK without npm write credentials."""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "@auroraview/sdk"
REPO = "try-auroraview/auroraview-web-sdk"
URL = "https://github.com/" + REPO
REPOSITORY = "git+" + URL + ".git"
REGISTRY = "https://registry.npmjs.org/"
NODE_VERSION = "24.22.3"
PROVENANCE = "https://slsa.dev/provenance/v1"
CONSUMER = Path(__file__).with_name("check_sdk_consumer.mjs")
BROWSER = Path("dist/auroraview.js")
EXPORTS = {".", "./react", "./vue", "./browser", "./inject/event-bridge"}
CORE = Path("crates/auroraview-core/src/assets/js")
ASSETS = {
    "core/bridge_stub.js": CORE / "core/bridge_stub.js",
    "core/event_bridge.js": CORE / "core/event_bridge.js",
    "core/state_bridge.js": CORE / "core/state_bridge.js",
    "plugins/clipboard.js": CORE / "plugins/clipboard.js",
    "plugins/dialog.js": CORE / "plugins/dialog.js",
    "plugins/fs.js": CORE / "plugins/fs.js",
    "plugins/shell.js": CORE / "plugins/shell.js",
    "extensions/chrome_polyfill.js": Path(
        "crates/auroraview-extensions/src/assets/js/chrome_polyfill.js"
    ),
}


def verify_assets(data, expected_sha256, root=ROOT):
    """Compare the release in memory. Never unpack over the Rust inputs."""
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("Web SDK injection archive SHA-256 mismatch")
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            # The release workflow runs tar -C assets . (including ./ prefixes).
            name = member.name[2:] if member.name.startswith("./") else member.name
            if member.isdir() and name in {".", "core", "plugins", "extensions"}:
                continue
            if not member.isfile() or name not in ASSETS or name in seen or not member.size:
                raise ValueError(f"Invalid Web SDK archive entry: {member.name}")
            with archive.extractfile(member) as script:
                if script.read() != (root / ASSETS[name]).read_bytes():
                    raise ValueError(f"Embedded Web SDK script differs: {ASSETS[name]}")
            seen.add(name)
    missing = ASSETS.keys() - seen
    if missing:
        raise ValueError(f"Missing Web SDK scripts: {', '.join(sorted(missing))}")


def compare_dist(local, installed):
    """Optionally compare the independent SDK build, including typings and maps."""

    def files(directory):
        return {path.relative_to(directory) for path in directory.rglob("*") if path.is_file()}

    expected = files(installed)
    if not expected or not local.is_dir():
        raise ValueError("Missing SDK dist directory for comparison.")
    actual = files(local)
    differences = expected ^ actual
    for name in expected & actual:
        if (local / name).read_bytes() != (installed / name).read_bytes():
            differences.add(name)
    if differences:
        raise ValueError(f"Web SDK dist differs: {', '.join(sorted(map(str, differences)))}")
    print(f"Matched all {len(expected)} SDK dist files", flush=True)


def validate(metadata, version):
    """Reject another package, version or publisher repository after installation."""
    if metadata.get("name") != PACKAGE or metadata.get("version") != version:
        raise ValueError("Installed Web SDK does not match the pinned npm release")
    repository = metadata.get("repository", {})
    if not isinstance(repository, dict) or repository.get("url") != REPOSITORY:
        raise ValueError("Web SDK must be published from auroraview-web-sdk")
    exports = metadata.get("exports", {})
    if not isinstance(exports, dict) or not EXPORTS.issubset(exports):
        raise ValueError("Missing required Web SDK exports")
    for entry in (".", "./react", "./vue"):
        conditions = exports[entry]
        if not isinstance(conditions, dict) or not {"types", "import", "require"}.issubset(
            conditions
        ):
            raise ValueError(f"Missing Web SDK type or module export for {entry}")
    if exports["./browser"] != "./" + BROWSER.as_posix():
        raise ValueError("Unexpected browser SDK export")
    if exports["./inject/event-bridge"] != "./dist/inject/event_bridge.js":
        raise ValueError("Unexpected event bridge export")


def verify_install(root, installed, pin, offline):
    """Check the exact npm archive and browser input before executing any JS."""
    if not offline:
        lock = json.loads((root / "package-lock.json").read_text(encoding="utf-8"))
        dependency = lock["packages"]["node_modules/" + PACKAGE]
        expected = "sha512-" + base64.b64encode(bytes.fromhex(pin["npm_sha512"])).decode()
        if dependency.get("integrity") != expected:
            raise ValueError("Installed SDK does not match the pinned npm archive")
    browser = (installed / BROWSER).read_bytes()
    if hashlib.sha256(browser).hexdigest() != pin["browser_sha256"]:
        raise ValueError("Web SDK browser SHA-256 mismatch")
    return browser


def stage_browser(browser, output):
    """Write only the verified browser export, atomically and after all checks."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        temporary = Path(staging) / output.name
        temporary.write_bytes(browser)
        temporary.replace(output)
    print(f"Verified browser SDK ready at {output}")


def validate_audit(report, version, pin):
    """Require npm-verified provenance from the independent release workflow."""
    if report.get("invalid") or report.get("missing"):
        raise ValueError("Web SDK has invalid or missing npm signatures")
    for package in report.get("verified", []):
        if package.get("name") != PACKAGE or package.get("version") != version:
            continue
        for attestation in package.get("attestationBundles", []):
            if attestation.get("predicateType") != PROVENANCE:
                continue
            statement = json.loads(
                base64.b64decode(attestation["bundle"]["dsseEnvelope"]["payload"], validate=True)
            )
            build = statement["predicate"]["buildDefinition"]
            workflow = build["externalParameters"]["workflow"]
            if (
                workflow.get("repository") == URL
                and workflow.get("path") == ".github/workflows/release.yml"
                and any(
                    dep.get("uri") == f"git+{URL}@{workflow.get('ref')}"
                    and dep.get("digest", {}).get("gitCommit") == pin["commit"]
                    for dep in build.get("resolvedDependencies", [])
                )
                and any(
                    item.get("digest", {}).get("sha512") == pin["npm_sha512"]
                    for item in statement.get("subject", [])
                )
            ):
                return
    raise ValueError("No verified Web SDK provenance for the pinned commit and npm archive")


def prepare(root, version, pin, offline):
    """Verify the embedded scripts and select the npm install source."""
    archive = f"sdk-assets-v{version}.tar.gz"
    if offline is None:
        subprocess.run(
            [
                "vx",
                "gh",
                "release",
                "download",
                f"sdk-v{version}",
                "--repo",
                REPO,
                "--pattern",
                archive,
                "--dir",
                str(root),
            ],
            check=True,
            timeout=120,
        )
    verify_assets(((offline or root) / archive).read_bytes(), pin["archive_sha256"])
    print(f"Matched all {len(ASSETS)} embedded scripts against {archive}", flush=True)
    if offline is None:
        return version
    data = (offline / f"auroraview-sdk-{version}.tgz").read_bytes()
    if hashlib.sha512(data).hexdigest() != pin["npm_sha512"]:
        raise ValueError("Web SDK npm archive SHA-512 mismatch")
    (root / "sdk.tgz").write_bytes(data)
    return "file:./sdk.tgz"


def install(root, dependency, npm, environment, offline):
    (root / "package.json").write_text(
        json.dumps({"private": True, "dependencies": {PACKAGE: dependency}}), encoding="utf-8"
    )
    config = root / ".npmrc"
    config.write_text(
        "registry=" + REGISTRY + "\n@auroraview:registry=" + REGISTRY + "\n", encoding="utf-8"
    )
    environment["NPM_CONFIG_USERCONFIG"] = str(config)
    flags = ["--ignore-scripts", "--no-audit", "--no-fund", "--omit=optional"]
    if offline:
        flags.append("--offline")
    subprocess.run(
        npm + ["install"] + flags + ["--registry", REGISTRY],
        cwd=root,
        env=environment,
        check=True,
        timeout=240,
    )


def consume(root, version, pin, offline, compare=None, browser_out=None):
    dependency = prepare(root, version, pin, offline)
    environment = os.environ.copy()
    for key in ("NODE_AUTH_TOKEN", "NPM_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "NODE_PATH"):
        environment.pop(key, None)
    vx = ["vx"] if offline is None else ["vx", "--cache-mode", "offline"]
    npm = vx + ["npm@" + NODE_VERSION]
    install(root, dependency, npm, environment, offline is not None)
    if offline is None:
        audited = subprocess.run(
            npm
            + ["audit", "signatures", "--json", "--include-attestations", "--registry", REGISTRY],
            cwd=root,
            env=environment,
            check=True,
            timeout=240,
            capture_output=True,
            text=True,
        )
        validate_audit(json.loads(audited.stdout), version, pin)
        print("npm registry signatures and provenance attestations verified")
    else:
        print("Offline verification uses pinned digests only. npm signatures were not rechecked.")

    installed = root / "node_modules" / PACKAGE
    metadata = json.loads((installed / "package.json").read_text(encoding="utf-8"))
    validate(metadata, version)
    browser = verify_install(root, installed, pin, offline is not None)
    if compare is not None:
        compare_dist(compare, installed / "dist")
    shutil.copyfile(CONSUMER, root / "consumer.mjs")
    # The Rust injection artifact has an extra wrapper. Exercise both forms
    # with the same installed client in fresh processes to isolate singletons.
    shutil.copyfile(ROOT / ASSETS["core/event_bridge.js"], root / "core-bridge.js")
    for bridge in ("npm", "core"):
        subprocess.run(
            vx + ["node@" + NODE_VERSION, "consumer.mjs", bridge],
            cwd=root,
            env=environment,
            check=True,
            timeout=60,
        )
    if browser_out is not None:
        stage_browser(browser, browser_out)
    print(f"Verified {PACKAGE}@{version} from {REPOSITORY}")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", type=Path, help="directory with both pinned release archives")
    parser.add_argument(
        "--compare-dist", type=Path, help="dist directory from the independent Web SDK checkout"
    )
    parser.add_argument(
        "--browser-out", type=Path, help="stage the verified browser export for offline clients"
    )
    args = parser.parse_args()
    version = (ROOT / ".auroraview-sdk-version").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version):
        raise ValueError("Invalid pinned Web SDK version")
    pin = json.loads((ROOT / ".auroraview-sdk-assets.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="auroraview-sdk-release-") as temporary:
        consume(Path(temporary), version, pin, args.offline, args.compare_dist, args.browser_out)


if __name__ == "__main__":
    run()
