//! Language-neutral application bridge driven by an existing host event loop.
//!
//! [`Client`] owns the native view and is deliberately neither `Send` nor
//! `Sync`. [`ClientHandle`] and [`Reply`] may cross worker threads. Call
//! [`Client::dispatch`] from the UI loop when the supplied wake callback fires,
//! and at [`Client::next_deadline`] to expire pending RPCs. No runtime or event
//! loop is created by this module.

#[cfg(feature = "wry-builder")]
mod assets;
#[cfg(feature = "wry-builder")]
mod fixed;
mod handle;
#[cfg(feature = "wry-builder")]
mod native;
mod operation;
mod surface;

use std::collections::HashMap;
use std::marker::PhantomData;
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

use crate::builder::{IpcMessageType, ParsedIpcMessage};
use handle::Shared;
use operation::Completion;

#[cfg(feature = "wry-builder")]
pub use assets::FrontendAssets;
#[cfg(feature = "wry-builder")]
pub use fixed::FixedAssets;
pub use handle::{ClientHandle, Reply};
#[cfg(feature = "wry-builder")]
pub use native::{ContentSource, ViewOptions};
pub use operation::Operation;
pub use surface::Surface;

const CAPACITY: usize = 256;

/// Client errors have stable categories without exposing a native backend type.
#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum Error {
    /// The native view or its owner has closed.
    #[error("Client is closed")]
    Closed,
    /// The caller must retry after the owner drains its bounded queue.
    #[error("Client queue is full")]
    QueueFull,
    /// A queued command was cancelled before it began.
    #[error("Operation was cancelled")]
    Cancelled,
    /// Blocking on the UI thread would deadlock the host.
    #[error("Cannot wait on the UI owner thread")]
    OwnerThreadWait,
    /// An observer deadline elapsed; this does not cancel the native command.
    #[error("Operation timed out")]
    Timeout,
    /// A named input violates the client contract.
    #[error("Invalid input: {0}")]
    InvalidInput(&'static str),
    /// The message is not in the existing AuroraView wire format.
    #[error("Invalid bridge message")]
    InvalidMessage,
    /// A native operation failed.
    #[error("Native view error: {0}")]
    Surface(String),
}

/// Result of a client operation.
pub type Result<T> = std::result::Result<T, Error>;

/// A business API error passed through `auroraview.call()`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RpcError {
    /// Stable application-defined error code.
    pub code: String,
    /// Human-readable explanation.
    pub message: String,
}

impl RpcError {
    /// Construct a structured RPC error.
    pub fn new(code: impl Into<String>, message: impl Into<String>) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
        }
    }
}

enum Command {
    Navigate(String, Completion),
    Html(String, Completion),
    Emit(String, Value, Completion),
    Bounds(i32, i32, u32, u32, Completion),
    Visible(bool, Completion),
    Close(Completion),
    Message(ParsedIpcMessage),
    Reply(u64, std::result::Result<Value, RpcError>),
    Navigated,
}

type Handler = Box<dyn FnMut(Value, Reply)>;
type Listener = Box<dyn FnMut(Value)>;

struct Pending {
    id: String,
    deadline: Instant,
}

/// Prepares the bridge before a native view is built, so early JS calls queue
/// safely until handlers have been installed and the host starts dispatching.
pub struct ClientBuilder {
    handle: ClientHandle,
    receiver: Option<mpsc::Receiver<Command>>,
    timeout: Duration,
    owner: PhantomData<Rc<()>>,
}

impl ClientBuilder {
    /// The wake callback must notify, not synchronously re-enter, the UI loop.
    pub fn new(wake: impl Fn() + Send + Sync + 'static) -> Self {
        let (sender, receiver) = mpsc::sync_channel(CAPACITY);
        Self {
            handle: ClientHandle(Arc::new(Shared {
                sender,
                wake: Box::new(wake),
                closed: AtomicBool::new(false),
                owner: std::thread::current().id(),
                admission: parking_lot::Mutex::new(()),
            })),
            receiver: Some(receiver),
            timeout: Duration::from_secs(30),
            owner: PhantomData,
        }
    }

    /// Set the maximum lifetime of a business API call.
    pub fn with_call_timeout(mut self, timeout: Duration) -> Self {
        self.timeout = timeout;
        self
    }

    /// Obtain the handle to wire into an existing native IPC callback.
    pub fn handle(&self) -> ClientHandle {
        self.handle.clone()
    }

    /// Use Core's existing frontend protocol without introducing another SDK.
    pub fn initialization_script(&self) -> String {
        crate::assets::get_event_bridge_js()
    }

