"""Offline checks for Web SDK release identity, embedded assets, and assets fetcher."""

import base64
import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = _load("sdk_release", "verify_sdk_release.py")
fetcher = _load("fetch_sdk_assets", "fetch_sdk_assets.py")


def _make_archive(entries: dict[str, bytes], symlinks: dict[str, str] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as archive:
        for name, data in entries.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        for name, target in (symlinks or {}).items():
            info = tarfile.TarInfo(name=name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            archive.addfile(info)
    return buf.getvalue()


class SdkReleaseTests(unittest.TestCase):
    pin = {"commit": "a" * 40, "npm_sha512": "b" * 128}

    def package(self, **changes):
        metadata = {
            "name": release.PACKAGE,
            "version": "1.2.3",
            "repository": {"url": release.REPOSITORY},
            "exports": dict.fromkeys(release.REQUIRED_EXPORTS, "./dist/index.js"),
        }
        metadata.update(changes)
        return metadata

    def test_independent_sdk_release_is_accepted(self):
        release.validate(self.package(), "1.2.3")

    def test_wrong_package_or_release_is_rejected(self):
        for metadata in (self.package(name="another-package"), self.package(version="1.2.4")):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                release.validate(metadata, "1.2.3")

    def test_missing_required_export_is_rejected(self):
        exports = {key: "./dist/index.js" for key in release.REQUIRED_EXPORTS if key != "./browser"}
        with self.assertRaisesRegex(ValueError, "required exports"):
            release.validate(self.package(exports=exports), "1.2.3")

    def test_legacy_core_publisher_and_missing_identity_are_rejected(self):
        for repository in (
            {"url": "git+https://github.com/try-auroraview/auroraview.git"},
            {},
            "https://github.com/try-auroraview/auroraview-web-sdk",
        ):
            with self.subTest(repository=repository), self.assertRaises(ValueError):
                release.validate(self.package(repository=repository), "1.2.3")

    def audit(self, repository):
        statement = {
            "subject": [{"digest": {"sha512": self.pin["npm_sha512"]}}],
            "predicate": {
                "buildDefinition": {
                    "resolvedDependencies": [
                        {
                            "uri": f"git+{repository}@refs/heads/main",
                            "digest": {"gitCommit": self.pin["commit"]},
                        }
                    ],
                    "externalParameters": {
                        "workflow": {
                            "ref": "refs/heads/main",
                            "repository": repository,
                            "path": ".github/workflows/release.yml",
                        }
                    },
                }
            },
        }
        return {
            "verified": [
                {
                    "name": release.PACKAGE,
                    "version": "1.2.3",
                    "attestationBundles": [
                        {
                            "predicateType": release.PROVENANCE,
                            "bundle": {
                                "dsseEnvelope": {
                                    "payload": base64.b64encode(
                                        json.dumps(statement).encode()
                                    ).decode()
                                }
                            },
                        }
                    ],
                }
            ]
        }

    def test_verified_provenance_from_sdk_workflow_is_accepted(self):
        release.validate_audit(self.audit(release.URL), "1.2.3", self.pin)

    def test_another_commit_or_archive_is_rejected_even_from_the_sdk_workflow(self):
        for key in self.pin:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "provenance"):
                release.validate_audit(self.audit(release.URL), "1.2.3", {**self.pin, key: "other"})

    def test_missing_or_other_repository_provenance_fails(self):
        for report in ({}, self.audit("https://github.com/try-auroraview/auroraview")):
            with self.subTest(report=report), self.assertRaises(ValueError):
                release.validate_audit(report, "1.2.3", self.pin)

    def test_invalid_signatures_fail_even_with_expected_provenance(self):
        report = self.audit("https://github.com/try-auroraview/auroraview-web-sdk")
        report["invalid"] = [{"name": release.PACKAGE}]
        with self.assertRaises(ValueError):
            release.validate_audit(report, "1.2.3", self.pin)


class SdkAssetTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name, relative in release.ASSETS.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())

    def archive(self, extra=None, omit=None):
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w:gz") as archive:
            for directory in (".", "./core", "./plugins", "./extensions"):
                member = tarfile.TarInfo(directory)
                member.type = tarfile.DIRTYPE
                archive.addfile(member)
            for name in release.ASSETS:
                if name != omit:
                    data = name.encode()
                    member = tarfile.TarInfo("./" + name)
                    member.size = len(data)
                    archive.addfile(member, io.BytesIO(data))
            if extra:
                data = extra.name.encode()
                if extra.isfile():
                    extra.size = len(data)
                archive.addfile(extra, io.BytesIO(data))
        return output.getvalue()

    def verify(self, data):
        release.verify_assets(data, hashlib.sha256(data).hexdigest(), self.root)

    def test_release_layout_matches_all_eight_inputs(self):
        self.assertEqual(len(release.ASSETS), 8)
        self.verify(self.archive())

    def test_corrupt_archive_fails_before_unpacking(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            release.verify_assets(b"corrupt", "0" * 64, self.root)

    def test_missing_duplicate_unexpected_and_link_entries_are_rejected(self):
        name = "core/event_bridge.js"
        link = tarfile.TarInfo(name)
        link.type = tarfile.SYMTYPE
        link.linkname = "bridge_stub.js"
        with self.assertRaisesRegex(ValueError, "Missing Web SDK scripts"):
            self.verify(self.archive(omit=name))
        for extra in (
            tarfile.TarInfo(name),
            tarfile.TarInfo("../outside.js"),
            tarfile.TarInfo("core/extra.js"),
            link,
        ):
            data = self.archive(extra, omit=name if extra.issym() else None)
            with self.subTest(entry=extra.name), self.assertRaisesRegex(ValueError, "Invalid"):
                self.verify(data)

    def test_drift_fails_without_overwriting_the_checkout(self):
        path = self.root / "crates/auroraview-extensions/src/assets/js/chrome_polyfill.js"
        path.write_bytes(b"local changes")
        with self.assertRaisesRegex(ValueError, "chrome_polyfill"):
            self.verify(self.archive())
        self.assertEqual(path.read_bytes(), b"local changes")

    def test_offline_tampering_fails_before_any_subprocess(self):
        data = self.archive()
        (self.root / "sdk-assets-v1.2.3.tar.gz").write_bytes(data)
        (self.root / "auroraview-sdk-1.2.3.tgz").write_bytes(b"modified")
        pin = {"archive_sha256": hashlib.sha256(data).hexdigest(), "npm_sha512": "0" * 128}
        with patch.object(release.subprocess, "run") as run, patch.object(release, "verify_assets"):
            with self.assertRaisesRegex(ValueError, "SHA-512"):
                release.consume(self.root, "1.2.3", pin, self.root)
            run.assert_not_called()

    def test_dist_requires_identical_file_sets_and_contents(self):
        local = self.root / "local"
        installed = self.root / "installed"
        installed.mkdir()
        (installed / "index.cjs").write_bytes(b"client")
        with self.assertRaisesRegex(ValueError, "Missing SDK dist directory"):
            release.compare_dist(local, installed)
        local.mkdir()
        with self.assertRaisesRegex(ValueError, "index.cjs"):
            release.compare_dist(local, installed)
        (local / "index.cjs").write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "index.cjs"):
            release.compare_dist(local, installed)
        (local / "index.cjs").write_bytes(b"client")
        release.compare_dist(local, installed)
        (local / "stale.js").touch()
        with self.assertRaisesRegex(ValueError, "stale.js"):
            release.compare_dist(local, installed)


