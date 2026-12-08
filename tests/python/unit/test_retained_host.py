"""Host lifecycle hooks for retained windows, without a native window."""

from pathlib import Path

import pytest

from auroraview.core import retained_host
from auroraview.core.retained_host import (
    RetainedHost,
    register_retained_host,
    resolve_retained_host,
    unregister_retained_host,
)


class FakeHost(RetainedHost):
    name = "fake"
    requires_main_interpreter = False
    polls_on_host_timer = True

    def __init__(self, present=True):
        self.present = present
        self.calls = []

    def detect(self):
        return self.present

    def install_exit_hook(self, on_exit):
        self.calls.append(("install", on_exit))

    def release_exit_hook(self):
        self.calls.append(("release",))

    def start_poll(self, poll):
        self.calls.append(("start", poll))
        return "handle"

    def stop_poll(self, handle):
        self.calls.append(("stop", handle))


@pytest.fixture(autouse=True)
def isolate_registry(monkeypatch):
    monkeypatch.setattr(retained_host, "_registered", [])
    monkeypatch.setattr(retained_host, "_BUILTIN_HOSTS", ())


def test_standalone_is_the_default_host():
    host = resolve_retained_host()
    assert type(host) is RetainedHost
    assert host.requires_main_interpreter
    assert not host.polls_on_host_timer
    assert host.start_poll(lambda: True) is None


def test_registered_host_wins_when_detected():
    host = FakeHost()
    register_retained_host(host)
    assert resolve_retained_host() is host


def test_registered_host_is_skipped_when_absent():
    register_retained_host(FakeHost(present=False))
    assert type(resolve_retained_host()) is RetainedHost


def test_registration_is_idempotent_and_reversible():
    host = FakeHost()
    register_retained_host(host)
    register_retained_host(host)
    unregister_retained_host(host)
    assert type(resolve_retained_host()) is RetainedHost
    unregister_retained_host(host)


def test_failing_detection_falls_through():
    class Broken(FakeHost):
        def detect(self):
            raise RuntimeError("host probe failed")

    register_retained_host(Broken())
    good = FakeHost()
    register_retained_host(good)
    assert resolve_retained_host() is good


def test_builtin_blender_host_requires_bpy(monkeypatch):
    import sys

    monkeypatch.setattr(
        retained_host,
        "_BUILTIN_HOSTS",
        ("auroraview.core.retained_hosts.blender:BlenderRetainedHost",),
    )
    monkeypatch.setitem(sys.modules, "bpy", None)
    assert type(resolve_retained_host()) is RetainedHost

    monkeypatch.setitem(sys.modules, "bpy", object())
    host = resolve_retained_host()
    assert host.name == "blender"
    assert host.polls_on_host_timer
    assert not host.requires_main_interpreter


def test_core_retained_window_has_no_host_sdk_references():
    source = Path(__file__).resolve().parents[3] / "python/auroraview/core/retained_window.py"
    text = source.read_text(encoding="utf-8")
    for forbidden in ("bpy", "blender", "Blender"):
        assert forbidden not in text, forbidden


def test_shared_host_exit_hook_stays_until_its_last_window(monkeypatch):
    from auroraview.core.retained_window import RetainedWindow

    host = FakeHost()
    window = object.__new__(RetainedWindow)
    sibling = object.__new__(RetainedWindow)
    window._host = sibling._host = host
    monkeypatch.setattr(RetainedWindow, "_instances", {sibling})
    window._release_exit_hook()
    assert host.calls == []
    RetainedWindow._instances.clear()
    window._release_exit_hook()
    assert host.calls == [("release",)]


def test_other_hosts_do_not_prevent_exit_hook_release(monkeypatch):
    from auroraview.core.retained_window import RetainedWindow

    host = FakeHost()
    window = object.__new__(RetainedWindow)
    other = object.__new__(RetainedWindow)
    window._host = host
    other._host = FakeHost()
    monkeypatch.setattr(RetainedWindow, "_instances", {other})
    window._release_exit_hook()
    assert host.calls == [("release",)]
    assert other._host.calls == []