    /// Attach an existing native view on its UI owner thread.
    pub fn attach<S: Surface>(mut self, surface: S) -> Result<Client<S>> {
        let receiver = self.receiver.take().ok_or(Error::Closed)?;
        Ok(Client {
            surface: Some(surface),
            handle: self.handle.clone(),
            receiver,
            timeout: self.timeout,
            handlers: HashMap::new(),
            listeners: HashMap::new(),
            pending: HashMap::new(),
            sequence: 0,
            owner: PhantomData,
        })
    }
}

impl Drop for ClientBuilder {
    fn drop(&mut self) {
        if self.receiver.is_some() {
            let _guard = self.handle.0.admission.lock();
            self.handle.0.closed.store(true, Ordering::Release);
        }
    }
}

/// One native view with RPC, events and bounded worker command admission.
/// Closing or dropping it destroys the native view on its owner thread.
///
/// ```compile_fail
/// use auroraview_core::client::{Client, Surface};
/// fn send_view_to_worker<S: Surface + Send + 'static>(client: Client<S>) {
///     std::thread::spawn(move || drop(client));
/// }
/// ```
pub struct Client<S: Surface> {
    surface: Option<S>,
    handle: ClientHandle,
    receiver: mpsc::Receiver<Command>,
    timeout: Duration,
    handlers: HashMap<String, Handler>,
    listeners: HashMap<String, Listener>,
    pending: HashMap<u64, Pending>,
    sequence: u64,
    owner: PhantomData<Rc<()>>,
}

impl<S: Surface> Client<S> {
    /// Obtain a worker-safe command handle.
    pub fn handle(&self) -> ClientHandle {
        self.handle.clone()
    }

    /// Bind a named API. The callback runs on the UI owner; move its reply to a
    /// worker for long-running work. Rebinding replaces the prior callback.
    pub fn bind(
        &mut self,
        method: impl Into<String>,
        handler: impl FnMut(Value, Reply) + 'static,
    ) -> Result<()> {
        self.ensure_open()?;
        let method = method.into();
        if method.trim().is_empty() {
            return Err(Error::InvalidInput("method"));
        }
        self.handlers.insert(method, Box::new(handler));
        Ok(())
    }

    /// Remove a bound API without invalidating already admitted replies.
    pub fn unbind(&mut self, method: &str) -> bool {
        self.handlers.remove(method).is_some()
    }

    /// Subscribe to an event from JavaScript. One owner callback per event;
    /// calling again replaces the previous callback.
    pub fn on(
        &mut self,
        event: impl Into<String>,
        listener: impl FnMut(Value) + 'static,
    ) -> Result<()> {
        self.ensure_open()?;
        let event = event.into();
        if event.trim().is_empty() {
            return Err(Error::InvalidInput("event"));
        }
        self.listeners.insert(event, Box::new(listener));
        Ok(())
    }

    /// Remove the event callback.
    pub fn off(&mut self, event: &str) -> bool {
        self.listeners.remove(event).is_some()
    }

    /// Earliest RPC expiry. Hosts should schedule dispatch at this time even
    /// when no worker command arrives.
    pub fn next_deadline(&self) -> Option<Instant> {
        self.pending.values().map(|pending| pending.deadline).min()
    }

    /// Process a bounded batch on the UI thread, then return control to the host.
    pub fn dispatch(&mut self) -> Result<usize> {
        self.expire()?;
        let mut count = 0;
        while count < CAPACITY {
            let Ok(command) = self.receiver.try_recv() else {
                break;
            };
            count += 1;
            self.execute(command)?;
        }
        self.expire()?;
        Ok(count)
    }

    fn ensure_open(&self) -> Result<()> {
        if self.surface.is_none() {
            Err(Error::Closed)
        } else {
            Ok(())
        }
    }

    fn surface(&self) -> Result<&S> {
        self.surface.as_ref().ok_or(Error::Closed)
    }

    fn emit(&self, event: &str, value: Value) -> Result<()> {
        // JSON serialization escapes names, quotes and payloads exactly once.
        let event =
            serde_json::to_string(event).map_err(|error| Error::Surface(error.to_string()))?;
        self.surface()?
            .eval_js(&format!("window.auroraview.trigger({event},{value});"))
    }

    fn reply(&self, id: &str, result: std::result::Result<Value, RpcError>) -> Result<()> {
        let value = match result {
            Ok(value) => json!({"id": id, "ok": true, "result": value}),
            Err(error) => json!({"id": id, "ok": false, "error": error}),
        };
        self.emit("__auroraview_call_result", value)
    }

