"""Exercise real Core metadata over loopback with synthetic service identities."""

import os
import socket

import pytest

from auroraview.adapter.ecosystem import ROUTES
from auroraview.dcc_mcp import Companion, is_available

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not is_available(), reason="Requires the optional dcc-mcp extra"),
]


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route.id)
def test_bound_service_context(route, tmp_path, monkeypatch):
    from dcc_mcp_core.server_base import DccServerBase, DccServerOptions

    monkeypatch.setenv("DCC_MCP_DISABLE_DEFAULT_SKILL_PATHS", "1")
    monkeypatch.setenv("DCC_MCP_REGISTRY_DIR", str(tmp_path))
    monkeypatch.setenv("DCC_MCP_JOB_STORAGE_PATH", str(tmp_path / "jobs.db"))
    monkeypatch.setenv("DCC_BUDDY_DISABLE", "1")
    skills = tmp_path / "skills"
    skills.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    options = DccServerOptions.from_env(
        route.id,
        builtin_skills_dir=skills,
        gateway_port=port,
        registry_dir=str(tmp_path),
        dcc_pid=os.getpid(),
        enable_telemetry=False,
    )
    server = DccServerBase(options)
    try:
        server.start(install_atexit_hook=False)
        reader = Companion(server, route.id)
        name = "Fixture " + route.id
        server.update_gateway_metadata(
            scene="synthetic", version="1", display_name=name, documents=["synthetic"]
        )
        assert reader.read() == {
            "instance_id": server.instance_id,
            "dcc": route.id,
            "version": "1",
            "scene": "synthetic",
            "display_name": name,
            "documents": ["synthetic"],
        }
        other = "maya" if route.id != "maya" else "blender"
        with pytest.raises(ValueError, match="Unexpected"):
            Companion(server, other).read()
    finally:
        server.stop()
    with pytest.raises(RuntimeError, match="session"):
        reader.read()
