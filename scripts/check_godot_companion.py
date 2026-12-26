"""Run an isolated Godot 4 editor and check AuroraView's read-only companion."""

import argparse
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENE = "res://Harbor.tscn"
PROJECT_NAME = "AuroraView Harbor"


def prepare(project, godot):
    from dcc_mcp_godot.install import main as install

    project.mkdir()
    (project / "project.godot").write_text(
        'config_version=5\n[application]\nconfig/name="{}"\nrun/main_scene="{}"\n'
        '[rendering]\nrenderer/rendering_method="gl_compatibility"\n'.format(PROJECT_NAME, SCENE),
        encoding="utf-8",
    )
    (project / "Harbor.tscn").write_text(
        "[gd_scene format=3]\n\n"
        '[node name="Harbor" type="Node3D"]\n\n'
        '[node name="Lighting" type="Node3D" parent="."]\n\n'
        '[node name="Sun" type="DirectionalLight3D" parent="Lighting"]\n\n'
        '[node name="Dock" type="Node3D" parent="."]\n\n'
        '[node name="Pier" type="MeshInstance3D" parent="Dock"]\n\n'
        '[node name="Lens" type="Camera3D" parent="."]\n',
        encoding="utf-8",
    )
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        status = install(["install", str(project), "--dcc-path", str(godot), "--yes", "--json"])
    if status != 50 or json.loads(output.getvalue()).get("status") != "requires_restart":
        raise RuntimeError("Could not prepare the isolated Godot project")


def configure(root):
    # This smoke test runs in its own interpreter. Never share a credential,
    # borrowed editor, fixed bridge port, service registry or user project.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    os.environ.pop("DCC_MCP_GODOT_BRIDGE_TOKEN", None)
    os.environ.update(
        DCC_BUDDY_DISABLE="1",
        DCC_MCP_REGISTRY_DIR=str(root / "registry"),
        DCC_MCP_JOB_STORAGE_PATH=str(root / "jobs.db"),
        DCC_MCP_DISABLE_DEFAULT_SKILL_PATHS="1",
        DCC_MCP_CHECKPOINT_IN_MEMORY="1",
        DCC_MCP_GODOT_BRIDGE_PORT=str(port),
        DCC_MCP_GODOT_BRIDGE_URL="ws://127.0.0.1:{}".format(port),
        DCC_MCP_GODOT_BRIDGE_TOKEN_FILE=str(root / "private" / "bridge.token"),
        AURORAVIEW_DISABLE_WARMUP="1",
    )


@contextlib.contextmanager
def editor_process(godot, project, window):
    command = [
        str(godot),
        "--headless",
        "--editor",
        "--path",
        str(project),
        "--max-fps",
        "30",
    ]
    # A headless editor may tick faster than wall time. In interactive mode
    # the view's lifetime controls shutdown, not an arbitrary frame count.
    if not window:
        command.extend(["--quit-after", "5400"])
    command.append(SCENE)
    with (project.parent / "editor.log").open("wb") as log:
        editor = subprocess.Popen(
            command,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            yield editor
        finally:
            if editor.poll() is None:
                editor.terminate()
                editor.wait(timeout=30)


def exercise(root, godot, artwork, native_client):
    from dcc_mcp_godot.bridge import get_bridge
    from dcc_mcp_godot.server import GodotMcpServer
    from reader import read_tree

    from auroraview.dcc_mcp import Companion

    project = root / "project"
    prepare(project, godot)
    server = GodotMcpServer(port=0)
    server.register_builtin_actions()
    try:
        server.start(install_atexit_hook=False)
        companion = Companion(server, "godot")
        bridge = get_bridge()
        with editor_process(godot, project, artwork is not None) as editor:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if editor.poll() is not None:
                    raise RuntimeError("The temporary Godot editor exited during startup")
                if bridge.is_connected():
                    context = companion.read()
                    if (
                        context.get("display_name") == PROJECT_NAME
                        and context.get("scene") == SCENE
                    ):
                        break
                time.sleep(0.2)
            else:
                raise RuntimeError("Godot did not publish the expected project and scene")
            result = read_tree(bridge, companion)
            expected = [
                ("Harbor", 0),
                ("Lighting", 1),
                ("Sun", 2),
                ("Dock", 1),
                ("Pier", 2),
                ("Lens", 1),
            ]
            if [(row["name"], row["depth"]) for row in result["nodes"]] != expected:
                raise RuntimeError("Unexpected Godot scene hierarchy")
            print(json.dumps(result, sort_keys=True), flush=True)
            if native_client is not None:
                from panel import show_native

                show_native(native_client, artwork, companion, bridge)
            elif artwork is not None:
                from panel import show

                show(artwork, companion, bridge)
    finally:
        server.stop()
    try:
        companion.read()
    except RuntimeError:
        print("Stopped service refused a stale context read", flush=True)
    else:
        raise RuntimeError("The stopped session still returned a context")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", default="godot", help="Godot 4 executable on PATH or by path")
    parser.add_argument("--native-client", type=Path, help="Use a built AuroraView Rust client")
    parser.add_argument("--artwork", type=Path, help="Show the panel with this Artwork checkout")
    args = parser.parse_args()
    if args.native_client and not args.artwork:
        parser.error("--native-client requires --artwork")
    godot = shutil.which(args.godot)
    if not godot:
        parser.error("Godot 4 is required")
    sys.path.insert(0, str(ROOT / "examples/godot_companion"))
    if args.artwork is None:
        # Headless validation runs directly from source. The panel requires a built wheel.
        sys.path.insert(0, str(ROOT / "python"))
    with tempfile.TemporaryDirectory(prefix="auroraview-godot-") as directory:
        root = Path(directory)
        configure(root)
        exercise(root, Path(godot).resolve(), args.artwork, args.native_client)


if __name__ == "__main__":
    main()
