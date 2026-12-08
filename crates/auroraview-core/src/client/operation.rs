//! Runtime-independent operation completion.

use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;
use std::task::{Context, Poll, Waker};
use std::thread::{self, ThreadId};
use std::time::{Duration, Instant};

use parking_lot::{Condvar, Mutex};

use super::{Error, Result};

#[derive(Default)]
struct State {
    result: Option<Result<()>>,
    terminal: bool,
    started: bool,
    waker: Option<Waker>,
}

struct Shared {
    state: Mutex<State>,
    ready: Condvar,
}

impl Shared {
    fn finish(&self, result: Result<()>, only_pending: bool) -> bool {
        let mut state = self.state.lock();
        if state.terminal || (only_pending && state.started) {
            return false;
        }
        state.terminal = true;
        state.result = Some(result);
        let waker = state.waker.take();
        drop(state);
        self.ready.notify_all();
        if let Some(waker) = waker {
            waker.wake();
        }
        true
    }
}

/// An admitted command's completion, awaitable on any Rust async runtime.
///
/// Dropping this value detaches observation; it does not cancel the command.
/// Call [`Operation::cancel`] explicitly to prevent a queued command from running.
#[must_use = "await the operation, or explicitly drop it to detach completion"]
pub struct Operation {
    shared: Arc<Shared>,
    owner: ThreadId,
}

pub(super) struct Completion(Arc<Shared>);

impl Operation {
    pub(super) fn pair(owner: ThreadId) -> (Self, Completion) {
        let shared = Arc::new(Shared {
            state: Mutex::new(State::default()),
            ready: Condvar::new(),
        });
        (
            Self {
                shared: shared.clone(),
                owner,
            },
            Completion(shared),
        )
    }

    /// Cancel an operation that has not completed. Cancellation is terminal.
    pub fn cancel(&self) -> bool {
        self.shared.finish(Err(Error::Cancelled), true)
    }

    /// Wait on a worker thread. Waiting on the UI owner is always rejected.
    /// A timeout ends observation, without cancelling an admitted command.
    pub fn wait(self, timeout: Duration) -> Result<()> {
        if thread::current().id() == self.owner {
            return Err(Error::OwnerThreadWait);
        }
        let deadline = Instant::now()
            .checked_add(timeout)
            .ok_or(Error::InvalidInput("timeout"))?;
        let mut state = self.shared.state.lock();
        loop {
            if let Some(result) = state.result.take() {
                return result;
            }
            let remaining = deadline.saturating_duration_since(Instant::now());
            if remaining.is_zero() {
                return Err(Error::Timeout);
            }
            self.shared.ready.wait_for(&mut state, remaining);
        }
    }
}

impl Future for Operation {
    type Output = Result<()>;

    fn poll(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Self::Output> {
        let mut state = self.shared.state.lock();
        if let Some(result) = state.result.take() {
            Poll::Ready(result)
        } else if state.terminal {
            Poll::Ready(Err(Error::Cancelled))
        } else {
            state.waker = Some(cx.waker().clone());
            Poll::Pending
        }
    }
}

impl Completion {
    pub(super) fn begin(&self) -> bool {
        let mut state = self.0.state.lock();
        if state.terminal {
            return false;
        }
        state.started = true;
        true
    }

    pub(super) fn finish(&self, result: Result<()>) -> bool {
        self.0.finish(result, false)
    }
}

impl Drop for Completion {
    fn drop(&mut self) {
        // The command owner disappeared without executing it.
        self.finish(Err(Error::Closed));
    }
}
