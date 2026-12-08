"""QObject bindings owned by Core; imports no Qt SDK."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from ._threading import ThreadBoundExecutor, on_owner, require_qt_owner

logger = logging.getLogger(__name__)

__all__ = ["QtObjectBridge", "QtProperty"]

_DEFAULT_WIDGET_SIGNALS: Tuple[str, ...] = (
    "valueChanged",
    "textChanged",
    "toggled",
    "currentTextChanged",
    "currentIndexChanged",
    "clicked",
    "stateChanged",
)

_COMMON_PROPERTY_PAIRS: Tuple[Tuple[str, str, str], ...] = (
    ("value", "value", "setValue"),
    ("text", "text", "setText"),
    ("checked", "isChecked", "setChecked"),
    ("currentText", "currentText", "setCurrentText"),
    ("currentIndex", "currentIndex", "setCurrentIndex"),
    ("enabled", "isEnabled", "setEnabled"),
    ("visible", "isVisible", "setVisible"),
    ("minimum", "minimum", "setMinimum"),
    ("maximum", "maximum", "setMaximum"),
    ("title", "title", "setTitle"),
)


def _json_safe(value: Any) -> Any:
    """Convert common Qt/Python values into JSON-serializable primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


@dataclass(frozen=True)
class QtProperty:
    """An explicitly exposed value; omit setter to make it read-only."""

    name: str
    getter: Callable[[], Any]
    setter: Optional[Callable[[Any], Any]] = None


class _BoundQtEntry:
    """Internal descriptor for a single live Qt object registered on a bridge."""

    def __init__(
        self,
        object_id: str,
        target: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
        property_bindings: Optional[Sequence[QtProperty]] = None,
    ) -> None:
        self._bindings = {item.name: item for item in (property_bindings or ())}
        if len(self._bindings) != len(property_bindings or ()):
            raise ValueError("Property binding names must be unique")
        if any(not name or not callable(item.getter) for name, item in self._bindings.items()):
            raise ValueError("Property bindings need a name and callable getter")
        self.object_id = object_id
        self.target = target
        self.label = label or object_id
        self.class_name = type(target).__name__
        self.properties = (
            list(properties) if properties is not None else self._discover_properties(target)
        )
        self.properties.extend(name for name in self._bindings if name not in self.properties)
        self.methods = list(methods) if methods is not None else []
        self.signal_names = list(signals) if signals is not None else self._discover_signals(target)
        self.connections: List[Tuple[Any, Callable[..., Any]]] = []

    @staticmethod
    def _discover_properties(target: Any) -> List[str]:
        found: List[str] = []
        for prop_name, getter_name, _setter_name in _COMMON_PROPERTY_PAIRS:
            if callable(getattr(target, getter_name, None)):
                found.append(prop_name)
        return found

    @staticmethod
    def _discover_signals(target: Any) -> List[str]:
        found: List[str] = []
        for sig_name in _DEFAULT_WIDGET_SIGNALS:
            sig = getattr(target, sig_name, None)
            if sig is not None and callable(getattr(sig, "connect", None)):
                found.append(sig_name)
        return found

    def read_property(self, name: str) -> Any:
        require_qt_owner(self.target)
        if name in self._bindings:
            return _json_safe(self._bindings[name].getter())
        if name not in self.properties:
            raise KeyError("Property {!r} is not exposed".format(name))
        for prop_name, getter_name, _setter_name in _COMMON_PROPERTY_PAIRS:
            if prop_name == name and callable(getattr(self.target, getter_name, None)):
                return _json_safe(getattr(self.target, getter_name)())
        if hasattr(self.target, "property") and callable(self.target.property):
            val = self.target.property(name)
            if val is not None:
                return _json_safe(val)
        if hasattr(self.target, name):
            attr = getattr(self.target, name)
            return _json_safe(attr() if callable(attr) else attr)
        raise KeyError("Property {!r} not found on Qt object {!r}".format(name, self.object_id))

    def write_property(self, name: str, value: Any) -> Any:
        require_qt_owner(self.target)
        if name in self._bindings:
            binding = self._bindings[name]
            if binding.setter is None:
                raise PermissionError("Property {!r} is read-only".format(name))
            binding.setter(value)
            return self.read_property(name)
        if name not in self.properties:
            raise KeyError("Property {!r} is not exposed".format(name))
        for prop_name, _getter_name, setter_name in _COMMON_PROPERTY_PAIRS:
            if prop_name == name and callable(getattr(self.target, setter_name, None)):
                getattr(self.target, setter_name)(value)
                return self.read_property(name)
        if hasattr(self.target, "setProperty") and callable(self.target.setProperty):
            if not self.target.setProperty(name, value):
                raise ValueError("Qt rejected property {!r}".format(name))
            return self.read_property(name)
        if hasattr(self.target, name):
            setattr(self.target, name, value)
            return _json_safe(value)
        raise KeyError(
            "Writable property {!r} not found on Qt object {!r}".format(name, self.object_id)
        )

    def snapshot(self) -> Dict[str, Any]:
        values: Dict[str, Any] = {}
        for prop in self.properties:
            try:
                values[prop] = self.read_property(prop)
            except Exception:
                values[prop] = None
        return {
            "id": self.object_id,
            "label": self.label,
            "class_name": self.class_name,
            "properties": list(self.properties),
            "values": values,
            "methods": list(self.methods),
            "signals": list(self.signal_names),
        }


