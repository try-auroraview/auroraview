# -*- coding: utf-8 -*-
"""Qt thread dispatcher backend."""

from __future__ import annotations

import logging
import threading
from functools import partial
from typing import Any, Callable, TypeVar

from ..base import ThreadDispatcherBackend

T = TypeVar("T")
logger = logging.getLogger(__name__)


class QtDispatcherBackend(ThreadDispatcherBackend):
    """Qt thread dispatcher backend.

    Uses a queued QObject slot on the application thread, including when the
    first submission comes from a worker without a Qt event loop.
    Works with any Qt-based application including Maya, Houdini, Nuke,
    and standalone Qt applications.
    """

    def __init__(self) -> None:
        self._relay = None
        self._application = None
        self._relay_lock = threading.Lock()

    def _get_relay(self):
        from qtpy.QtCore import QCoreApplication, QObject, Qt, Signal, Slot

        app = QCoreApplication.instance()
        if app is None or app.closingDown():
            raise RuntimeError("Qt application is not running")
        with self._relay_lock:
            if self._application is app and self._relay is not None:
                return self._relay

            class Relay(QObject):
                requested = Signal(object)

                def __init__(self):
                    super().__init__()
                    self.closed = False

                @Slot(object)
                def invoke(self, callback):
                    if not self.closed:
                        try:
                            callback()
                        except BaseException:
                            logger.exception("Unhandled deferred Qt callback")

                @Slot()
                def shutdown(self):
                    self.closed = True

            relay = Relay()
            # A QObject may only be moved by its current owner. Construct it
            # here, parentless, then move it before exposing it to callers.
            relay.moveToThread(app.thread())
            # Older PySide6 caches the receiver's thread when connecting a
            # Python slot. Establish the connection only after moving it.
            relay.requested.connect(relay.invoke, Qt.QueuedConnection)
            app.aboutToQuit.connect(relay.shutdown)
            app.destroyed.connect(relay.deleteLater)
            self._application = app
            self._relay = relay
            return relay

    def is_available(self) -> bool:
        """Check if Qt is available."""
        try:
            from qtpy.QtCore import QCoreApplication

            return QCoreApplication.instance() is not None
        except ImportError:
            return False

    def run_deferred(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> None:
        """Queue on the application's owner, never the submitting thread."""
        relay = self._get_relay()
        if relay.closed:
            raise RuntimeError("Qt application is shutting down")
        relay.requested.emit(partial(func, *args, **kwargs))

    def run_sync(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Execute on the owner with Core's bounded, cancellable wait."""
        from auroraview.runtime import HostRuntime

        self._get_relay()
        return HostRuntime(self).call(func, *args, **kwargs)

    def is_main_thread(self) -> bool:
        """Check if running on Qt's main thread."""
        try:
            from qtpy.QtCore import QCoreApplication, QThread

            app = QCoreApplication.instance()
            if app is None:
                return super().is_main_thread()
            return QThread.currentThread() == app.thread()
        except ImportError:
            return super().is_main_thread()
