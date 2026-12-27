"""
Pytest configuration for integration tests.

Provides the shared Qt application fixture and makes the in-tree package
importable when it is not installed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Project paths
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent


def _is_package_installed() -> bool:
    """Check if auroraview is installed as a package (with _core module)."""
    try:
        import importlib.util

        spec = importlib.util.find_spec("auroraview._core")
        return spec is not None
    except (ImportError, ModuleNotFoundError):
        return False


# Only add source paths if the package is not installed
# This allows CI to use the installed wheel while local dev uses source
if not _is_package_installed():
    sys.path.insert(0, str(PROJECT_ROOT / "python"))


@pytest.fixture(scope="session")
def qapp():
    """Provide a QApplication instance for Qt integration tests.

    Scope is ``session`` because Qt enforces a single QApplication per
    process — creating/destroying it per-function is impossible and would
    crash.  The instance created here lives for the entire pytest session;
    individual tests must not mutate global app state (stylesheets, event
    filters) without restoring it.

    Reuses an existing QApplication if one is already running (as Qt
    only allows a single QApplication per process).

    Uses a fixed argv to avoid leaking pytest arguments into Qt
    (which may trigger unknown-argument warnings).
    """
    pytest.importorskip("qtpy", reason="Qt tests require qtpy")
    from qtpy.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(["auroraview-test"])
    yield app
    # Flush any pending events so dependent session-scoped fixtures that
    # tear down after us (e.g. QThread / signal cleanup) see a quiescent
    # event loop — avoids segfaults from dangling DeferredDelete events.
    app.processEvents()
    app.sendPostedEvents()  # ensure DeferredDelete events are delivered
