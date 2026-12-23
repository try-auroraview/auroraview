"""Offline contracts for macOS release jobs, partial artifact aggregation and summaries."""

import fnmatch
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def workflow(name):
    return yaml.safe_load((ROOT / ".github/workflows" / name).read_text(encoding="utf-8"))


def step(job, name):
    return next(s for s in job["steps"] if s.get("name") == name)


def matrix_targets(job):
    return {entry["target"]: entry for entry in job["strategy"]["matrix"]["include"]}


class ReleaseMacOSMatrix(unittest.TestCase):
    def test_cli_and_gallery_build_native_macos_targets(self):
        cli = matrix_targets(workflow("build-cli.yml")["jobs"]["build"])
        gallery = matrix_targets(workflow("build-gallery.yml")["jobs"]["build"])
        self.assertEqual(
            set(cli),
            {
                "x86_64-pc-windows-msvc",
                "aarch64-apple-darwin",
                "x86_64-apple-darwin",
                "x86_64-unknown-linux-gnu",
            },
        )
        self.assertEqual(set(cli), set(gallery))
        for targets in (cli, gallery):
            self.assertEqual(targets["aarch64-apple-darwin"]["os"], "macos-latest")
            self.assertEqual(targets["x86_64-apple-darwin"]["os"], "macos-15-intel")

    def test_downstream_asset_names_and_summary_match_matrix(self):
        cli = matrix_targets(workflow("build-cli.yml")["jobs"]["build"])
        gallery = matrix_targets(workflow("build-gallery.yml")["jobs"]["build"])
        release = workflow("release.yml")
        rename = next(
            s["run"]
            for job in release["jobs"].values()
            for s in job.get("steps", [])
            if s.get("name") == "Rename artifacts with version"
        )
        for targets, product in ((cli, "cli"), (gallery, "gallery")):
            for entry in targets.values():
                self.assertIn(f"\n        {entry['archive']})", rename)
                self.assertIn(
                    f"auroraview-{product}-${{VERSION}}-{entry['target']}",
                    rename,
                )
        summary = next(
            s["run"]
            for job in release["jobs"].values()
            for s in job.get("steps", [])
            if s.get("name") == "Release Summary"
        )
        self.assertIn('echo "- CLI binaries (x64 and ARM64)"', summary)
        self.assertIn('echo "- Gallery binaries (x64 and ARM64)"', summary)
        self.assertIn("use CLI/Gallery ARM64 binaries", summary)


class PartialArtifactCombine(unittest.TestCase):
    def test_combine_jobs_publish_available_artifacts_when_one_build_is_cancelled(self):
        for name, artifact_name, prefix in (
            ("build-cli.yml", "cli-all-platforms", "cli-"),
            ("build-gallery.yml", "gallery-all-platforms", "gallery-release-"),
        ):
            with self.subTest(workflow=name):
                build = workflow(name)["jobs"]["build"]
                combine = workflow(name)["jobs"]["combine-artifacts"]
                self.assertEqual(combine.get("if"), "always() && !cancelled()")
                download = step(combine, "Download all artifacts")
                pattern = download["with"]["pattern"]
                self.assertEqual(pattern, f"{prefix}*")
                self.assertTrue(download.get("continue-on-error"))
                upload = step(combine, "Upload combined artifact")
                self.assertEqual(upload["with"]["name"], artifact_name)
                self.assertEqual(upload["with"]["if-no-files-found"], "warn")
                self.assertIn("has_artifacts", upload["if"])

                targets = matrix_targets(build)
                upload_artifact = next(
                    s["with"]["name"]
                    for s in build["steps"]
                    if "upload-artifact@" in s.get("uses", "")
                )
                available = {
                    upload_artifact.replace("${{ matrix.target }}", target): {
                        entry["archive"]: entry["archive"].encode()
                    }
                    for target, entry in targets.items()
                    if target != "aarch64-apple-darwin"
                }
                selected = {
                    key: files
                    for key, files in available.items()
                    if fnmatch.fnmatchcase(key, pattern)
                }
                self.assertEqual(len(selected), len(targets) - 1)
                self.assertTrue(any("x86_64-apple-darwin" in key for key in selected))
                self.assertFalse(any("aarch64-apple-darwin" in key for key in selected))

                # Run the exact check step against the simulated partial download.
                check = step(combine, "Check if any artifacts exist")["run"]
                github_output = self._make_temp_file()
                bash = shutil.which("bash")
                self.assertIsNotNone(bash)
                completed = subprocess.run(
                    [bash, "--noprofile", "--norc", "-e", "-c", check],
                    capture_output=True,
                    text=True,
                    env={"GITHUB_OUTPUT": str(github_output), "PATH": os.environ["PATH"]},
                    cwd=self._workspace_with_artifacts(selected),
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIn("has_artifacts=true", github_output.read_text(encoding="utf-8"))

    def _make_temp_file(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name) / "output.txt"

    def _workspace_with_artifacts(self, selected):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        directory = root / "artifacts"
        directory.mkdir()
        for files in selected.values():
            for name, data in files.items():
                (directory / name).write_bytes(data)
        return root
