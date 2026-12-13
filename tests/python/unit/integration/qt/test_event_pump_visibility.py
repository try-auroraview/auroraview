# -*- coding: utf-8 -*-
"""Fake-Qt tests for the event-pump and hidden-state optimisation."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[5]
PACKAGE_ROOT = ROOT / "python"


def _install_fake_qt(monkeypatch):
    qtcore = types.ModuleType("qtpy.QtCore")
    app_type = type("QCoreApplication", (), {})
    app_type.processEvents = MagicMock()
    qtcore.QCoreApplication = app_type
    timer_type = type("QTimer", (), {})
    timer_type.singleShot = MagicMock()
    qtcore.QTimer = timer_type
    qtcore.QEvent = object
    qtcore.Qt = types.SimpleNamespace()
    qtcore.Signal = object
    qtcore.Slot = lambda *args, **kwargs: lambda fn: fn
    qtwidgets = types.ModuleType("qtpy.QtWidgets")
    qtwidgets.QApplication = qtcore.QCoreApplication
    qtwidgets.QFrame = object
    qtwidgets.QLabel = object
    qtwidgets.QStackedWidget = object
    qtwidgets.QVBoxLayout = object
    qtwidgets.QWidget = object
    qtwidgets.QFileDialog = object
    qtgui = types.ModuleType("qtpy.QtGui")
    qtgui.QWindow = object
    qtgui.QIcon = object
    qtpy = types.ModuleType("qtpy")
    qtpy.QtCore = qtcore
    qtpy.QtWidgets = qtwidgets
    qtpy.QtGui = qtgui
    qtpy.API_NAME = "Fake"
    qtpy.QT_VERSION = "5.15.0"
    for name, module in (
        ("qtpy", qtpy),
        ("qtpy.QtCore", qtcore),
        ("qtpy.QtGui", qtgui),
        ("qtpy.QtWidgets", qtwidgets),
    ):
        monkeypatch.setitem(sys.modules, name, module)
    return qtcore


def _load(name: str, relative: str):
    path = PACKAGE_ROOT / relative
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(PACKAGE_ROOT))
    fake_qt = _install_fake_qt(monkeypatch)
    event_processor = _load(
        "fake_qt_event_processor", "auroraview/integration/qt/event_processor.py"
    )
    embedding = _load("fake_qt_embedding", "auroraview/integration/qt/embedding.py")
    lifecycle = _load("fake_qt_lifecycle", "auroraview/integration/qt/lifecycle.py")
    return event_processor, embedding, lifecycle, fake_qt


def test_event_processor_drains_ipc_without_qt_reentry(modules):
    event_processor, _embedding, _lifecycle, fake_qt = modules
    view = MagicMock()
    processor = event_processor.QtEventProcessor(view)

    processor.process()

    fake_qt.QCoreApplication.processEvents.assert_not_called()
    view.process_events_ipc_only.assert_called_once_with()
    view.process_events.assert_not_called()
    assert processor._process_count == 1


def test_event_processor_falls_back_without_ipc_api(modules):
    event_processor, _embedding, _lifecycle, fake_qt = modules
    view = MagicMock(spec=["process_events"])

    event_processor.QtEventProcessor(view).process()

    fake_qt.QCoreApplication.processEvents.assert_not_called()
    view.process_events.assert_called_once_with()


def test_hidden_geometry_sync_defers_without_native_work(modules):
    _event_processor, _embedding, lifecycle, fake_qt = modules
    host = MagicMock()
    host._is_closing = False
    host._geometry_sync_in_progress = False
    host._child_window_fix_in_progress = False
    host.isVisible.return_value = False
    callbacks = []
    fake_qt.QTimer.singleShot.side_effect = lambda delay, cb: callbacks.append((delay, cb))

    with patch.object(lifecycle, "QTimer", fake_qt.QTimer):
        lifecycle._delayed_geometry_sync(host, retries_left=3)

    host._force_container_geometry.assert_not_called()
    assert callbacks == []
    assert host._deferred_geometry_sync is True
    host.isVisible.return_value = True
    for _ in range(2):
        lifecycle.LifecycleMixin._resume_visible_geometry(host)
    host._force_container_geometry.assert_called_once_with()


def test_hidden_child_fix_defers_without_native_work(modules, monkeypatch):
    _event_processor, embedding, _lifecycle, _fake_qt = modules
    host = MagicMock()
    host._is_closing = False
    host._geometry_sync_in_progress = False
    host._child_window_fix_in_progress = False
    host.isVisible.return_value = False
    backend = MagicMock()
    callbacks = []
    fake_timer = type("QTimer", (), {})
    fake_timer.singleShot = MagicMock(side_effect=lambda delay, cb: callbacks.append((delay, cb)))
    monkeypatch.setattr("auroraview.integration.qt.platforms.get_backend", lambda: backend)

    with patch.object(embedding, "QTimer", fake_timer), patch(
        "auroraview.integration.qt.platforms.get_backend", return_value=backend
    ):
        embedding.EmbeddingMixin._schedule_child_window_fixes(host, 0xABCD)

    backend._fix_all_child_windows.assert_not_called()
    assert [delay for delay, _cb in callbacks] == [250, 1000]
    with patch.object(embedding, "QTimer", fake_timer):
        for _, callback in list(callbacks):
            callback()
    assert len(callbacks) == 2  # no recurring work while hidden
    assert host._deferred_child_fix == 0xABCD
    host.get_hwnd.return_value = 0xABCD
    host.isVisible.return_value = True
    for _ in range(2):
        _lifecycle.LifecycleMixin._resume_visible_geometry(host)
    host._schedule_child_window_fixes.assert_called_once_with(0xABCD)


def test_reshow_drops_an_old_or_replaced_controller(modules):
    _event_processor, _embedding, lifecycle, _qt = modules
    host = MagicMock()
    host._is_closing = False
    host._deferred_child_fix = 0xABCD
    host.get_hwnd.return_value = 0xDCBA
    host.isVisible.return_value = True
    lifecycle.LifecycleMixin._resume_visible_geometry(host)
    assert host._deferred_child_fix is None
    host._schedule_child_window_fixes.assert_not_called()