class FetchSdkAssetsTests(unittest.TestCase):
    def _sample_entries(self) -> dict[str, bytes]:
        return {
            f"./{logical}": f"// {logical}\n".encode("utf-8") for logical in fetcher.REQUIRED_ASSETS
        }

    def test_verify_archive_checksum_enforces_remote_and_pinned_match(self):
        archive = _make_archive(self._sample_entries())
        digest = hashlib.sha256(archive).hexdigest()
        checksum_text = f"{digest}  sdk-assets-v0.5.16.tar.gz\n"
        self.assertEqual(
            fetcher.verify_archive_checksum(archive, checksum_text, "0.5.16", digest),
            digest,
        )
        with self.assertRaises(ValueError):
            fetcher.verify_archive_checksum(archive, checksum_text, "0.5.16", "0" * 64)
        with self.assertRaises(ValueError):
            fetcher.verify_archive_checksum(
                archive, f"{'f' * 64}  sdk-assets-v0.5.16.tar.gz\n", "0.5.16", None
            )

    def test_read_pinned_checksum_uses_json_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            digest = "a" * 64
            (root / fetcher.PIN_FILE).write_text(
                json.dumps({"commit": "b" * 40, "archive_sha256": digest, "npm_sha512": "c" * 128}),
                encoding="utf-8",
            )
            self.assertEqual(fetcher.read_pinned_checksum("0.5.16", root), digest)

    def test_extract_required_assets_rejects_traversal_symlinks_and_missing(self):
        with self.assertRaises(ValueError):
            fetcher.extract_required_assets(_make_archive({"../escape.js": b"bad"}))
        with self.assertRaises(ValueError):
            fetcher.extract_required_assets(
                _make_archive(
                    self._sample_entries(),
                    symlinks={"./core/evil.js": "/etc/passwd"},
                )
            )
        incomplete = self._sample_entries()
        incomplete.pop("./extensions/chrome_polyfill.js")
        with self.assertRaises(ValueError):
            fetcher.extract_required_assets(_make_archive(incomplete))

    def test_vendor_and_verify_roundtrip(self):
        archive = _make_archive(self._sample_entries())
        assets = fetcher.extract_required_assets(archive)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fetcher.vendor_assets(assets, root)
            fetcher.verify_vendored_assets(assets, root)
            polyfill = root / "crates/auroraview-extensions/src/assets/js/chrome_polyfill.js"
            polyfill.write_bytes(b"// tampered\n")
            with self.assertRaises(ValueError):
                fetcher.verify_vendored_assets(assets, root)

    def test_write_pin_updates_version_and_json_manifest(self):
        archive = _make_archive(self._sample_entries())
        digest = hashlib.sha256(archive).hexdigest()
        checksum_text = f"{digest}  sdk-assets-v0.5.17.tar.gz\n".encode("utf-8")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(fetcher, "download_bytes", side_effect=[archive, checksum_text]):
                fetcher.run(
                    root=root,
                    version="0.5.17",
                    commit="a" * 40,
                    npm_sha512="b" * 128,
                    write_pin=True,
                )
            self.assertEqual((root / ".auroraview-sdk-version").read_text().strip(), "0.5.17")
            pin = json.loads((root / ".auroraview-sdk-assets.json").read_text())
            self.assertEqual(
                pin,
                {
                    "commit": "a" * 40,
                    "archive_sha256": digest,
                    "npm_sha512": "b" * 128,
                },
            )


if __name__ == "__main__":
    unittest.main()
