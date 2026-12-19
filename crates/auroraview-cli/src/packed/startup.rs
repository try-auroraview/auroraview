//! Startup transitions shared by the handshake reader and deadline guard.

use std::io::BufRead;
use std::sync::atomic::{AtomicU8, Ordering};
use std::time::{Duration, Instant};

/// Pong deadlines only run after the handshake has completed.
#[derive(Default)]
pub struct PongDeadline(Option<Instant>);

impl PongDeadline {
    /// Begin monitoring, or refresh the deadline after a pong.
    pub fn refresh(&mut self, now: Instant) {
        self.0 = Some(now);
    }

    /// Detect a missing pong without charging time spent starting Python.
    pub fn expired(&self, now: Instant) -> bool {
        self.0
            .is_some_and(|last| now.duration_since(last) >= Duration::from_secs(8))
    }
}

/// A terminal startup result can only be selected once.
#[derive(Default)]
pub struct StartupState(AtomicU8);

impl StartupState {
    /// Whether the startup deadline is still active.
    pub fn is_starting(&self) -> bool {
        self.0.load(Ordering::SeqCst) == 0
    }
    /// Accept a genuine handshake while startup is pending.
    pub fn ready(&self) -> bool {
        self.0
            .compare_exchange(0, 1, Ordering::SeqCst, Ordering::SeqCst)
            .is_ok()
    }

    /// Fail startup without overriding an accepted handshake.
    pub fn fail(&self) -> bool {
        self.0
            .compare_exchange(0, 2, Ordering::SeqCst, Ordering::SeqCst)
            .is_ok()
    }

    /// Whether a genuine handshake has been accepted.
    pub fn is_ready(&self) -> bool {
        self.0.load(Ordering::SeqCst) == 1
    }
}

/// Read exactly one handshake, preserving subsequent response lines.
pub fn read_ready(reader: &mut impl BufRead) -> Result<Vec<String>, String> {
    let mut line = String::new();
    match reader.read_line(&mut line) {
        Ok(0) => Err("Python stdout closed before ready signal".to_string()),
        Ok(_) => parse_ready(line.trim()),
        Err(e) => Err(format!("Failed to read ready signal: {e}")),
    }
}

/// Parse the first protocol line; an empty handler list is valid.
pub fn parse_ready(line: &str) -> Result<Vec<String>, String> {
    #[derive(serde::Deserialize)]
    struct Ready {
        #[serde(rename = "type")]
        kind: String,
        handlers: Vec<String>,
    }
    let ready: Ready =
        serde_json::from_str(line).map_err(|e| format!("Invalid ready signal: {e}"))?;
    if ready.kind != "ready" {
        return Err("Expected Python ready signal".to_string());
    }
    Ok(ready.handlers)
}
