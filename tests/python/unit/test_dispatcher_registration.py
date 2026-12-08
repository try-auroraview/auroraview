"""External host packages can replace dispatchers without host discovery."""

from unittest.mock import patch

import pytest

from auroraview.utils.thread_dispatcher import registry
from auroraview.utils.thread_dispatcher.base import ThreadDispatcherBackend


class ExternalDispatcher(ThreadDispatcherBackend):
    def is_available(self):
        return True

    def run_deferred(self, func, *args, **kwargs):
        return func(*args, **kwargs)

    def run_sync(self, func, *args, **kwargs):
        return func(*args, **kwargs)


@pytest.fixture(autouse=True)
def isolated_registry():
    entries = list(registry._DISPATCHER_BACKENDS)
    cached = registry._cached_backend
    builtins = registry._builtins_registered
    registry.clear_dispatcher_backends()
    yield
    registry._DISPATCHER_BACKENDS[:] = entries
    registry._cached_backend = cached
    registry._builtins_registered = builtins


def test_external_registration_is_lazy_and_replaces_the_builtin_slot():
    with patch.object(
        registry.importlib, "import_module", side_effect=AssertionError("host import")
    ):
        registry.register_dispatcher_backend(ExternalDispatcher, priority=200, name="Maya")
        registry.register_dispatcher_backend(ExternalDispatcher, priority=200, name="Maya")
    entries = registry._DISPATCHER_BACKENDS
    assert len([entry for entry in entries if entry[2] == "Maya"]) == 1
    assert next(entry[1] for entry in entries if entry[2] == "Maya") is ExternalDispatcher
    assert {entry[2] for entry in entries} >= {"Maya", "Houdini", "Fallback"}
    assert registry.get_dispatcher_backend().__class__ is ExternalDispatcher


def test_replacement_invalidates_the_selected_dispatcher():
    registry.register_dispatcher_backend(ExternalDispatcher, priority=300, name="External")
    first = registry.get_dispatcher_backend()

    class Replacement(ExternalDispatcher):
        pass

    registry.register_dispatcher_backend(Replacement, priority=300, name="External")
    second = registry.get_dispatcher_backend()
    assert type(first) is ExternalDispatcher
    assert type(second) is Replacement


def test_string_registration_retains_priority_and_slot_without_importing():
    registry.register_dispatcher_backend("external_host:Dispatcher", priority=999, name="Maya")
    entries = registry._DISPATCHER_BACKENDS
    assert entries[0] == (999, "external_host:Dispatcher", "Maya")
    assert len(entries) == 8
