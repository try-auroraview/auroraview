"""Release host resources before a Qt container closes or destroys its children."""

from __future__ import annotations

from typing import Any, Callable

from ._threading import require_qt_owner


def observe_widget_lifetime(widget: Any, release: Callable[[], None]) -> Callable[[], None]:
    """Return an idempotent disconnect function for one container lifetime.

    Maya can delete a workspace control without invoking its close command.
    ``destroyed`` is emitted before Qt destroys the children, so borrowed
    children can still be detached by the release callback.
    """
    require_qt_owner(widget)
    signal = widget.destroyed
    active = [True]
    connected = [True]
    observer = None

    def notify(*_args: Any) -> None:
        if active[0]:
            active[0] = False
            release()

    if callable(getattr(widget, "installEventFilter", None)):
        from qtpy.QtCore import QEvent, QObject

        class Observer(QObject):
            def eventFilter(self, _watched: Any, event: Any) -> bool:
                if event.type() in (QEvent.Close, QEvent.DeferredDelete):
                    notify()
                return False

        observer = Observer(widget)
        widget.installEventFilter(observer)
    signal.connect(notify)

    def disconnect() -> None:
        if not connected[0]:
            return
        connected[0] = False
        active[0] = False
        try:
            signal.disconnect(notify)
            if observer is not None:
                widget.removeEventFilter(observer)
        except RuntimeError:
            # Qt has already invalidated the container wrapper during destroyed.
            pass

    return disconnect
