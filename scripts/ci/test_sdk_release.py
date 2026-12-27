"""Offline checks for Web SDK release identity and embedded assets."""

import base64
import hashlib
import importlib.util
import io
import json
import re
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "sdk_release", Path(__file__).with_name("verify_sdk_release.py")
)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


class SdkReleaseTests(unittest.TestCase):
    pin = {"commit": "a" * 40, "npm_sha512": "b" * 128}

    def package(self, **changes):
        metadata = {
            "name": release.PACKAGE,
            "version": "1.2.3",
            "repository": {"url": release.REPOSITORY},
            "exports": {
                **{
                    path: {
                        "types": f"./dist/{name}.d.ts",
                        "import": f"./dist/{name}.js",
                        "require": f"./dist/{name}.cjs",
                    }
                    for path, name in ((".", "index"), ("./react", "react"), ("./vue", "vue"))
                },
                "./browser": "./dist/auroraview.js",
                "./inject/event-bridge": "./dist/inject/event_bridge.js",
            },
        }
        metadata.update(changes)
        return metadata

    def test_independent_sdk_release_is_accepted(self):
        release.validate(self.package(), "1.2.3")

    def test_required_public_exports(self):
        for key in release.EXPORTS:
            metadata = self.package()
            del metadata["exports"][key]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "exports"):
                release.validate(metadata, "1.2.3")

    def test_script_exports_must_point_to_the_verified_files(self):
        for key in ("./browser", "./inject/event-bridge"):
            metadata = self.package()
            metadata["exports"][key] = "./dist/unverified.js"
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "export"):
                release.validate(metadata, "1.2.3")

    def test_frontend_entries_keep_typings_and_both_module_formats(self):
        for entry in (".", "./react", "./vue"):
            for kind in ("types", "import", "require"):
                metadata = self.package()
                del metadata["exports"][entry][kind]
                with self.subTest(entry=entry, kind=kind), self.assertRaisesRegex(
                    ValueError, "type or module export"
                ):
                    release.validate(metadata, "1.2.3")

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

    def test_staged_browser_contains_only_the_verified_script(self):
        target = self.root / "target/web-sdk/auroraview.js"
        release.stage_browser(b"old", target)
        release.stage_browser(b"browser", target)
        self.assertEqual(target.read_bytes(), b"browser")
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_npm_install_requires_exact_archive_and_browser(self):
        installed = self.root / "node_modules/@auroraview/sdk"
        browser = installed / release.BROWSER
        browser.parent.mkdir(parents=True)
        browser.write_bytes(b"tampered")
        pin = {"npm_sha512": "a" * 128, "browser_sha256": hashlib.sha256(b"js").hexdigest()}
        dependency = {"integrity": "sha512-unexpected"}
        lock = {"packages": {"node_modules/@auroraview/sdk": dependency}}
        lockfile = self.root / "package-lock.json"
        lockfile.write_text(json.dumps(lock))
        with self.assertRaisesRegex(ValueError, "npm archive"):
            release.verify_install(self.root, installed, pin, False)
        dependency["integrity"] = (
            "sha512-" + base64.b64encode(bytes.fromhex(pin["npm_sha512"])).decode()
        )
        lockfile.write_text(json.dumps(lock))
        for offline in (False, True):
            with self.subTest(offline=offline), self.assertRaisesRegex(
                ValueError, "browser SHA-256"
            ):
                release.verify_install(self.root, installed, pin, offline)

    def test_dist_requires_identical_file_sets_and_contents(self):
        local = self.root / "local"
        installed = self.root / "installed"
        installed.mkdir()
        (installed / "index.cjs").write_bytes(b"client")
        with self.assertRaisesRegex(ValueError, "Missing SDK dist"):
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

    def test_window_drag_and_resize_match_desktop_ipc_handler(self):
        bridge = (
            release.ROOT / "crates/auroraview-core/src/assets/js/core/event_bridge.js"
        ).read_text(encoding="utf-8")
        handler = (release.ROOT / "src/webview/desktop/webview_builder.rs").read_text(
            encoding="utf-8"
        )
        match = re.search(r"startDrag:\s*function\s*\(\)\s*\{", bridge)
        self.assertIsNotNone(match)
        depth = 1
        end = match.end()
        while depth > 0 and end < len(bridge):
            if bridge[end] == "{":
                depth += 1
            elif bridge[end] == "}":
                depth -= 1
            end += 1
        self.assertEqual(depth, 0)
        body = bridge[match.end() : end - 1]
        uses_parsed_window_cmd = (
            "IpcMessageHandler::parse(body_str)" in handler
            and "parsed.as_window_command()" in handler
            and "UserEvent::WindowCommand(cmd)" in handler
        )
        if 'command("window.start_drag")' in body:
            if not uses_parsed_window_cmd:
                self.assertIn('msg_type == "command"', handler)
                self.assertIn('"window.start_drag"', handler)
        elif 'action: "drag_window"' in body:
            self.assertIn('msg_type == "__internal"', handler)
            self.assertIn('action == "drag_window"', handler)
        else:
            self.fail("Unrecognized startDrag IPC protocol in event_bridge.js")
        if 'command("window.start_resize"' in bridge:
            if not uses_parsed_window_cmd:
                self.assertIn('msg_type == "command"', handler)
                self.assertIn('"window.start_resize"', handler)

    def test_source_version_guard_rejects_mismatch(self):
        spec = importlib.util.spec_from_file_location(
            "sdk_source_version", Path(__file__).with_name("check_sdk_source_version.py")
        )
        source_version = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(source_version)

        pkg_json = self.root / "packages/auroraview-sdk/package.json"
        pkg_json.parent.mkdir(parents=True)
        (self.root / ".auroraview-sdk-version").write_text("0.5.17\n", encoding="utf-8")
        pkg_json.write_text(json.dumps({"version": "0.5.16"}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "does not match locked Web SDK version"):
            source_version.validate_source_version(self.root)
        pkg_json.write_text(json.dumps({"version": "0.5.17"}), encoding="utf-8")
        self.assertEqual(source_version.validate_source_version(self.root), "0.5.17")


if __name__ == "__main__":
    unittest.main()
