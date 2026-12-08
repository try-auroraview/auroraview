"""Offline red/green tests for the optional-dependency guard in Rust Crates CI.

The guard must *generate* the minimal ``auroraview-core`` dependency tree first
and fail when that generation fails. Otherwise a cargo resolution error looks
identical to "the dependency is absent" and the guard silently passes. These
tests execute the real workflow shell block against a deterministic ``cargo``
shim, so they prove the fail-closed behaviour without a full Rust build.

They also assert the workflow is triggered by ``pull_request``; the guard was
previously dead code on PRs because only main pushes triggered the workflow.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "rust-crates-ci.yml"
GUARD_STEP = "Guard optional auroraview-core dependencies"
BANNED = (
    "warp",
    "auroraview-plugins",
    "auroraview-extensions",
    "auroraview-workspace-hack",
    "reqwest",
    "rmcp",
)


def _workflow():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _guard_script():
    workflow = _workflow()
    steps = {
        step["name"]: step
        for step in workflow["jobs"]["test-core"]["steps"]
        if isinstance(step, dict) and "name" in step
    }
    assert GUARD_STEP in steps, f"{GUARD_STEP} is missing from test-core"
    return steps[GUARD_STEP]["run"]


class GuardTriggerTests(unittest.TestCase):
    def test_guard_workflow_runs_on_pull_requests(self):
        workflow = _workflow()
        # PyYAML 1.1 parses the bare `on:` key as boolean True.
        triggers = workflow.get("on", workflow.get(True)) or {}
        self.assertIn("pull_request", triggers)
        paths = triggers["pull_request"].get("paths", [])
        self.assertIn("crates/**", paths)
        self.assertIn("Cargo.toml", paths)

    def test_detect_changes_can_read_pull_request_files(self):
        # dorny/paths-filter@v3 lists changed files through the pull-requests
        # API. Without `pull-requests: read` it reports no changes on PRs and
        # the guard job is skipped even though the workflow is triggered.
        job = _workflow()["jobs"]["detect-changes"]
        permissions = job.get("permissions", {})
        self.assertEqual(permissions.get("contents"), "read")
        self.assertEqual(permissions.get("pull-requests"), "read")
        steps = job.get("steps", [])
        self.assertTrue(
            any(str(step.get("uses", "")).startswith("dorny/paths-filter@") for step in steps)
        )


class GuardShellTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.cargo = self.bin / "cargo"
        self.script = _guard_script()

    def run_guard(
        self,
        tree="auroraview-core v0.5.15\nserde v1.0\n",
        exit_code=0,
        feature_tree="auroraview-core v0.5.15\n",
        feature_exit_code=0,
    ):
        """Run the guard with a shim cargo that emits ``tree`` and ``exit_code``."""
        shim = "\n".join(
            [
                "#!/bin/sh",
                'case "$*" in *"-e features"*)',
                "printf '%b' " + repr(feature_tree),
                f"exit {feature_exit_code};; esac",
                "printf '%b' " + repr(tree),
                f"exit {exit_code}",
            ]
        )
        self.cargo.write_text(
            shim + "\n",
            encoding="utf-8",
            newline="\n",  # keep the shebang LF so the shim executes on any host
        )
        self.cargo.chmod(0o755)
        bash = shutil.which("bash")
        self.assertIsNotNone(bash, "bash is required to execute workflow steps")
        env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"])
        return subprocess.run(
            [bash, "--noprofile", "--norc", "-e", "-c", self.script],
            cwd=self.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )

    def test_passes_when_minimal_tree_has_no_banned_crates(self):
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fails_when_a_banned_crate_is_present(self):
        tree = "auroraview-core v0.5.15\nwarp v0.4.3\n"
        result = self.run_guard(tree=tree)
        self.assertEqual(result.returncode, 1)
        self.assertIn("warp", result.stdout + result.stderr)

    def test_fails_closed_when_cargo_tree_errors(self):
        # Regression for the NACK: a nonzero cargo exit must never be treated
        # as "dependency absent".
        result = self.run_guard(tree="", exit_code=101)
        self.assertNotEqual(result.returncode, 0)

    def test_does_not_match_transitive_path_or_substring(self):
        # Flat output lists each package in the first column; a dependency
        # graph line such as an indented `warp v...` under another crate is
        # not a top-level package and must not fail the guard.
        tree = "auroraview-core v0.5.15\nother-crate v1.0\n  warp v0.4.3\nwarp-transitive v1.0\n"
        result = self.run_guard(tree=tree)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_banned_crates_are_checked(self):
        for dep in BANNED:
            with self.subTest(dep=dep):
                result = self.run_guard(tree=f"auroraview-core v0.5.15\n{dep} v1.0\n")
                self.assertEqual(result.returncode, 1)

    def test_browser_pages_are_excluded_from_minimal_core(self):
        result = self.run_guard(feature_tree='auroraview-assets feature "browser-pages"\n')
        self.assertEqual(result.returncode, 1)
        self.assertIn("browser pages", result.stdout + result.stderr)

    def test_feature_tree_errors_are_not_treated_as_absence(self):
        result = self.run_guard(feature_exit_code=101)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
