# -*- coding: utf-8 -*-
"""Houdini thread dispatcher backend."""

from __future__ import annotations

import threading
from typing import Any, Callable, TypeVar

from ..base import ThreadDispatcherBackend

T = TypeVar("T")


class HoudiniDispatcherBackend(ThreadDispatcherBackend):
    """Houdini thread dispatcher backend.

    Houdini owns the event loop. Synchronous workers submit with
    executeInMainThreadWithResult. UI callbacks can already access HOM.
    """

    def is_available(self) -> bool:
        """Check if Houdini is available."""
        try:
            import hdefereval  # noqa: F401

            return True
        except ImportError:
            return False

    def run_deferred(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> None:
        """Execute function using hdefereval.executeDeferred()."""
        import hdefereval

        hdefereval.executeDeferred(lambda: func(*args, **kwargs))

    def run_sync(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Never block the UI owner waiting on its own idle queue."""
        import hdefereval

        if threading.current_thread() is threading.main_thread():
            return func(*args, **kwargs)

        dispatch = getattr(hdefereval, "executeInMainThreadWithResult", None)
        if not callable(dispatch):
            # Compatibility with older host wrappers. Choose the entry before
            # submission so exceptions in user code cannot trigger a replay.
            dispatch = getattr(hdefereval, "executeInMainThread", None)
        if not callable(dispatch):
            raise RuntimeError("Houdini has no synchronous main-thread dispatcher")
        return dispatch(lambda: func(*args, **kwargs))
