"""Public package activation, ownership and query contracts. No native SDK."""

import sys
from threading import Event, Thread

import pytest

from auroraview import adapter
from auroraview.adapter import (
    DispatcherBackedHostAdapter,
    HostRegistry,
    QtHostAdapterMixin,
    RegistrationConflict,
    RegistryEntry,
    get_dispatcher_registry,
    get_host_package,
    register_host_package,
)
from auroraview.utils.thread_dispatcher import (
    DispatcherRegistry,
    ThreadDispatcherBackend,
    get_dispatcher_backend,
    registry,
)


class ExampleDispatcher(ThreadDispatcherBackend):
    def is_available(self):
        return True

    def run_deferred(self, func, *args, **kwargs):
        func(*args, **kwargs)

    def run_sync(self, func, *args, **kwargs):
        return func(*args, **kwargs)


class ExampleHost(QtHostAdapterMixin, DispatcherBackedHostAdapter):
    id = "studio"
    display_name = "Studio"
    dispatcher_spec = __name__ + ":ExampleDispatcher"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    hosts = HostRegistry()
    hosts.register_builtins()
    dispatchers = DispatcherRegistry()
    dispatchers.register_builtins()
    monkeypatch.setattr(adapter, "get_host_registry", lambda: hosts)
    monkeypatch.setattr(registry, "get_dispatcher_registry", lambda: dispatchers)
    monkeypatch.delenv("AURORAVIEW_HOST", raising=False)
    monkeypatch.delenv("AURORAVIEW_DISPATCHER", raising=False)
    return hosts, dispatchers


@pytest.mark.parametrize(
    "key,slot,priority",
    [
        ("maya", "Maya", 200),
        ("houdini", "Houdini", 190),
        ("nuke", "Nuke", 180),
        ("blender", "Blender", 170),
        ("3dsmax", "Max", 160),
        ("unreal", "Unreal", 150),
    ],
)
def test_shared_defaults_and_external_activation(monkeypatch, isolated, key, slot, priority):
    hosts, dispatchers = isolated
    original = get_host_package(key)
    assert original.id == key
    assert original.host.priority == original.dispatcher.priority == priority
    assert original.dispatcher.name == slot
    assert original.host.spec.dispatcher_spec == original.dispatcher.spec
    host = type("PackageHost", (ExampleHost,), {"id": key})
    original_entries = hosts.entries(), dispatchers.entries()
    with monkeypatch.context() as guard:
        guard.setattr(
            ExampleDispatcher, "is_available", lambda self: pytest.fail("unexpected probe")
        )
        guard.setattr(ExampleHost, "detect", lambda self: pytest.fail("unexpected host detection"))
        registered = register_host_package(host, ExampleDispatcher)
        assert register_host_package(host, ExampleDispatcher) == registered
        assert registered == get_host_package(key.upper())
        assert registered == get_host_package(slot)
    assert registered.host.spec is host
    assert registered.dispatcher.spec is ExampleDispatcher
    assert registered.host.name == original.host.name
    for before, after, entry in zip(
        original_entries,
        (hosts.entries(), dispatchers.entries()),
        (registered.host, registered.dispatcher),
    ):
        assert tuple(entry if item.name == entry.name else item for item in before) == after
    monkeypatch.setenv("AURORAVIEW_DISPATCHER", slot)
    assert type(get_dispatcher_backend()) is ExampleDispatcher
    assert type(hosts.detect(key).value) is host


def test_third_party_id_uses_no_core_mapping(isolated):
    hosts, dispatchers = isolated
    assert get_host_package("studio") is None
    pair = register_host_package(ExampleHost, ExampleDispatcher, priority=301)
    assert pair.host == RegistryEntry(301, ExampleHost, "studio")
    assert pair.dispatcher == RegistryEntry(301, ExampleDispatcher, "studio")
    assert pair.host == hosts.get_entry("studio")
    assert pair.dispatcher == get_dispatcher_registry().get_entry("studio")
    assert type(dispatchers.current()) is ExampleDispatcher
    assert hosts.current().id == "studio"
    assert dispatchers.unregister("studio")
    assert get_host_package("studio").dispatcher is None
    assert hosts.unregister("studio")
    assert get_host_package("studio") is None


