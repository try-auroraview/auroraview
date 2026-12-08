"""Optional composite Qt/WebView panel built from shared Core helpers."""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence, Tuple

from auroraview.runtime import ResourceScope

from ._threading import ThreadBoundExecutor, on_owner
from .appearance import get_theme_tokens
from .bridge import QtObjectBridge
from .widgets import embed_in_widget


class HybridPanel:
    """Composite Qt + AuroraView panel combining native Qt controls and embedded WebViews.

    Constructs a real Qt ``QWidget`` containing a ``QSplitter``: one pane holds
    native Qt widgets (authored with PySide2/PySide6 or wrapped from Maya), and
    the other pane embeds a Core ``QtWebView``. A ``QtObjectBridge`` is wired
    automatically so native Qt widgets and the WebView stay in live two-way sync.
    """

    def __init__(
        self,
        *,
        parent: Any = None,
        orientation: str = "vertical",
        url: Optional[str] = None,
        html: Optional[str] = None,
        webview: Any = None,
        debug: bool = False,
        api: Any = None,
        split_sizes: Tuple[int, int] = (240, 420),
        executor: Any = None,
        **webview_kwargs: Any,
    ) -> None:
        from qtpy.QtCore import QCoreApplication, Qt, QThread
        from qtpy.QtWidgets import QSplitter, QVBoxLayout, QWidget

        self._executor = executor if executor is not None else ThreadBoundExecutor()
        self._executor.call(lambda: None)
        app = QCoreApplication.instance()
        if app is None or app.thread() != QThread.currentThread():
            raise RuntimeError("HybridPanel must be constructed on the Qt application thread")
        self._owns_view = webview is None
        old_parent = getattr(webview, "parent", None)
        self._borrowed_parent = old_parent() if callable(old_parent) else None
        self._scope = ResourceScope()
        scope = self._scope

        class PanelRoot(QWidget):
            def closeEvent(root, event):
                scope.close()
                super().closeEvent(event)

        self.root = PanelRoot(parent)
        try:
            self.root.setObjectName("AuroraViewHybridPanel")
            root_layout = QVBoxLayout(self.root)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(0)

            qt_orient = Qt.Horizontal if orientation == "horizontal" else Qt.Vertical
            self.splitter = QSplitter(qt_orient, self.root)
            root_layout.addWidget(self.splitter)

            self.qt_pane = QWidget(self.splitter)
            self.qt_pane.setObjectName("AuroraViewNativeQtPane")
            self.qt_layout = QVBoxLayout(self.qt_pane)
            self.qt_layout.setContentsMargins(8, 8, 8, 8)
            self.qt_layout.setSpacing(6)

            self.web_pane = QWidget(self.splitter)
            self.web_pane.setObjectName("AuroraViewEmbeddedWebPane")
            self.webview = embed_in_widget(
                self.web_pane,
                url=url,
                html=html,
                webview=webview,
                margins=0,
                debug=debug,
                api=api,
                **webview_kwargs,
            )

            if self._owns_view:
                self._scope.add(self.webview.close)
            else:
                self._scope.add(lambda: self.webview.setParent(self._borrowed_parent))
            self.splitter.addWidget(self.qt_pane)
            self.splitter.addWidget(self.web_pane)
            self.splitter.setSizes(list(split_sizes))

            self.bridge = QtObjectBridge(self.webview, executor=self._executor)
            self._scope.add(self.bridge.dispose)
            self.root.destroyed.connect(lambda *_args: scope.close())
            self.theme_tokens = get_theme_tokens(self.root)
        except Exception:
            try:
                self._scope.close()
            finally:
                self.root.close()
            raise

    @on_owner
    def add_qt_widget(
        self,
        object_id: str,
        widget: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
        add_to_layout: bool = True,
    ) -> Dict[str, Any]:
        """Add a native Qt widget to the Qt pane and bind it to ``self.bridge``."""
        if add_to_layout:
            self.qt_layout.addWidget(widget)
        return self.bridge.bind(
            object_id,
            widget,
            properties=properties,
            methods=methods,
            signals=signals,
            label=label,
        )

    @on_owner
    def bind_qt_object(
        self,
        object_id: str,
        target: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Bind any external Qt ``QObject`` / ``QWidget`` without reparenting it."""
        return self.bridge.bind(
            object_id,
            target,
            properties=properties,
            methods=methods,
            signals=signals,
            label=label,
        )

    @on_owner
    def dispose(self) -> None:
        """Disconnect bridged Qt signals and close the embedded WebView."""
        self._scope.close()
