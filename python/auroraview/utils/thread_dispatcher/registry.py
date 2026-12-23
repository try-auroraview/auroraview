"""Thread dispatch using Core's shared priority registry."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator, List, Optional, Tuple, Type, Union

from ...adapter.defaults import DCC_HOSTS, AdapterPriority
from ...adapter.registry import REGISTRY_LOCK, Registry, RegistryEntry
from .base import ThreadDispatcherBackend

ENV_DISPATCHER_BACKEND = "AURORAVIEW_DISPATCHER"
BackendSpec = Union[Type[ThreadDispatcherBackend], str]


class DispatcherPriority(AdapterPriority):
    """DCC priorities are shared with host discovery."""

    QT = 100
    FALLBACK = 0


def _name(spec: BackendSpec) -> str:
    name = spec.rsplit(":", 1)[-1] if isinstance(spec, str) else spec.__name__
    for suffix in ("Backend", "Dispatcher"):
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name[: -len(suffix)]
    return name


class DispatcherRegistry:
    """A dispatcher registry with lazy selection and non-probing metadata."""

    def __init__(self) -> None:
        self._registry = Registry(base=ThreadDispatcherBackend, kind="dispatcher")
        self._cached: Optional[ThreadDispatcherBackend] = None
        self._revision = 0
        self._initialized = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Keep selection state consistent with the committed registrations."""
        with self._registry.transaction():
            cached, revision, initialized = self._cached, self._revision, self._initialized
            try:
                yield
            except BaseException:
                self._cached, self._revision, self._initialized = cached, revision, initialized
                raise

    def register_builtins(self) -> None:
        """Populate lazy specs only. No SDK or Qt imports."""
        with REGISTRY_LOCK:
            if self._initialized:
                return
            for host, name, priority in DCC_HOSTS:
                self.register(host.dispatcher_spec, priority=priority, name=name)
            self.register(
                "auroraview.utils.thread_dispatcher.backends.qt:QtDispatcherBackend",
                priority=DispatcherPriority.QT,
                name="Qt",
            )
            self.register(
                "auroraview.utils.thread_dispatcher.backends.fallback:FallbackDispatcherBackend",
                priority=DispatcherPriority.FALLBACK,
                name="Fallback",
            )
            self._initialized = True

    def entries(self) -> Tuple[RegistryEntry, ...]:
        return tuple(self._registry.entries)

    def get_entry(self, name: str) -> Optional[RegistryEntry]:
        return self._registry.get_entry(name)

    def names(self) -> List[str]:
        return self._registry.names()

    def _invalidate(self) -> None:
        self._cached = None
        self._revision += 1

    def register(self, backend: BackendSpec, priority: int = 0, name: str = "") -> None:
        """Replace a named slot without probing it."""
        with REGISTRY_LOCK:
            self._registry.register(backend, priority=priority, name=name or _name(backend))
            self._invalidate()

    def unregister(self, name: str) -> bool:
        with REGISTRY_LOCK:
            removed = self._registry.unregister(name)
            if removed:
                self._invalidate()
            return removed

    def clear(self) -> None:
        with REGISTRY_LOCK:
            self._registry.clear()
            self._initialized = False
            self._invalidate()

    def current(self) -> ThreadDispatcherBackend:
        """Select outside the lock. Discard probes superseded by a registration."""
        while True:
            with REGISTRY_LOCK:
                if self._cached is not None:
                    return self._cached
                revision = self._revision
            selected = self._registry.select(
                lambda backend: (
                    isinstance(backend, ThreadDispatcherBackend) and backend.is_available()
                ),
                env_override=os.environ.get(ENV_DISPATCHER_BACKEND, ""),
            )
            with REGISTRY_LOCK:
                if revision != self._revision:
                    continue
                if selected is None:
                    raise RuntimeError("No thread dispatcher backend available!")
                if self._cached is None:
                    self._cached = selected.value
                return self._cached

    def probe(self, name: str) -> Optional[ThreadDispatcherBackend]:
        """Probe only the requested slot."""
        backend = self._registry.build(name)
        try:
            if isinstance(backend, ThreadDispatcherBackend) and backend.is_available():
                return backend
        except Exception:
            pass
        return None


_DISPATCHERS = DispatcherRegistry()


def get_dispatcher_registry() -> DispatcherRegistry:
    """Return the process-wide registry with built-in dispatchers."""
    _DISPATCHERS.register_builtins()
    return _DISPATCHERS


def dispatcher_entries() -> Tuple[RegistryEntry, ...]:
    """Return a read-only snapshot, without importing or probing candidates."""
    return get_dispatcher_registry().entries()


def register_dispatcher_backend(backend: BackendSpec, priority: int = 0, *, name: str = "") -> None:
    get_dispatcher_registry().register(backend, priority, name)


def unregister_dispatcher_backend(backend: BackendSpec) -> bool:
    """Remove a previously registered class or lazy module path."""
    with REGISTRY_LOCK:
        dispatchers = get_dispatcher_registry()
        for entry in dispatchers.entries():
            if entry.spec is backend or (isinstance(backend, str) and entry.spec == backend):
                return dispatchers.unregister(entry.name)
        return False


def clear_dispatcher_backends() -> None:
    get_dispatcher_registry().clear()


def get_dispatcher_backend() -> ThreadDispatcherBackend:
    return get_dispatcher_registry().current()


def list_dispatcher_backends() -> List[Tuple[int, str, bool]]:
    """Probe all backends. Use dispatcher_entries() for metadata only."""
    dispatchers = get_dispatcher_registry()
    return [
        (entry.priority, entry.name, dispatchers.probe(entry.name) is not None)
        for entry in dispatchers.entries()
    ]


def is_dcc_environment() -> bool:
    dispatchers = get_dispatcher_registry()
    return any(
        dispatchers.probe(entry.name) is not None
        for entry in dispatchers.entries()
        if entry.priority >= DispatcherPriority.DCC_THRESHOLD
    )


def get_current_dcc_name() -> Optional[str]:
    """Return the first available DCC backend's name."""
    dispatchers = get_dispatcher_registry()
    for entry in dispatchers.entries():
        if entry.priority >= DispatcherPriority.DCC_THRESHOLD:
            backend = dispatchers.probe(entry.name)
            if backend is not None:
                try:
                    return backend.get_name()
                except Exception:
                    continue
    return None
