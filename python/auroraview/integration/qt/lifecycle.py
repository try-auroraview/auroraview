# -*- coding: utf-8 -*-
"""Lifecycle management mixin for QtWebView.

This module provides the LifecycleMixin class that handles WebView initialization,
show/hide logic, close events, and state reset for reuse.
"""

import logging
import os
import sys
import time
from typing import TYPE_CHECKING, Optional

try:
    from qtpy.QtCore import Qt, QTimer
    from qtpy.QtWidgets import QApplication
except ImportError as e:
    raise ImportError(
        "Qt backend requires qtpy and Qt bindings. Install with: pip install auroraview[qt]"
    ) from e

from auroraview.integration.qt._compat import (
    hide_window_for_init,
    show_window_after_init,
)
from auroraview.integration.qt._locks import (
    FLAG_CHILD_WINDOW_FIX,
    FLAG_GEOMETRY_SYNC,
    acquire_exclusive,
)

if TYPE_CHECKING:
    from qtpy.QtGui import QWindow
    from qtpy.QtWidgets import QStackedWidget, QWidget

    from auroraview.core.webview import WebView

logger = logging.getLogger(__name__)

# Performance optimization: Check verbose logging once at import time
_VERBOSE_LOGGING = os.environ.get("AURORAVIEW_LOG_VERBOSE", "").lower() in (
    "1",
    "true",
    "yes",
    "on",
)

# Constants for the delayed geometry-sync retry logic.
_DELAYED_SYNC_MAX_RETRIES = 3
_DELAYED_SYNC_RETRY_INTERVAL_MS = 300


def _set_ipc_visibility(host, visible: bool) -> None:
    """Forward visibility without creating a timer or touching a native HWND."""
    timer = getattr(getattr(host, "_webview", None), "_auto_timer", None)
    setter = getattr(timer, "set_host_visible", None)
    if callable(setter):
        setter(visible)


def _is_host_hidden(host) -> bool:
    """Use Qt's existing visibility probe without traversing a dead widget."""
    probe = getattr(host, "isVisible", None)
    if not callable(probe):
        return False
    try:
        return not bool(probe())
    except RuntimeError:
        return True


def _delayed_geometry_sync(host, retries_left: int = _DELAYED_SYNC_MAX_RETRIES) -> None:
    """Sync geometry after layout has stabilized.

    This is the retry loop that ``_init_webview_progressive`` schedules via
    ``QTimer.singleShot``.  Extracted as a module-level function so unit
    tests can import and exercise it directly without replicating the logic.

    Args:
        host: The ``QtWebView`` instance (or any object implementing the
            expected attributes: ``_is_closing``, ``_force_container_geometry``,
            and the mutex flags read by ``acquire_exclusive``).
        retries_left: Remaining reschedules if the child-window fixer is
            currently in flight.  Hitting zero means we let ``resizeEvent``
            handle subsequent geometry settles.
    """
    if getattr(host, "_is_closing", False):
        return
    if _is_host_hidden(host):
        host._deferred_geometry_sync = True
        return
    with acquire_exclusive(
        host,
        FLAG_GEOMETRY_SYNC,
        FLAG_CHILD_WINDOW_FIX,
    ) as got:
        if not got:
            if retries_left > 0:
                QTimer.singleShot(
                    _DELAYED_SYNC_RETRY_INTERVAL_MS,
                    lambda: _delayed_geometry_sync(host, retries_left - 1),
                )
            return
        try:
            host._force_container_geometry()
            if _VERBOSE_LOGGING:
                logger.debug("[LifecycleMixin] Delayed geometry sync completed")
        except Exception as e:
            logger.debug(f"[LifecycleMixin] delayed_geometry_sync failed: {e!r}")


