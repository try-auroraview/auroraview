"""Keep the mutation jobs on a consistent Rust toolchain."""

from __future__ import annotations

import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
_WORKFLOW = _ROOT / ".github/workflows/mutation-testing.yml"
_REF_RE = re.compile(r"dtolnay/rust-toolchain@([0-9]+\.[0-9]+\.[0-9]+)")


def _toolchain_refs():
    text = _WORKFLOW.read_text(encoding="utf-8")
    return [tuple(int(part) for part in v.split(".")) for v in _REF_RE.findall(text)]


def test_all_three_jobs_pin_a_fixed_toolchain():
    refs = _toolchain_refs()
    # Increment (PR), full (schedule) and single-crate (dispatch) jobs.
    assert len(refs) == 3, f"expected 3 toolchain pins, found {len(refs)}"
    # All refspecs are concrete X.Y.Z versions (no floating @stable/@nightly).
    assert all(len(v) == 3 for v in refs)


def test_toolchain_meets_workspace_msrv():
    manifest = (_ROOT / "Cargo.toml").read_text(encoding="utf-8")
    match = re.search(r'^rust-version = "([0-9]+)\.([0-9]+)"$', manifest, re.MULTILINE)
    assert match is not None, "Workspace Rust version is missing"
    msrv = (int(match[1]), int(match[2]), 0)
    assert all(ref >= msrv for ref in _toolchain_refs())


def test_jobs_use_the_same_toolchain():
    refs = _toolchain_refs()
    assert refs, "no toolchain pins found"
    # Keep the three jobs coherent so they all build the same dependency graph.
    assert len(set(refs)) == 1, f"jobs disagree on toolchain: {refs}"
