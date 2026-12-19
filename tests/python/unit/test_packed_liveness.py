"""Exercise the real stdio server with a controlled child process."""

import importlib.util
import json
import queue
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace


def child():
    source = Path(__file__).resolve().parents[3] / "python/auroraview/core/packed.py"
    spec = importlib.util.spec_from_file_location("packed_under_test", str(source))
    packed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(packed)
    packed.PACKED_MODE = True

    def slow():
        packed.send_event("handler_started", {})
        time.sleep(10)
        return {"thread": threading.current_thread().name}

    packed.run_api_server(SimpleNamespace(_bound_functions={"slow": slow}))


class TestPackedLiveness(unittest.TestCase):
    def test_ping_responds_during_serial_handler(self):
        process = subprocess.Popen(
            [sys.executable, "-u", str(Path(__file__).resolve()), "--child"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
        )
        lines = queue.Queue()

        def read():
            for line in process.stdout:
                lines.put(json.loads(line))

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        pending = []

        def receive(predicate, timeout=3):
            for index, message in enumerate(pending):
                if predicate(message):
                    return pending.pop(index)
            deadline = time.monotonic() + timeout
            while True:
                message = lines.get(timeout=max(0.01, deadline - time.monotonic()))
                if predicate(message):
                    return message
                pending.append(message)

        def send(request):
            process.stdin.write(json.dumps(request) + "\n")
            process.stdin.flush()

        try:
            ready = receive(lambda msg: msg.get("type") == "ready")
            self.assertEqual(ready["handlers"], ["slow"])
            send({"id": "slow", "method": "slow"})
            receive(lambda msg: msg.get("event") == "handler_started")
            for index in range(5):
                ping_id = "__av_ping_{}".format(index)
                send({"id": ping_id, "method": "__ping__"})
                pong = receive(lambda msg, expected=ping_id: msg.get("id") == expected, timeout=1)
                self.assertTrue(pong["ok"])
                self.assertEqual(pong["result"]["status"], "pong")
                time.sleep(1.8)
            process.stdin.close()
            result = receive(lambda msg: msg.get("id") == "slow", timeout=3)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"], {"thread": "MainThread"})
            self.assertEqual(process.wait(timeout=3), 0)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=3)
            reader.join(timeout=3)
            process.stdout.close()
            if not process.stdin.closed:
                process.stdin.close()


if __name__ == "__main__":
    if "--child" in sys.argv:
        child()
    else:
        unittest.main()
