"""Thread ownership for Qt helpers that do not own an event loop."""

from __future__ import annotations

import threading
from functools import wraps
from typing import Any, Callable


class ThreadBoundExecutor:
    """Default for direct Qt use; hosts can inject a marshalling HostRuntime."""

    def __init__(self) -> None:
        self._owner = threading.get_ident()

    def call(self, callback: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        if threading.get_ident() != self._owner:
            raise RuntimeError("Qt operation requires its owner thread or an injected HostRuntime")
        return callback(*args, **kwargs)


def require_qt_owner(target: Any) -> None:
    """Check a real QObject's affinity without importing Qt for plain objects."""
    owner = getattr(target, "thread", None)
    if callable(owner):
        from qtpy.QtCore import QThread

        if owner() != QThread.currentThread():
            raise RuntimeError("QObject belongs to another Qt thread")


def on_owner(method: Callable[..., Any]) -> Callable[..., Any]:
    """Marshal a helper method through its injected execution contract."""

    @wraps(method)
    def invoke(self: Any, *args: Any, **kwargs: Any) -> Any:
        return self._executor.call(method, self, *args, **kwargs)

    return invoke
