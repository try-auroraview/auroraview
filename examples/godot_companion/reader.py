"""Keep Godot-specific operations outside AuroraView and on the editor bridge."""

import json
from contextlib import contextmanager


def project_tree(root):
    """Return ordered names and node classes. Do not expose editor paths or scripts."""
    rows = []
    pending = [(root, 0)]
    while pending and len(rows) < 200:
        node, depth = pending.pop()
        if not isinstance(node, dict) or not all(
            isinstance(node.get(key), str) for key in ("name", "type")
        ):
            raise ValueError("Invalid Godot node")
        children = node.get("children", [])
        if not isinstance(children, list):
            raise ValueError("Invalid Godot children")
        rows.append({"name": node["name"], "type": node["type"], "depth": depth})
        pending.extend((child, depth + 1) for child in reversed(children))
    return {"nodes": rows, "truncated": bool(pending)}


def read_tree(bridge, companion):
    """Do not combine an old document name with a new document's nodes."""
    context = companion.read()
    if not bridge.is_connected() or not context.get("scene"):
        raise RuntimeError("Godot has no connected scene")
    before = bridge.call("context.snapshot")
    if (
        before.get("scene") != context["scene"]
        or before.get("display_name") != context["display_name"]
    ):
        raise RuntimeError("Godot is switching projects or scenes")
    tree = project_tree(bridge.call("capability.get_scene_tree")["root"])
    after = bridge.call("context.snapshot")
    if (
        not bridge.is_connected()
        or any(after.get(key) != before.get(key) for key in ("scene", "display_name"))
        or companion.read() != context
    ):
        raise RuntimeError("Godot changed while reading the scene")
    return dict(context, **tree)


@contextmanager
def bind_scene(view, companion, bridge):
    """Borrow both the view and bridge. Remove only this session's bindings."""

    def inspect_scene():
        return read_tree(bridge, companion)

    with companion.bind(view):
        if view.is_method_bound("scene.tree"):
            raise RuntimeError("scene.tree is already bound")
        view.bind_call("scene.tree", inspect_scene, allow_rebind=False)
        try:
            yield
        finally:
            view.unbind_call("scene.tree", inspect_scene)


def serve_requests(incoming, outgoing, companion, bridge):
    """Read just the two methods bound by the Rust client on its private pipes."""
    operations = {
        "host.context": companion.read,
        "scene.tree": lambda: read_tree(bridge, companion),
    }
    next_id = 0
    while True:
        frame = incoming.readline(4097)
        if not frame:
            return
        if len(frame) > 4096 or not frame.endswith(b"\n"):
            raise ValueError("Invalid companion frame")
        request = json.loads(frame.decode("utf-8"))
        if (
            not isinstance(request, dict)
            or set(request) != {"id", "method"}
            or type(request["id"]) is not int
            or request["id"] != next_id
            or not isinstance(request["method"], str)
            or request["method"] not in operations
        ):
            raise ValueError("Unexpected companion request")
        failure = json.dumps({"id": next_id, "ok": False}).encode("ascii")
        try:
            result = operations[request["method"]]()
            success = {"id": next_id, "ok": True, "result": result}
            data = json.dumps(success, allow_nan=False, ensure_ascii=False).encode("utf-8")
        except (OSError, RuntimeError, ValueError, KeyError):
            # Only the caller can interpret host-specific failure details.
            data = failure
        if len(data) >= 256 * 1024:
            data = failure
        outgoing.write(data + b"\n")
        outgoing.flush()
        next_id += 1
