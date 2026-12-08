//! Sendable command admission and deferred RPC replies.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc};
use std::thread::ThreadId;

use serde_json::Value;

use super::operation::{Completion, Operation};
use super::{Command, Error, Result, RpcError};

pub(super) struct Shared {
    pub sender: mpsc::SyncSender<Command>,
    pub wake: Box<dyn Fn() + Send + Sync>,
    pub closed: AtomicBool,
    pub owner: ThreadId,
    pub admission: parking_lot::Mutex<()>,
}

impl Shared {
    pub fn send(&self, command: Command) -> Result<()> {
        let guard = self.admission.lock();
        if self.closed.load(Ordering::Acquire) {
            return Err(Error::Closed);
        }
        self.sender.try_send(command).map_err(|error| match error {
            mpsc::TrySendError::Full(_) => Error::QueueFull,
            mpsc::TrySendError::Disconnected(_) => Error::Closed,
        })?;
        drop(guard);
        (self.wake)();
        Ok(())
    }
}

/// A bounded, thread-safe handle. Success admits work; await its operation to
/// observe the native result. The wake callback must schedule the host UI loop.
#[derive(Clone)]
pub struct ClientHandle(pub(super) Arc<Shared>);

impl ClientHandle {
    fn submit(&self, make: impl FnOnce(Completion) -> Command) -> Result<Operation> {
        let (operation, completion) = Operation::pair(self.0.owner);
        self.0.send(make(completion))?;
        Ok(operation)
    }

    /// Navigate on the owner thread.
    pub fn navigate(&self, url: impl Into<String>) -> Result<Operation> {
        let url = url.into();
        if url.trim().is_empty() {
            return Err(Error::InvalidInput("url"));
        }
        self.submit(|done| Command::Navigate(url, done))
    }

    /// Replace the page on the owner thread.
    pub fn load_html(&self, html: impl Into<String>) -> Result<Operation> {
        self.submit(|done| Command::Html(html.into(), done))
    }

    /// Deliver a JSON event through the existing AuroraView bridge.
    pub fn emit(&self, event: impl Into<String>, data: Value) -> Result<Operation> {
        let event = event.into();
        if event.trim().is_empty() {
            return Err(Error::InvalidInput("event"));
        }
        self.submit(|done| Command::Emit(event, data, done))
    }

    /// Resize on the owner thread, using logical pixels.
    pub fn set_bounds(&self, x: i32, y: i32, width: u32, height: u32) -> Result<Operation> {
        if width == 0 || height == 0 {
            return Err(Error::InvalidInput("bounds"));
        }
        self.submit(|done| Command::Bounds(x, y, width, height, done))
    }

    /// Show or hide on the owner thread.
    pub fn set_visible(&self, visible: bool) -> Result<Operation> {
        self.submit(|done| Command::Visible(visible, done))
    }

    /// Request native teardown. Admission closes only when the owner processes it.
    pub fn close(&self) -> Result<Operation> {
        self.submit(Command::Close)
    }

    /// Whether the owner has begun teardown.
    pub fn is_closed(&self) -> bool {
        self.0.closed.load(Ordering::Acquire)
    }

    /// Admit a message from the existing JS bridge without running user code.
    pub fn receive(&self, body: &str) -> Result<()> {
        let parsed = crate::builder::IpcMessageHandler::parse(body).ok_or(Error::InvalidMessage)?;
        self.0.send(Command::Message(parsed))
    }

    /// Invalidate replies when a host reports a new document navigation.
    pub fn navigation_started(&self) -> Result<()> {
        self.0.send(Command::Navigated)
    }
}

/// A single-use RPC reply. It may be moved to a worker thread; stale replies
/// after navigation/close cannot resolve a call in a different document.
pub struct Reply {
    pub(super) shared: Arc<Shared>,
    pub(super) token: Option<u64>,
}

impl Reply {
    /// Resolve the JavaScript promise with JSON.
    pub fn resolve(mut self, value: Value) -> Result<()> {
        self.send(Ok(value))
    }

    /// Reject the JavaScript promise with a structured error.
    pub fn reject(mut self, error: RpcError) -> Result<()> {
        self.send(Err(error))
    }

    fn send(&mut self, result: std::result::Result<Value, RpcError>) -> Result<()> {
        if let Some(token) = self.token.take() {
            self.shared.send(Command::Reply(token, result))
        } else {
            Err(Error::Cancelled)
        }
    }
}

impl Drop for Reply {
    fn drop(&mut self) {
        let _ = self.send(Err(RpcError::new("CANCELLED", "Handler dropped its reply")));
    }
}
