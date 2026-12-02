# -*- coding: utf-8 -*-
"""AuroraView host-adapter and render-backend contracts.

This package is the **dependency-direction firewall** for the AuroraView
package split. It holds contracts, value types and registries -- and no host
implementation.

The invariant
-------------

::

    auroraview (core)   <-- imported by -->   auroraview_maya / _unreal / _unity
          |                                            |
          +----------------> adapter contracts <-------+

Core never imports a host module. Host packages import core and register an
adapter here. Discovery runs through :class:`HostRegistry`, so adding a host is
a registration, not an edit to core.

Quick start -- register a new host
----------------------------------

::

    from auroraview.adapter import HostAdapter, register_host_adapter

    class GodotHostAdapter(HostAdapter):
        id = "godot"
        display_name = "Godot"
        ui_framework = UiFramework.UNKNOWN
        thread_model = ThreadModel.HOST_UI_THREAD
        embed_mode = EmbedMode.FLOATING

        def detect(self):
            try:
                import godot  # noqa: F401
                return True
            except ImportError:
                return False

        def run_deferred(self, func, *args, **kwargs):
            func(*args, **kwargs)

    register_host_adapter(GodotHostAdapter, priority=140)

Or without importing AuroraView at all, from a separate distribution::

    auroraview.adapter.register_host_adapter(
        "auroraview_godot.adapter:GodotHostAdapter", priority=140
    )

The ``"module:ClassName"`` form is resolved lazily, so ``auroraview_godot`` is
imported only when host discovery actually probes it.

Quick start -- pick a render backend
------------------------------------

::

    from auroraview.adapter import select_backend, probe_backend

    selection = select_backend()          # honours AURORAVIEW_BACKEND
    print(selection.name, selection.warnings)

    print(probe_backend("chromium").render())

Capability probing never raises
-------------------------------

Missing features are data, not exceptions. Probing returns a
:class:`CapabilitySupport` -- ``supported``, ``unsupported`` (with a reason and
a ``how_to_enable`` hint), or ``unknown``. The single raising call is
``CapabilitySupport.require(...)``, used only by callers that cannot degrade
gracefully.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Callable, Iterator, List, Optional, Tuple, Type, Union

logger = logging.getLogger(__name__)

from .backends import (
    ENV_BACKEND,
    BackendError,
    BackendFamily,
    BackendRegistry,
    ChromiumBackend,
    NativeWebviewBackend,
    RenderBackend,
    RenderSurface,
    SurfaceSpec,
    get_backend_registry,
    probe_backend,
    select_backend,
)
from .base import (
    EmbedMode,
    HostAdapter,
    HostError,
    HostInfo,
    ThreadModel,
    UiFramework,
)
from .capability import (
    CapabilityError,
    CapabilityReport,
    CapabilitySupport,
    Feature,
)
from .defaults import DCC_HOSTS, AdapterPriority
from .discovery import ENTRY_POINT_GROUP, discover_hosts, host_id, host_slot
from .hosts import (
    BlenderHostAdapter,
    DispatcherBackedHostAdapter,
    HoudiniHostAdapter,
    MaxHostAdapter,
    MayaHostAdapter,
    NukeHostAdapter,
    PowerPointHostAdapter,
    QtHostAdapterMixin,
    StandaloneHostAdapter,
    UnrealHostAdapter,
)
from .packages import (
    HostRegistration,
    RegistrationConflict,
    get_dispatcher_registry,
    get_host_package,
    register_host_package,
)
from .registry import REGISTRY_LOCK, Registry, RegistryEntry, Selection, load_spec

__all__ = [
    # capability
    "Feature",
    "CapabilitySupport",
    "CapabilityError",
    "CapabilityReport",
    # registry
    "Registry",
    "Selection",
    "load_spec",
    # host contract
    "UiFramework",
    "ThreadModel",
    "EmbedMode",
    "HostAdapter",
    "HostError",
    "HostInfo",
    "HostRegistry",
    "RegistryEntry",
    "HostRegistration",
    "RegistrationConflict",
    "get_dispatcher_registry",
    "register_host_package",
    "get_host_package",
    "AdapterPriority",
    "ENV_HOST",
    "ENTRY_POINT_GROUP",
    "get_host_registry",
    "register_host_adapter",
    "unregister_host_adapter",
    "clear_host_adapters",
    "list_host_adapters",
    "detect_host",
    "current_host",
    # built-in host adapters
    "DispatcherBackedHostAdapter",
    "QtHostAdapterMixin",
    "StandaloneHostAdapter",
    "MayaHostAdapter",
    "HoudiniHostAdapter",
    "NukeHostAdapter",
    "BlenderHostAdapter",
    "MaxHostAdapter",
    "UnrealHostAdapter",
    "PowerPointHostAdapter",
    # backend contract
    "BackendFamily",
    "BackendError",
    "BackendRegistry",
    "RenderBackend",
    "RenderSurface",
    "SurfaceSpec",
    "NativeWebviewBackend",
    "ChromiumBackend",
    "ENV_BACKEND",
    "get_backend_registry",
    "select_backend",
    "probe_backend",
]

#: Environment variable used to pin a host adapter.
ENV_HOST = "AURORAVIEW_HOST"

#: Python packaging entry-point group for external host adapter discovery.
ENTRY_POINT_GROUP = "auroraview.hosts"


def _iter_entry_points(group: str) -> List[Any]:
    """Return entry points in *group* across Python 3.7-3.13 without raising."""
    try:
        import importlib.metadata as importlib_metadata  # type: ignore
    except ImportError:  # pragma: no cover - Python 3.7 fallback
        try:
            import importlib_metadata  # type: ignore
        except ImportError:
            return []

    try:
        eps = importlib_metadata.entry_points()
    except Exception as exc:  # pragma: no cover - defensive
        logger.debug("Entry-point discovery failed for %s: %s", group, exc)
        return []

    if hasattr(eps, "select"):
        return list(eps.select(group=group))
    if isinstance(eps, dict):
        return list(eps.get(group, ()))
    return [ep for ep in eps if getattr(ep, "group", None) == group]


#: Spec accepted by :func:`register_host_adapter`.
HostSpec = Union[Type[HostAdapter], Callable[[], HostAdapter], str]


class HostRegistry(object):
    """Registry of host adapters.

    Wraps the shared :class:`~auroraview.adapter.registry.Registry` so host
    adapters use exactly the same priority / lazy-spec / env-override mechanics
    as render backends.

    The process-wide instance is available via :func:`get_host_registry`.
    """

    def __init__(self) -> None:
        self._registry: Registry = Registry(base=HostAdapter, kind="host adapter")
        self._builtins_registered = False
        self._entry_points_loaded = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Group metadata writes under the registry lock. Do not probe hosts here."""
        with self._registry.transaction():
            initialized = self._builtins_registered
            try:
                yield
            except BaseException:
                self._builtins_registered = initialized
                raise

    def register(self, adapter: "HostSpec", priority: int = 0, name: str = "") -> None:
        """Register an adapter class, factory, or ``"module:ClassName"`` spec.

        When *name* is omitted it defaults to the adapter's contract ``id``, so
        ``AURORAVIEW_HOST=maya`` matches the registered name.
        """
        if not name and isinstance(adapter, type):
            adapter_id = getattr(adapter, "id", None)
            if isinstance(adapter_id, str):
                name = adapter_id
        self._registry.register(adapter, priority=priority, name=host_slot(name))

    def unregister(self, name: str) -> bool:
        """Remove an adapter by name."""
        return self._registry.unregister(host_slot(name))

    def clear(self) -> None:
        """Remove every adapter."""
        with REGISTRY_LOCK:
            self._registry.clear()
            self._builtins_registered = False
            self._entry_points_loaded = False

    def names(self) -> List[str]:
        """Registered adapter names in priority order."""
        return self._registry.names()

    def entries(self) -> Tuple[RegistryEntry, ...]:
        """Return ordered metadata without loading plugins or calling detect()."""
        return tuple(self._registry.entries)

    def get_entry(self, name: str) -> Optional[RegistryEntry]:
        """Read one registered (priority, spec, name) without constructing or detecting a host.

        An optional integration can use the returned immutable tuple to restore
        a displaced adapter on unload. Check the current spec again before
        restoring it so a later registration keeps ownership.
        """
        return self._registry.get_entry(host_slot(name))

    def __len__(self) -> int:
        return len(self._registry)

    def load_entry_points(self) -> List[str]:
        """Add external adapters lazily. Existing registrations take precedence."""
        specs, errors = discover_hosts()
        entries = self.entries()
        names = {name.lower(): spec for _, spec, name in entries}
        for name, spec in specs:
            if name in names:
                if names[name] != spec:
                    errors.append("occupied_host:" + host_id(name))
            elif spec in names.values():
                errors.append("duplicate_spec:" + host_id(name))
            else:
                self.register(spec, priority=AdapterPriority.DCC_THRESHOLD, name=name)
                names[name] = spec
        return errors

    def catalog(self, name: Optional[str] = None, *, probe: bool = False) -> List[dict]:
        """Describe registered hosts. A filter never probes another host."""
        result = []
        for priority, spec, slot in self.entries():
            if name is not None and host_slot(name).strip().lower() != slot.lower():
                continue
            item = {
                "id": host_id(slot),
                "aliases": ["max"] if slot == "max" else [],
                "priority": priority,
                "status": "registered",
            }
            if isinstance(spec, type) and issubclass(spec, HostAdapter):
                for field in ("display_name", "ui_framework", "thread_model", "embed_mode"):
                    value = getattr(spec, field, None)
                    if isinstance(value, str):
                        item[field] = value
            if probe:
                item["status"] = self._probe(slot)
            result.append(item)
        return result

    def _probe(self, name: str) -> str:
        try:
            adapter = self._registry.build(name)
            if not isinstance(adapter, HostAdapter):
                return "error"
            return "detected" if adapter.detect() else "unavailable"
        except Exception:
            return "error"

    def list(self) -> List[Tuple[int, str, bool]]:
        """``(priority, name, detected)`` for every adapter, highest first."""
        result: List[Tuple[int, str, bool]] = []
        for priority, _spec, name in self.entries():
            result.append((priority, name, self._probe(name) == "detected"))
        return result

    def detect(self, env_override: Optional[str] = None) -> Optional[Selection]:
        """Detect the host, honouring an override (defaults to ``AURORAVIEW_HOST``)."""
        if env_override is None:
            env_override = os.environ.get(ENV_HOST, "")
        return self._registry.select(
            lambda adapter: adapter.detect(), env_override=host_slot(env_override)
        )

    def current(self) -> Optional[HostInfo]:
        """Return a :class:`HostInfo` snapshot of the detected host."""
        selection = self.detect()
        if selection is None:
            return None
        return selection.value.info()

    def load_entry_points(self, group: str = ENTRY_POINT_GROUP) -> int:
        """Lazily register host adapters advertised under *group* entry points.

        Entry points are registered as ``"module:ClassName"`` specs when possible
        so external host packages are not imported unless actually probed.
        """
        registered = 0
        for ep in _iter_entry_points(group):
            try:
                spec = getattr(ep, "value", None)
                name = getattr(ep, "name", "") or ""
                if isinstance(spec, str) and ":" in spec:
                    self.register(spec, priority=AdapterPriority.DCC_THRESHOLD, name=name)
                else:
                    loaded = ep.load()
                    self.register(loaded, priority=AdapterPriority.DCC_THRESHOLD, name=name)
                registered += 1
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("Failed to register host entry point %r: %s", ep, exc)
        self._entry_points_loaded = True
        return registered

    def register_builtins(self) -> None:
        """Register the built-in host adapters and entry points. Idempotent."""
        with REGISTRY_LOCK:
            if self._builtins_registered:
                return
            for host, _, priority in DCC_HOSTS:
                self.register(host, priority=priority)
            self.register(PowerPointHostAdapter, priority=AdapterPriority.NON_PYTHON)
            self.register(StandaloneHostAdapter, priority=AdapterPriority.STANDALONE)
            self._builtins_registered = True
            if not self._entry_points_loaded:
                self.load_entry_points()


