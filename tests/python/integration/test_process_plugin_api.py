"""Headless PluginManager and process integration tests."""

from __future__ import annotations

import sys
import time
from queue import Empty, Queue

import pytest

pytestmark = pytest.mark.integration


@pytest.fixture
def plugins():
    """Clean up only children owned by this test, including on assertion failures."""
    from auroraview import PluginManager

    manager = PluginManager.permissive()
    try:
        yield manager
    finally:
        manager.handle_command("plugin:process|kill_all", "{}")


@pytest.fixture
def process_event(plugins):
    """Receive the matching process event even if it preceded the spawn response."""
    events = Queue()
    plugins.set_emit_callback(lambda name, data: events.put((name, data)))

    def receive(expected, pid):
        deadline = time.monotonic() + 20
        while True:
            try:
                name, payload = events.get(timeout=max(0, deadline - time.monotonic()))
            except Empty:
                pytest.fail(f"No {expected} event for process {pid}")
            if name == expected and payload.get("pid") == pid:
                return payload

    return receive


class TestPluginManagerBasics:
    """Test PluginManager basic functionality."""

    def test_plugin_manager_import(self):
        """Test that PluginManager can be imported."""
        from auroraview import PluginManager

        assert PluginManager is not None

    def test_plugin_manager_permissive(self):
        """Test creating a permissive PluginManager."""
        from auroraview import PluginManager

        plugins = PluginManager.permissive()
        assert plugins is not None

    def test_plugin_manager_handle_command_list(self):
        """Test plugin:process|list command."""
        from auroraview import PluginManager, json_loads

        plugins = PluginManager.permissive()
        result_json = plugins.handle_command("plugin:process|list", "{}")
        result = json_loads(result_json)

        assert result.get("success") is True
        assert "data" in result
        assert "processes" in result["data"]
        assert isinstance(result["data"]["processes"], list)


class TestProcessPluginSpawnKill:
    """Test ProcessPlugin spawn and kill functionality."""

    def test_spawn_ipc_and_kill(self, plugins):
        """Test spawning a process and killing it."""
        from auroraview import json_dumps, json_loads

        # Spawn a simple Python process that sleeps
        spawn_args = json_dumps(
            {
                "command": sys.executable,
                "args": ["-I", "-u", "-S", "-c", "import time; time.sleep(60)"],
            }
        )
        result_json = plugins.handle_command("plugin:process|spawn_ipc", spawn_args)
        result = json_loads(result_json)

        assert result.get("success") is True
        assert "data" in result
        pid = result["data"].get("pid")
        assert pid is not None
        assert isinstance(pid, int)
        assert pid > 0

        # Verify process is in list
        list_result = json_loads(plugins.handle_command("plugin:process|list", "{}"))
        assert list_result.get("success") is True
        assert pid in list_result["data"]["processes"]

        # Kill the process - pass pid as object
        kill_args = json_dumps({"pid": pid})
        kill_result = json_loads(plugins.handle_command("plugin:process|kill", kill_args))
        assert kill_result.get("success") is True

        # Verify process is removed from list
        list_result = json_loads(plugins.handle_command("plugin:process|list", "{}"))
        assert pid not in list_result["data"]["processes"]

    def test_spawn_ipc_without_console(self, plugins):
        """Test spawning a process with console option."""
        from auroraview import json_dumps, json_loads

        spawn_args = json_dumps(
            {
                "command": sys.executable,
                "args": ["-I", "-u", "-S", "-c", "import time; time.sleep(1)"],
                "showConsole": False,
            }
        )
        result_json = plugins.handle_command("plugin:process|spawn_ipc", spawn_args)
        result = json_loads(result_json)

        assert result.get("success") is True
        pid = result["data"].get("pid")
        assert pid is not None

        # Clean up
        kill_args = json_dumps({"pid": pid})
        plugins.handle_command("plugin:process|kill", kill_args)

    def test_kill_nonexistent_process(self, plugins):
        """Test killing a process that doesn't exist."""
        from auroraview import json_dumps, json_loads

        # Kill a nonexistent process should succeed (already exited)
        kill_args = json_dumps({"pid": 999999})
        result = json_loads(plugins.handle_command("plugin:process|kill", kill_args))
        assert result.get("success") is True

    def test_kill_all(self, plugins):
        """Test kill_all command."""
        from auroraview import json_dumps, json_loads

        # Spawn multiple processes
        pids = []
        for _i in range(3):
            spawn_args = json_dumps(
                {
                    "command": sys.executable,
                    "args": ["-I", "-u", "-S", "-c", "import time; time.sleep(60)"],
                }
            )
            result = json_loads(plugins.handle_command("plugin:process|spawn_ipc", spawn_args))
            if result.get("success"):
                pids.append(result["data"]["pid"])

        assert len(pids) == 3

        # Verify all processes are in list
        list_result = json_loads(plugins.handle_command("plugin:process|list", "{}"))
        for pid in pids:
            assert pid in list_result["data"]["processes"]

        # Kill all
        kill_all_result = json_loads(plugins.handle_command("plugin:process|kill_all", "{}"))
        assert kill_all_result.get("success") is True
        assert kill_all_result["data"]["killed"] == 3

        # Verify all processes are removed
        list_result = json_loads(plugins.handle_command("plugin:process|list", "{}"))
        assert len(list_result["data"]["processes"]) == 0


