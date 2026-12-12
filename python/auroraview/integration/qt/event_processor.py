# -*- coding: utf-8 -*-
"""Qt event processor for AuroraView.

This module provides the QtEventProcessor class that handles event processing
for Qt-integrated WebViews by draining only AuroraView's IPC queue. Qt owns
the native event loop, so nested ``processEvents()`` calls are unsafe here.
"""

import logging
import os

from auroraview.core.webview import WebView

logger = logging.getLogger(__name__)

# Performance optimization: Check verbose logging once at import time
_VERBOSE_LOGGING = os.environ.get("AURORAVIEW_LOG_VERBOSE", "").lower() in (
    "1",
    "true",
    "yes",
    "on",
)


class QtEventProcessor:
    """Event processor for Qt integration (strategy pattern).

    Qt owns the event loop. ``process()`` only drains AuroraView's internal
    IPC queue with ``process_events_ipc_only()``; it never re-enters Qt with
    ``processEvents()`` while handling ``emit()`` or ``eval_js()``. Close and
    window messages remain available through the owner's Qt event loop.

    Architecture:
        WebView (base class)
            ↓ uses
        QtEventProcessor (strategy)
            ↓ processes
        Qt events + WebView events

    Example:
        >>> webview = WebView()
        >>> processor = QtEventProcessor(webview)
        >>> webview.set_event_processor(processor)
        >>>
        >>> # Now emit() and eval_js() automatically process Qt + WebView events
        >>> webview.emit("my_event", {"data": 123})
    """

    def __init__(self, webview: WebView):
        """Initialize Qt event processor.

        Args:
            webview: WebView instance to process events for
        """
        self._webview = webview
        self._process_count = 0

    def process(self) -> None:
        """Drain AuroraView IPC without re-entering the Qt event loop.

        This is the core method called by WebView._auto_process_events().
        """
        self._process_count += 1

        try:
            drain = getattr(self._webview, "process_events_ipc_only", None)
            if callable(drain):
                drain()
            else:
                self._webview.process_events()
        except Exception as e:  # pragma: no cover - best-effort only
            if _VERBOSE_LOGGING:
                logger.debug(f"QtEventProcessor: Event processing failed: {e}")


__all__ = ["QtEventProcessor"]
