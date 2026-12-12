"""Embed an existing CueMesh Chat endpoint using AuroraView's host surfaces.

The reusable React components live at
https://github.com/try-auroraview/auroraview-agent-ui.
"""

import os
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit


class _HttpChatBackend:
    def call(self, name, params):
        raise NotImplementedError("CueMesh Chat uses HTTP for agent and DCC operations")


_HTTP_CHAT_BACKEND = _HttpChatBackend()


def chat_url(origin, app):
    """Identify the current local host so CueMesh can resolve it at send time."""
    url = urlsplit(origin)
    if (
        url.scheme not in ("http", "https")
        or url.hostname not in ("127.0.0.1", "::1", "localhost")
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("Use a loopback CueMesh Chat URL without credentials")
    query = urlencode({"dcc_app": app, "dcc_pid": os.getpid()})
    return urlunsplit((url.scheme, url.netloc, url.path or "/", query, ""))


def _show_dock(main_window, origin, app):
    from qtpy.QtCore import Qt
    from qtpy.QtWidgets import QDockWidget, QMainWindow

    if not isinstance(main_window, QMainWindow):
        raise RuntimeError("The DCC main window does not support Qt docking")
    if not main_window.isVisible():
        raise RuntimeError("Open the CueMesh dock after the DCC main window is visible")

    from auroraview import QtWebView

    url = chat_url(origin, app)
    name = "CueMeshAgentDock"
    dock = main_window.findChild(QDockWidget, name)
    if dock is None:
        dock = QDockWidget("CueMesh Agent", main_window)
        dock.setObjectName(name)
        dock.setMinimumWidth(280)
        main_window.addDockWidget(Qt.RightDockWidgetArea, dock)
    view = dock.widget()
    created = view is None
    if created:
        try:
            # A host process may already own a WebView2 environment with
            # different settings. Give CueMesh its own process-scoped profile.
            home = Path(os.environ.get("CUEMESH_HOME") or Path.home() / ".cuemesh")
            profile = home / "run" / "auroraview" / app / str(os.getpid())
            view = QtWebView(
                parent=dock, url=url, data_directory=str(profile.resolve()), auto_prewarm=False
            )
            dock.setWidget(view)
        except Exception:
            main_window.removeDockWidget(dock)
            dock.setObjectName("")
            dock.deleteLater()
            raise
    else:
        view.load_url(url)
    dock.show()
    dock.raise_()
    view.show()
    if created:
        main_window.resizeDocks([dock], [360], Qt.Horizontal)
    return dock


def show_maya(origin):
    """Call on Maya's main thread after startup."""
    from maya.OpenMayaUI import MQtUtil
    from qtpy import PYSIDE6
    from qtpy.QtWidgets import QMainWindow

    if PYSIDE6:
        from shiboken6 import wrapInstance
    else:
        from shiboken2 import wrapInstance

    handle = MQtUtil.mainWindow()
    if not handle:
        raise RuntimeError("Maya main window is unavailable")
    return _show_dock(wrapInstance(int(handle), QMainWindow), origin, "maya")


def show_3dsmax(origin):
    """Call on 3ds Max's main thread after startup."""
    from qtmax import DisableMaxAcceleratorsOnFocus, GetQMaxMainWindow

    dock = _show_dock(GetQMaxMainWindow(), origin, "3dsmax")
    # 3ds Max stacks new docks below the command panel by default.
    dock.setMinimumHeight(540)
    DisableMaxAcceleratorsOnFocus(dock.widget(), True)
    return dock


def show_blender(origin, adapter, context=None):
    """Open a native split with the registered AuroraView Blender extension."""
    return adapter.open_editor(
        context,
        split=True,
        url=chat_url(origin, "blender"),
        backend=_HTTP_CHAT_BACKEND,
    )
