use std::cell::RefCell;
use std::collections::HashMap;
use std::ffi::{c_char, CStr, CString};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::{Arc, LazyLock};
use std::time::Duration;

use auroraview_core::client::Error as CoreError;
use parking_lot::Mutex;

use crate::{Config, Error, Event, Request, Result, Session, Ticket};

/// ABI status codes; zero always means success.
#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AvStatus {
    /// Successful operation.
    Ok = 0,
    /// Invalid input, JSON, UTF-8 or null required pointer.
    InvalidArgument = 1,
    /// Expired, consumed or wrong-kind token.
    InvalidHandle = 2,
    /// Observation timed out without cancelling work.
    Timeout = 3,
    /// Session has closed.
    Closed = 4,
    /// Bounded capacity is exhausted; retry after draining.
    Busy = 5,
    /// Explicit cancellation won before execution.
    Cancelled = 6,
    /// Native runner is unavailable on this platform/build.
    Unsupported = 7,
    /// Renderer or unexpected runtime failure.
    Runtime = 8,
    /// Blocking on the UI owner would deadlock.
    OwnerThread = 9,
}

/// Caller-owned event storage. Strings are owned by the ABI until freed.
#[repr(C)]
pub struct AvEvent {
    /// See `EventKind` and the C header.
    pub kind: u32,
    /// Single-use reply token; only meaningful for calls.
    pub id: u64,
    /// UTF-8 method or event name.
    pub name: *mut c_char,
    /// JSON parameters/data, encoded as UTF-8.
    pub json: *mut c_char,
}

impl Default for AvEvent {
    fn default() -> Self {
        Self {
            kind: 0,
            id: 0,
            name: std::ptr::null_mut(),
            json: std::ptr::null_mut(),
        }
    }
}

enum Resource {
    Reserved,
    Client(Arc<Session>),
    Operation(Arc<Ticket>),
}

#[derive(Default)]
struct Registry {
    next: u64,
    entries: HashMap<u64, Resource>,
}

static REGISTRY: LazyLock<Mutex<Registry>> = LazyLock::new(Mutex::default);
thread_local! {
    static LAST_ERROR: RefCell<CString> = RefCell::new(CString::default());
}

struct Reservation {
    id: u64,
    committed: bool,
}

impl Reservation {
    fn new() -> Result<Self> {
        let mut registry = REGISTRY.lock();
        if registry.entries.len() >= 4096 {
            return Err(Error::Busy);
        }
        let id = registry.next.checked_add(1).ok_or(Error::Busy)?;
        registry.next = id;
        registry.entries.insert(id, Resource::Reserved);
        Ok(Self {
            id,
            committed: false,
        })
    }

    fn commit(mut self, resource: Resource) -> u64 {
        REGISTRY.lock().entries.insert(self.id, resource);
        self.committed = true;
        self.id
    }
}

impl Drop for Reservation {
    fn drop(&mut self) {
        if !self.committed {
            REGISTRY.lock().entries.remove(&self.id);
        }
    }
}

fn client(id: u64) -> Result<Arc<Session>> {
    match REGISTRY.lock().entries.get(&id) {
        Some(Resource::Client(session)) => Ok(session.clone()),
        _ => Err(Error::InvalidHandle),
    }
}

fn ticket(id: u64) -> Result<Arc<Ticket>> {
    match REGISTRY.lock().entries.get(&id) {
        Some(Resource::Operation(ticket)) => Ok(ticket.clone()),
        _ => Err(Error::InvalidHandle),
    }
}

fn status(error: &Error) -> AvStatus {
    match error {
        Error::InvalidArgument(_)
        | Error::Core(CoreError::InvalidInput(_) | CoreError::InvalidMessage) => {
            AvStatus::InvalidArgument
        }
        Error::InvalidHandle => AvStatus::InvalidHandle,
        Error::Timeout | Error::Core(CoreError::Timeout) => AvStatus::Timeout,
        Error::Closed | Error::Core(CoreError::Closed) => AvStatus::Closed,
        Error::Busy | Error::Core(CoreError::QueueFull) => AvStatus::Busy,
        Error::Cancelled | Error::Core(CoreError::Cancelled) => AvStatus::Cancelled,
        Error::Unsupported => AvStatus::Unsupported,
        Error::Core(CoreError::OwnerThreadWait) => AvStatus::OwnerThread,
        Error::Runtime(_) | Error::Core(CoreError::Surface(_)) => AvStatus::Runtime,
    }
}

