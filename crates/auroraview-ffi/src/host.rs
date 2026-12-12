use std::cell::RefCell;
use std::collections::HashMap;
use std::future::Future;
use std::pin::Pin;
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, AtomicU8, Ordering};
use std::sync::{mpsc, Arc};
use std::task::{Context, Poll, Waker};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

use auroraview_core::client::{
    Client, ClientBuilder, ClientHandle, Operation, Reply, RpcError, Surface,
};
use parking_lot::Mutex;
use serde_json::json;

use crate::config::validate_name;
use crate::events::Events;
use crate::{Config, Error, Event, EventKind, Request, Result};

struct Shared {
    fixed: bool,
    sender: mpsc::SyncSender<Task>,
    wake: Box<dyn Fn() + Send + Sync>,
    stopping: AtomicBool,
    events: Events,
    owner: std::thread::ThreadId,
}

/// Sendable client endpoint. Dropping it closes admission and wakes its owner.
pub struct Session {
    shared: Arc<Shared>,
    pub(crate) thread: Mutex<Option<JoinHandle<()>>>,
}

impl Session {
    /// Admit one command without blocking the UI owner.
    pub fn request(&self, command: Request) -> Result<Ticket> {
        if self.shared.stopping.load(Ordering::Acquire) {
            return Err(Error::Closed);
        }
        if self.shared.fixed
            && matches!(
                &command,
                Request::Navigate { .. }
                    | Request::LoadHtml { .. }
                    | Request::Bind { .. }
                    | Request::On { .. }
            )
        {
            return Err(Error::InvalidArgument("fixed document".into()));
        }
        let (complete, receiver) = mpsc::sync_channel(1);
        let phase = Arc::new(AtomicU8::new(0));
        self.shared
            .sender
            .try_send(Task {
                command,
                complete,
                phase: phase.clone(),
            })
            .map_err(|error| match error {
                mpsc::TrySendError::Full(_) => Error::Busy,
                mpsc::TrySendError::Disconnected(_) => Error::Closed,
            })?;
        (self.shared.wake)();
        Ok(Ticket {
            receiver: Mutex::new(Some(receiver)),
            phase,
            owner: self.shared.owner,
        })
    }

    /// Read one call or event. Only one consumer should poll a session.
    pub fn poll(&self, timeout: Duration) -> Result<Event> {
        if !timeout.is_zero() && std::thread::current().id() == self.shared.owner {
            return Err(auroraview_core::client::Error::OwnerThreadWait.into());
        }
        self.shared.events.poll(timeout)
    }

    /// Close admission, stop the owned runner, and wait for native destruction.
    pub fn shutdown(&self) {
        self.shared.stopping.store(true, Ordering::Release);
        (self.shared.wake)();
        if let Some(thread) = self.thread.lock().take() {
            let _ = thread.join();
        }
    }
}

impl Drop for Session {
    fn drop(&mut self) {
        self.shutdown();
    }
}

/// Single-consumer completion. Dropping it detaches observation.
pub struct Ticket {
    receiver: Mutex<Option<mpsc::Receiver<Result<()>>>>,
    // queued = 0, started = 1, complete = 2, cancelled = 3.
    phase: Arc<AtomicU8>,
    owner: std::thread::ThreadId,
}

impl Ticket {
    /// Cancel only when owner-side execution has not started.
    pub fn cancel(&self) -> bool {
        self.phase
            .compare_exchange(0, 3, Ordering::AcqRel, Ordering::Acquire)
            .is_ok()
    }

    /// Consume observation. A timeout does not cancel an admitted command.
    pub fn wait(&self, timeout: Duration) -> Result<()> {
        if std::thread::current().id() == self.owner {
            return Err(auroraview_core::client::Error::OwnerThreadWait.into());
        }
        let receiver = self.receiver.lock().take().ok_or(Error::InvalidHandle)?;
        receiver
            .recv_timeout(timeout)
            .map_err(|error| match error {
                mpsc::RecvTimeoutError::Timeout => Error::Timeout,
                mpsc::RecvTimeoutError::Disconnected => Error::Closed,
            })?
    }
}