class TestProcessPluginSend:
    """Test ProcessPlugin send functionality."""

    def test_send_to_process(self, plugins, process_event):
        """Test sending data to a process."""
        from auroraview import json_dumps, json_loads

        # Spawn a process that reads stdin
        spawn_args = json_dumps(
            {
                "command": sys.executable,
                "args": ["-I", "-u", "-S", "-c", "import sys; print(sys.stdin.readline())"],
            }
        )
        result = json_loads(plugins.handle_command("plugin:process|spawn_ipc", spawn_args))
        assert result.get("success") is True
        pid = result["data"]["pid"]

        # Send data to process
        send_args = json_dumps({"pid": pid, "data": "hello\n"})
        send_result = json_loads(plugins.handle_command("plugin:process|send", send_args))
        assert send_result.get("success") is True

        assert "hello" in process_event("process:stdout", pid)["data"]

        # Clean up (might already be exited)
        kill_args = json_dumps({"pid": pid})
        plugins.handle_command("plugin:process|kill", kill_args)

    def test_send_to_nonexistent_process(self, plugins):
        """Test sending data to a nonexistent process."""
        from auroraview import json_dumps, json_loads

        send_args = json_dumps({"pid": 999999, "data": "test"})
        result = json_loads(plugins.handle_command("plugin:process|send", send_args))
        assert result.get("success") is False
        assert "error" in result


class TestProcessPluginEvents:
    """Test ProcessPlugin event emission."""

    def test_process_stdout_event(self, plugins, process_event):
        """Test that process stdout is captured."""
        from auroraview import json_dumps, json_loads

        # Spawn a process that prints to stdout
        spawn_args = json_dumps(
            {
                "command": sys.executable,
                "args": ["-I", "-u", "-S", "-c", "print('hello from stdout')"],
            }
        )
        result = json_loads(plugins.handle_command("plugin:process|spawn_ipc", spawn_args))
        assert result.get("success") is True
        pid = result["data"]["pid"]

        event_data = process_event("process:stdout", pid)
        assert event_data.get("pid") == pid
        assert "hello from stdout" in event_data.get("data", "")

        # Clean up
        kill_args = json_dumps({"pid": pid})
        plugins.handle_command("plugin:process|kill", kill_args)

    def test_process_exit_event(self, plugins, process_event):
        """Test that process exit event is emitted."""
        from auroraview import json_dumps, json_loads

        # Spawn a process that exits immediately
        spawn_args = json_dumps(
            {
                "command": sys.executable,
                "args": ["-I", "-u", "-S", "-c", "print('done')"],
            }
        )
        result = json_loads(plugins.handle_command("plugin:process|spawn_ipc", spawn_args))
        assert result.get("success") is True
        pid = result["data"]["pid"]

        event_data = process_event("process:exit", pid)

        # Verify event data
        assert event_data.get("pid") == pid
        assert event_data.get("code") == 0


class TestShellPlugin:
    """Test ShellPlugin functionality."""

    def test_shell_open_requires_a_path(self, plugins):
        from auroraview import json_loads

        result = json_loads(plugins.handle_command("plugin:shell|open", "{}"))
        assert result.get("success") is False

    def test_shell_which(self, plugins):
        """Test shell which command."""
        from auroraview import json_dumps, json_loads

        which_args = json_dumps({"command": "python"})
        result = json_loads(plugins.handle_command("plugin:shell|which", which_args))
        assert result.get("success") is True

    def test_shell_get_env(self, plugins):
        """Test shell get_env command."""
        from auroraview import json_dumps, json_loads

        env_args = json_dumps({"name": "PATH"})
        result = json_loads(plugins.handle_command("plugin:shell|get_env", env_args))
        assert result.get("success") is True
        assert result["data"]["value"] is not None


class TestProcessWorkflows:
    """Simulate client API calls to test the full flow."""

    def test_run_sample_flow(self, plugins, process_event):
        """Test the full client run_sample -> kill_process flow."""
        from auroraview import json_dumps, json_loads

        # Simulate run_sample API call
        spawn_args = json_dumps(
            {
                "command": sys.executable,
                "args": [
                    "-I",
                    "-u",
                    "-S",
                    "-c",
                    "import sys; print('Sample running', flush=True); sys.stdin.readline()",
                ],
                "showConsole": False,
            }
        )
        result = json_loads(plugins.handle_command("plugin:process|spawn_ipc", spawn_args))

        assert result.get("success") is True
        pid = result["data"]["pid"]
        assert pid > 0

        assert "Sample running" in process_event("process:stdout", pid)["data"]

        # The frontend now sends { pid: number } instead of just number
        kill_args = json_dumps({"pid": pid})
        kill_result = json_loads(plugins.handle_command("plugin:process|kill", kill_args))

        assert kill_result.get("success") is True

        # Verify process is gone
        list_result = json_loads(plugins.handle_command("plugin:process|list", "{}"))
        assert pid not in list_result["data"]["processes"]

    def test_list_processes_flow(self, plugins):
        """Test the client list_processes flow."""
        from auroraview import json_dumps, json_loads

        # Spawn a few processes
        pids = []
        for _ in range(2):
            spawn_args = json_dumps(
                {
                    "command": sys.executable,
                    "args": ["-I", "-u", "-S", "-c", "import time; time.sleep(30)"],
                }
            )
            result = json_loads(plugins.handle_command("plugin:process|spawn_ipc", spawn_args))
            if result.get("success"):
                pids.append(result["data"]["pid"])

        # List processes
        list_result = json_loads(plugins.handle_command("plugin:process|list", "{}"))
        assert list_result.get("success") is True
        assert len(list_result["data"]["processes"]) >= 2

        # Clean up
        plugins.handle_command("plugin:process|kill_all", "{}")
