"""Release packaging and immutable upstream contracts; no native AuroraView import."""

import hashlib
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "webview2_builder_under_test", Path(__file__).with_name("build_webview2_bundle.py")
)
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="webview2-release-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir()
        (self.runtime / "msedgewebview2.exe").write_bytes(b"browser")
        (self.runtime / "msedge.dll").write_bytes(b"engine")
        bridge = self.runtime / "EBWebView/x64/EmbeddedBrowserWebView.dll"
        bridge.parent.mkdir(parents=True)
        bridge.write_bytes(b"bridge")
        self.lock = {
            "schema": 1,
            "runtime_version": "1.2.3.4",
            "architecture": "x64",
            "upstream": {"sha256": "0" * 64},
        }

    def test_zip_contains_runtime_setup_and_file_integrity_manifest(self):
        with mock.patch.object(BUILDER, "run_check"):
            bundle = BUILDER.package_runtime(self.runtime, self.lock, "1.2.3", self.root / "out")
        self.assertEqual(bundle.name, "auroraview-webview2-1.2.3-runtime-1.2.3.4-windows-x64.zip")
        with zipfile.ZipFile(bundle) as archive:
            names = set(archive.namelist())
            self.assertTrue(
                {
                    "setup.ps1",
                    "setup.cmd",
                    "fix.cmd",
                    "activate.ps1",
                    "activate.cmd",
                    "README.md",
                    "webview2-manifest.json",
                }.issubset(names)
            )
            manifest = json.loads(archive.read("webview2-manifest.json"))
            self.assertEqual(manifest["architecture"], self.lock["architecture"])
            self.assertEqual(manifest["release_version"], "1.2.3")
            self.assertEqual(manifest["runtime_version"], self.lock["runtime_version"])
            for relative, digest in manifest["files"].items():
                self.assertEqual(
                    hashlib.sha256(archive.read("runtime/" + relative)).hexdigest(), digest
                )
            self.assertIn("runtime/EBWebView/x64/EmbeddedBrowserWebView.dll", names)
        self.assertTrue(
            bundle.with_suffix(".zip.sha256").read_text().startswith(BUILDER.sha256(bundle))
        )

    def test_invalid_version_is_rejected_before_any_output(self):
        with self.assertRaises(ValueError):
            BUILDER.package_runtime(self.runtime, self.lock, "../bad", self.root / "out")
        self.assertFalse((self.root / "out").exists())

    def test_bad_cached_cab_is_not_used_without_digest_verification(self):
        asset = {
            "url": "https://msedge.sf.dl.delivery.mp.microsoft.com/runtime.cab",
            "size": 4,
            "sha256": hashlib.sha256(b"good").hexdigest(),
        }
        cache = self.root / "cache"
        cache.mkdir()
        (cache / "runtime.cab").write_bytes(b"bad!")
        response = mock.MagicMock()
        response.geturl.return_value = asset["url"]
        response.read.side_effect = [b"good", b""]
        response.__enter__.return_value = response
        with mock.patch.object(BUILDER.urllib.request, "urlopen", return_value=response):
            result = BUILDER.download(asset, cache)
        self.assertEqual(result.read_bytes(), b"good")

    def test_wrong_download_digest_does_not_publish_partial_cab(self):
        asset = {
            "url": "https://msedge.sf.dl.delivery.mp.microsoft.com/runtime.cab",
            "size": 4,
            "sha256": "0" * 64,
        }
        response = mock.MagicMock()
        response.geturl.return_value = asset["url"]
        response.read.side_effect = [b"bad!", b""]
        response.__enter__.return_value = response
        with mock.patch.object(BUILDER.urllib.request, "urlopen", return_value=response):
            with self.assertRaises(ValueError):
                BUILDER.download(asset, self.root / "cache")
        self.assertFalse((self.root / "cache/runtime.cab").exists())

    def test_verification_runs_the_script_inside_the_extracted_release(self):
        with mock.patch.object(BUILDER, "run_check") as run:
            bundle = BUILDER.package_runtime(self.runtime, self.lock, "1.2.3", self.root / "out")
            run.reset_mock()
            BUILDER.verify_bundle(bundle)
        arguments = run.call_args[0]
        self.assertEqual(arguments[2].name, "setup.ps1")
        self.assertNotEqual(arguments[2], BUILDER.SCRIPT)
        self.assertEqual(arguments[4], "Setup")

    def test_modified_archive_is_rejected_before_running_setup(self):
        with mock.patch.object(BUILDER, "run_check") as run:
            bundle = BUILDER.package_runtime(self.runtime, self.lock, "1.2.3", self.root / "out")
            run.reset_mock()
            with bundle.open("ab") as stream:
                stream.write(b"damage")
            with self.assertRaisesRegex(ValueError, "checksum"):
                BUILDER.verify_bundle(bundle)
            run.assert_not_called()

    def test_non_microsoft_and_plain_http_downloads_are_rejected(self):
        for url in [
            "http://msedge.sf.dl.delivery.mp.microsoft.com/runtime.cab",
            "https://example.com/runtime.cab",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                BUILDER.download({"url": url}, self.root)


class ReleaseContracts(unittest.TestCase):
    def load(self, name):
        return yaml.load(
            (ROOT / ".github/workflows" / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader
        )

    def test_release_waits_for_and_requires_the_portable_runtime_artifact(self):
        workflow = self.load("release.yml")
        producer = workflow["jobs"]["build-webview2"]
        self.assertEqual(producer["uses"], "./.github/workflows/build-webview2.yml")
        upload = workflow["jobs"]["upload-release-assets"]
        self.assertIn("build-webview2", upload["needs"])
        steps = [
            step
            for step in upload["steps"]
            if step.get("with", {}).get("name") == "webview2-runtime-windows-x64"
        ]
        self.assertEqual(len(steps), 1)
        self.assertNotIn("continue-on-error", steps[0])
        self.assertEqual(steps[0]["with"]["path"], "release-artifacts")

    def test_pr_validation_does_not_download_or_publish_a_runtime(self):
        workflow = self.load("build-webview2.yml")
        self.assertIn("pull_request", workflow["on"])
        self.assertIn("!= 'pull_request'", workflow["jobs"]["build"]["if"])
        self.assertEqual(workflow["permissions"]["contents"], "read")
        self.assertEqual(
            workflow["jobs"]["build"]["env"]["WEBVIEW2_RELEASE_TAG"], "${{ inputs.release-tag }}"
        )

    def test_artifact_is_verified_before_upload(self):
        steps = self.load("build-webview2.yml")["jobs"]["build"]["steps"]
        verified = next(
            i for i, step in enumerate(steps) if step.get("run") == "vx just webview2-verify"
        )
        uploaded = next(
            i
            for i, step in enumerate(steps)
            if step.get("uses", "").startswith("actions/upload-artifact@")
        )
        self.assertLess(verified, uploaded)

    def test_pin_has_exact_version_architecture_size_and_digest(self):
        lock = json.loads(BUILDER.LOCK.read_text(encoding="utf-8"))
        self.assertRegex(lock["runtime_version"], r"^\d+\.\d+\.\d+\.\d+$")
        self.assertRegex(lock["upstream"]["sha256"], r"^[a-f0-9]{64}$")
        self.assertEqual(lock["architecture"], lock["upstream"]["architecture"])
        self.assertGreater(lock["upstream"]["size"], 0)
        self.assertIn(".{}.cab".format(lock["architecture"]), lock["upstream"]["url"])


if __name__ == "__main__":
    unittest.main()
