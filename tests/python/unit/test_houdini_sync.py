"""Contract for the built-in Houdini dispatcher, using no native SDK."""

from __future__ import annotations

import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from auroraview.utils.thread_dispatcher.backends.houdini import HoudiniDispatcherBackend


def _worker(backend, callback):
    result = {}

    def invoke():
        try:
            result["value"] = backend.run_sync(callback, 7, flag=True)
        except Exception as exc:
            result["error"] = exc

    return threading.Thread(target=invoke, daemon=True), result


def test_owner_never_waits_for_the_houdini_event_loop(monkeypatch):
    sdk = SimpleNamespace(executeInMainThreadWithResult=Mock(side_effect=AssertionError))
    monkeypatch.setitem(sys.modules, "hdefereval", sdk)
    backend = HoudiniDispatcherBackend()
    assert backend.run_sync(lambda x, *, y: x + y, 5, y=4) == 9
    sdk.executeInMainThreadWithResult.assert_not_called()


@pytest.mark.parametrize("entry", ["executeInMainThreadWithResult", "executeInMainThread"])
def test_queued_worker_runs_on_owner_and_keeps_arguments(monkeypatch, entry):
    from queue import Queue

    queued = Queue()
    done = threading.Event()
    result = []

    def submit(callback):
        queued.put(callback)
        assert done.wait(3)
        return result[0]

    monkeypatch.setitem(sys.modules, "hdefereval", SimpleNamespace(**{entry: submit}))
    thread, outcome = _worker(
        HoudiniDispatcherBackend(),
        lambda x, *, flag: (x, flag, threading.get_ident()),
    )
    thread.start()
    try:
        callback = queued.get(timeout=3)
        assert thread.is_alive()
        result.append(callback())
    finally:
        done.set()
        thread.join(3)
    assert not thread.is_alive()
    assert outcome == {"value": (7, True, threading.get_ident())}


def test_missing_sync_api_cannot_execute_on_a_worker(monkeypatch):
    monkeypatch.setitem(sys.modules, "hdefereval", SimpleNamespace())
    callback = Mock()
    thread, result = _worker(HoudiniDispatcherBackend(), callback)
    thread.start()
    thread.join(3)
    assert not thread.is_alive()
    assert isinstance(result["error"], RuntimeError)
    callback.assert_not_called()


def test_sdk_failure_does_not_retry_the_legacy_method(monkeypatch):
    error = AttributeError("scheduling failed")
    legacy = Mock()
    sdk = SimpleNamespace(
        executeInMainThreadWithResult=Mock(side_effect=error),
        executeInMainThread=legacy,
    )
    monkeypatch.setitem(sys.modules, "hdefereval", sdk)
    thread, result = _worker(HoudiniDispatcherBackend(), lambda: None)
    thread.start()
    thread.join(3)
    assert not thread.is_alive()
    assert result["error"] is error
    legacy.assert_not_called()
