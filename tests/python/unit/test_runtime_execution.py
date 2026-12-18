"""Host execution contracts with a manually pumped owner, without a DCC SDK."""

import queue
import threading
import time
import unittest
from concurrent.futures import CancelledError

from auroraview.runtime import HostRuntime, ResourceScope, RuntimeClosed, RuntimeDeadline


class QueuedHost:
    def __init__(self):
        self.owner = threading.get_ident()
        self.queue = queue.Queue()
        self.queued = threading.Event()

    def is_main_thread(self):
        return threading.get_ident() == self.owner

    def run_deferred(self, callback):
        self.queue.put(callback)
        self.queued.set()

    def pump(self):
        self.queue.get(timeout=2)()

    def drain(self):
        """Execute any admitted callback; a request may expire before admission."""
        try:
            callback = self.queue.get_nowait()
        except queue.Empty:
            return
        callback()


class HostRuntimeTests(unittest.TestCase):
    def test_owner_calls_inline_and_worker_executes_on_owner(self):
        host = QueuedHost()
        runtime = HostRuntime(host)
        self.assertEqual(runtime.call(threading.get_ident), host.owner)
        results = []
        worker = threading.Thread(target=lambda: results.append(runtime.call(threading.get_ident)))
        worker.start()
        self.assertTrue(host.queued.wait(2))
        host.pump()
        worker.join(2)
        self.assertEqual(results, [host.owner])

    def test_queued_deadline_cancels_side_effects(self):
        host = QueuedHost()
        runtime = HostRuntime(host, timeout=0.01)
        effects, errors = [], []

        def request():
            try:
                runtime.call(lambda: effects.append(True))
            except RuntimeDeadline as error:
                errors.append(error)

        worker = threading.Thread(target=request)
        worker.start()
        worker.join(2)
        self.assertEqual(len(errors), 1)
        self.assertFalse(errors[0].started)
        host.pump()
        self.assertEqual(effects, [])

    def test_shutdown_invalidates_queue_and_rejects_new_admission(self):
        host = QueuedHost()
        runtime = HostRuntime(host)
        effects = []
        result = runtime.submit(lambda: effects.append(True))
        runtime.close()
        host.pump()
        with self.assertRaises(CancelledError):
            result.result()
        with self.assertRaises(RuntimeClosed):
            runtime.call(lambda: None)
        self.assertEqual(effects, [])

    def test_host_checks_deadline_even_if_the_waiter_has_not_cancelled(self):
        host = QueuedHost()
        runtime = HostRuntime(host)
        effects = []
        future = runtime.submit_before(time.monotonic() - 1, lambda: effects.append(True))
        host.pump()
        with self.assertRaises(RuntimeDeadline):
            future.result()
        self.assertEqual(effects, [])

    def test_capacity_is_bounded_and_queue_submit_failure_cancels_work(self):
        host = QueuedHost()
        runtime = HostRuntime(host, capacity=1)
        future = runtime.submit(lambda: 42)
        with self.assertRaisesRegex(RuntimeError, "queue is full"):
            runtime.submit(lambda: None)
        host.pump()
        self.assertEqual(future.result(), 42)
        effects = []

        def failed_schedule(callback):
            host.queue.put(callback)
            raise ValueError("schedule failed")

        host.run_deferred = failed_schedule
        with self.assertRaises(ValueError):
            runtime.submit(lambda: effects.append(True))
        host.pump()
        self.assertEqual(effects, [])

    def test_scope_cleans_in_reverse_once_even_after_failure(self):
        scope = ResourceScope()
        closed = []
        scope.add(lambda: closed.append("first"))

        def fail():
            closed.append("second")
            raise ValueError("cleanup failed")

        scope.add(fail)
        scope.add(lambda: closed.append("third"))
        with self.assertRaises(ValueError):
            scope.close()
        scope.close()
        self.assertEqual(closed, ["third", "second", "first"])


if __name__ == "__main__":
    unittest.main()
