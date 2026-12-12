"""Host discovery must be deterministic and safe to use in build tools."""

import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from auroraview import _host_cli, adapter
from auroraview.adapter import HostRegistry, StandaloneHostAdapter, discovery


@pytest.fixture
def registry(monkeypatch):
    isolated = HostRegistry()
    isolated.register_builtins()
    monkeypatch.setattr(adapter, "_HOST_REGISTRY", isolated)
    return isolated


@pytest.mark.parametrize("name", ["max", "3dsmax", "3DSMAX"])
def test_max_has_one_slot_and_one_public_id(registry, name):
    registry.register(lambda: StandaloneHostAdapter(), 160, name)
    assert registry.names().count("max") == 1
    assert "3dsmax" not in registry.names()
    assert registry.detect(name).via_env_override
    assert registry.catalog(name)[0]["id"] == "3dsmax"
    assert registry.catalog(name)[0]["aliases"] == ["max"]
    assert registry.unregister(name)


def test_inventory_never_builds_candidates_or_scans_plugins(registry, monkeypatch, capsys):
    def forbidden(*args):
        pytest.fail("unexpected discovery")

    monkeypatch.setattr(registry._registry, "build", forbidden)
    monkeypatch.setattr(discovery, "_entries", forbidden)
    assert _host_cli.run([]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["schema_version"] == 1
    assert report["platform"] == sys.platform
    assert report["python"] == list(sys.version_info[:3])
    assert all(row["status"] == "registered" for row in report["hosts"])
    hosts = {row["id"]: row for row in report["hosts"]}
    assert hosts["blender"]["embed_mode"] == "floating"
    assert hosts["maya"]["ui_framework"] == "qt"
    assert hosts["unreal"]["thread_model"] == "game_thread"


def test_requested_host_never_falls_back(registry, capsys, monkeypatch):
    monkeypatch.setenv("AURORAVIEW_HOST", "standalone")
    registry.register(lambda: pytest.fail("wrong adapter"), 999, "other")
    assert _host_cli.run(["--host", "absent", "--probe"]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "unknown_host"
    assert _host_cli.run(["--host", "powerpoint", "--probe"]) == 1
    assert json.loads(capsys.readouterr().out)["hosts"][0]["status"] == "unavailable"


def test_broken_plugin_is_isolated(registry, capsys):
    class Broken(StandaloneHostAdapter):
        id = "broken"

        def detect(self):
            print("plugin output")
            raise RuntimeError("probe failed")

    registry.register(Broken, 1000)
    assert _host_cli.run(["--host", "broken", "--probe"]) == 1
    output = capsys.readouterr()
    assert json.loads(output.out)["hosts"][0]["status"] == "error"
    assert "plugin output" in output.err
    assert registry.list()[0] == (1000, "broken", False)
    assert registry.detect("broken").name == "standalone"


def test_import_error_is_isolated(registry, monkeypatch):
    registry.register("unusable:Plugin", 999, "unusable")

    def broken_import(name):
        raise RuntimeError("SDK cannot initialize")

    monkeypatch.setattr(adapter.registry.importlib, "import_module", broken_import)
    assert registry.catalog("unusable", probe=True)[0]["status"] == "error"
    assert registry.detect("unusable").name == "standalone"


def test_entry_point_is_lazy_and_idempotent(registry, monkeypatch, capsys):
    entry = SimpleNamespace(name="example", value="example_plugin:ExampleHost")
    monkeypatch.setattr(discovery, "_entries", lambda: [entry, entry])
    assert _host_cli.run(["--plugins", "--host", "example"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["warnings"] == []
    assert report["hosts"][0]["status"] == "registered"
    assert "example_plugin" not in sys.modules
    assert registry.load_entry_points() == []
    assert registry.names().count("example") == 1
    plugin = type("ExampleHost", (StandaloneHostAdapter,), {"id": "example"})
    monkeypatch.setitem(sys.modules, "example_plugin", SimpleNamespace(ExampleHost=plugin))
    assert registry.detect("example").via_env_override
    assert registry.catalog("example", probe=True)[0]["status"] == "detected"


def test_plugins_cannot_replace_slots_or_depend_on_install_order(registry, monkeypatch):
    entries = [
        SimpleNamespace(name="maya", value="external:Maya"),
        SimpleNamespace(name="third", value="one:Host"),
        SimpleNamespace(name="THIRD", value="two:Host"),
        SimpleNamespace(name="bad", value="invalid"),
        SimpleNamespace(name="3dsmax", value="external:Max"),
    ]
    original = registry.names()
    for order in (entries, entries[::-1]):
        monkeypatch.setattr(discovery, "_entries", lambda order=order: order)
        assert set(registry.load_entry_points()) == {
            "occupied_host:maya",
            "occupied_host:3dsmax",
            "ambiguous_entry_point:third",
            "invalid_entry_point",
        }
        assert registry.names() == original


def test_old_and_new_metadata_apis():
    group = {adapter.ENTRY_POINT_GROUP: ["host"], "unrelated": ["ignored"]}
    assert discovery._group(group) == ["host"]
    points = SimpleNamespace(select=lambda **kwargs: group[kwargs["group"]])
    assert discovery._group(points) == ["host"]


@pytest.mark.parametrize(
    "exc,warning", [(ImportError, "metadata_unavailable"), (RuntimeError, "metadata_error")]
)
def test_optional_metadata_errors_preserve_builtins(registry, monkeypatch, exc, warning):
    def fail():
        raise exc

    monkeypatch.setattr(discovery, "_entries", fail)
    assert registry.load_entry_points() == [warning]
    assert registry.detect("standalone").via_env_override


def test_module_cli_does_not_start_a_window():
    result = subprocess.run(
        [sys.executable, "-m", "auroraview", "hosts", "--host", "standalone", "--probe"],
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path), AURORAVIEW_DISABLE_WARMUP="1"),
        capture_output=True,
        timeout=15,
        check=True,
    )
    assert json.loads(result.stdout)["hosts"][0]["status"] == "detected"
