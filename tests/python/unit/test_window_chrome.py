"""Standalone frame selection must preserve explicit and DCC-owned window policy."""

from unittest.mock import MagicMock

import pytest


@pytest.mark.parametrize(
    "options, glass, decorated",
    [
        ({"html": "<main>Local</main>"}, True, True),
        ({"url": "file:///project/index.html"}, True, True),
        ({"url": "https://example.com/"}, False, True),
        ({"html": "local", "frame": True}, False, True),
        ({"html": "local", "frame": False}, False, False),
        ({"html": "local", "transparent": True}, False, False),
        ({"html": "local", "tool_window": True}, False, False),
        ({"html": "local", "parent_hwnd": 1234}, False, True),
        ({"html": "local", "dcc_mode": True}, False, True),
    ],
)
def test_standalone_frame_selection(monkeypatch, options, glass, decorated):
    import auroraview.core.webview as module

    factory = MagicMock()
    monkeypatch.setattr(module, "_CoreWebView", factory)
    monkeypatch.setattr(module, "_IS_PACKED_MODE", False)
    view = module.WebView(**{"dcc_mode": False, "debug": False, **options})
    try:
        factory.assert_called_once()
        kwargs = factory.call_args[1]
        assert kwargs.get("window_chrome", False) is glass
        # Do not hide OS controls while a page has no functional toolbar.
        assert kwargs["decorations"] is decorated
    finally:
        view.close()


@pytest.mark.parametrize("inside_dcc", [False, True])
def test_automatic_dcc_detection_precedes_chrome_selection(monkeypatch, inside_dcc):
    import auroraview.core.webview as module
    from auroraview.utils import thread_dispatcher

    factory = MagicMock()
    monkeypatch.setattr(module, "_CoreWebView", factory)
    monkeypatch.setattr(module, "_IS_PACKED_MODE", False)
    monkeypatch.setattr(thread_dispatcher, "is_dcc_environment", lambda: inside_dcc)
    view = module.WebView(html="local", debug=False)
    try:
        assert factory.call_args[1].get("window_chrome", False) is not inside_dcc
    finally:
        view.close()