    fn invalidate(&mut self, code: &str) -> Result<()> {
        let pending = std::mem::take(&mut self.pending);
        let mut result = Ok(());
        for request in pending.into_values() {
            if let Err(error) = self.reply(
                &request.id,
                Err(RpcError::new(code, "View lifecycle changed")),
            ) {
                result = Err(error);
            }
        }
        result
    }

    fn expire(&mut self) -> Result<()> {
        let now = Instant::now();
        let expired: Vec<_> = self
            .pending
            .iter()
            .filter(|(_, p)| p.deadline <= now)
            .map(|(id, _)| *id)
            .collect();
        for token in expired {
            if let Some(pending) = self.pending.remove(&token) {
                self.reply(
                    &pending.id,
                    Err(RpcError::new("TIMEOUT", "API call timed out")),
                )?;
            }
        }
        Ok(())
    }

    fn execute(&mut self, command: Command) -> Result<()> {
        match command {
            Command::Message(message) => self.message(message)?,
            Command::Navigated => {
                self.invalidate("CANCELLED")?;
            }
            Command::Reply(token, result) => {
                if let Some(pending) = self.pending.remove(&token) {
                    if pending.deadline > Instant::now() {
                        self.reply(&pending.id, result)?;
                    } else {
                        self.reply(
                            &pending.id,
                            Err(RpcError::new("TIMEOUT", "API call timed out")),
                        )?;
                    }
                }
            }
            Command::Navigate(url, done) => {
                if done.begin() {
                    let result = self
                        .invalidate("CANCELLED")
                        .and_then(|_| self.surface()?.navigate(&url));
                    done.finish(result);
                }
            }
            Command::Html(html, done) => {
                if done.begin() {
                    let result = self
                        .invalidate("CANCELLED")
                        .and_then(|_| self.surface()?.load_html(&html));
                    done.finish(result);
                }
            }
            Command::Emit(event, value, done) => {
                if done.begin() {
                    done.finish(self.emit(&event, value));
                }
            }
            Command::Bounds(x, y, width, height, done) => {
                if done.begin() {
                    done.finish(self.surface()?.set_bounds(x, y, width, height));
                }
            }
            Command::Visible(visible, done) => {
                if done.begin() {
                    done.finish(self.surface()?.set_visible(visible));
                }
            }
            Command::Close(done) => {
                if done.begin() {
                    done.finish(self.close());
                }
            }
        }
        Ok(())
    }

    fn message(&mut self, message: ParsedIpcMessage) -> Result<()> {
        self.ensure_open()?;
        match message.msg_type {
            IpcMessageType::Call => {
                let (Some(id), Some(method)) = (message.id, message.name) else {
                    return Err(Error::InvalidMessage);
                };
                if self.pending.len() >= CAPACITY {
                    return self.reply(&id, Err(RpcError::new("BUSY", "Too many pending calls")));
                }
                if self.pending.values().any(|pending| pending.id == id) {
                    return Err(Error::InvalidMessage);
                }
                if !self.handlers.contains_key(&method) {
                    return self.reply(&id, Err(RpcError::new("METHOD_NOT_FOUND", method)));
                }
                self.sequence = self
                    .sequence
                    .checked_add(1)
                    .ok_or(Error::InvalidInput("request sequence"))?;
                let deadline = Instant::now()
                    .checked_add(self.timeout)
                    .ok_or(Error::InvalidInput("call timeout"))?;
                self.pending.insert(self.sequence, Pending { id, deadline });
                let reply = Reply {
                    shared: self.handle.0.clone(),
                    token: Some(self.sequence),
                };
                if let Some(handler) = self.handlers.get_mut(&method) {
                    handler(message.data, reply);
                }
            }
            IpcMessageType::Event => {
                if let Some(listener) = message.name.and_then(|name| self.listeners.get_mut(&name))
                {
                    listener(message.data);
                }
            }
            _ => return Err(Error::InvalidMessage),
        }
        Ok(())
    }

    /// Stop admission, settle pending RPCs and destroy the view on its owner.
    /// Repeated calls are safe. Queued operations resolve as `Closed`.
    pub fn close(&mut self) -> Result<()> {
        if self.surface.is_none() {
            return Ok(());
        }
        {
            let _guard = self.handle.0.admission.lock();
            self.handle.0.closed.store(true, Ordering::Release);
        }
        let result = self.invalidate("CLOSED");
        self.handlers.clear();
        self.listeners.clear();
        self.surface.take();
        while let Ok(command) = self.receiver.try_recv() {
            drop(command);
        }
        result
    }
}

impl<S: Surface> Drop for Client<S> {
    fn drop(&mut self) {
        let _ = self.close();
    }
}
