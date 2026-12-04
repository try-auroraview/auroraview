"""Feature wiring of the root crate that the Python wheel is built from."""

import re
from pathlib import Path

CARGO = Path(__file__).resolve().parents[3] / "Cargo.toml"


def _feature(name):
    match = re.search(
        r"^%s\s*=\s*\[(.*?)\]" % re.escape(name), CARGO.read_text("utf-8"), re.S | re.M
    )
    assert match, name
    return [item.strip().strip('"') for item in match.group(1).split(",") if item.strip()]


def test_python_bindings_do_not_imply_error_reporting():
    members = _feature("python-bindings")
    assert "pyo3" in members
    assert not {"telemetry-python", "sentry-python"} & set(members)


def test_telemetry_and_sentry_stay_explicit_features():
    assert "dep:auroraview-telemetry" in _feature("telemetry-python")
    assert "telemetry-python" in _feature("sentry-python")
