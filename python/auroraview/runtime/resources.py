"""Deterministic ownership of callbacks, widgets and subscriptions."""

from __future__ import annotations

import threading
from contextlib import ExitStack
from typing import Any, Callable

from .execution import RuntimeClosed


class ResourceScope:
    """Close owned resources once, in reverse order, including after failures.

    Cleanup callbacks run on the caller's thread. A GUI owner must enter its
    HostRuntime before closing the scope. Borrowed objects are never registered.
    """

    def __init__(self) -> None:
        self._stack = ExitStack()
        self._lock = threading.RLock()
        self._closed = False

    @property
    def closed(self) -> bool:
        with self._lock:
            return self._closed

    def add(self, cleanup: Callable[[], Any]) -> None:
        with self._lock:
            if self._closed:
                raise RuntimeClosed("Resource scope is closed")
            self._stack.callback(cleanup)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            stack = self._stack.pop_all()
        stack.close()

    def __enter__(self) -> "ResourceScope":
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()