fn boundary(work: impl FnOnce() -> Result<()>) -> AvStatus {
    let result = catch_unwind(AssertUnwindSafe(work))
        .unwrap_or_else(|_| Err(Error::Runtime("panic contained at ABI boundary".into())));
    match result {
        Ok(()) => AvStatus::Ok,
        Err(error) => {
            LAST_ERROR.with_borrow_mut(|last| {
                *last = CString::new(error.to_string().replace('\0', "\\0")).unwrap_or_default();
            });
            status(&error)
        }
    }
}

unsafe fn read_json<T: serde::de::DeserializeOwned>(value: *const c_char) -> Result<T> {
    if value.is_null() {
        return Err(Error::InvalidArgument("null string".into()));
    }
    // SAFETY: The caller supplies a live NUL-terminated string for this call.
    let json = unsafe { CStr::from_ptr(value) }
        .to_str()
        .map_err(|_| Error::InvalidArgument("UTF-8".into()))?;
    serde_json::from_str(json).map_err(|error| Error::InvalidArgument(error.to_string()))
}

fn start(config: Config) -> Result<Session> {
    config.validate()?;
    #[cfg(all(feature = "native", windows))]
    {
        crate::native::start(config)
    }
    #[cfg(not(all(feature = "native", windows)))]
    {
        let _ = config;
        Err(Error::Unsupported)
    }
}

/// Current binary contract version. Call before using any other entry point.
#[no_mangle]
pub extern "C" fn av_abi_version() -> u32 {
    1
}

/// Optional native features available in this particular binary. This never
/// starts a renderer. The low bit indicates fixed, single-document assets.
#[no_mangle]
pub extern "C" fn av_client_features() -> u32 {
    u32::from(cfg!(all(windows, feature = "native")))
}

/// Last error on this thread, borrowed until its next failed ABI call.
#[no_mangle]
pub extern "C" fn av_last_error() -> *const c_char {
    LAST_ERROR.with_borrow(|last| last.as_ptr())
}

/// Start a standalone client. The output token is zero on failure.
///
/// # Safety
/// `config` must be a live NUL-terminated UTF-8 string and `out` writable.
#[no_mangle]
pub unsafe extern "C" fn av_client_create(config: *const c_char, out: *mut u64) -> AvStatus {
    boundary(|| {
        if out.is_null() {
            return Err(Error::InvalidArgument("null output".into()));
        }
        // SAFETY: Required by this entry point's caller contract.
        unsafe {
            out.write(0);
        }
        // SAFETY: Required by this entry point's caller contract.
        let config = unsafe { read_json(config)? };
        let slot = Reservation::new()?;
        let session = start(config)?;
        let id = slot.commit(Resource::Client(Arc::new(session)));
        // SAFETY: `out` was checked non-null and is caller-owned storage.
        unsafe {
            out.write(id);
        }
        Ok(())
    })
}

/// Submit a command; wait/release its operation token exactly once.
///
/// # Safety
/// `json` must be a live NUL-terminated UTF-8 string and `out` writable.
#[no_mangle]
pub unsafe extern "C" fn av_client_request(
    id: u64,
    json: *const c_char,
    out: *mut u64,
) -> AvStatus {
    boundary(|| {
        if out.is_null() {
            return Err(Error::InvalidArgument("null output".into()));
        }
        // SAFETY: Required by this entry point's caller contract.
        unsafe {
            out.write(0);
        }
        // SAFETY: Required by this entry point's caller contract.
        let request: Request = unsafe { read_json(json)? };
        let session = client(id)?;
        let slot = Reservation::new()?;
        let operation = session.request(request)?;
        let token = slot.commit(Resource::Operation(Arc::new(operation)));
        // SAFETY: `out` is caller-owned writable storage.
        unsafe {
            out.write(token);
        }
        Ok(())
    })
}

