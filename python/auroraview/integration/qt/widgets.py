"""Mount a Core WebView in a borrowed Qt widget."""

from __future__ import annotations

from typing import Any, Optional


def embed_in_widget(
    target_widget: Any,
    *,
    url: Optional[str] = None,
    html: Optional[str] = None,
    webview: Any = None,
    margins: int = 0,
    debug: bool = False,
    api: Any = None,
    executor: Any = None,
    **webview_kwargs: Any,
) -> Any:
    """Embed a Core ``QtWebView`` directly inside any existing Qt ``QWidget``.

    If ``target_widget`` has no layout yet, a ``QVBoxLayout`` is created on it.
    Returns the mounted ``QtWebView`` instance.
    """
    if executor is not None:
        return executor.call(
            embed_in_widget,
            target_widget,
            url=url,
            html=html,
            webview=webview,
            margins=margins,
            debug=debug,
            api=api,
            **webview_kwargs,
        )
    if callable(getattr(target_widget, "thread", None)):
        from qtpy.QtCore import QThread

        if target_widget.thread() != QThread.currentThread():
            raise RuntimeError("Embedding requires the target widget's owner thread")
    if hasattr(target_widget, "winId"):
        target_widget.winId()

    created = webview is None
    parent_fn = getattr(webview, "parent", None)
    previous_parent = parent_fn() if callable(parent_fn) else None
    if created:
        from auroraview import QtWebView

        webview = QtWebView(
            parent=target_widget,
            url=url,
            html=html,
            dev_tools=debug,
            **webview_kwargs,
        )
    elif hasattr(webview, "setParent"):
        parent_fn = getattr(webview, "parent", None)
        current_parent = parent_fn() if callable(parent_fn) else None
        if current_parent is not target_widget:
            webview.setParent(target_widget)

    try:
        if api is not None:
            webview.bind_api(api)
        layout = target_widget.layout()
        if layout is None:
            from qtpy.QtWidgets import QVBoxLayout

            layout = QVBoxLayout(target_widget)
            layout.setContentsMargins(margins, margins, margins, margins)
            layout.setSpacing(0)
        elif margins:
            layout.setContentsMargins(margins, margins, margins, margins)
        layout.addWidget(webview)
        webview.show()
    except Exception:
        if created:
            webview.close()
        elif callable(getattr(webview, "setParent", None)):
            webview.setParent(previous_parent)
        raise
    return webview