struct Task {
    command: Request,
    complete: mpsc::SyncSender<Result<()>>,
    phase: Arc<AtomicU8>,
}

struct Pending {
    operation: Operation,
    complete: mpsc::SyncSender<Result<()>>,
    phase: Arc<AtomicU8>,
}

struct StoredReply {
    reply: Reply,
    deadline: Instant,
}

#[derive(Default)]
struct Replies {
    next: u64,
    values: HashMap<u64, StoredReply>,
}

/// UI-owner driver. It never moves a native surface or runs its own event loop.
pub struct Host<S: Surface> {
    client: Client<S>,
    shared: Arc<Shared>,
    receiver: mpsc::Receiver<Task>,
    pending: Vec<Pending>,
    replies: Rc<RefCell<Replies>>,
    call_timeout: Duration,
}

impl<S: Surface> Host<S> {
    /// Build a client on the caller's UI thread and install its initial handlers.
    /// The wake callback must schedule this owner's next `dispatch` call.
    pub fn build(
        config: &Config,
        wake: impl Fn() + Send + Sync + 'static,
        build: impl FnOnce(ClientBuilder) -> auroraview_core::client::Result<Client<S>>,
    ) -> Result<(Session, Self)> {
        config.validate()?;
        let (sender, receiver) = mpsc::sync_channel(256);
        let shared = Arc::new(Shared {
            fixed: matches!(&config.content, crate::Content::FixedAssets { .. }),
            sender,
            wake: Box::new(wake),
            stopping: AtomicBool::new(false),
            events: Events::default(),
            owner: std::thread::current().id(),
        });
        let notify = shared.clone();
        let call_timeout = Duration::from_millis(u64::from(config.call_timeout_ms));
        let builder = ClientBuilder::new(move || (notify.wake)()).with_call_timeout(call_timeout);
        let client = build(builder)?;
        let mut host = Self {
            client,
            shared: shared.clone(),
            receiver,
            pending: Vec::new(),
            replies: Rc::new(RefCell::new(Replies::default())),
            call_timeout,
        };
        for name in &config.bindings {
            host.bind(name.clone())?;
        }
        for name in &config.events {
            host.subscribe(name.clone())?;
        }
        Ok((
            Session {
                shared,
                thread: Mutex::new(None),
            },
            host,
        ))
    }

    /// Earliest API deadline. Hosts must dispatch at this instant as well as on wake.
    pub fn next_deadline(&self) -> Option<Instant> {
        self.client.next_deadline()
    }

    /// Connect an existing host's IPC callback to Core's frontend protocol.
    pub fn handle(&self) -> ClientHandle {
        self.client.handle()
    }

    /// Whether the native runner should destroy its window.
    pub fn is_closed(&self) -> bool {
        self.shared.stopping.load(Ordering::Acquire) || self.client.handle().is_closed()
    }

    /// Drain a bounded batch and observe Core's actual native command results.
    pub fn dispatch(&mut self) -> Result<()> {
        if self.shared.stopping.load(Ordering::Acquire) {
            return self.close();
        }
        for _ in 0..256 {
            let Ok(task) = self.receiver.try_recv() else {
                break;
            };
            if task
                .phase
                .compare_exchange(0, 1, Ordering::AcqRel, Ordering::Acquire)
                .is_err()
            {
                let _ = task.complete.send(Err(Error::Cancelled));
                continue;
            }
            match self.execute(task.command) {
                Ok(Some(operation)) => self.pending.push(Pending {
                    operation,
                    complete: task.complete,
                    phase: task.phase,
                }),
                result => {
                    task.phase.store(2, Ordering::Release);
                    let _ = task.complete.send(result.map(|_| ()));
                }
            }
        }
        let result = self.client.dispatch().map(|_| ()).map_err(Error::from);
        let mut context = Context::from_waker(Waker::noop());
        self.pending.retain_mut(|pending| {
            if let Poll::Ready(result) = Pin::new(&mut pending.operation).poll(&mut context) {
                pending.phase.store(2, Ordering::Release);
                let _ = pending.complete.send(result.map_err(Error::from));
                false
            } else {
                true
            }
        });
        self.replies
            .borrow_mut()
            .values
            .retain(|_, reply| reply.deadline > Instant::now());
        if self.client.handle().is_closed() {
            self.shared.stopping.store(true, Ordering::Release);
            self.shared.events.close();
        }
        result
    }

