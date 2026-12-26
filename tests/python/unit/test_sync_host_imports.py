"""Keep metadata and synchronous commands usable in stripped host interpreters."""

import os
import subprocess
import sys
from pathlib import Path


def test_sync_host_without_asyncio():
    source = Path(__file__).resolve().parents[3] / "python"
    program = """
import sys
sys.path.insert(0, sys.argv[1])
sys.argv = ["-m", "hosts", "--ecosystem"]
sys.modules["asyncio"] = None
sys.modules["_overlapped"] = None
import auroraview
from auroraview.adapter.ecosystem import routes
from auroraview.core import CommandRegistry

assert "Bridge" in dir(auroraview) and "Bridge" in dir(auroraview.integration)
assert auroraview._host_inventory
assert "auroraview.integration.bridge" not in sys.modules
assert "auroraview.integration.browser_extension" not in sys.modules
assert routes("motionbuilder")[0].id == "mobu"
registry = CommandRegistry()
registry.register("read")(lambda: "ok")
result = registry._handle_invoke({"command": "read", "args": {}, "id": "a"})
assert result["result"] == "ok", result
"""
    subprocess.run(
        [sys.executable, "-I", "-c", program, str(source)],
        env=dict(os.environ, AURORAVIEW_DISABLE_WARMUP="1"),
        check=True,
        timeout=60,
    )


def test_optional_exports_keep_module_identity():
    import auroraview
    from auroraview.integration import Bridge, BrowserExtensionBridge, bridge, browser_extension

    assert auroraview.Bridge is Bridge is bridge.Bridge
    assert BrowserExtensionBridge is browser_extension.BrowserExtensionBridge