class LifecycleMixin:
    """Mixin class providing WebView lifecycle management.

    This mixin handles:
    - WebView initialization on first show
    - Anti-flicker hiding during init (Windows)
    - Close event handling and cleanup
    - State reset for widget reuse in DCC environments

    The mixin expects the host class to have:
    - self._webview: WebView instance
    - self._webview_initialized: bool flag
    - self._is_closing: bool flag
    - self._stack: QStackedWidget for page management
    - self._initial_url: Optional initial URL
    - self._initial_html: Optional initial HTML
    - self._embed_mode: Embedding mode string
    - self._create_webview_container(): method for container creation
    - self._force_container_geometry(): method for geometry sync
    - self._sync_webview2_controller_bounds(): method for bounds sync
    - self.winId(): method to get Qt widget's native handle
    - self.setAttribute(): Qt widget method
    """

    # Type hints for expected attributes
    _webview: "WebView"
    _webview_initialized: bool
    _is_closing: bool
    _geometry_sync_in_progress: bool
    _child_window_fix_in_progress: bool
    _stack: "QStackedWidget"
    _initial_url: Optional[str]
    _initial_html: Optional[str]
    _embed_mode: str
    _webview_container: Optional["QWidget"]  # type: ignore[name-defined]
    _webview_qwindow: Optional["QWindow"]  # type: ignore[name-defined]
    _pre_show_hidden: bool
    _show_start_time: float

    def _initialize_webview(self) -> None:
        """Initialize the WebView and load initial content.

        This is called automatically on first show. It handles:
        1. Anti-flicker hiding (on Windows)
        2. WebView creation and container setup
        3. Loading initial URL or HTML
        4. Starting the event timer

        Due to Rust WebView limitations (!Send), we must create and run
        the WebView on the main thread. We use progressive initialization
        with QApplication.processEvents() to keep the UI responsive.
        """
        self._show_start_time = time.time()
        if _VERBOSE_LOGGING:
            logger.debug("[LifecycleMixin] _initialize_webview() started with anti-flicker")

        # Step 1: Hide the window before initialization (anti-flicker)
        self._pre_show_hidden = False
        if sys.platform == "win32":
            # Ensure native window handle exists
            self.setAttribute(Qt.WA_NativeWindow, True)  # type: ignore[attr-defined]
            qt_hwnd = int(self.winId())  # type: ignore[attr-defined]
            if qt_hwnd:
                self._pre_show_hidden = hide_window_for_init(qt_hwnd)
                if _VERBOSE_LOGGING:
                    logger.debug(f"[LifecycleMixin] Pre-show hidden applied: HWND=0x{qt_hwnd:X}")

        # Ensure QStackedWidget shows loading page
        self._stack.setCurrentIndex(0)

        # Process events to ensure the widget geometry is established
        QApplication.processEvents()

        # Step 2: Initialize WebView with progressive event processing
        self._init_webview_progressive()

    def _init_webview_progressive(self) -> None:
        """Initialize WebView on main thread with progressive event processing.

        This keeps the DCC UI responsive by processing Qt events between
        initialization steps.
        """
        start_time = getattr(self, "_show_start_time", time.time())

        # Step 1: Get the core WebView object
        core = getattr(self._webview, "_core", None)
        if core is None:
            logger.warning("[LifecycleMixin] No core WebView available, using fallback")
            self._webview.show()
            return

        # Process events to keep UI responsive
        QApplication.processEvents()

        # Step 2: Create and show the embedded WebView
        embed_mode = getattr(self, "_embed_mode", None)
        show_embedded = getattr(core, "show_embedded", None)

        # Setup callback for event-driven initialization
        setup_via_callback = False
        if hasattr(core, "set_on_hwnd_created"):

            def on_hwnd_created(hwnd):
                if _VERBOSE_LOGGING:
                    logger.debug(f"[LifecycleMixin] Rust callback: HWND created 0x{hwnd:X}")
                # Initialize container immediately
                self._create_webview_container(core, hwnd=hwnd)  # type: ignore[attr-defined]

            try:
                core.set_on_hwnd_created(on_hwnd_created)
                setup_via_callback = True
                if _VERBOSE_LOGGING:
                    logger.debug("[LifecycleMixin] set_on_hwnd_created callback registered")
            except Exception as e:
                logger.warning(f"[LifecycleMixin] Failed to set on_hwnd_created callback: {e}")

        try:
            if callable(show_embedded):
                core_show_start = time.time()
                if _VERBOSE_LOGGING:
                    logger.debug(
                        f"[LifecycleMixin] Calling core.show_embedded() for embed_mode={embed_mode!r}"
                    )
                show_embedded()
                core_show_time = (time.time() - core_show_start) * 1000
                if _VERBOSE_LOGGING:
                    logger.debug(
                        f"[LifecycleMixin] core.show_embedded() returned in {core_show_time:.1f}ms"
                    )
            else:
                core_show_start = time.time()
                logger.warning(
                    "[LifecycleMixin] core.show_embedded() not available; "
                    "falling back to core.show() (may block DCC UI!)"
                )
                core.show()
                core_show_time = (time.time() - core_show_start) * 1000
                if _VERBOSE_LOGGING:
                    logger.debug(
                        f"[LifecycleMixin] core.show() fallback returned in {core_show_time:.1f}ms"
                    )
        except Exception as exc:
            logger.warning(
                f"[LifecycleMixin] core.show_embedded()/core.show() failed ({exc}); "
                "falling back to WebView.show()"
            )
            self._webview.show()
            return

        # Process events after blocking operation
        QApplication.processEvents()

        # Step 3: Create Qt container for WebView
        if not setup_via_callback:
            self._create_webview_container(core)  # type: ignore[attr-defined]

        QApplication.processEvents()

        # Step 4: Subclass tao HWND BEFORE making visible to prevent white border flash.
        # The subclass intercepts WM_NCCALCSIZE to force zero NC area.
        if sys.platform == "win32" and getattr(self, "_using_direct_embed", False):
            direct_hwnd = getattr(self, "_direct_embed_hwnd", None)
            if direct_hwnd:
                try:
                    from auroraview.integration.qt.platforms import get_backend

                    backend = get_backend()
                    size = self.size()  # type: ignore[attr-defined]
                    w = size.width() if size.width() > 0 else 800
                    h = size.height() if size.height() > 0 else 600
                    if hasattr(backend, "_strip_nc_area"):
                        backend._strip_nc_area(direct_hwnd, w, h)
                except Exception as e:
                    if _VERBOSE_LOGGING:
                        logger.debug(f"[LifecycleMixin] Pre-visible NC subclass failed: {e}")

        # Step 5: Ensure WebView is visible after container creation
        try:
            core.set_visible(True)
            core.process_events()
            if _VERBOSE_LOGGING:
                logger.debug("[LifecycleMixin] WebView visibility ensured after container creation")
        except Exception as e:
            if _VERBOSE_LOGGING:
                logger.debug(f"[LifecycleMixin] Failed to set visibility: {e}")

        QApplication.processEvents()

        # Step 6: Switch from loading page to webview page
        self._stack.setCurrentIndex(1)

        # Step 7: Restore window visibility (anti-flicker completion)
        if getattr(self, "_pre_show_hidden", False) and sys.platform == "win32":
            qt_hwnd = int(self.winId())  # type: ignore[attr-defined]
            if qt_hwnd:
                show_window_after_init(qt_hwnd)
                if _VERBOSE_LOGGING:
                    logger.debug(f"[LifecycleMixin] Restored visibility: HWND=0x{qt_hwnd:X}")
            self._pre_show_hidden = False

        QApplication.processEvents()

        # Step 7: Schedule delayed geometry sync for DCC apps.
        #
        # IMPORTANT: This must be reentrancy-safe and must not run
        # concurrently with the WebView2 child-window fixer scheduled
        # by EmbeddingMixin._schedule_child_window_fixes. Reasons:
        #   1. _force_container_geometry() ultimately calls
        #      sync_webview_bounds() in Rust, which performs
        #      SetWindowPos(SWP_FRAMECHANGED) and
        #      ICoreWebView2Controller::put_Bounds (a synchronous
        #      COM call on the STA thread).
        #   2. The child-window fixer enumerates every WebView2 child
        #      HWND and runs SetWindowPos / SetWindowLongPtrW on each.
        #   3. If both run while the other is still in flight (for
        #      example because Qt processes a pending QTimer during
        #      a SetWindowPos), the resulting Win32 + WebView2 STA
        #      message cascade deadlocks the DCC main thread. This is
        #      what we observed in Maya: the UI freezes after the
        #      second `Delayed geometry sync completed` line.
        #   4. resizeEvent already syncs bounds when geometry actually
        #      changes, so the delayed pass only needs to run for the
        #      initial layout settle.
        # The two boolean flags on self (initialised in _core.py) act
        # as a cross-task mutex between the geometry sync and the
        # child-window fixer; see auroraview.integration.qt._locks.
        #
        # Schedule catch-up syncs. The previous fan-out
        # (150ms / 600ms / 1500ms) was a workaround for the case
        # where the WebView2 controller bounds did not match the
        # container after the initial show. With the size-idempotency
        # guard inside _sync_webview2_controller_bounds (see
        # EmbeddingMixin), repeated calls at the same size are no-ops.
        #
        # We keep two ticks:
        #   - 150ms: primary catch-up right after the layout settles.
        #   - 500ms: backup that lands between the child-window fixer's
        #     250ms and 1000ms ticks, covering the window where the
        #     primary 150ms tick can be skipped because the fixer is
        #     in flight.  Idempotency makes this essentially free if
        #     the primary already succeeded.
        #
        # 3 retries at 300ms each cover 300/600/900ms; the fixer's
        # longest tick is 1000ms, so this comfortably outlives a normal
        # fixer pass.  After that we give up and let resizeEvent /
        # _force_container_geometry pick up future geometry changes.
        QTimer.singleShot(150, lambda: _delayed_geometry_sync(self))
        QTimer.singleShot(500, lambda: _delayed_geometry_sync(self))

        # Step 8: Load initial content
        if self._initial_url:
            if _VERBOSE_LOGGING:
                logger.debug(f"[LifecycleMixin] Loading initial URL: {self._initial_url}")
            self._webview.load_url(self._initial_url)
        elif self._initial_html:
            if _VERBOSE_LOGGING:
                logger.debug(
                    f"[LifecycleMixin] Loading initial HTML ({len(self._initial_html)} bytes)"
                )
            self._webview.load_html(self._initial_html)

        # Step 9: Start EventTimer for message processing
        timer = getattr(self._webview, "_auto_timer", None)
        if timer is not None:
            try:
                timer.start()
                if _is_host_hidden(self):
                    _set_ipc_visibility(self, False)
                total_time = (time.time() - start_time) * 1000
                if _VERBOSE_LOGGING:
                    logger.debug(f"[LifecycleMixin] Ready in {total_time:.1f}ms")
                return
            except Exception as exc:
                logger.warning(f"[LifecycleMixin] EventTimer failed ({exc}), using fallback")

        # Fallback
        self._webview.show()

    def _resume_visible_geometry(self) -> None:
        """Resume pending geometry once after Qt finishes revealing this tab."""
        if self._is_closing or _is_host_hidden(self):
            return
        pending = getattr(self, "_deferred_child_fix", None)
        self._deferred_child_fix = None
        if isinstance(pending, int) and pending and self.get_hwnd() == pending:
            self._schedule_child_window_fixes(pending)
        if getattr(self, "_deferred_geometry_sync", False) is True:
            self._deferred_geometry_sync = False
            _delayed_geometry_sync(self)

    def _handle_close_event(self) -> bool:
        """Handle close event logic.

        Returns:
            True if close was already in progress (should accept and return early)
        """
        if self._is_closing:
            return True

        # Emit aboutToClose BEFORE any state mutation.
        # At this point the widget is still fully alive -- external listeners
        # can save state, cancel pending async tasks, disconnect callbacks, etc.
        try:
            self.aboutToClose.emit()  # type: ignore[attr-defined]
        except (RuntimeError, AttributeError):
            pass  # Widget may already be partially destroyed

        if _VERBOSE_LOGGING:
            logger.debug("[LifecycleMixin] closeEvent")
        self._is_closing = True
        self._deferred_geometry_sync = False
        self._deferred_child_fix = None
        self._child_fix_generation = None

        # Each cleanup step is wrapped in its own try/except so that a
        # failure in one step (e.g. signal bridge teardown raising because
        # the host is partially constructed) does not skip the remaining
        # steps.  In particular, _webview.close() and _reset_state_for_reuse()
        # MUST run even if _teardown_signal_bridge() blows up, otherwise
        # the widget cannot be reused on subsequent shows.

        # Teardown signal bridge to release callback references
        try:
            self._teardown_signal_bridge()  # type: ignore[attr-defined]
        except Exception as e:
            if _VERBOSE_LOGGING:
                logger.debug("[LifecycleMixin] _teardown_signal_bridge failed: %s", e)

        # Close the WebView
        try:
            self._webview.close()
        except Exception as e:
            if _VERBOSE_LOGGING:
                logger.debug("[LifecycleMixin] error closing embedded WebView: %s", e)

        # Reset initialization state for potential reuse
        try:
            self._reset_state_for_reuse()
        except Exception as e:
            if _VERBOSE_LOGGING:
                logger.debug("[LifecycleMixin] _reset_state_for_reuse failed: %s", e)

        return False

    def _reset_state_for_reuse(self) -> None:
        """Reset internal state so the widget can be shown again.

        This is called during closeEvent to prepare the widget for potential reuse.
        In DCC environments, users may close and reopen tool panels multiple times.
        Without resetting state, the WebView would not reinitialize on subsequent shows.
        """
        if _VERBOSE_LOGGING:
            logger.debug("[LifecycleMixin] Resetting state for reuse")

        # Reset initialization flag so showEvent will reinitialize
        self._webview_initialized = False

        # Note: We intentionally do NOT reset _is_closing here.
        # The _is_closing flag remains True after closeEvent to ensure all
        # pending async callbacks (IPC, navigation events, timers) are
        # short-circuited by is_alive guards. The flag is reset in showEvent
        # when the widget is re-shown (DCC reuse pattern: close panel ->
        # reopen same panel instance). At that point _teardown_signal_bridge()
        # is called first to clear stale callbacks before the flag reset,
        # then _setup_signal_bridge() re-establishes fresh callbacks.

        # Clear container references (will be recreated on next show)
        self._webview_container = None
        self._webview_qwindow = None

        # Reset the Rust WebView state if the method exists
        try:
            core = getattr(self._webview, "_core", None)
            if core is not None and hasattr(core, "reset"):
                core.reset()
                if _VERBOSE_LOGGING:
                    logger.debug("[LifecycleMixin] Rust WebView state reset")
        except Exception as e:
            if _VERBOSE_LOGGING:
                logger.debug("[LifecycleMixin] Failed to reset Rust state: %s", e)

    def _handle_destructor(self) -> None:
        """Handle destructor cleanup.

        Called from __del__ to ensure cleanup if the widget is GC'ed unexpectedly.
        """
        try:
            if not getattr(self, "_is_closing", False):
                webview = getattr(self, "_webview", None)
                if webview is not None:
                    webview.close()
        except Exception as e:  # pragma: no cover
            if _VERBOSE_LOGGING:
                logger.debug("[LifecycleMixin] __del__ error: %s", e)


__all__ = ["LifecycleMixin"]