/// Consume an operation, including on timeout. Never wait on the UI owner.
#[no_mangle]
pub extern "C" fn av_operation_wait(id: u64, timeout_ms: u32) -> AvStatus {
    boundary(|| {
        let operation = {
            let mut registry = REGISTRY.lock();
            if !matches!(registry.entries.get(&id), Some(Resource::Operation(_))) {
                return Err(Error::InvalidHandle);
            }
            registry.entries.remove(&id)
        };
        match operation {
            Some(Resource::Operation(ticket)) => {
                ticket.wait(Duration::from_millis(u64::from(timeout_ms)))
            }
            _ => Err(Error::InvalidHandle),
        }
    })
}

/// Cancel a queued operation. Returns `Cancelled` if execution already started.
#[no_mangle]
pub extern "C" fn av_operation_cancel(id: u64) -> AvStatus {
    boundary(|| {
        if ticket(id)?.cancel() {
            Ok(())
        } else {
            Err(Error::Cancelled)
        }
    })
}

/// Detach observation without cancelling the admitted command.
#[no_mangle]
pub extern "C" fn av_operation_release(id: u64) -> AvStatus {
    boundary(|| {
        let mut registry = REGISTRY.lock();
        if !matches!(registry.entries.get(&id), Some(Resource::Operation(_))) {
            return Err(Error::InvalidHandle);
        }
        registry.entries.remove(&id);
        Ok(())
    })
}

fn export_event(event: Event) -> Result<AvEvent> {
    let name = CString::new(event.name).map_err(|_| Error::InvalidArgument("event name".into()))?;
    let json = CString::new(event.data.to_string())
        .map_err(|_| Error::InvalidArgument("event JSON".into()))?;
    Ok(AvEvent {
        kind: event.kind as u32,
        id: event.id,
        name: name.into_raw(),
        json: json.into_raw(),
    })
}

/// Read one event into zeroed storage. Free a successful result before reuse.
///
/// # Safety
/// `out` must point to writable `AvEvent` storage, with no unfreed event in it.
#[no_mangle]
pub unsafe extern "C" fn av_client_poll(id: u64, timeout_ms: u32, out: *mut AvEvent) -> AvStatus {
    boundary(|| {
        if out.is_null() {
            return Err(Error::InvalidArgument("null event output".into()));
        }
        // SAFETY: Required by this entry point's caller contract.
        unsafe {
            out.write(AvEvent::default());
        }
        let event = client(id)?.poll(Duration::from_millis(u64::from(timeout_ms)))?;
        let event = export_event(event)?;
        // SAFETY: `out` is caller-owned writable storage.
        unsafe {
            out.write(event);
        }
        Ok(())
    })
}

/// Release event strings and clear its storage. Repeated calls are safe.
///
/// # Safety
/// `event` must be null or point to zeroed storage or a result of `av_client_poll`.
#[no_mangle]
pub unsafe extern "C" fn av_event_free(event: *mut AvEvent) {
    if event.is_null() {
        return;
    }
    // SAFETY: The caller guarantees valid storage owned by this ABI.
    let event = unsafe { std::mem::take(&mut *event) };
    for string in [event.name, event.json] {
        if !string.is_null() {
            // SAFETY: These pointers came from `CString::into_raw` in `export_event`.
            drop(unsafe { CString::from_raw(string) });
        }
    }
}

/// Close and release a client. Stale/double releases return `InvalidHandle`.
#[no_mangle]
pub extern "C" fn av_client_release(id: u64) -> AvStatus {
    boundary(|| {
        let resource = {
            let mut registry = REGISTRY.lock();
            if !matches!(registry.entries.get(&id), Some(Resource::Client(_))) {
                return Err(Error::InvalidHandle);
            }
            registry.entries.remove(&id)
        };
        if let Some(Resource::Client(session)) = resource {
            session.shutdown();
        }
        Ok(())
    })
}
