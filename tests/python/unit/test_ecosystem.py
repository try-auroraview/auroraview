"""An offline route does not imply that an editor is running or embedded."""

import json
import runpy
from io import BytesIO
from pathlib import Path

import pytest

from auroraview import _host_cli, adapter
from auroraview.adapter.ecosystem import ROUTES, routes

AUDIT = Path(__file__).resolve().parents[3] / "scripts/ci/audit_host_routes.py"


@pytest.mark.parametrize(
    "requirement,expected",
    [
        ("dcc-mcp-core>=0.22.2,<0.23", "compatible"),
        ("dcc-mcp-core<0.21", "conflict"),
        ("dcc-mcp-core ; python_version >= '3.9'", "review_dependency"),
    ],
)
def test_published_check_reads_only_distribution_metadata(requirement, expected, monkeypatch):
    def metadata(url, timeout):
        assert url == "https://pypi.org/pypi/dcc-mcp-godot/json"
        return BytesIO(
            json.dumps({"info": {"version": "1.0", "requires_dist": [requirement]}}).encode()
        )

    monkeypatch.setattr("urllib.request.urlopen", metadata)
    read = runpy.run_path(str(AUDIT))["published"]
    assert read("dcc-mcp-godot", "0.22.7")["status"] == expected
    with pytest.raises(ValueError):
        read("../../other", "0.22.7")


def test_routes_are_offline_and_unique(monkeypatch, capsys):
    monkeypatch.setattr(adapter, "get_host_registry", lambda: pytest.fail("unexpected probe"))
    assert _host_cli.run(["--ecosystem"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["source"] == "dcc-buddy"
    rows = report["hosts"]
    names = [key for row in rows for key in [row["id"]] + row["aliases"]]
    assert len(names) == len(set(names))
    assert all(row["status"] == "catalogued" for row in rows)
    assert {row["id"] for row in rows} >= {
        "maya",
        "blender",
        "houdini",
        "speedtree",
        "photoshop",
        "zbrush",
        "unreal",
        "substance3d_designer",
        "3dsmax",
        "mobu",
        "godot",
        "unity",
    }
    for row in rows:
        assert (row["view_repository"] is None) == (row["surface"] == "companion")


@pytest.mark.parametrize(
    "name,host,surface",
    [
        ("max", "3dsmax", "qt"),
        ("MotionBuilder", "mobu", "companion"),
        ("substance3d-designer", "substance3d_designer", "companion"),
        ("Godot", "godot", "companion"),
        ("unity", "unity", "webview2"),
        ("unreal", "unreal", "cef"),
    ],
)
def test_exact_route(name, host, surface, capsys):
    assert _host_cli.run(["--ecosystem", "--host", name]) == 0
    (row,) = json.loads(capsys.readouterr().out)["hosts"]
    assert (row["id"], row["surface"]) == (host, surface)
    assert row["dcc_repository"] == "dcc-mcp/dcc-mcp-" + host.replace("_", "-")


def test_missing_route_is_not_standalone(capsys):
    assert _host_cli.run(["--ecosystem", "--host", "missing"]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "unknown_host"
    assert not routes("")


@pytest.mark.parametrize("option", ["--plugins", "--probe"])
def test_routes_cannot_be_probed(option):
    with pytest.raises(SystemExit) as caught:
        _host_cli.run(["--ecosystem", option])
    assert caught.value.code == 2


def test_live_audit_selection_is_strict_and_keeps_named_engines():
    audit = runpy.run_path(str(AUDIT))
    entries, repos = [], []
    for host, stars in [
        ("maya", 102),
        ("unity", 2),
        ("godot", 5),
        ("unreal", 15),
        ("other", 5),
        ("new", 6),
        ("archived", 100),
        ("private", 50),
        ("library", 120),
    ]:
        name = "dcc-mcp-" + host
        repos.append(
            {
                "name": name,
                "stargazerCount": stars,
                "isPrivate": host == "private",
                "isArchived": host == "archived",
            }
        )
        entries.append(
            {
                "name": name,
                "url": "https://github.com/dcc-mcp/" + name,
                "dcc": [host],
                "tags": ["adapter"] if host != "library" else ["core"],
            }
        )
    hosts = audit["targets"](entries, repos)
    assert set(hosts) == {"maya", "godot", "unreal", "unity", "new"}
    assert audit["audit"](hosts, ROUTES) == ["new"]
    with pytest.raises(ValueError, match="missing an engine"):
        audit["targets"](entries, [])
