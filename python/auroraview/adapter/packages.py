"""Public host-package registration and metadata lookup."""

from __future__ import annotations

import re
import sys
from inspect import isabstract
from typing import TYPE_CHECKING, NamedTuple, Optional, Tuple, Type

from .defaults import DCC_HOSTS, AdapterPriority
from .discovery import host_id, host_slot
from .hosts import DispatcherBackedHostAdapter
from .registry import REGISTRY_LOCK, RegistryEntry

if TYPE_CHECKING:
    from ..utils.thread_dispatcher.base import ThreadDispatcherBackend
    from ..utils.thread_dispatcher.registry import DispatcherRegistry


class RegistrationConflict(RuntimeError):
    """Another owner or a custom priority prevents a package from taking a slot."""


class HostRegistration(NamedTuple):
    """Snapshot of the two slots for a host. A missing side is explicit."""

    id: str
    host: Optional[RegistryEntry]
    dispatcher: Optional[RegistryEntry]


def get_dispatcher_registry() -> DispatcherRegistry:
    """Load the registry on demand, keeping SDK imports out of discovery."""
    from ..utils.thread_dispatcher import registry

    return registry.get_dispatcher_registry()


def _default(slot: str):
    return next((row for row in DCC_HOSTS if row[0].id == slot), None)


def get_host_package(name: str) -> Optional[HostRegistration]:
    """Look up both slots by host ID. Never construct candidates or fall back."""
    from . import get_host_registry

    slot = host_slot(name.strip().lower())
    default = _default(slot)
    dispatcher_name = default[1] if default else ("Fallback" if slot == "standalone" else slot)
    dispatchers = get_dispatcher_registry()
    with REGISTRY_LOCK:
        host = get_host_registry().get_entry(slot)
        dispatcher = dispatchers.get_entry(dispatcher_name)
        if host is None and dispatcher is None:
            return None
        return HostRegistration(host_id(slot), host, dispatcher)


def _spec(cls: type) -> str:
    return f"{cls.__module__}:{cls.__name__}"


def _check_slot(
    entries: Tuple[RegistryEntry, ...],
    name: str,
    priority: int,
    candidate: type,
    builtin: Optional[object],
) -> None:
    """Reject foreign owners, changed priorities and aliases before either write."""
    key = _spec(candidate)
    original_key = _spec(builtin) if isinstance(builtin, type) else builtin
    for entry in entries:
        spec = entry.spec
        same = spec is candidate or (isinstance(spec, str) and spec == key)
        if entry.name.casefold() == name.casefold():
            original = builtin is not None and (
                spec is builtin
                or (isinstance(spec, str) and spec == original_key)
                or (isinstance(builtin, str) and isinstance(spec, type) and _spec(spec) == builtin)
            )
            if entry.name != name or entry.priority != priority or not (same or original):
                raise RegistrationConflict(f"Custom registration owns {name!r}")
        elif same:
            raise RegistrationConflict(f"{name!r} is already registered as {entry.name!r}")


def register_host_package(
    host: Type[DispatcherBackedHostAdapter],
    dispatcher: Type[ThreadDispatcherBackend],
    *,
    priority: Optional[int] = None,
) -> HostRegistration:
    """Activate a host and its dispatcher together before creating views.

    Existing DCC slots retain their standard priority. A new host ID creates
    two matching slots and defaults to DCC_THRESHOLD. No discovery or SDK
    callbacks run during registration.
    """
    from . import get_host_registry

    slot, name, rank, original = _validate(host, dispatcher, priority)
    hosts = get_host_registry()
    backends = get_dispatcher_registry()
    with REGISTRY_LOCK:
        _check_slot(hosts.entries(), slot, rank, host, original)
        _check_slot(
            backends.entries(),
            name,
            rank,
            dispatcher,
            original.dispatcher_spec if original else None,
        )
        previous = hosts.get_entry(slot)
        backend = backends.get_entry(name)
        if previous and previous.spec is host and backend and backend.spec is dispatcher:
            return HostRegistration(host_id(slot), previous, backend)
        hosts.register(host, priority=rank, name=slot)
        try:
            backends.register(dispatcher, priority=rank, name=name)
        except Exception:
            if previous is None:
                hosts.unregister(slot)
            else:
                hosts.register(previous.spec, priority=previous.priority, name=slot)
            raise
        return HostRegistration(host_id(slot), hosts.get_entry(slot), backends.get_entry(name))


def _validate(host, dispatcher, priority):
    from ..utils.thread_dispatcher.base import ThreadDispatcherBackend

    if (
        not isinstance(host, type)
        or not issubclass(host, DispatcherBackedHostAdapter)
        or isabstract(host)
    ):
        raise TypeError("Expected a concrete dispatcher-backed host class")
    if (
        not isinstance(dispatcher, type)
        or not issubclass(dispatcher, ThreadDispatcherBackend)
        or isabstract(dispatcher)
    ):
        raise TypeError("Expected a concrete dispatcher class")
    if not isinstance(host.id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", host.id):
        raise ValueError("Expected a lowercase host ID")
    slot = host_slot(host.id)
    if slot in ("qt", "fallback", "standalone", "powerpoint"):
        raise ValueError(f"{slot!r} is not a DCC host slot")
    if (
        host.dispatcher_spec != _spec(dispatcher)
        or getattr(sys.modules.get(dispatcher.__module__), dispatcher.__name__, None)
        is not dispatcher
    ):
        raise ValueError(f"Dispatcher does not match {slot!r} dispatcher_spec")

    default = _default(slot)
    if default:
        original, name, rank = default
        if priority is not None and priority != rank:
            raise ValueError(f"{slot!r} requires priority {rank}")
    else:
        original, name = None, slot
        rank = AdapterPriority.DCC_THRESHOLD if priority is None else priority
    if type(rank) is not int or rank < AdapterPriority.DCC_THRESHOLD:
        raise ValueError("Expected an integer DCC priority")
    return slot, name, rank, original
