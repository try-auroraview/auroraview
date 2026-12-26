"""Read-only context for a separate AuroraView borrowing a DCC Buddy service.

The application selects a running service. The page cannot select a network
destination, pass a tool name, start a service or change its owning document.
"""

import http.client
import json
import re
from contextlib import contextmanager

from ..adapter.ecosystem import routes

_MAX_BYTES = 256 * 1024
_ENDPOINT = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/mcp")


def _host_id(host):
    matches = routes(host) if isinstance(host, str) else ()
    if len(matches) != 1:
        raise ValueError("Expected one known DCC Buddy host")
    return matches[0].id


class _RegistrySession:
    """Retain the selected registration identity, never a whole registry snapshot."""

    _IDENTITY = ("mcp_url", "pid", "host_pid", "registered_at")

    def __init__(self, inventory, host, instance_id):
        if not callable(inventory) or not isinstance(instance_id, str) or not instance_id.strip():
            raise ValueError("An inventory reader and exact instance ID are required")
        self._inventory = inventory
        self._host = host
        self.instance_id = instance_id
        row = self._select()
        self.mcp_url = row.get("mcp_url")
        self._identity = tuple(row.get(key) for key in self._IDENTITY)

    def _select(self):
        rows = self._inventory().get("instances", [])
        matches = [row for row in rows if row.get("instance_id") == self.instance_id]
        if (
            len(matches) != 1
            or matches[0].get("status") != "available"
            or matches[0].get("dcc_type") != self._host
        ):
            raise RuntimeError("DCC Buddy registration is absent, ambiguous or unavailable")
        return matches[0]

    def current(self):
        row = self._select()
        if tuple(row.get(key) for key in self._IDENTITY) != self._identity:
            raise RuntimeError("DCC Buddy registration changed")
        return row

    @property
    def is_running(self):
        self.current()
        return True


def _read(port):
    # Do not follow redirects, use system proxies or pass credentials to a page.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request("GET", "/v1/context", headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError("Host context unavailable (HTTP {})".format(response.status))
        data = response.read(_MAX_BYTES + 1)
    finally:
        connection.close()
    if len(data) > _MAX_BYTES:
        raise ValueError("Host context exceeds the response limit")
    return json.loads(data.decode("utf-8"))


class Companion:
    """Pin a single live Core service and expose its published context only.

    Construct this on the trusted application side with a started DccServerBase.
    Reading metadata is not a scene operation or evidence the host is ticking.
    Run reads off the host UI thread. Reconnect by creating another companion.
    """

    def __init__(self, server, host):
        self._host = _host_id(host)
        self._server = server
        self._registry_only = False
        self._instance = server.instance_id
        self._url = server.mcp_url
        if not isinstance(self._instance, str) or not self._instance.strip():
            raise ValueError("A registered service instance is required")
        match = _ENDPOINT.fullmatch(self._url) if isinstance(self._url, str) else None
        if not match or int(match[1]) > 65535:
            raise ValueError("Expected a numeric loopback MCP endpoint")
        self._port = int(match[1])
        self._check_session()

    @classmethod
    def from_registry(cls, inventory, host, instance_id, *, registry_only=False):
        """Use a fresh local DCC Buddy inventory callback for an external service.

        An exact instance ID is required, even when only one editor is listed.
        Older services can explicitly expose registry metadata without HTTP.
        """
        if type(registry_only) is not bool:
            raise TypeError("registry_only must be a boolean")
        selected = _RegistrySession(inventory, _host_id(host), instance_id)
        context = cls(selected, host)
        context._registry_only = registry_only
        return context

    def _check_session(self):
        if (
            not self._server.is_running
            or self._server.instance_id != self._instance
            or self._server.mcp_url != self._url
        ):
            raise RuntimeError("DCC Buddy session ended or changed")

    def read(self):
        """Read the selected service's latest published metadata, without tool access."""
        result = {"dcc": self._host, "instance_id": self._instance}
        if self._registry_only:
            context = self._server.current()
            result["metadata_source"] = "registry"
        else:
            self._check_session()
            context = _read(self._port)
            self._check_session()
            if not isinstance(context, dict) or context.get("dcc") != self._host:
                raise ValueError("Unexpected DCC Buddy host")
        for key in ("display_name", "version", "scene"):
            value = context.get(key)
            if value is not None:
                if not isinstance(value, str):
                    raise ValueError("Expected text for " + key)
                result[key] = value
        documents = None if self._registry_only else context.get("documents")
        if documents is not None:
            if not isinstance(documents, list) or any(
                not isinstance(doc, str) for doc in documents
            ):
                raise ValueError("Expected document names")
            result["documents"] = documents
        return result

    @contextmanager
    def bind(self, view):
        """Bind on the view owner thread, without replacing another handler."""
        self._check_session()
        if view.is_method_bound("host.context"):
            raise RuntimeError("host.context is already bound on this view")
        read = self.read
        view.bind_call("host.context", read, allow_rebind=False)
        try:
            yield self
        finally:
            view.unbind_call("host.context", read)
