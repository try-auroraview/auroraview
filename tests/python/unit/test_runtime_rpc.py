"""Real loopback transport with a manually pumped host thread."""

import threading
import time
import unittest
from dataclasses import replace

from auroraview.runtime import HostRuntime, RemoteError, RuntimeClient, RuntimeServer

if __package__:
    from .test_runtime_execution import QueuedHost
else:
    from test_runtime_execution import QueuedHost


class RuntimeRpcTests(unittest.TestCase):
    def setUp(self):
        self.host = QueuedHost()
        self.runtime = HostRuntime(self.host)
        self.effects = []
        self.server = RuntimeServer(
            self.runtime,
            {
                "owner": threading.get_ident,
                "mutate": lambda: self.effects.append(True),
                "bad_result": object,
            },
        )
        self.endpoint = self.server.start()
        self.client = RuntimeClient(self.endpoint)
        self.addCleanup(self.runtime.close)
        self.addCleanup(self.server.close)

    def test_rpc_runs_on_host_owner_and_health_does_not_wait_for_host(self):
        self.assertTrue(self.client.call("runtime.health")["accepting"])
        values = []
        worker = threading.Thread(target=lambda: values.append(self.client.call("owner")))
        worker.start()
        self.assertTrue(self.host.queued.wait(2))
        self.host.pump()
        worker.join(2)
        self.assertEqual(values, [self.host.owner])

    def test_bad_token_and_unexposed_methods_cannot_queue_work(self):
        bad = RuntimeClient(replace(self.endpoint, token="x" * 64))
        with self.assertRaises(RemoteError) as error:
            bad.call("mutate")
        self.assertEqual(error.exception.code, "unauthorized")
        with self.assertRaises(RemoteError) as error:
            self.client.call("eval", {"code": "anything"})
        self.assertEqual(error.exception.code, "unknown_method")
        self.assertTrue(self.host.queue.empty())

    def test_expired_wire_request_is_rejected_before_host_admission(self):
        result = self.server.dispatch(
            {
                "protocol": 1,
                "session_id": self.endpoint.session_id,
                "token": self.endpoint.token,
                "id": "expired",
                "method": "mutate",
                "timeout_ms": 1000,
                "deadline_ms": int(time.time() * 1000) - 1,
            }
        )
        self.assertEqual(result["error"]["code"], "deadline")
        self.assertTrue(self.host.queue.empty())

    def test_timed_out_queue_is_never_executed_or_retried(self):
        with self.assertRaises(RemoteError) as error:
            self.client.call("mutate", timeout=0.02)
        self.assertEqual(error.exception.code, "deadline")
        self.assertFalse(error.exception.indeterminate)
        self.host.drain()
        self.assertEqual(self.effects, [])

    def test_invalid_host_result_is_explicitly_indeterminate(self):
        errors = []

        def request():
            try:
                self.client.call("bad_result")
            except RemoteError as error:
                errors.append(error)

        worker = threading.Thread(target=request)
        worker.start()
        self.assertTrue(self.host.queued.wait(2))
        self.host.pump()
        worker.join(2)
        self.assertEqual(errors[0].code, "invalid_result")
        self.assertTrue(errors[0].indeterminate)


if __name__ == "__main__":
    unittest.main()
