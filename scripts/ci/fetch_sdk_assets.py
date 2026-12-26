"""Fetch and verify pinned Web SDK inject scripts from auroraview-web-sdk."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPO = "try-auroraview/auroraview-web-sdk"
VERSION_FILE = Path(".auroraview-sdk-version")
PIN_FILE = Path(".auroraview-sdk-assets.json")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SHA256_LINE_RE = re.compile(r"^([0-9a-f]{64}) [ *](.+)$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
SHA512_RE = re.compile(r"^[0-9a-f]{128}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

REQUIRED_ASSETS = {
    "core/event_bridge.js": Path("crates/auroraview-core/src/assets/js/core/event_bridge.js"),
    "core/state_bridge.js": Path("crates/auroraview-core/src/assets/js/core/state_bridge.js"),
    "core/bridge_stub.js": Path("crates/auroraview-core/src/assets/js/core/bridge_stub.js"),
    "plugins/fs.js": Path("crates/auroraview-core/src/assets/js/plugins/fs.js"),
    "plugins/dialog.js": Path("crates/auroraview-core/src/assets/js/plugins/dialog.js"),
    "plugins/clipboard.js": Path("crates/auroraview-core/src/assets/js/plugins/clipboard.js"),
    "plugins/shell.js": Path("crates/auroraview-core/src/assets/js/plugins/shell.js"),
    "extensions/chrome_polyfill.js": Path(
        "crates/auroraview-extensions/src/assets/js/chrome_polyfill.js"
    ),
}


def archive_name(version: str) -> str:
    return f"sdk-assets-v{version}.tar.gz"


def validate_version(version: str) -> str:
    cleaned = version.strip()
    if not VERSION_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid Web SDK version: {version!r}")
    return cleaned


def validate_repo(repo: str) -> str:
    cleaned = repo.strip()
    if not REPO_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid GitHub repository slug: {repo!r}")
    return cleaned


def parse_checksum_file(content: str, expected_archive: str) -> str:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if len(lines) != 1:
        raise ValueError(
            f"Expected exactly 1 checksum line for {expected_archive}, got {len(lines)}"
        )
    match = SHA256_LINE_RE.fullmatch(lines[0])
    if not match:
        raise ValueError(f"Malformed SHA-256 checksum line: {lines[0]!r}")
    digest, filename = match.group(1), match.group(2).strip()
    if filename != expected_archive:
        raise ValueError(f"Checksum targets {filename!r}, expected {expected_archive!r}")
    return digest


def read_pinned_version(root: Path = ROOT) -> str:
    return validate_version((root / VERSION_FILE).read_text(encoding="utf-8"))


def read_pinned_checksum(version: str, root: Path = ROOT) -> str:
    pin_path = root / PIN_FILE
    if not pin_path.is_file():
        raise ValueError(f"Missing pinned SDK assets manifest: {pin_path}")
    data = json.loads(pin_path.read_text(encoding="utf-8"))
    digest = data.get("archive_sha256")
    if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
        raise ValueError(
            f"Invalid or missing archive_sha256 in {PIN_FILE.as_posix()} for v{version}"
        )
    return digest


def verify_archive_checksum(
    archive_bytes: bytes,
    remote_checksum_text: str,
    version: str,
    pinned_sha256: str | None,
) -> str:
    expected = archive_name(version)
    remote_sha256 = parse_checksum_file(remote_checksum_text, expected)
    actual_sha256 = hashlib.sha256(archive_bytes).hexdigest()
    if actual_sha256 != remote_sha256:
        raise ValueError(
            f"Remote checksum mismatch for {expected}: expected {remote_sha256}, got {actual_sha256}"
        )
    if pinned_sha256 is not None and actual_sha256 != pinned_sha256:
        raise ValueError(
            f"Pinned checksum mismatch for {expected}: pinned {pinned_sha256}, got {actual_sha256}"
        )
    return actual_sha256


def _normalize_member_name(name: str) -> str | None:
    if "\\" in name:
        raise ValueError(f"Backslash path not allowed in archive member: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe path in archive member: {name!r}")
    parts = [part for part in path.parts if part not in ("", ".")]
    if not parts:
        return None
    return "/".join(parts)


def extract_required_assets(archive_bytes: bytes) -> dict[str, bytes]:
    extracted: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as archive:
        for member in archive.getmembers():
            logical = _normalize_member_name(member.name)
            if member.issym() or member.islnk():
                raise ValueError(
                    f"Symlink/hardlink not allowed in SDK assets archive: {member.name!r}"
                )
            if not member.isfile() or logical is None:
                continue
            if logical not in REQUIRED_ASSETS:
                continue
            if logical in extracted:
                raise ValueError(f"Duplicate archive entry for {logical!r}")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"Unable to read archive member: {member.name!r}")
            payload = stream.read()
            if not payload:
                raise ValueError(f"Empty SDK asset in archive: {logical!r}")
            extracted[logical] = payload

    missing = sorted(set(REQUIRED_ASSETS) - set(extracted))
    if missing:
        raise ValueError(f"Missing required SDK assets in archive: {', '.join(missing)}")
    return extracted


def _write_atomic(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".sdk-asset-", dir=target.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temp_path, target)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def vendor_assets(assets: dict[str, bytes], root: Path = ROOT) -> None:
    for logical, rel_dest in REQUIRED_ASSETS.items():
        if logical not in assets:
            raise ValueError(f"Missing asset payload for {logical!r}")
        _write_atomic(root / rel_dest, assets[logical])


def verify_vendored_assets(assets: dict[str, bytes], root: Path = ROOT) -> None:
    mismatches: list[str] = []
    for logical, rel_dest in REQUIRED_ASSETS.items():
        dest = root / rel_dest
        if not dest.is_file():
            mismatches.append(f"missing {rel_dest.as_posix()}")
            continue
        if dest.read_bytes() != assets[logical]:
            mismatches.append(f"drift in {rel_dest.as_posix()}")
    if mismatches:
        raise ValueError(
            "Vendored SDK assets do not match pinned release: " + "; ".join(mismatches)
        )


def download_bytes(url: str, retries: int = 3, timeout: int = 30) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(f"Refusing non-HTTPS URL: {url!r}")
    last_error: Exception | None = None
    headers = {"User-Agent": "auroraview-sdk-assets-fetcher"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(2 * attempt)
    raise RuntimeError(f"Failed to download {url} after {retries} attempts: {last_error}")


def release_urls(repo: str, version: str) -> tuple[str, str]:
    archive = archive_name(version)
    base = f"https://github.com/{repo}/releases/download/sdk-v{version}/{archive}"
    return base, f"{base}.sha256"


def resolve_release_commit(repo: str, version: str) -> str:
    ref_url = f"https://api.github.com/repos/{repo}/git/ref/tags/sdk-v{version}"
    ref = json.loads(download_bytes(ref_url).decode("utf-8"))
    obj = ref["object"]
    if obj.get("type") == "tag":
        tag = json.loads(download_bytes(obj["url"]).decode("utf-8"))
        sha = tag["object"]["sha"]
    else:
        sha = obj["sha"]
    if not isinstance(sha, str) or not COMMIT_RE.fullmatch(sha):
        raise ValueError(f"Invalid release commit SHA for sdk-v{version}: {sha!r}")
    return sha


def resolve_npm_sha512(version: str) -> str:
    meta_url = f"https://registry.npmjs.org/@auroraview%2fsdk/{version}"
    meta = json.loads(download_bytes(meta_url).decode("utf-8"))
    integrity = meta.get("dist", {}).get("integrity", "")
    if not isinstance(integrity, str) or not integrity.startswith("sha512-"):
        raise ValueError(f"Missing sha512 integrity in npm metadata for @auroraview/sdk@{version}")
    digest = base64.b64decode(integrity[len("sha512-") :], validate=True).hex()
    if not SHA512_RE.fullmatch(digest):
        raise ValueError(f"Invalid decoded npm sha512 for @auroraview/sdk@{version}")
    return digest


def run(
    *,
    root: Path = ROOT,
    version: str | None = None,
    repo: str | None = None,
    commit: str | None = None,
    npm_sha512: str | None = None,
    write_pin: bool = False,
    verify_only: bool = False,
) -> str:
    if write_pin and verify_only:
        raise ValueError("--write-pin and --verify-only are mutually exclusive")

    resolved_repo = validate_repo(repo or os.environ.get("AURORAVIEW_SDK_REPO") or DEFAULT_REPO)
    env_version = os.environ.get("AURORAVIEW_SDK_ASSETS_VERSION")
    resolved_version = validate_version(version or env_version or read_pinned_version(root))

    pinned_sha256: str | None = None
    if not write_pin:
        pinned_sha256 = read_pinned_checksum(resolved_version, root)

    archive_url, checksum_url = release_urls(resolved_repo, resolved_version)
    print(f"Fetching SDK inject assets {resolved_version} from {resolved_repo}")
    archive_bytes = download_bytes(archive_url)
    remote_checksum_text = download_bytes(checksum_url).decode("utf-8")

    digest = verify_archive_checksum(
        archive_bytes,
        remote_checksum_text,
        resolved_version,
        pinned_sha256,
    )
    print(f"Checksum verified for {archive_name(resolved_version)} ({digest})")

    assets = extract_required_assets(archive_bytes)
    if verify_only:
        verify_vendored_assets(assets, root)
        print("Verified all 8 vendored SDK inject assets match the pinned release byte-for-byte.")
        return digest

    vendor_assets(assets, root)
    if write_pin:
        resolved_commit = commit or resolve_release_commit(resolved_repo, resolved_version)
        resolved_npm_sha512 = npm_sha512 or resolve_npm_sha512(resolved_version)
        if not COMMIT_RE.fullmatch(resolved_commit):
            raise ValueError(f"Invalid commit SHA: {resolved_commit!r}")
        if not SHA512_RE.fullmatch(resolved_npm_sha512):
            raise ValueError(f"Invalid npm SHA-512 digest: {resolved_npm_sha512!r}")
        pin_payload = {
            "commit": resolved_commit,
            "archive_sha256": digest,
            "npm_sha512": resolved_npm_sha512,
        }
        _write_atomic(root / VERSION_FILE, f"{resolved_version}\n".encode("utf-8"))
        _write_atomic(
            root / PIN_FILE,
            (json.dumps(pin_payload, indent=2) + "\n").encode("utf-8"),
        )
        print(
            f"Updated {VERSION_FILE.as_posix()} and {PIN_FILE.as_posix()} for v{resolved_version}"
        )

    print(f"Vendored SDK assets {resolved_version} into:")
    print(f"  {(root / 'crates/auroraview-core/src/assets/js/core').as_posix()}/")
    print(f"  {(root / 'crates/auroraview-core/src/assets/js/plugins').as_posix()}/")
    print(f"  {(root / 'crates/auroraview-extensions/src/assets/js').as_posix()}/")
    return digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", help="Override pinned Web SDK version")
    parser.add_argument("--repo", help="Override GitHub repository slug")
    parser.add_argument("--commit", help="Override release commit SHA when using --write-pin")
    parser.add_argument("--npm-sha512", help="Override npm tarball SHA-512 when using --write-pin")
    parser.add_argument(
        "--write-pin",
        action="store_true",
        help="Update .auroraview-sdk-version and .auroraview-sdk-assets.json from verified release",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify committed vendored assets match the pinned release without modifying files",
    )
    args = parser.parse_args(argv)
    run(
        version=args.version,
        repo=args.repo,
        commit=args.commit,
        npm_sha512=args.npm_sha512,
        write_pin=args.write_pin,
        verify_only=args.verify_only,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
