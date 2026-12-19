use std::collections::VecDeque;
use std::time::{Duration, Instant};

use parking_lot::{Condvar, Mutex};
use serde_json::{json, Value};

use crate::{Error, Result};

/// Discriminants shared with the C header.
#[repr(u32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EventKind {
    /// A frontend API call that needs one reply.
    Call = 1,
    /// A subscribed frontend event.
    Event = 2,
    /// Some notification events exceeded the bounded event queue.
    Overflow = 3,
}

/// An owned event; no renderer object crosses the thread boundary.
#[derive(Debug)]
pub struct Event {
    /// Event category.
    pub kind: EventKind,
    /// Reply token for calls, otherwise zero.
    pub id: u64,
    /// Method or event name.
    pub name: String,
    /// JSON parameters or event data.
    pub data: Value,
}

#[derive(Default)]
struct State {
    queue: VecDeque<Event>,
    dropped: u64,
    closed: bool,
}

#[derive(Default)]
pub(crate) struct Events {
    state: Mutex<State>,
    ready: Condvar,
}

impl Events {
    pub fn push(&self, event: Event) -> bool {
        let mut state = self.state.lock();
        if state.closed {
            return false;
        }
        if state.queue.len() == 256 {
            if event.kind != EventKind::Call {
                state.dropped = state.dropped.saturating_add(1);
            }
            return false;
        }
        state.queue.push_back(event);
        self.ready.notify_one();
        true
    }

    pub fn poll(&self, timeout: Duration) -> Result<Event> {
        let deadline = Instant::now() + timeout;
        let mut state = self.state.lock();
        loop {
            if state.dropped != 0 {
                let dropped = std::mem::take(&mut state.dropped);
                return Ok(Event {
                    kind: EventKind::Overflow,
                    id: 0,
                    name: String::new(),
                    data: json!({"dropped": dropped}),
                });
            }
            if let Some(event) = state.queue.pop_front() {
                return Ok(event);
            }
            if state.closed {
                return Err(Error::Closed);
            }
            let remaining = deadline.saturating_duration_since(Instant::now());
            if remaining.is_zero() {
                return Err(Error::Timeout);
            }
            self.ready.wait_for(&mut state, remaining);
        }
    }

    pub fn close(&self) {
        let mut state = self.state.lock();
        state.closed = true;
        state.queue.clear();
        state.dropped = 0;
        drop(state);
        self.ready.notify_all();
    }
}
