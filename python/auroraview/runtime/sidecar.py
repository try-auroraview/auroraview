"""Explicit launch of the Rust sidecarkit supervisor, compatible with Python 3.7."""

from __future__ import annotations

import os
import socket
import subprocess
import time
from pathlib import Path
from typing import Optional

from .rpc import RemoteError, RuntimeClient, RuntimeEndpoint


class SidecarProcess:
    """One host session's supervisor. Runtime installation remains operator-owned.

    The Rust process owns election, health probes, restart backoff and the
    crash-loop breaker. Python only launches it, waits for readiness and
    requests shutdown. The host never needs sidecarkit's Python extension.
    """

    def __init__(self, executable: str, host: RuntimeEndpoint) -> None:
        self._executable = Path(executable).resolve(strict=True)
        self._host = host
        self._process: Optional[subprocess.Popen] = None
        self.endpoint: Optional[RuntimeEndpoint] = None

    def start(self, *, timeout: float = 5.0) -> RuntimeEndpoint:
        if self._process is not None:
            if self._process.poll() is not None:
                raise RuntimeError("Runtime supervisor has exited; create a new session")
            return self.endpoint
        # Reserve a candidate local port. A bind race is a startup failure,
        # never a reason to attach to an unrelated process or replay a call.
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        self.endpoint = RuntimeEndpoint(
            "127.0.0.1",
            port,
            self._host.session_id,
            self._host.token,
            self._host.owner_pid,
        )
        command = [
            str(self._executable),
            "--host",
            self._host.address,
            "--listen",
            self.endpoint.address,
            "--session",
            self._host.session_id,
            "--owner-pid",
            str(self._host.owner_pid),
        ]
        environment = os.environ.copy()
        environment["AURORAVIEW_RUNTIME_TOKEN"] = self._host.token
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        self._process = subprocess.Popen(
            command,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
        deadline = time.monotonic() + timeout
        client = RuntimeClient(self.endpoint)
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                code = self._process.returncode
                self.close()
                raise RuntimeError("Runtime supervisor exited before readiness ({})".format(code))
            try:
                client.call("runtime.sidecar_health", timeout=0.2)
                return self.endpoint
            except (RemoteError, OSError):
                time.sleep(0.025)
        self.close()
        raise RuntimeError("Runtime sidecar did not become ready before the deadline")

    def close(self) -> None:
        process, self._process = self._process, None
        if process is None or process.poll() is not None:
            return
        if self.endpoint is not None:
            try:
                RuntimeClient(self.endpoint).call("runtime.sidecar_shutdown", timeout=0.5)
            except (RemoteError, OSError):
                pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            # The child also watches its supervisor, so this cannot leave an
            # orphan child alive until the editor exits.
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