    /// Destroy the surface on its owner and settle queued operations.
    pub fn close(&mut self) -> Result<()> {
        self.shared.stopping.store(true, Ordering::Release);
        let result = self.client.close().map_err(Error::from);
        self.replies.borrow_mut().values.clear();
        self.pending.clear();
        while self.receiver.try_recv().is_ok() {}
        self.shared.events.close();
        result
    }

    fn execute(&mut self, request: Request) -> Result<Option<Operation>> {
        let handle = self.client.handle();
        let operation = match request {
            Request::Navigate { url } => {
                self.replies.borrow_mut().values.clear();
                Some(handle.navigate(url)?)
            }
            Request::LoadHtml { html } => {
                self.replies.borrow_mut().values.clear();
                Some(handle.load_html(html)?)
            }
            Request::Emit { event, data } => Some(handle.emit(event, data)?),
            Request::SetSize { width, height } => Some(handle.set_bounds(0, 0, width, height)?),
            Request::SetVisible { visible } => Some(handle.set_visible(visible)?),
            Request::Bind { method } => {
                self.bind(method)?;
                None
            }
            Request::Unbind { method } => {
                self.client.unbind(&method);
                None
            }
            Request::On { event } => {
                self.subscribe(event)?;
                None
            }
            Request::Off { event } => {
                self.client.off(&event);
                None
            }
            Request::Resolve { id, value } => {
                self.replies
                    .borrow_mut()
                    .values
                    .remove(&id)
                    .ok_or(Error::InvalidHandle)?
                    .reply
                    .resolve(value)?;
                None
            }
            Request::Reject { id, code, message } => {
                self.replies
                    .borrow_mut()
                    .values
                    .remove(&id)
                    .ok_or(Error::InvalidHandle)?
                    .reply
                    .reject(RpcError::new(code, message))?;
                None
            }
            Request::Close => Some(handle.close()?),
        };
        Ok(operation)
    }

    fn bind(&mut self, method: String) -> Result<()> {
        validate_name(&method)?;
        let shared = self.shared.clone();
        let replies = self.replies.clone();
        let timeout = self.call_timeout;
        let name = method.clone();
        self.client.bind(method, move |data, reply| {
            let mut replies = replies.borrow_mut();
            let Some(id) = replies
                .next
                .checked_add(1)
                .filter(|_| replies.values.len() < 256)
            else {
                let _ = reply.reject(RpcError::new("BUSY", "Reply capacity exceeded"));
                return;
            };
            replies.next = id;
            if !shared.events.push(Event {
                kind: EventKind::Call,
                id,
                name: name.clone(),
                data,
            }) {
                let _ = reply.reject(RpcError::new("BUSY", "Host event queue is full"));
                return;
            }
            replies.values.insert(
                id,
                StoredReply {
                    reply,
                    deadline: Instant::now() + timeout,
                },
            );
        })?;
        Ok(())
    }

    fn subscribe(&mut self, name: String) -> Result<()> {
        validate_name(&name)?;
        let shared = self.shared.clone();
        let event = name.clone();
        self.client.on(name, move |data| {
            shared.events.push(Event {
                kind: EventKind::Event,
                id: 0,
                name: event.clone(),
                data,
            });
        })?;
        Ok(())
    }

    /// Report an owner error through the same bounded event channel.
    pub fn report(&self, error: &Error) {
        self.shared.events.push(Event {
            kind: EventKind::Event,
            id: 0,
            name: "runtime.error".into(),
            data: json!({"message": error.to_string()}),
        });
        (self.shared.wake)();
    }
}

impl<S: Surface> Drop for Host<S> {
    fn drop(&mut self) {
        let _ = self.close();
    }
}
