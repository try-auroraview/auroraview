"""The tray runtime is an explicit feature, not part of the Python wheel build."""

import re
from pathlib import Path

CARGO = Path(__file__).resolve().parents[3] / "Cargo.toml"


def _feature(name):
    text = CARGO.read_text("utf-8")
    match = re.search(r"^%s\s*=\s*\[(.*?)\]" % re.escape(name), text, re.S | re.M)
    assert match, name
    return [item.strip().strip('"') for item in match.group(1).split(",") if item.strip()]


def test_python_bindings_do_not_pull_in_the_tray_runtime():
    members = set(_feature("python-bindings"))
    assert not {"desktop-shell", "dep:tray-icon", "dep:muda"} & members


def test_desktop_shell_owns_the_tray_dependencies():
    assert set(_feature("desktop-shell")) == {"dep:tray-icon", "dep:muda"}


def test_tray_dependencies_are_optional():
    text = CARGO.read_text("utf-8")
    for name in ("tray-icon", "muda"):
        line = next(line for line in text.splitlines() if line.startswith(name + " ="))
        assert "optional = true" in line, name
