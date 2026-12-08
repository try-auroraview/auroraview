"""Admit work to an existing host scheduler; never create another event loop."""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import Future, TimeoutError
from functools import wraps
from typing import Any, Callable, Optional, Set, TypeVar

T = TypeVar("T")


def on_host_thread(method: Callable[..., Any]) -> Callable[..., Any]:
    """Execute an owner's method through its ``_executor.call`` contract."""

    @wraps(method)
    def invoke(self: Any, *args: Any, **kwargs: Any) -> Any:
        return self._executor.call(method, self, *args, **kwargs)

    return invoke


class RuntimeClosed(RuntimeError):
    """The owning host session no longer accepts work."""


class RuntimeDeadline(TimeoutError):
    """A deadline elapsed. Running host code cannot safely be interrupted."""

    def __init__(self, message: str, *, started: bool = False) -> None:
        super().__init__(message)
        self.started = started


class HostRuntime:
    """One execution session over a Core thread-dispatcher backend.

    ``backend`` implements ``is_main_thread`` and ``run_deferred``. Work on
    the host thread runs inline; workers only enqueue and wait. Closing
    invalidates queued work and rejects new calls. An already-running call
    finishes normally: cancellation never implies that its effects rolled back.
    """

    def __init__(self, backend: Any, *, timeout: float = 30.0, capacity: int = 256) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._backend = backend
        self._timeout = timeout
        self._capacity = capacity
        self._lock = threading.RLock()
        self._closed = False
        self._pending: Set[Future] = set()

    @property
    def closed(self) -> bool:
        with self._lock:
            return self._closed

    def is_host_thread(self) -> bool:
        return bool(self._backend.is_main_thread())

    def submit(self, callback: Callable[..., T], *args: Any, **kwargs: Any) -> Future:
        """Queue one call, returning a cancellable future without blocking."""
        return self._submit(None, callback, args, kwargs)

    def submit_before(
        self, deadline: float, callback: Callable[..., T], *args: Any, **kwargs: Any
    ) -> Future:
        """Queue work with an absolute monotonic admission deadline."""
        if not math.isfinite(deadline):
            raise ValueError("deadline must be finite")
        return self._submit(deadline, callback, args, kwargs)

    def _submit(
        self, deadline: Optional[float], callback: Callable[..., T], args: Any, kwargs: Any
    ) -> Future:
        future: Future = Future()
        with self._lock:
            if self._closed:
                raise RuntimeClosed("Host runtime is closed")
            if len(self._pending) >= self._capacity:
                raise RuntimeError("Host runtime queue is full")
            self._pending.add(future)

        def forget(_future: Future) -> None:
            with self._lock:
                self._pending.discard(future)

        future.add_done_callback(forget)

        def invoke() -> None:
            with self._lock:
                if self._closed:
                    future.cancel()
                if deadline is not None and time.monotonic() >= deadline and not future.done():
                    future.set_exception(RuntimeDeadline("Host admission deadline exceeded"))
                    return
                if not future.set_running_or_notify_cancel():
                    return
            try:
                if not self.is_host_thread():
                    raise RuntimeError("Host scheduler executed work on the wrong thread")
                result = callback(*args, **kwargs)
            except BaseException as error:
                future.set_exception(error)
            else:
                future.set_result(result)

        try:
            self._backend.run_deferred(invoke)
        except BaseException as error:
            # A scheduler may enqueue and then fail. Cancel the admitted callback
            # so the queue cannot perform its side effects after this rejection.
            future.cancel()
            raise error
        return future

    def call(
        self, callback: Callable[..., T], *args: Any, timeout: Optional[float] = None, **kwargs: Any
    ) -> T:
        """Run on the owner, with a bounded wait for callers on other threads."""
        limit = self._timeout if timeout is None else timeout
        if not math.isfinite(limit) or limit <= 0:
            raise ValueError("timeout must be finite and positive")
        with self._lock:
            if self._closed:
                raise RuntimeClosed("Host runtime is closed")
        if self.is_host_thread():
            return callback(*args, **kwargs)
        deadline = time.monotonic() + limit
        future = self.submit_before(deadline, callback, *args, **kwargs)
        try:
            return future.result(max(0.0, deadline - time.monotonic()))
        except TimeoutError:
            # A host callable itself may raise TimeoutError. Preserve that error.
            if future.done() and not future.cancelled():
                return future.result()
            cancelled = future.cancel()
            raise RuntimeDeadline("Host call deadline exceeded", started=not cancelled) from None

    def close(self) -> None:
        """Reject new calls and invalidate every call that has not started."""
        with self._lock:
            self._closed = True
            pending = tuple(self._pending)
        for future in pending:
            future.cancel()