def test_reads_do_not_probe_and_snapshots_do_not_change(isolated):
    hosts, dispatchers = isolated
    hosts.register(lambda: pytest.fail("called factory"), priority=250, name="pipeline")
    dispatchers.register("not_installed:Pipeline", priority=250, name="pipeline")
    snapshot = get_host_package("pipeline")
    assert snapshot.dispatcher.spec == "not_installed:Pipeline"
    assert "not_installed" not in sys.modules
    assert isinstance(hosts.entries(), tuple) and isinstance(dispatchers.entries(), tuple)
    with pytest.raises(AttributeError):
        snapshot.host.priority = 0
    dispatchers.unregister("pipeline")
    assert snapshot.dispatcher.priority == 250


@pytest.mark.parametrize("target", ["host", "dispatcher"])
@pytest.mark.parametrize("problem", ["foreign", "priority", "alias", "lazy_alias", "case"])
def test_conflict_preserves_both_slots_and_selected_backend(isolated, target, problem):
    hosts, dispatchers = isolated
    host = type("StudioNuke", (ExampleHost,), {"id": "nuke"})
    is_host = target == "host"
    reg = hosts if is_host else dispatchers
    slot = "nuke" if is_host else "Nuke"
    spec = host if is_host else ExampleDispatcher
    if problem == "priority":
        reg.register(reg.get_entry(slot).spec, priority=999, name=slot)
    elif problem == "foreign":
        reg.register("external:Foreign", priority=180, name=slot)
    elif problem == "case":
        reg.register(spec, priority=180, name=slot.upper())
    else:
        if problem == "lazy_alias":
            spec = f"{spec.__module__}:{spec.__name__}"
        reg.register(spec, priority=500, name="Alias")
    before = hosts.entries(), dispatchers.entries()
    cached = dispatchers.current()
    with pytest.raises(RegistrationConflict):
        register_host_package(host, ExampleDispatcher)
    assert (hosts.entries(), dispatchers.entries()) == before
    assert dispatchers.current() is cached


@pytest.mark.parametrize("name", ["", "Bad ID", "qt", "fallback", "standalone", "powerpoint"])
def test_reserved_or_invalid_id_rejected(name):
    with pytest.raises(ValueError):
        register_host_package(type("Bad", (ExampleHost,), {"id": name}), ExampleDispatcher)


def test_invalid_pair_cannot_install_one_side(isolated):
    hosts, dispatchers = isolated
    before = hosts.entries(), dispatchers.entries()
    with pytest.raises(ValueError):
        register_host_package(adapter.NukeHostAdapter, ExampleDispatcher)
    with pytest.raises(TypeError):
        register_host_package(ExampleHost, ThreadDispatcherBackend)
    with pytest.raises(TypeError):
        register_host_package(object, ExampleDispatcher)
    with pytest.raises(ValueError):
        register_host_package(ExampleHost, ExampleDispatcher, priority=0)
    assert (hosts.entries(), dispatchers.entries()) == before


