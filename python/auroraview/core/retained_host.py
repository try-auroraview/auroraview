# -*- coding: utf-8 -*-
"""Host lifecycle hooks for :class:`~auroraview.core.retained_window.RetainedWindow`.

A retained window outlives a single ``show()`` call, so it has to cooperate with
the host that owns the main thread: poll completion on a host timer and close
cleanly when the host exits. Those duties are host specific and therefore live
behind :class:`RetainedHost`, never inside ``retained_window.py``.

A host package supplies its implementation explicitly::

    from auroraview.core.retained_host import RetainedHost, register_retained_host

    class MyHost(RetainedHost):
        name = "myhost"
        requires_main_interpreter = False

        def detect(self):
            return my_host_is_running()

    register_retained_host(MyHost())

Resolution order is explicitly registered hosts, installed host providers,
bundled compatibility providers, then :class:`RetainedHost` itself (a plain
standalone process).
"""

from __future__ import annotations

import importlib
import logging
import threading
from typing import Any, Callable, List, Optional

logger = logging.getLogger(__name__)

__all__ = [
    "RetainedHost",
    "register_retained_host",
    "unregister_retained_host",
    "resolve_retained_host",
]


class RetainedHost(object):
    """Default hooks: a standalone process that owns its interpreter."""

    #: Stable identifier, matching the ``HostAdapter.id`` of the same host.
    name = "standalone"
    #: Whether retained windows may only be created in the main interpreter.
    requires_main_interpreter = True
    #: ``True`` when the host polls completion on its own timer, so the owner
    #: thread must not marshal the poll onto the host thread itself.
    polls_on_host_timer = False

    def detect(self) -> bool:
        """Return ``True`` when this host is the running one."""
        return True

    def install_exit_hook(self, on_exit: Callable[[], None]) -> None:
        """Arrange for *on_exit* to run when the host is shutting down."""

    def release_exit_hook(self) -> None:
        """Remove the hook installed by :meth:`install_exit_hook`."""

    def start_poll(self, poll: Callable[[], bool]) -> Optional[Any]:
        """Call *poll* periodically on the host thread until it returns ``True``.

        Returns an opaque handle for :meth:`stop_poll`, or ``None`` when the
        host has no timer and completion is polled by other means.
        """
        return None

    def stop_poll(self, handle: Any) -> None:
        """Cancel a poll started by :meth:`start_poll`."""


_lock = threading.Lock()
_registered: List[RetainedHost] = []

#: ``"module:factory"`` providers, preferring the matching host package.
_BUILTIN_HOSTS = (
    "auroraview_blender.retained:get_retained_host",
    "auroraview.core.retained_hosts.blender:get_retained_host",
)


def register_retained_host(host: RetainedHost) -> None:
    """Register *host*; it is consulted before the built-in hosts."""
    with _lock:
        if host not in _registered:
            _registered.append(host)


def unregister_retained_host(host: RetainedHost) -> None:
    """Remove a host registered with :func:`register_retained_host`."""
    with _lock:
        if host in _registered:
            _registered.remove(host)


def _builtin_hosts() -> List[RetainedHost]:
    hosts = []
    for spec in _BUILTIN_HOSTS:
        module_path, factory_name = spec.rsplit(":", 1)
        try:
            module = importlib.import_module(module_path)
            hosts.append(getattr(module, factory_name)())
        except Exception:
            logger.debug("Built-in retained host %s unavailable", spec, exc_info=True)
    return hosts


def resolve_retained_host() -> RetainedHost:
    """Return the host the current process runs under."""
    with _lock:
        candidates = list(_registered)
    for host in candidates + _builtin_hosts():
        try:
            if host.detect():
                return host
        except Exception:
            logger.debug("Retained host %s detection failed", host.name, exc_info=True)
    return RetainedHost()
