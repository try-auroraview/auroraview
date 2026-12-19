"""Offline checks for the external SDK release identity gate and assets fetcher."""

import base64
import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "sdk_release", Path(__file__).with_name("verify_sdk_release.py")
)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)

FETCH_SPEC = importlib.util.spec_from_file_location(
    "fetch_sdk_assets", Path(__file__).with_name("fetch_sdk_assets.py")
)
fetcher = importlib.util.module_from_spec(FETCH_SPEC)
FETCH_SPEC.loader.exec_module(fetcher)


def build_assets_tarball(entries: dict[str, bytes], *, prefix: str = "") -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, payload in entries.items():
            info = tarfile.TarInfo(name=f"{prefix}{name}")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


def complete_assets_map() -> dict[str, bytes]:
    return {name: f"// fixture for {name}\n".encode("utf-8") for name in fetcher.REQUIRED_ASSETS}


class SdkReleaseTests(unittest.TestCase):
    def package(self, **changes):
        metadata = {
            "name": release.PACKAGE,
            "version": "1.2.3",
            "repository": {"url": release.REPOSITORY},
        }
        metadata.update(changes)
        return metadata

    def test_independent_sdk_release_is_accepted(self):
        release.validate(self.package(), "1.2.3")

    def test_wrong_package_or_release_is_rejected(self):
        for metadata in (self.package(name="another-package"), self.package(version="1.2.4")):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                release.validate(metadata, "1.2.3")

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
            "predicate": {
                "buildDefinition": {
                    "externalParameters": {
                        "workflow": {
                            "repository": repository,
                            "path": ".github/workflows/release.yml",
                        }
                    }
                }
            }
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
        release.validate_audit(
            self.audit("https://github.com/try-auroraview/auroraview-web-sdk"), "1.2.3"
        )

    def test_missing_or_other_repository_provenance_fails(self):
        for report in ({}, self.audit("https://github.com/try-auroraview/auroraview")):
            with self.subTest(report=report), self.assertRaises(ValueError):
                release.validate_audit(report, "1.2.3")

    def test_invalid_signatures_fail_even_with_expected_provenance(self):
        report = self.audit("https://github.com/try-auroraview/auroraview-web-sdk")
        report["invalid"] = [{"name": release.PACKAGE}]
        with self.assertRaises(ValueError):
            release.validate_audit(report, "1.2.3")

    def test_committed_assets_checksum_pin_matches_version(self):
        version = (release.ROOT / ".auroraview-sdk-version").read_text(encoding="utf-8").strip()
        digest = release.validate_assets_pin(version)
        self.assertEqual(len(digest), 64)

    def test_mismatched_assets_checksum_pin_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            pin = Path(temporary) / "sdk-assets.sha256"
            pin.write_text("a" * 64 + "  sdk-assets-v9.9.9.tar.gz\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                release.validate_assets_pin("1.2.3", checksum_path=pin)


class SdkAssetsFetcherTests(unittest.TestCase):
    def test_verifies_both_remote_and_pinned_checksums(self):
        tarball = build_assets_tarball(complete_assets_map(), prefix="./")
        digest = hashlib.sha256(tarball).hexdigest()
        remote = f"{digest}  sdk-assets-v0.5.16.tar.gz\n"
        self.assertEqual(
            fetcher.verify_archive_checksum(tarball, remote, "0.5.16", digest),
            digest,
        )
        with self.assertRaises(ValueError):
            fetcher.verify_archive_checksum(tarball, remote, "0.5.16", "0" * 64)
        with self.assertRaises(ValueError):
            fetcher.verify_archive_checksum(
                tarball, "0" * 64 + "  sdk-assets-v0.5.16.tar.gz\n", "0.5.16", digest
            )

    def test_extracts_both_prefixed_and_unprefixed_tarballs(self):
        expected = complete_assets_map()
        for prefix in ("", "./"):
            with self.subTest(prefix=prefix):
                extracted = fetcher.extract_required_assets(
                    build_assets_tarball(expected, prefix=prefix)
                )
                self.assertEqual(extracted, expected)

    def test_rejects_missing_required_asset(self):
        partial = complete_assets_map()
        del partial["extensions/chrome_polyfill.js"]
        with self.assertRaisesRegex(ValueError, "extensions/chrome_polyfill.js"):
            fetcher.extract_required_assets(build_assets_tarball(partial))

    def test_rejects_path_traversal_and_symlinks(self):
        traversal = build_assets_tarball({"../escape.js": b"bad"})
        with self.assertRaisesRegex(ValueError, "Unsafe path"):
            fetcher.extract_required_assets(traversal)

        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            link = tarfile.TarInfo(name="core/event_bridge.js")
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            archive.addfile(link)
        with self.assertRaisesRegex(ValueError, "Symlink"):
            fetcher.extract_required_assets(buffer.getvalue())

    def test_vendor_and_verify_roundtrip_and_drift_detection(self):
        expected = complete_assets_map()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fetcher.vendor_assets(expected, root=root)
            fetcher.verify_vendored_assets(expected, root=root)

            ext_asset = root / "crates/auroraview-extensions/src/assets/js/chrome_polyfill.js"
            ext_asset.write_bytes(b"// tampered\n")
            with self.assertRaisesRegex(ValueError, "chrome_polyfill.js"):
                fetcher.verify_vendored_assets(expected, root=root)


if __name__ == "__main__":
    unittest.main()
