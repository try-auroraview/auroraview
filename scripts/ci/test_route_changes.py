"""Exercise the Git selector, workflow wiring and the exact PR Ready gate offline."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.ci import route_changes as route
from scripts.harness_changed import build_command_plan


def workflow(name):
    path = route.ROOT / ".github" / "workflows" / (name + ".yml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class Selection(unittest.TestCase):
    def test_readme_and_assets_only_check_links_and_commits(self):
        paths = [
            "README.md",
            "README_zh.md",
            "assets/images/gallery_e2e.png",
            "llms.txt",
            "crates/auroraview-pack/README.md",
            "packages/auroraview-node/README.md",
            "examples/static_client/README.md",
        ]
        self.assertEqual(route.plan(paths)["jobs"], ["commitlint"])
        self.assertEqual(route.plan(paths, "push")["jobs"], [])
        self.assertEqual(build_command_plan(paths), ["vx just check-repository-links"])

    def test_site_and_translations_build_once(self):
        for path in (
            "docs/guide/api.md",
            "docs/zh/index.md",
            "docs/public/logo.svg",
            "docs/.vitepress/config.ts",
            "assets/brand/exports/auroraview-icon-512.png",
            "docs/package-lock.json",
        ):
            with self.subTest(path=path):
                self.assertEqual(route.plan([path])["jobs"], ["commitlint", "docs-build"])
                self.assertEqual(route.plan([path], "push")["jobs"], ["docs-build"])

    def test_reverse_dependencies_and_test_only_changes(self):
        pack = route.plan(["crates/auroraview-protect/src/lib.rs"])
        self.assertEqual(
            pack["crates"], ["auroraview-cli", "auroraview-pack", "auroraview-protect"]
        )
        self.assertIn("cli-build", pack["jobs"])
        self.assertNotIn("pre-build", pack["jobs"])
        test = route.plan(["crates/auroraview-pack/tests/builder_tests.rs"])
        self.assertEqual(test["crates"], ["auroraview-pack"])
        self.assertNotIn("cli-build", test["jobs"])
        plugin = route.plan(["crates/auroraview-plugins/core/src/lib.rs"])
        self.assertIn("auroraview-plugin-fs", plugin["crates"])
        self.assertIn("auroraview-core", plugin["crates"])
        self.assertIn("pre-build", plugin["jobs"])
        self.assertIn("cli-build", plugin["jobs"])
        self.assertNotIn("verify-sdk-release", plugin["jobs"])

    def test_python_matrix_and_windows_dependencies(self):
        test = route.plan(["tests/python/unit/test_backend.py"])
        self.assertEqual(len(test["python_matrix"]["include"]), 2)
        self.assertTrue({"dcc", "qt-tests", "python37-test", "cli-build"}.isdisjoint(test["jobs"]))
        win = route.plan(["src/platform/windows/webview2.rs", "docs/zh/index.md"])
        self.assertEqual(win["platforms"], [route.WINDOWS])
        self.assertIn("pre-build", win["jobs"])
        self.assertIn("docs-build", win["jobs"])
        shared = route.plan(["python/auroraview/core/window_api.py"])
        self.assertEqual(len(shared["python_matrix"]["include"]), 10)
        self.assertIn("dcc", shared["jobs"])
        self.assertNotIn("clippy", shared["jobs"])
        self.assertIn("qt-tests", shared["jobs"])

    def test_unrelated_crates_run_their_own_tests(self):
        result = route.plan(["crates/auroraview-runtime/src/main.rs"])
        self.assertEqual(result["extra_tests"], ["auroraview-runtime"])
        self.assertNotIn("pre-build", result["jobs"])
        self.assertNotIn("cli-build", result["jobs"])

    def test_single_host_reuses_a_linux_wheel(self):
        result = route.plan(["tests/python/integration/test_blender_integration.py"])
        self.assertEqual(result["platforms"], [route.LINUX])
        self.assertEqual(result["host"], "blender")
        self.assertIn("dcc", result["jobs"])
        self.assertNotIn("python-tests", result["jobs"])

    def test_sdk_and_mixed_union(self):
        sdk = ["examples/godot_companion/panel.py"]
        docs = ["docs/zh/guide/api.md"]
        sdk_jobs = set(route.plan(sdk)["jobs"])
        self.assertTrue({"verify-sdk-release", "dcc", "pre-build"} <= sdk_jobs)
        self.assertNotIn("rust-tests", sdk_jobs)
        self.assertEqual(set(route.plan(docs + sdk)["jobs"]), sdk_jobs | {"docs-build"})
        self.assertIn("vx just ci-docs-build", build_command_plan(docs + sdk))

    def test_independent_push_and_full_fallback(self):
        self.assertEqual(
            route.plan(["crates/auroraview-core/src/lib.rs"], "push")["jobs"], ["rust-crates"]
        )
        self.assertEqual(
            route.plan(["python/auroraview/core/window_api.py"], "push")["jobs"],
            ["dcc", "docs-build"],
        )
        for paths in (
            [],
            [".github/workflows/pr-checks.yml"],
            ["Cargo.lock"],
            ["uv.lock"],
            ["vx.lock"],
            ["build.rs"],
            ["future/component"],
            ["contracts/runtime-rpc-v1.schema.json"],
        ):
            with self.subTest(paths=paths):
                result = route.plan(paths)
                self.assertTrue(result["full"])
                self.assertIn("auroraview-core", result["crates"])
                self.assertTrue(
                    {"pre-build", "verify-sdk-release", "rust-crates", "docs-build", "dcc"}
                    <= set(result["jobs"])
                )
        self.assertTrue(route.plan([], "workflow_dispatch")["full"])

    @patch.dict(os.environ, GIT_CONFIG_COUNT="0", GIT_CONFIG_GLOBAL=os.devnull)
    def test_real_git_range_includes_both_sides_and_deletions(self):
        with tempfile.TemporaryDirectory() as directory:

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=directory, text=True).strip()

            git("init", "-q")
            git("config", "user.name", "loonghao")
            git("config", "user.email", "hal.long@outlook.com")
            root = Path(directory)
            (root / "src").mkdir()
            (root / "src/old.rs").write_text("old")
            (root / "uv.lock").write_text("locked")
            git("add", ".")
            git("commit", "-qm", "test: base")
            base = git("rev-parse", "HEAD")
            (root / "src/old.rs").rename(root / "new readme.md")
            (root / "uv.lock").unlink()
            git("add", "-A")
            git("commit", "-qm", "test: moved")
            head = git("rev-parse", "HEAD")
            expected = {"src/old.rs", "new readme.md", "uv.lock"}
            with patch.object(route, "ROOT", root):
                self.assertEqual(
                    set(route.changed_files("push", {"before": base, "after": head})), expected
                )
                pr = {"pull_request": {"base": {"sha": base}, "head": {"sha": head}}}
                self.assertEqual(set(route.changed_files("pull_request", pr)), expected)

    def test_incomplete_diff_falls_back(self):
        with tempfile.TemporaryDirectory() as directory:
            event = Path(directory) / "event"
            output = Path(directory) / "output"
            event.write_text(json.dumps({"before": "1" * 40, "after": "2" * 40}))
            env = {
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_EVENT_PATH": str(event),
                "GITHUB_OUTPUT": str(output),
            }
            with (
                patch.dict(os.environ, env),
                patch.object(
                    subprocess,
                    "check_output",
                    side_effect=subprocess.CalledProcessError(128, "git"),
                ),
            ):
                route.main()
            self.assertIn("full=true", output.read_text())
            self.assertEqual(
                route.changed_files("push", {"before": "0" * 40, "after": "1" * 40}), []
            )


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = workflow("pr-checks")["jobs"]

    def test_all_routes_are_gated(self):
        planned = set(route.plan([])["jobs"])
        self.assertEqual(set(self.jobs["pr-ready"]["needs"]), planned | {"path-filter"})
        self.assertEqual(set(self.jobs), planned | {"path-filter", "pr-ready"})
        for job in planned - {"commitlint"}:
            self.assertIn(
                f"contains(fromJSON(needs.path-filter.outputs.jobs), '{job}')", self.jobs[job]["if"]
            )
        self.assertIn("vx just check-repository-links", str(self.jobs["path-filter"]))

    def test_docs_have_no_native_setup_or_preview_artifacts(self):
        for name in ("docs", "codeql", "security-audit", "dcc-integration", "rust-crates-ci"):
            triggers = workflow(name)[True]
            self.assertIn("workflow_call", triggers)
            self.assertNotIn("pull_request", triggers)
            self.assertNotIn("push", triggers)
        build = workflow("docs")["jobs"]["build"]
        self.assertNotIn("setup-auroraview", str(build))
        self.assertNotIn("actions/upload-artifact", str(build))
        self.assertIn("github.event_name == 'push'", build["steps"][-1]["if"])

    def test_only_real_release_evidence_is_reusable(self):
        release = workflow("release")["jobs"]
        verify = release["check-pr-artifacts"]["steps"][-1]["with"]["script"]
        self.assertIn("source.tree.sha === target.tree.sha", verify)
        self.assertIn("wheelNames.every(hasArtifact)", verify)
        self.assertIn("run.conclusion !== 'success'", verify)
        self.assertIn("wheels-macos-universal2-apple-darwin", verify)
        self.assertNotIn("pr-sdk-npm-consumer", verify)
        for job in ("pypi-publish", "upload-release-assets"):
            self.assertIn("verify-sdk-release", release[job]["needs"])
            self.assertIn("needs.verify-sdk-release.result == 'success'", release[job]["if"])
        self.assertNotIn("verify-sdk-release", route.plan([], "push")["jobs"])
        self.assertIn("artifacts-available != 'true'", release["build-wheels"]["if"])

    def test_pr_cache_and_artifact_scope(self):
        path = route.ROOT / ".github/actions/cache-setup/action.yml"
        cache_steps = yaml.safe_load(path.read_text(encoding="utf-8"))["runs"]["steps"]
        for step in cache_steps:
            if step.get("uses") == "actions/cache@v5" and step["id"] != "test-cache":
                self.assertIn("refs/heads/main", step["if"])
                self.assertNotIn("target/", step["with"]["path"])
                self.assertNotIn("dist/", step["with"]["path"])
        self.assertIn("wheels-linux-x86_64", self.jobs["dcc"]["with"]["wheel"])
        self.assertFalse(
            any("upload-artifact" in s.get("uses", "") for s in self.jobs["cli-build"]["steps"])
        )

    def test_native_inputs_require_the_installed_sdk_contract(self):
        for path in (
            "crates/auroraview-core/src/assets/js/core/event_bridge.js",
            "crates/auroraview-core/src/assets/js/plugins/fs.js",
            "crates/auroraview-extensions/src/assets/js/chrome_polyfill.js",
            ".auroraview-sdk-assets.json",
            ".auroraview-sdk-version",
        ):
            with self.subTest(path=path):
                self.assertIn("verify-sdk-release", route.plan([path])["jobs"])
                self.assertIn("vx just check-sdk-release", build_command_plan([path]))
        self.assertIn("verify-sdk-release", self.jobs["pr-ready"]["needs"])
        self.assertEqual(
            self.jobs["verify-sdk-release"]["uses"], "./.github/workflows/verify-sdk-release.yml"
        )
        self.assertNotIn("pull_request", workflow("verify-sdk-release")[True])

    def test_host_output_and_dcc_gate(self):
        job = workflow("dcc-integration")["jobs"]["dcc-test-results"]
        gate = job["steps"][0]["run"]
        with tempfile.TemporaryDirectory() as directory:
            event = Path(directory) / "event"
            output = Path(directory) / "output"
            event.write_text("{}")
            env = dict(
                os.environ,
                GITHUB_EVENT_NAME="pull_request",
                GITHUB_EVENT_PATH=str(event),
                GITHUB_OUTPUT=str(output),
                GITHUB_STEP_SUMMARY=str(Path(directory) / "summary"),
            )
            results = {name: {"result": "skipped"} for name in job["needs"]}
            results["test-cross-dcc"]["result"] = "success"
            results["test-blender"]["result"] = "success"
            for host, paths in (
                ("all", ["justfile"]),
                ("blender", ["tests/python/integration/test_blender_integration.py"]),
            ):
                output.write_text("")
                with (
                    patch.dict(os.environ, env),
                    patch.object(route, "changed_files", return_value=paths),
                ):
                    route.main()
                outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual(outputs["host"], host)
                run = subprocess.run(
                    [sys.executable, "-c", gate],
                    env=dict(env, HOST=outputs["host"], RESULTS=json.dumps(results)),
                    capture_output=True,
                )
                self.assertEqual(run.returncode == 0, host == "blender", run.stderr)
            for name in ("test-godot", "test-openscad"):
                results[name]["result"] = "success"
            run = subprocess.run(
                [sys.executable, "-c", gate],
                env=dict(env, HOST="all", RESULTS=json.dumps(results)),
                capture_output=True,
            )
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_gate_rejects_failure_cancellation_and_unexpected_skip(self):
        gate = self.jobs["pr-ready"]["steps"][0]["run"]
        with tempfile.TemporaryDirectory() as directory:
            env = dict(
                os.environ,
                GITHUB_STEP_SUMMARY=str(Path(directory) / "summary"),
                GITHUB_EVENT_NAME="pull_request",
            )
            results = {name: {"result": "skipped"} for name in self.jobs["pr-ready"]["needs"]}
            results["path-filter"] = {
                "result": "success",
                "outputs": {"jobs": '["commitlint","docs-build"]'},
            }
            results["commitlint"]["result"] = "success"
            for status in ("success", "skipped", "failure", "cancelled"):
                results["docs-build"]["result"] = status
                run = subprocess.run(
                    [sys.executable, "-c", gate],
                    env=dict(env, RESULTS=json.dumps(results)),
                    capture_output=True,
                )
                self.assertEqual(run.returncode == 0, status == "success", run.stderr)
