# -*- coding: utf-8 -*-
"""Blender hooks for retained windows.

Kept in core only until ``auroraview-blender`` registers the same hooks itself
through :func:`auroraview.core.retained_host.register_retained_host`.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from auroraview.core.retained_host import RetainedHost

logger = logging.getLogger(__name__)

_exit_callback: Optional[Callable[[], None]] = None


def _blender_exit_pre(_user_exit: bool) -> None:
    callback = _exit_callback
    if callback is not None:
        callback()


class BlenderRetainedHost(RetainedHost):
    """Blender: ``bpy.app.timers`` drive polling and ``exit_pre`` closes windows."""

    name = "blender"
    requires_main_interpreter = False
    polls_on_host_timer = True

    def detect(self) -> bool:
        try:
            import bpy  # noqa: F401
        except ImportError:
            return False
        return True

    def install_exit_hook(self, on_exit: Callable[[], None]) -> None:
        global _exit_callback
        import bpy

        if not hasattr(bpy.app.handlers, "exit_pre"):
            raise RuntimeError("Blender exit_pre is required for retained windows")
        _exit_callback = on_exit
        handler = _blender_exit_pre
        bpy.app.handlers.persistent(handler)
        if handler not in bpy.app.handlers.exit_pre:
            bpy.app.handlers.exit_pre.append(handler)

    def release_exit_hook(self) -> None:
        global _exit_callback
        _exit_callback = None
        try:
            import bpy

            handlers = bpy.app.handlers.exit_pre
            if _blender_exit_pre in handlers:
                handlers.remove(_blender_exit_pre)
        except (ImportError, AttributeError, ValueError):
            logger.debug("Retained Blender exit handler already unavailable", exc_info=True)

    def start_poll(self, poll: Callable[[], bool]) -> Optional[Any]:
        try:
            import bpy
        except ImportError:
            return None

        def timer():
            return None if poll() else 0.02

        bpy.app.timers.register(timer, first_interval=0.02, persistent=True)
        return timer

    def stop_poll(self, handle: Any) -> None:
        try:
            import bpy

            if bpy.app.timers.is_registered(handle):
                bpy.app.timers.unregister(handle)
        except (ImportError, ValueError):
            logger.debug("Retained poll timer already stopped", exc_info=True)


_host = BlenderRetainedHost()


def get_retained_host() -> BlenderRetainedHost:
    """Return the process-wide compatibility host for shared exit ownership."""
    return _host
