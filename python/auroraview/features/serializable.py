"""Compatibility alias: ``Serializable`` now lives in :mod:`auroraview.core.serializable`."""

from __future__ import annotations

from auroraview.core.serializable import Serializable, _resolve_type_hints

__all__ = ["Serializable", "_resolve_type_hints"]
