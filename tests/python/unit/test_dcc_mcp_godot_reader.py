"""Only named read operations may cross the standalone inspector pipes."""

import io
import json
import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[3]
READER = runpy.run_path(str(ROOT / "examples/godot_companion/reader.py"))


def snapshot():
    return {"scene": "res://Dock.tscn", "display_name": "Harbor"}


def node(name, *children):
    return {"name": name, "type": "Node3D", "children": list(children), "path": "private"}


def test_companion_keeps_order_and_omits_host_internals():
    root = node("Dock", node("Rig", node("Left"), node("Right")), node("Camera"))
    result = READER["project_tree"](root)
    rows = result["nodes"]
    assert not result["truncated"]
    assert [(row["name"], row["depth"]) for row in rows] == [
        ("Dock", 0),
        ("Rig", 1),
        ("Left", 2),
        ("Right", 2),
        ("Camera", 1),
    ]
    assert all(set(row) == {"name", "depth", "type"} for row in rows)


def test_large_scene_has_explicit_limit():
    tree = node("Dock", *(node(str(i)) for i in range(200)))
    result = READER["project_tree"](tree)
    assert result["truncated"] and len(result["nodes"]) == 200


def test_document_change_invalidates_node_results():
    bridge, companion = Mock(), Mock()
    companion.read.return_value = snapshot()
    bridge.call.side_effect = [snapshot(), {"root": node("Dock")}, dict(snapshot(), scene="new")]
    with pytest.raises(RuntimeError, match="changed"):
        READER["read_tree"](bridge, companion)


def test_readonly_pipe_rejects_stale_target_and_can_recover():
    service, bridge = Mock(), Mock()
    service.read.side_effect = [RuntimeError("private details"), snapshot(), snapshot()]
    bridge.call.side_effect = [snapshot(), {"root": node("Dock")}, snapshot()]
    requests = io.BytesIO(b'{"id":0,"method":"host.context"}\n{"id":1,"method":"scene.tree"}\n')
    output = io.BytesIO()
    READER["serve_requests"](requests, output, service, bridge)
    first, second = map(json.loads, output.getvalue().splitlines())
    assert first == {"id": 0, "ok": False}
    assert second["id"] == 1 and second["ok"]
    assert second["result"]["nodes"][0]["name"] == "Dock"


@pytest.mark.parametrize(
    "request_line",
    [
        b'{"id":0,"method":"scene.delete"}\n',
        b'{"id":0,"method":"host.context","params":{"target":"other"}}\n',
        b'{"id":1,"method":"scene.tree"}\n',
        b'{"id":false,"method":"scene.tree"}\n',
        b'{"id":0,"method":"scene.tree"}',
        b'{"id":0,"method":"scene.tree"}' + b" " * 4096 + b"\n",
    ],
    ids=["unknown", "params", "sequence", "boolean", "incomplete", "oversize"],
)
def test_refuse_before_reading_host(request_line):
    service, bridge = Mock(), Mock()
    with pytest.raises(ValueError):
        READER["serve_requests"](io.BytesIO(request_line), io.BytesIO(), service, bridge)
    service.read.assert_not_called()
    bridge.call.assert_not_called()
