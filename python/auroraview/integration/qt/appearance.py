"""Qt binding, pointer and palette helpers; SDK imports remain lazy."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple


def get_qt_binding() -> Tuple[Optional[str], Optional[int]]:
    """Return ``(binding_name, qt_major_version)`` for the active Qt runtime."""
    try:
        import qtpy

        api_name = getattr(qtpy, "API_NAME", None)
        qt_ver = getattr(qtpy, "QT_VERSION", "")
        major = int(str(qt_ver).split(".", 1)[0]) if qt_ver else None
        return (str(api_name) if api_name else None, major)
    except Exception:
        pass

    for mod_name, major in (
        ("PySide6", 6),
        ("PySide2", 5),
        ("PyQt6", 6),
        ("PyQt5", 5),
    ):
        try:
            __import__(mod_name)
            return (mod_name, major)
        except Exception:
            continue
    return (None, None)


def _resolve_wrap_instance() -> Any:
    """Return the active ``wrapInstance`` callable (shiboken6 / shiboken2 / sip)."""
    binding, _major = get_qt_binding()
    wrapper = {"PySide6": "shiboken6", "PySide2": "shiboken2"}.get(binding)
    if wrapper is not None:
        mod = __import__(wrapper)
        return mod.wrapInstance
    if binding in ("PyQt5", "PyQt6"):
        from qtpy import sip  # type: ignore

        return sip.wrapinstance
    raise ImportError("Cannot wrap a Qt pointer without an active PySide or PyQt binding.")


def wrap_widget(ptr: int, base_type: Any = None) -> Any:
    """Wrap a Maya ``MQtUtil`` integer pointer into a Qt widget instance."""
    if not ptr:
        raise ValueError("Cannot wrap a null Maya Qt widget pointer.")
    if base_type is None:
        from qtpy.QtWidgets import QWidget

        base_type = QWidget
    wrap_fn = _resolve_wrap_instance()
    return wrap_fn(int(ptr), base_type)


def _color_hex(color: Any, fallback: str) -> str:
    try:
        name = color.name()
        if isinstance(name, str) and name.startswith("#"):
            return name
    except Exception:
        pass
    return fallback


def get_theme_tokens(widget: Any = None) -> Dict[str, Any]:
    """Extract the current Qt palette and DPI metrics as CSS-friendly tokens.

    Falls back to the default dark studio palette when running without Qt.
    """
    tokens: Dict[str, Any] = {
        "bg": "#2b2b2b",
        "surface": "#373737",
        "surface_alt": "#444444",
        "well": "#1e1e1e",
        "border": "#525252",
        "text": "#e6e6e6",
        "text_muted": "#9c9c9c",
        "accent": "#5285a6",
        "accent_bright": "#64a5cf",
        "dpi_scale": 1.0,
        "qt_binding": get_qt_binding()[0] or "none",
    }
    try:
        from qtpy.QtGui import QPalette
        from qtpy.QtWidgets import QApplication

        target = widget
        if target is None:
            app = QApplication.instance()
            palette = app.palette() if app is not None else None
        else:
            palette = target.palette()

        if palette is not None:
            tokens["bg"] = _color_hex(palette.color(QPalette.Window), tokens["bg"])
            tokens["surface"] = _color_hex(palette.color(QPalette.Button), tokens["surface"])
            tokens["well"] = _color_hex(palette.color(QPalette.Base), tokens["well"])
            tokens["surface_alt"] = _color_hex(
                palette.color(QPalette.AlternateBase), tokens["surface_alt"]
            )
            tokens["text"] = _color_hex(palette.color(QPalette.WindowText), tokens["text"])
            tokens["accent"] = _color_hex(palette.color(QPalette.Highlight), tokens["accent"])

        if target is not None and hasattr(target, "devicePixelRatioF"):
            tokens["dpi_scale"] = float(target.devicePixelRatioF())
    except Exception:
        pass
    return tokens