@pytest.mark.parametrize("name", ["nuke", "studio"])
@pytest.mark.parametrize("side", ["host", "dispatcher"])
@pytest.mark.parametrize("phase", ["before", "sort", "after"])
def test_failed_activation_restores_pair_and_cache(isolated, monkeypatch, name, side, phase):
    hosts, dispatchers = isolated
    host = type("External", (ExampleHost,), {"id": name})
    target = hosts if side == "host" else dispatchers
    error = RuntimeError("registration failed")

    class Rank(int):
        armed = False

        def __lt__(self, other):
            if self.armed:
                raise error
            return super().__lt__(other)

        def __gt__(self, other):
            if self.armed:
                raise error
            return super().__gt__(other)

    class Cached(ExampleDispatcher):
        pass

    # Include a priority tie and a real comparison that can fail during sorting.
    rank = Rank(180)
    target.register("unloaded:Peer", priority=rank, name="peer")
    target.register("unloaded:Other", priority=180, name="other")
    dispatchers.register(Cached, priority=310, name="cached")
    cached = dispatchers.current()
    before = hosts.entries(), dispatchers.entries()
    register = target.register

    def fail(*args, **kwargs):
        if phase == "after":
            register(*args, **kwargs)
        raise error

    with monkeypatch.context() as guard:
        if phase == "sort":
            guard.setattr(Rank, "armed", True)
        else:
            guard.setattr(target, "register", fail)
        with pytest.raises(RuntimeError) as raised:
            register_host_package(host, ExampleDispatcher, priority=180)
    assert raised.value is error
    assert (hosts.entries(), dispatchers.entries()) == before
    assert dispatchers.current() is cached

    pair = register_host_package(host, ExampleDispatcher, priority=180)
    assert pair == get_host_package(name)
    assert pair.host.spec is host and pair.dispatcher.spec is ExampleDispatcher
    assert pair.host.priority == pair.dispatcher.priority == 180
    monkeypatch.setenv("AURORAVIEW_DISPATCHER", pair.dispatcher.name)
    selected = dispatchers.current()
    assert type(selected) is ExampleDispatcher
    assert register_host_package(host, ExampleDispatcher, priority=180) == pair
    assert dispatchers.current() is selected
    for entries, table, change in zip(before, (hosts, dispatchers), (pair.host, pair.dispatcher)):
        assert [row for row in table.entries() if row.name != change.name] == [
            row for row in entries if row.name != change.name
        ]


@pytest.mark.parametrize("factory", [HostRegistry, DispatcherRegistry])
def test_interrupted_initialization_can_be_retried(factory):
    table = factory()
    with pytest.raises(KeyboardInterrupt):
        with table.transaction():
            table.register_builtins()
            expected = table.entries()
            raise KeyboardInterrupt
    assert not table.entries()
    table.register_builtins()
    assert table.entries() == expected
    assert expected


@pytest.mark.parametrize("rollback", [False, True], ids=["commit", "rollback"])
def test_inflight_probe_follows_committed_registration(isolated, monkeypatch, rollback):
    _, dispatchers = isolated
    started, proceed = Event(), Event()
    probes = []

    class Slow(ExampleDispatcher):
        def is_available(self):
            probes.append(self)
            started.set()
            assert proceed.wait(3)
            return True

    dispatchers.register(Slow, priority=300)
    register = dispatchers.register

    def fail_after(*args, **kwargs):
        register(*args, **kwargs)
        raise RuntimeError("late failure")

    result = []
    worker = Thread(target=lambda: result.append(dispatchers.current()))
    worker.start()
    try:
        assert started.wait(3)
        if rollback:
            monkeypatch.setattr(dispatchers, "register", fail_after)
            with pytest.raises(RuntimeError, match="late failure"):
                register_host_package(ExampleHost, ExampleDispatcher, priority=301)
        else:
            register_host_package(ExampleHost, ExampleDispatcher, priority=301)
    finally:
        proceed.set()
        worker.join(timeout=5)
    assert not worker.is_alive()
    assert result == [dispatchers.current()]
    assert len(probes) == 1
    if rollback:
        assert result[0] is probes[0]
    else:
        assert type(result[0]) is ExampleDispatcher


def test_repeat_keeps_live_dispatcher_and_does_not_reprobe(isolated):
    _, dispatchers = isolated
    register_host_package(ExampleHost, ExampleDispatcher, priority=310)
    first = dispatchers.current()
    register_host_package(ExampleHost, ExampleDispatcher, priority=310)
    assert dispatchers.current() is first


def test_query_does_not_fall_back_for_missing_hosts():
    assert get_host_package("unknown") is None
    assert get_host_package("standalone").dispatcher.name == "Fallback"
    assert get_host_package("powerpoint").dispatcher is None


def test_registered_lazy_specs_can_be_activated_without_importing(isolated):
    hosts, dispatchers = isolated
    hosts.register(__name__ + ":ExampleHost", priority=150, name="studio")
    dispatchers.register(ExampleHost.dispatcher_spec, priority=150, name="studio")
    pair = register_host_package(ExampleHost, ExampleDispatcher)
    assert pair.host.spec is ExampleHost and pair.dispatcher.spec is ExampleDispatcher
