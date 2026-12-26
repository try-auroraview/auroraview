"""A companion borrows one service and cannot acquire another through the page."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from auroraview.adapter.ecosystem import ROUTES
from auroraview.dcc_mcp import Companion, companion


@pytest.fixture
def service():
    return SimpleNamespace(
        instance_id="editor-a", is_running=True, mcp_url="http://127.0.0.1:51001/mcp"
    )


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route.id)
def test_only_public_fields_for_the_declared_host(monkeypatch, service, route):
    public = {"dcc": route.id, "scene": "Scene A", "documents": ["Scene A"], "version": "4"}
    reader = Mock(return_value=dict(public, token="private", profile={"path": "private"}))
    monkeypatch.setattr(companion, "_read", reader)
    context = Companion(service, route.id)
    reader.assert_not_called()
    assert context.read() == dict(public, instance_id="editor-a")
    reader.assert_called_once_with(51001)
    with pytest.raises(TypeError):
        context.read(method="other")


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:123/mcp",
        "http://192.0.2.1:123/mcp",
        "http://127.0.0.1:0/mcp",
        "http://127.0.0.1:65536/mcp",
        "http://user@127.0.0.1:123/mcp",
        "http://127.0.0.1:123/mcp?x=y",
        "http://127.0.0.1:123/mcp/other",
        None,
    ],
)
def test_no_arbitrary_destinations(service, url):
    service.mcp_url = url
    with pytest.raises(ValueError, match="loopback"):
        Companion(service, "godot")


@pytest.mark.parametrize(
    "changed",
    [
        {"is_running": False},
        {"instance_id": "editor-b"},
        {"mcp_url": "http://127.0.0.1:123/mcp"},
    ],
)
def test_superseded_before_or_during_a_read(service, monkeypatch, changed):
    def replace(port):
        vars(service).update(changed)
        return {"dcc": "godot"}

    reader = Mock(side_effect=replace)
    monkeypatch.setattr(companion, "_read", reader)
    context = Companion(service, "godot")
    for _ in range(2):
        with pytest.raises(RuntimeError, match="session"):
            context.read()
    reader.assert_called_once()


@pytest.mark.parametrize(
    "invalid",
    [
        [],
        {},
        {"dcc": "other"},
        {"dcc": "maya", "scene": {}},
        {"dcc": "maya", "documents": "name"},
        {"dcc": "maya", "documents": [1]},
    ],
)
def test_reject_malformed_metadata(service, monkeypatch, invalid):
    monkeypatch.setattr(companion, "_read", lambda port: invalid)
    with pytest.raises(ValueError):
        Companion(service, "maya").read()


def test_scoped_binding_uses_callable_identity_even_on_failure(service):
    view = Mock()
    view.is_method_bound.return_value = False
    with pytest.raises(RuntimeError, match="closed"):
        with Companion(service, "godot").bind(view):
            raise RuntimeError("closed")
    args, kwargs = view.bind_call.call_args
    assert args[0] == "host.context"
    assert kwargs == {"allow_rebind": False}
    view.unbind_call.assert_called_once_with(*args)
    assert view.unbind_call.call_args[0][1] is args[1]
    assert service.is_running


def test_rejects_another_binding_without_replacing_or_unbinding_it(service):
    view = Mock()
    view.is_method_bound.return_value = True
    with pytest.raises(RuntimeError, match="already bound"):
        with Companion(service, "godot").bind(view):
            pytest.fail("An existing binding must not be borrowed")
    view.bind_call.assert_not_called()
    view.unbind_call.assert_not_called()


def test_requires_explicit_identity(service):
    for host in ("unknown", "", None):
        with pytest.raises(ValueError, match="known"):
            Companion(service, host)
    service.instance_id = None
    with pytest.raises(ValueError, match="registered"):
        Companion(service, "godot")


@pytest.fixture
def registered():
    return {
        "dcc_type": "3dsmax",
        "instance_id": "exact-id",
        "status": "available",
        "mcp_url": "http://127.0.0.1:50123/mcp",
        "pid": 23,
        "host_pid": 46,
        "registered_at": "first",
        "metadata": {"secret": "private"},
        "scene": "Saved",
    }


def test_registry_only_is_explicit_and_refreshes_without_http(registered, monkeypatch):
    monkeypatch.setattr(companion, "_read", lambda port: pytest.fail("unexpected HTTP"))
    client = Companion.from_registry(
        lambda: {"instances": [registered]}, "max", "exact-id", registry_only=True
    )
    registered["scene"] = "Active"
    assert client.read() == {
        "dcc": "3dsmax",
        "instance_id": "exact-id",
        "metadata_source": "registry",
        "scene": "Active",
    }


def test_http_error_does_not_silently_use_the_registry(registered, monkeypatch):
    client = Companion.from_registry(lambda: {"instances": [registered]}, "3dsmax", "exact-id")
    monkeypatch.setattr(companion, "_read", Mock(side_effect=RuntimeError("HTTP 404")))
    with pytest.raises(RuntimeError, match="HTTP 404"):
        client.read()


@pytest.mark.parametrize(
    "field", ["mcp_url", "pid", "host_pid", "registered_at", "status", "dcc_type"]
)
def test_registry_replacement_during_read_fails_closed(registered, field, monkeypatch):
    def change(port):
        registered[field] = "replacement"
        return {"dcc": "3dsmax"}

    monkeypatch.setattr(companion, "_read", change)
    client = Companion.from_registry(lambda: {"instances": [registered]}, "3dsmax", "exact-id")
    with pytest.raises(RuntimeError, match="registration"):
        client.read()


def test_registry_requires_one_exact_live_match(registered):
    other = dict(registered, instance_id="other-id")
    for entries in ([], [other], [registered, registered], [dict(registered, status="stale")]):
        with pytest.raises(RuntimeError, match="registration"):
            Companion.from_registry(lambda rows=entries: {"instances": rows}, "max", "exact-id")
    with pytest.raises(RuntimeError, match="registration"):
        Companion.from_registry(lambda: {"instances": [registered]}, "max", "exact")
    with pytest.raises(TypeError):
        Companion.from_registry(
            lambda: {"instances": [registered]}, "max", "exact-id", registry_only="yes"
        )


@pytest.mark.parametrize(
    "status,payload,error",
    [
        (302, b"", RuntimeError),
        pytest.param(200, b"x" * (256 * 1024 + 1), ValueError, id="oversize"),
        (200, b"not json", json.JSONDecodeError),
    ],
)
def test_http_failures_close_without_redirect_or_retry(monkeypatch, status, payload, error):
    client = Mock()
    response = client.getresponse.return_value
    response.status = status
    response.read.return_value = payload
    factory = Mock(return_value=client)
    monkeypatch.setattr(companion.http.client, "HTTPConnection", factory)
    with pytest.raises(error):
        companion._read(51001)
    factory.assert_called_once_with("127.0.0.1", 51001, timeout=2)
    client.request.assert_called_once_with(
        "GET", "/v1/context", headers={"Accept": "application/json"}
    )
    client.close.assert_called_once()