_HOST_REGISTRY = HostRegistry()


def get_host_registry() -> HostRegistry:
    """Return the process-wide registry with lazy built-in host descriptors."""
    _HOST_REGISTRY.register_builtins()
    return _HOST_REGISTRY


def _registry() -> HostRegistry:
    """Backwards-compatible alias for :func:`get_host_registry`."""
    return get_host_registry()


def register_host_adapter(adapter: HostSpec, priority: int = 0, name: str = "") -> None:
    """Register a host adapter.

    Args:
        adapter: A :class:`HostAdapter` subclass, a zero-argument factory, or a
            ``"module:ClassName"`` string. The string form is imported lazily,
            which is how a separate ``auroraview_<host>`` distribution plugs in
            without AuroraView importing it.
        priority: Higher is probed first; see :class:`AdapterPriority`.
        name: Optional display name; defaults to the class name.

    Registering the same adapter twice updates its priority in place.
    """
    _registry().register(adapter, priority=priority, name=name)


def unregister_host_adapter(name: str) -> bool:
    """Remove a host adapter by name. Returns whether it was present."""
    return _registry().unregister(name)


def clear_host_adapters() -> None:
    """Remove every registered host adapter.

    Mainly for tests: ``register_host_adapter`` mutates process-wide state.
    """
    _registry().clear()


def list_host_adapters() -> List[Tuple[int, str, bool]]:
    """Return ``(priority, name, detected)`` for every adapter, highest first.

    Mirrors
    :func:`auroraview.utils.thread_dispatcher.list_dispatcher_backends` so
    diagnostics output looks the same in both languages.
    """
    return _registry().list()


def detect_host(env_override: Optional[str] = None) -> Optional[Selection]:
    """Detect the current host.

    Args:
        env_override: Explicit override; defaults to the ``AURORAVIEW_HOST``
            environment variable.

    Returns:
        A :class:`Selection` whose ``.value`` is the detected
        :class:`HostAdapter`. Falls back through priority order to the
        standalone adapter, so this only returns ``None`` if even that was
        unregistered.
    """
    return _registry().detect(env_override=env_override)


def current_host(env_override: Optional[str] = None) -> Optional[HostInfo]:
    """Return a :class:`HostInfo` snapshot of the detected host."""
    if env_override is None:
        return _registry().current()
    selection = detect_host(env_override=env_override)
    if selection is None:
        return None
    return selection.value.info()
