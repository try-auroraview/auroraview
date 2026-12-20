"""Real Qt loop tests: no Maya, native WebView or nested processEvents."""

import threading

import pytest
from qtpy.QtCore import QCoreApplication, QEventLoop, QTimer

from auroraview.runtime import HostRuntime, RuntimeDeadline
from auroraview.utils.thread_dispatcher.backends.max import MaxDispatcherBackend
from auroraview.utils.thread_dispatcher.backends.qt import QtDispatcherBackend


def loop_until(predicate):
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: loop.quit() if predicate() else None)
    timer.start(5)
    QTimer.singleShot(3000, loop.quit)
    loop.exec_()
    timer.stop()
    assert predicate(), "Qt owner did not receive the worker submission"


@pytest.mark.parametrize("dispatcher", [QtDispatcherBackend, MaxDispatcherBackend])
def test_worker_first_submission_uses_application_thread(dispatcher):
    app = QCoreApplication.instance() or QCoreApplication([])
    owner = threading.get_ident()
    backend = dispatcher()
    observed = []

    def worker():
        observed.append(backend.run_sync(threading.get_ident))

    thread = threading.Thread(target=worker)
    thread.start()
    loop_until(lambda: bool(observed))
    thread.join(1)
    assert observed == [owner]
    assert backend._relay.thread() == app.thread()


@pytest.mark.parametrize("dispatcher", [QtDispatcherBackend, MaxDispatcherBackend])
def test_expired_or_closed_submission_never_mutates_owner(dispatcher):
    app = QCoreApplication.instance() or QCoreApplication([])
    runtime = HostRuntime(dispatcher(), timeout=0.02)
    mutations = []
    errors = []

    def worker():
        try:
            runtime.call(mutations.append, "late")
        except RuntimeDeadline as error:
            errors.append(error)
        runtime.submit(mutations.append, "closed")
        runtime.close()

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(1)  # Deliberately withhold owner loop past the deadline.
    assert not thread.is_alive()
    assert len(errors) == 1 and not errors[0].started
    drained = []
    QTimer.singleShot(25, lambda: drained.append(True))
    loop_until(lambda: bool(drained))
    assert mutations == []
    assert app is not None
