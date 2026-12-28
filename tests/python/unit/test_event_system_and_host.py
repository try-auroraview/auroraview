# -*- coding: utf-8 -*-
"""Unit tests for unified Python event registry, closing veto, and adapter entry points."""

from __future__ import annotations

import sys
import types

from auroraview.adapter import (
    ENTRY_POINT_GROUP,
    AdapterPriority,
    EmbedMode,
    HostAdapter,
    HostRegistry,
    StandaloneHostAdapter,
    ThreadModel,
    UiFramework,
)
from auroraview.core.mixins.events import WebViewEventMixin
from auroraview.core.signals import Signal, SignalRegistry


class _DummyCore:
    """Minimal mock of _CoreWebView event API for unit testing."""

    def __init__(self) -> None:
        self.handlers = {}

    def on(self, event_name: str, callback) -> None:
        self.handlers.setdefault(event_name, []).append(callback)

    def off(self, event_name: str) -> None:
        self.handlers.pop(event_name, None)

    def fire(self, event_name: str, data=None):
        results = []
        for cb in list(self.handlers.get(event_name, [])):
            results.append(cb(data))
        return results


class _DummyWebView(WebViewEventMixin):
    def __init__(self) -> None:
        import threading

        self._core = _DummyCore()
        self._async_core = None
        self._async_core_lock = threading.Lock()
        self._event_handlers = {}
        self._event_handlers_lock = threading.Lock()
        self._post_eval_js_hook = None
        self._auto_process_events = lambda: None
        self._dcc_mode = False
        self._init_signals()

    def _get_active_core(self):
        return self._core

    def _is_core_owner(self, _core) -> bool:
        return True

    def _check_open(self) -> None:
        return None


class TestSignalCancellableAndSingleRegistry:
    def test_signal_emit_cancellable_veto(self):
        sig = Signal("closing")
        called = []
        sig.connect(lambda _v=None: called.append("first"))
        sig.connect(lambda _v=None: False)
        sig.connect(lambda _v=None: called.append("third"))

        allowed = sig.emit_cancellable({})
        assert allowed is False
        assert called == ["first", "third"]

    def test_signal_registry_emit_cancellable(self):
        reg = SignalRegistry()
        assert reg.emit_cancellable("missing", {}) is True
        reg.connect("closing", lambda _v=None: True)
        assert reg.emit_cancellable("closing", {}) is True
        reg.connect("closing", lambda _v=None: False)
        assert reg.emit_cancellable("closing", {}) is False

    def test_single_rust_dispatcher_and_real_disconnect(self):
        wv = _DummyWebView()
        calls_a = []
        calls_b = []

        id_a = wv.on("ping", lambda d: calls_a.append(d))
        id_b = wv.on("ping", lambda d: calls_b.append(d))

        # Only ONE bridge dispatcher should be registered on Rust core
        assert len(wv._core.handlers["ping"]) == 1

        wv._core.fire("ping", {"n": 1})
        assert calls_a == [{"n": 1}]
        assert calls_b == [{"n": 1}]

        # Disconnect first listener: second still receives
        assert wv.disconnect("ping", id_a) is True
        wv._core.fire("ping", {"n": 2})
        assert calls_a == [{"n": 1}]
        assert calls_b == [{"n": 1}, {"n": 2}]

        # Disconnect last listener (using 1-arg form): Rust core handler removed
        assert wv.disconnect(id_b) is True
        assert "ping" not in wv._core.handlers
        wv._core.fire("ping", {"n": 3})
        assert calls_b == [{"n": 1}, {"n": 2}]

    def test_on_closing_veto_propagates_and_fires_once(self):
        wv = _DummyWebView()
        seen = []

        @wv.on_closing
        def _deny(_data):
            seen.append("called")
            return False

        results = wv._core.fire("closing", {})
        assert seen == ["called"]
        assert results == [False]


class TestHostAdapterAndRegistry:
    @staticmethod
    def _patch_entry_points(monkeypatch, entry_points_fn):
        try:
            import importlib.metadata as importlib_metadata
        except ImportError:
            try:
                import importlib_metadata
            except ImportError:
                importlib_metadata = types.ModuleType("importlib_metadata")
                monkeypatch.setitem(sys.modules, "importlib_metadata", importlib_metadata)
        monkeypatch.setattr(importlib_metadata, "entry_points", entry_points_fn, raising=False)

    def test_entry_point_group_constant_matches_rfc(self):
        assert ENTRY_POINT_GROUP == "auroraview.hosts"

    def test_load_entry_points_registers_lazy_specs_without_eager_import(self, monkeypatch):
        imported = []

        class _LazyHostAdapter(HostAdapter):
            id = "lazy_dcc"
            display_name = "Lazy DCC"
            ui_framework = UiFramework.UNKNOWN
            thread_model = ThreadModel.HOST_UI_THREAD

            def __init__(self) -> None:
                imported.append("instantiated")

            @property
            def embed_mode(self) -> EmbedMode:
                return EmbedMode.FLOATING

            def detect(self) -> bool:
                return True

            def run_deferred(self, func, *args, **kwargs):
                func(*args, **kwargs)

        class _FakeEntryPoint:
            def __init__(self, name: str, value: str) -> None:
                self.name = name
                self.value = value
                self.group = ENTRY_POINT_GROUP

            def load(self):
                raise AssertionError("Eager ep.load() must not be called for module:Class specs")

        class _BrokenEntryPoint:
            name = "broken"
            value = "invalid_spec_no_colon"
            group = ENTRY_POINT_GROUP

            def load(self):
                raise ImportError("missing host package")

        fake_mod = types.ModuleType("_fake_lazy_host_mod")
        fake_mod.LazyHostAdapter = _LazyHostAdapter
        monkeypatch.setitem(sys.modules, "_fake_lazy_host_mod", fake_mod)

        class _FakeEntryPoints:
            def select(self, group: str):
                if group == ENTRY_POINT_GROUP:
                    return [
                        _FakeEntryPoint("lazy_dcc", "_fake_lazy_host_mod:LazyHostAdapter"),
                        _BrokenEntryPoint(),
                    ]
                return []

        self._patch_entry_points(monkeypatch, lambda: _FakeEntryPoints())

        reg = HostRegistry()
        reg.register(StandaloneHostAdapter, priority=AdapterPriority.STANDALONE)
        errors = reg.load_entry_points()

        assert "invalid_entry_point" in errors
        assert "lazy_dcc" in reg.names()
        # Not instantiated until detect() probes it
        assert imported == []

        selection = reg.detect()
        assert selection is not None
        assert selection.name == "lazy_dcc"
        assert imported == ["instantiated"]

    def test_register_builtins_does_not_scan_entry_points(self, monkeypatch):
        calls = []
        self._patch_entry_points(monkeypatch, lambda: calls.append("probed") or [])

        reg = HostRegistry()
        reg.register_builtins()
        reg.register_builtins()
        assert calls == []
        assert "standalone" in reg.names()
