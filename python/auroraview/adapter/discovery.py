"""Read host metadata without importing installed adapters."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Iterable, List, Tuple

ENTRY_POINT_GROUP = "auroraview.hosts"


def host_slot(name: str) -> str:
    """Keep the legacy registry slot and dispatcher name during migration."""
    return "max" if name.strip().lower() in ("max", "3dsmax") else name


def host_id(name: str) -> str:
    return "3dsmax" if name == "max" else name


def _entries() -> Iterable[Any]:
    try:
        from importlib import metadata
    except ImportError:
        # Python 3.7 hosts can always register adapters explicitly.
        import importlib_metadata as metadata  # type: ignore[import-not-found]

    return _group(metadata.entry_points())


def _group(points: Any) -> Iterable[Any]:
    if hasattr(points, "select"):
        return points.select(group=ENTRY_POINT_GROUP)
    return points.get(ENTRY_POINT_GROUP, ())


def discover_hosts() -> Tuple[List[Tuple[str, str]], List[str]]:
    """Return unambiguous, lazy module:ClassName specs and diagnostics."""
    errors = []
    candidates = defaultdict(set)
    try:
        entries = list(_entries())
    except ImportError:
        return [], ["metadata_unavailable"]
    except Exception:
        return [], ["metadata_error"]
    for entry in entries:
        try:
            name = entry.name.strip().lower()
            module, _, attr = entry.value.strip().partition(":")
            if not (
                re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name)
                and all(part.isidentifier() for part in module.split("."))
                and attr.isidentifier()
            ):
                raise ValueError
            candidates[host_slot(name)].add(module + ":" + attr)
        except Exception:
            errors.append("invalid_entry_point")
    specs = []
    for name, values in sorted(candidates.items()):
        if len(values) == 1:
            specs.append((name, next(iter(values))))
        else:
            errors.append("ambiguous_entry_point:" + host_id(name))
    return specs, errors