class QtObjectBridge:
    """Bidirectional bridge between live Qt ``QObject`` / ``QWidget`` instances and AuroraView.

    Registers RPC endpoints under the ``qt`` namespace on a ``QtWebView`` (or
    any AuroraView-compatible view implementing ``bind_call`` and ``emit``):

    - ``qt.list_objects`` -> snapshots of all bound Qt objects & current values
    - ``qt.get_property`` -> read a property from a bound Qt object
    - ``qt.set_property`` -> write a property on a bound Qt object (loop-safe)
    - ``qt.invoke`` -> call an allowlisted method/slot on a bound Qt object

    Whenever a bound Qt widget emits one of its connected signals, the bridge
    pushes a ``qt.signal`` event (with ``object_id``, ``signal``, ``args``, and
    updated ``values``) to the WebView.
    """

    def __init__(self, webview: Any = None, *, namespace: str = "qt", executor: Any = None) -> None:
        if not namespace or "." in namespace:
            raise ValueError("namespace must be a non-empty single name")
        self._executor = executor if executor is not None else ThreadBoundExecutor()
        self._rpc_bindings: Dict[str, Callable[..., Any]] = {}
        self._webview = webview
        self._namespace = namespace
        self._objects: Dict[str, _BoundQtEntry] = {}
        self._syncing: Dict[str, int] = {}
        self._signal_listeners: List[Callable[[Dict[str, Any]], Any]] = []
        self._bound_to_webview = False
        self._disposed = False
        if webview is not None:
            self.attach(webview)

    @on_owner
    def attach(self, webview: Any) -> "QtObjectBridge":
        """Register ``qt.*`` RPC handlers on ``webview``."""
        require_qt_owner(webview)
        if self._disposed:
            raise RuntimeError("Cannot attach a disposed QtObjectBridge.")
        if self._bound_to_webview:
            if self._webview is not webview:
                raise ValueError("A QtObjectBridge belongs to one WebView.")
            return self
        for name in ("bind_call", "unbind_call", "is_method_bound", "emit"):
            if not callable(getattr(webview, name, None)):
                raise TypeError("WebView must implement {}".format(name))
        handlers = {
            self._namespace + ".list_objects": self._rpc_list_objects,
            self._namespace + ".get_property": self._rpc_get_property,
            self._namespace + ".set_property": self._rpc_set_property,
            self._namespace + ".invoke": self._rpc_invoke,
        }
        if any(webview.is_method_bound(name) for name in handlers):
            raise ValueError("Qt bridge namespace is already bound: " + self._namespace)
        self._webview = webview
        try:
            for name, handler in handlers.items():
                # Record before binding: native registration can fail after admission.
                self._rpc_bindings[name] = handler
                webview.bind_call(name, handler)
        except Exception:
            for name, handler in self._rpc_bindings.items():
                webview.unbind_call(name, handler)
            self._rpc_bindings.clear()
            self._webview = None
            raise
        self._bound_to_webview = True
        return self

    @on_owner
    def on_signal(self, listener: Callable[[Dict[str, Any]], Any]) -> None:
        """Register an optional Python-side observer for bridged Qt signal payloads."""
        self._signal_listeners.append(listener)

    @on_owner
    def bind(
        self,
        object_id: str,
        target: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
        property_bindings: Optional[Sequence[QtProperty]] = None,
    ) -> Dict[str, Any]:
        """Bind a live Qt ``QObject`` / ``QWidget`` under ``object_id``."""
        require_qt_owner(target)
        if self._disposed:
            raise RuntimeError("Cannot bind objects on a disposed QtObjectBridge.")
        if not object_id:
            raise ValueError("object_id must be a non-empty string.")
        if object_id in self._objects:
            self.unbind(object_id)

        entry = _BoundQtEntry(
            object_id,
            target,
            properties=properties,
            methods=methods,
            signals=signals,
            label=label,
            property_bindings=property_bindings,
        )
        for sig_name in entry.signal_names:
            sig = getattr(target, sig_name, None)
            if sig is None or not callable(getattr(sig, "connect", None)):
                continue

            def _make_slot(oid: str, sname: str) -> Callable[..., Any]:
                def _slot(*args: Any) -> None:
                    self._handle_qt_signal(oid, sname, args)

                return _slot

            slot = _make_slot(object_id, sig_name)
            try:
                sig.connect(slot)
                entry.connections.append((sig, slot))
            except Exception:
                logger.debug(
                    "Could not connect Qt signal %s.%s", object_id, sig_name, exc_info=True
                )

        self._objects[object_id] = entry
        return entry.snapshot()

    @on_owner
    def unbind(self, object_id: str) -> bool:
        """Disconnect signals and remove ``object_id`` from the bridge."""
        entry = self._objects.pop(object_id, None)
        if entry is None:
            return False
        for sig, slot in entry.connections:
            try:
                sig.disconnect(slot)
            except Exception:
                pass
        entry.connections.clear()
        return True

    @on_owner
    def list_objects(self) -> List[Dict[str, Any]]:
        """Return snapshots of all currently bound Qt objects."""
        return [entry.snapshot() for entry in self._objects.values()]

    @on_owner
    def get_property(self, object_id: str, name: str) -> Any:
        """Read a property from a bound Qt object."""
        entry = self._require(object_id)
        return entry.read_property(name)

    @on_owner
    def set_property(self, object_id: str, name: str, value: Any) -> Dict[str, Any]:
        """Write a property on a bound Qt object with loop-prevention guard."""
        entry = self._require(object_id)
        self._syncing[object_id] = self._syncing.get(object_id, 0) + 1
        try:
            updated = entry.write_property(name, value)
        finally:
            remaining = self._syncing.get(object_id, 1) - 1
            if remaining <= 0:
                self._syncing.pop(object_id, None)
            else:
                self._syncing[object_id] = remaining
        return {
            "ok": True,
            "object_id": object_id,
            "property": name,
            "value": updated,
            "snapshot": entry.snapshot(),
        }

    @on_owner
    def invoke(
        self,
        object_id: str,
        method: str,
        args: Optional[Iterable[Any]] = None,
    ) -> Dict[str, Any]:
        """Invoke an allowlisted method/slot on a bound Qt object."""
        entry = self._require(object_id)
        if method not in entry.methods:
            raise PermissionError(
                "Method {!r} is not exposed on Qt object {!r}".format(method, object_id)
            )
        fn = getattr(entry.target, method, None)
        if not callable(fn):
            raise AttributeError(
                "Method {!r} is not callable on Qt object {!r}".format(method, object_id)
            )
        call_args = list(args) if args is not None else []
        result = fn(*call_args)
        return {
            "ok": True,
            "object_id": object_id,
            "method": method,
            "result": _json_safe(result),
            "snapshot": entry.snapshot(),
        }

    @on_owner
    def dispose(self) -> None:
        """Disconnect all bridged Qt signals and clear object references."""
        if self._disposed:
            return
        self._disposed = True
        for oid in list(self._objects.keys()):
            self.unbind(oid)
        self._signal_listeners.clear()
        self._syncing.clear()
        view, self._webview = self._webview, None
        bindings, self._rpc_bindings = self._rpc_bindings, {}
        self._bound_to_webview = False
        if view is not None:
            for name, handler in bindings.items():
                view.unbind_call(name, handler)

    def _require(self, object_id: str) -> _BoundQtEntry:
        entry = self._objects.get(object_id)
        if entry is None:
            raise KeyError("Unknown bridged Qt object {!r}".format(object_id))
        require_qt_owner(entry.target)
        return entry

    @on_owner
    def _handle_qt_signal(self, object_id: str, signal_name: str, args: Tuple[Any, ...]) -> None:
        if self._syncing.get(object_id, 0) > 0:
            return
        entry = self._objects.get(object_id)
        if entry is None:
            return
        payload: Dict[str, Any] = {
            "object_id": object_id,
            "label": entry.label,
            "class_name": entry.class_name,
            "signal": signal_name,
            "args": [_json_safe(item) for item in args],
            "values": entry.snapshot()["values"],
        }
        emit = getattr(self._webview, "emit", None)
        if callable(emit):
            try:
                emit("{}.signal".format(self._namespace), payload)
            except Exception:
                logger.debug("Failed to emit Qt signal event to WebView", exc_info=True)
        for listener in list(self._signal_listeners):
            try:
                listener(payload)
            except Exception:
                logger.debug("QtObjectBridge listener failed", exc_info=True)

    # RPC adapters supporting both dict-payload and positional styles.
    def _rpc_list_objects(self, _params: Any = None) -> Dict[str, Any]:
        return {"ok": True, "objects": self.list_objects()}

    @staticmethod
    def _payload(params: Optional[Dict[str, Any]], kwargs: Dict[str, Any]) -> Dict[str, Any]:
        if params is not None and kwargs:
            raise TypeError("Use either a payload or keyword arguments.")
        return dict(params if params is not None else kwargs)

    def _rpc_get_property(
        self, params: Optional[Dict[str, Any]] = None, **kwargs: Any
    ) -> Dict[str, Any]:
        data = self._payload(params, kwargs)
        oid = str(data["object_id"])
        name = str(data["property"])
        return {
            "ok": True,
            "object_id": oid,
            "property": name,
            "value": self.get_property(oid, name),
        }

    def _rpc_set_property(
        self, params: Optional[Dict[str, Any]] = None, **kwargs: Any
    ) -> Dict[str, Any]:
        data = self._payload(params, kwargs)
        return self.set_property(str(data["object_id"]), str(data["property"]), data.get("value"))

    def _rpc_invoke(self, params: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        data = self._payload(params, kwargs)
        return self.invoke(str(data["object_id"]), str(data["method"]), data.get("args"))
