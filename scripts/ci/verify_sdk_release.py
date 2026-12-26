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
CONSUMER_SCRIPT = Path(__file__).with_name("check_sdk_consumer.mjs")
PIN_FILE = ROOT / ".auroraview-sdk-assets.json"
PACKAGE = "@auroraview/sdk"
REPO = "try-auroraview/auroraview-web-sdk"
URL = "https://github.com/" + REPO
REPOSITORY = "git+" + URL + ".git"
REGISTRY = "https://registry.npmjs.org/"
NODE_VERSION = "24.22.3"
PROVENANCE = "https://slsa.dev/provenance/v1"
REQUIRED_EXPORTS = (".", "./browser", "./inject/event-bridge", "./react", "./vue")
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
    """Optionally compare an external SDK dist directory, including typings and maps."""

    def files(directory):
        return {path.relative_to(directory) for path in directory.rglob("*") if path.is_file()}

    expected = files(installed)
    if not expected or not local.is_dir():
        raise ValueError(f"Missing SDK dist directory: {local}")
    actual = files(local)
    differences = expected ^ actual
    for name in expected & actual:
        if (local / name).read_bytes() != (installed / name).read_bytes():
            differences.add(name)
    if differences:
        raise ValueError(f"Web SDK dist differs: {', '.join(sorted(map(str, differences)))}")
    print(f"Matched all {len(expected)} SDK dist files", flush=True)


def validate(metadata, version):
    """Reject another package, version, publisher repository, or missing public exports."""
    if metadata.get("name") != PACKAGE or metadata.get("version") != version:
        raise ValueError("Installed Web SDK does not match the pinned npm release")
    repository = metadata.get("repository", {})
    if not isinstance(repository, dict) or repository.get("url") != REPOSITORY:
        raise ValueError("Web SDK must be published from auroraview-web-sdk")
    exports = metadata.get("exports")
    if exports is not None:
        if not isinstance(exports, dict):
            raise ValueError("Published Web SDK exports field must be an object")
        missing = [subpath for subpath in REQUIRED_EXPORTS if subpath not in exports]
        if missing:
            raise ValueError(f"Published Web SDK is missing required exports: {', '.join(missing)}")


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


def consume(root, version, pin, offline, compare_dist_dir=None):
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
    if not isinstance(metadata.get("exports"), dict):
        raise ValueError("Published Web SDK package.json is missing exports")
    validate(metadata, version)
    if compare_dist_dir is not None:
        compare_dist(compare_dist_dir, installed / "dist")
    shutil.copyfile(CONSUMER_SCRIPT, root / "consumer.mjs")
    subprocess.run(
        vx + ["node@" + NODE_VERSION, "consumer.mjs"],
        cwd=root,
        env=environment,
        check=True,
        timeout=60,
    )
    print(f"Verified {PACKAGE}@{version} from {REPOSITORY}")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", type=Path, help="directory with both pinned release archives")
    parser.add_argument(
        "--compare-dist",
        type=Path,
        help="optional external SDK dist directory to compare byte for byte",
    )
    args = parser.parse_args()
    version = (ROOT / ".auroraview-sdk-version").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version):
        raise ValueError("Invalid pinned Web SDK version")
    pin = json.loads(PIN_FILE.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="auroraview-sdk-release-") as temporary:
        consume(Path(temporary), version, pin, args.offline, args.compare_dist)


if __name__ == "__main__":
    run()
