"""3ds Max dispatch through the Qt application owner thread."""

from .qt import QtDispatcherBackend


class MaxDispatcherBackend(QtDispatcherBackend):
    """Detect pymxs lazily and reuse the bounded Qt owner-thread dispatcher."""

    def is_available(self) -> bool:
        """Check if 3ds Max is available."""
        try:
            import pymxs  # noqa: F401

            return True
        except ImportError:
            return False
