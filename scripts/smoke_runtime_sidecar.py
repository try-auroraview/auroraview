"""Exercise the built sidecar, host thread and guardian without a DCC or GUI."""

from __future__ import annotations

import argparse
import json
import os
import queue
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from auroraview.runtime import (  # noqa: E402
    HostRuntime,
    RemoteError,
    RuntimeClient,
    RuntimeServer,
    SidecarProcess,
)


class Owner:
    def __init__(self) -> None:
        self.ident = threading.get_ident()
        self.queue = queue.Queue()

    def is_main_thread(self) -> bool:
        return threading.get_ident() == self.ident

    def run_deferred(self, callback) -> None:
        self.queue.put(callback)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar", required=True)
    args = parser.parse_args()
    # This is an explicit headless test, not automatic startup in a test runner.
    os.environ["AURORAVIEW_RUNTIME_MODE"] = "force"
    owner = Owner()
    runtime = HostRuntime(owner)
    effects = []
    server = RuntimeServer(
        runtime,
        {
            "owner": threading.get_ident,
            "mutate": lambda: effects.append("once"),
        },
    )
    endpoint = server.start()
    process = SidecarProcess(args.sidecar, endpoint)
    try:
        remote = process.start()
        client = RuntimeClient(remote)
        first_pid = client.call("runtime.sidecar_health")["sidecar_pid"]
        results, errors = [], []

        def request():
            try:
                results.append(client.call("owner"))
            except Exception as error:
                errors.append(error)

        worker = threading.Thread(target=request)
        worker.start()
        owner.queue.get(timeout=3)()
        worker.join(3)
        assert not worker.is_alive() and not errors, errors
        assert results == [owner.ident], results
        try:
            client.call("mutate", timeout=0.05)
            raise AssertionError("Expected the unpumped call to time out")
        except RemoteError as error:
            assert error.code == "deadline" and not error.indeterminate, vars(error)
        owner.queue.get(timeout=3)()
        assert effects == [], effects

        # Kill only the authenticated sidecar child we just launched.
        os.kill(first_pid, signal.SIGTERM)
        restarted_pid = first_pid
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                restarted_pid = client.call("runtime.sidecar_health", timeout=0.2)["sidecar_pid"]
                if restarted_pid != first_pid:
                    break
            except RemoteError:
                pass
            time.sleep(0.05)
        assert restarted_pid != first_pid, "Guardian did not restart the crashed child"
        assert client.call("runtime.health")["owner_pid"] == os.getpid()
        print(
            json.dumps(
                {
                    "accepted": True,
                    "owner_thread_verified": True,
                    "late_mutation_cancelled": True,
                    "guardian_restart_verified": True,
                    "real_maya": False,
                    "real_unreal": False,
                }
            )
        )
    finally:
        process.close()
        server.close()
        runtime.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
