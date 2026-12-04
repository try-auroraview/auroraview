"""The browser and feature subpackages are imported on first use."""

import subprocess
import sys

import pytest


def _run(code):
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)


def test_import_does_not_load_browser_or_features():
    result = _run(
        "import sys, auroraview;"
        "print([m for m in ('auroraview.browser', 'auroraview.features') if m in sys.modules])"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


@pytest.mark.parametrize(
    "name,module",
    [
        ("Browser", "auroraview.browser"),
        ("TabContainer", "auroraview.browser"),
        ("BookmarkManager", "auroraview.features"),
        ("NotificationType", "auroraview.features"),
    ],
)
def test_lazy_symbol_resolves_to_the_submodule_object(name, module):
    result = _run(
        "import importlib, auroraview;"
        "value = getattr(auroraview, %r);"
        "real = getattr(importlib.import_module(%r), %r);"
        "print(value is real, %r in vars(auroraview))" % (name, module, name, name)
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["True", "True"]


def test_submodule_attribute_access_and_star_import():
    result = _run(
        "import auroraview;"
        "assert auroraview.features.BookmarkManager;"
        "assert auroraview.browser.Browser;"
        "ns = {};"
        "exec('from auroraview import *', ns);"
        "missing = [n for n in auroraview.__all__ if n not in ns and not n.startswith('_')];"
        "print(missing)"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


def test_unknown_attribute_still_raises():
    result = _run("import auroraview; auroraview.definitely_missing")
    assert result.returncode != 0
    assert "AttributeError" in result.stderr
