# Copyright (c) 2025 Long Hao
# Licensed under the MIT License
"""AuroraView Integration Module.

This module contains DCC and Qt integration functionality:
- AuroraView: High-level framework class for DCC integration
- Bridge: WebSocket bridge for DCC communication
- BrowserExtensionBridge: Bridge for Chrome/Firefox extension integration
- Qt: Qt/PySide integration utilities

Example:
    >>> from auroraview.integration import AuroraView, Bridge
    >>> app = AuroraView(title="DCC Tool", url="http://localhost:3000")
    >>> app.show()

    >>> # Browser extension integration
    >>> from auroraview.integration import BrowserExtensionBridge
    >>> bridge = BrowserExtensionBridge(ws_port=9001, http_port=9002)
    >>> @bridge.on("get_data")
    ... async def handle(data, client):
    ...     return {"result": "ok"}
    >>> bridge.start_background()
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

from . import framework as framework
from .framework import AuroraView

if TYPE_CHECKING:
    from . import bridge as bridge
    from . import browser_extension as browser_extension
    from .bridge import Bridge as Bridge
    from .browser_extension import BrowserExtensionBridge as BrowserExtensionBridge
    from .browser_extension import create_browser_bridge as create_browser_bridge

# Some embedded Python builds omit asyncio's Windows event loop. The
# WebSocket modules handle their own optional dependencies when requested.
_NETWORK_EXPORTS = {
    "Bridge": "bridge",
    "BrowserExtensionBridge": "browser_extension",
    "create_browser_bridge": "browser_extension",
}


def __getattr__(name):
    if name in ("bridge", "browser_extension"):
        return import_module("." + name, __name__)
    module = _NETWORK_EXPORTS.get(name)
    if module is None:
        raise AttributeError("module {!r} has no attribute {!r}".format(__name__, name))
    value = getattr(import_module("." + module, __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))


# Qt backend placeholder class (for testing and when Qt is not available)
class _QtWebViewPlaceholder:
    """Qt backend placeholder - not available."""

    def __init__(self, *_args, **_kwargs):
        raise ImportError(
            "Qt backend is not available. "
            "Install with: pip install auroraview[qt]\n"
            "Original error: Qt/PySide not installed"
        )


# Qt backend is optional
_QT_IMPORT_ERROR = None
try:
    from .qt import QtWebView
except ImportError as e:
    _QT_IMPORT_ERROR = str(e)
    QtWebView = _QtWebViewPlaceholder  # type: ignore


# Qt module is optional
try:
    from . import qt as qt
except ImportError:
    qt = None  # type: ignore

__all__ = [
    # Framework
    "AuroraView",
    # Bridge
    "Bridge",
    # Browser Extension Bridge
    "BrowserExtensionBridge",
    "create_browser_bridge",
    # Qt Integration (optional)
    "QtWebView",
    # Qt placeholder (for testing)
    "_QtWebViewPlaceholder",
    # Submodules
    "bridge",
    "browser_extension",
    "framework",
    "qt",
]
