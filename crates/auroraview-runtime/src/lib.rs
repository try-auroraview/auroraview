//! A bounded loopback relay. Host SDK work is always performed by the host.

use serde_json::{json, Value};
use std::io::{self, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const PROTOCOL: u64 = 1;
pub const MAX_FRAME_BYTES: usize = 262_144;
const MAX_CONNECTIONS: usize = 32;

#[derive(Clone)]
pub struct ProxyConfig {
    pub listen: SocketAddr,
    pub host: SocketAddr,
    pub session: String,
    pub token: String,
    pub owner_pid: u32,
}

impl ProxyConfig {
    pub fn validate(&self) -> io::Result<()> {
        if !self.listen.ip().is_loopback() || !self.host.ip().is_loopback() {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "loopback endpoints required",
            ));
        }
        if self.host.port() == 0
            || self.owner_pid == 0
            || self.token.len() < 32
            || self.session.is_empty()
            || self.session.len() > 64
            || !self
                .session
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || c == b'-')
        {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "invalid host session",
            ));
        }
        Ok(())
    }
}

/// The listener is independent of any GUI, Python ABI or engine event loop.
pub struct RuntimeProxy {
    listener: TcpListener,
    config: Arc<ProxyConfig>,
}

impl RuntimeProxy {
    pub fn bind(config: ProxyConfig) -> io::Result<Self> {
        config.validate()?;
        let listener = TcpListener::bind(config.listen)?;
        listener.set_nonblocking(true)?;
        Ok(Self {
            listener,
            config: Arc::new(config),
        })
    }

    pub fn address(&self) -> io::Result<SocketAddr> {
        self.listener.local_addr()
    }

    pub fn serve(self, stop: impl Fn() -> bool) -> io::Result<()> {
        let active = Arc::new(AtomicUsize::new(0));
        let requested_stop = Arc::new(AtomicBool::new(false));
        while !stop() && !requested_stop.load(Ordering::Acquire) {
            match self.listener.accept() {
                Ok((stream, _)) => {
                    if active.fetch_add(1, Ordering::AcqRel) >= MAX_CONNECTIONS {
                        active.fetch_sub(1, Ordering::AcqRel);
                        continue;
                    }
                    let config = self.config.clone();
                    let active = active.clone();
                    let requested_stop = requested_stop.clone();
                    std::thread::spawn(move || {
                        let _slot = ConnectionSlot(active);
                        let _ = handle(stream, &config, &requested_stop);
                    });
                }
                Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                    std::thread::sleep(Duration::from_millis(10));
                }
                Err(error) => return Err(error),
            }
        }
        Ok(())
    }
}

struct ConnectionSlot(Arc<AtomicUsize>);

impl Drop for ConnectionSlot {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::AcqRel);
    }
}

fn authorized(request: &Value, config: &ProxyConfig) -> bool {
    let token = request.get("token").and_then(Value::as_str).unwrap_or("");
    let matches = token.len() == config.token.len()
        && token
            .bytes()
            .zip(config.token.bytes())
            .fold(0u8, |diff, (a, b)| diff | (a ^ b))
            == 0;
    request.get("protocol").and_then(Value::as_u64) == Some(PROTOCOL)
        && request.get("session_id").and_then(Value::as_str) == Some(config.session.as_str())
        && matches
}

fn failure(request: &Value, config: &ProxyConfig, code: &str, indeterminate: bool) -> Value {
    json!({"protocol": PROTOCOL, "session_id": config.session, "id": request.get("id"),
        "ok": false, "error": {"code": code, "message": code, "indeterminate": indeterminate}})
}

fn handle(mut client: TcpStream, config: &ProxyConfig, stop: &AtomicBool) -> io::Result<()> {
    // Accepted sockets inherit a nonblocking listener's mode on Windows.
    // The per-connection worker uses deadline-bound blocking reads.
    client.set_nonblocking(false)?;
    let mut request = read_frame(&mut client, Duration::from_secs(5))?;
    if !authorized(&request, config) {
        return write_frame(
            &mut client,
            &failure(&request, config, "unauthorized", false),
        );
    }
    let timeout_ms = request
        .get("timeout_ms")
        .and_then(Value::as_u64)
        .unwrap_or(30_000);
    if timeout_ms == 0 || timeout_ms > 30_000 {
        return write_frame(
            &mut client,
            &failure(&request, config, "invalid_timeout", false),
        );
    }
    if request.get("method").and_then(Value::as_str) == Some("runtime.sidecar_shutdown") {
        stop.store(true, Ordering::Release);
        return write_frame(
            &mut client,
            &json!({"protocol": PROTOCOL,
            "session_id": config.session, "id": request.get("id"), "ok": true, "result": null}),
        );
    }
    if request.get("method").and_then(Value::as_str) == Some("runtime.sidecar_health") {
        return write_frame(
            &mut client,
            &json!({"protocol": PROTOCOL,
            "session_id": config.session, "id": request.get("id"), "ok": true,
            "result": {"sidecar_pid": std::process::id(), "owner_pid": config.owner_pid}}),
        );
    }
    let deadline = request
        .get("deadline_ms")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64;
    if deadline <= now {
        return write_frame(&mut client, &failure(&request, config, "deadline", false));
    }
    let start = Instant::now();
    let timeout = Duration::from_millis(timeout_ms.min(deadline - now));
    let response = (|| {
        let mut host = TcpStream::connect_timeout(&config.host, timeout)?;
        let remaining = timeout
            .checked_sub(start.elapsed())
            .ok_or_else(|| io::Error::new(io::ErrorKind::TimedOut, "deadline"))?;
        request["timeout_ms"] = json!(remaining.as_millis().max(1) as u64);
        host.set_write_timeout(Some(remaining))?;
        write_frame(&mut host, &request)?;
        let response = read_frame(&mut host, remaining + Duration::from_millis(100))?;
        if response.get("protocol").and_then(Value::as_u64) != Some(PROTOCOL)
            || response.get("session_id") != request.get("session_id")
            || response.get("id") != request.get("id")
        {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "host response identity mismatch",
            ));
        }
        Ok(response)
    })()
    .unwrap_or_else(|_| failure(&request, config, "host_transport", true));
    // No automatic retries: a disconnected reply may follow a completed mutation.
    write_frame(&mut client, &response)
}

pub fn read_frame(stream: &mut TcpStream, timeout: Duration) -> io::Result<Value> {
    let deadline = Instant::now() + timeout;
    let mut bytes = Vec::new();
    loop {
        let remaining = deadline
            .checked_duration_since(Instant::now())
            .ok_or_else(|| io::Error::new(io::ErrorKind::TimedOut, "frame deadline"))?;
        stream.set_read_timeout(Some(remaining))?;
        let mut chunk = [0u8; 4096];
        let count = stream.read(&mut chunk)?;
        if count == 0 {
            return Err(io::Error::new(
                io::ErrorKind::UnexpectedEof,
                "incomplete RPC frame",
            ));
        }
        bytes.extend_from_slice(&chunk[..count]);
        if bytes.len() > MAX_FRAME_BYTES {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "RPC frame too large",
            ));
        }
        if let Some(end) = bytes.iter().position(|byte| *byte == b'\n') {
            if end + 1 != bytes.len() {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "one frame per connection",
                ));
            }
            let value: Value = serde_json::from_slice(&bytes[..end])?;
            if !value.is_object() {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "RPC object required",
                ));
            }
            return Ok(value);
        }
    }
}

pub fn write_frame(stream: &mut TcpStream, value: &Value) -> io::Result<()> {
    let mut bytes = serde_json::to_vec(value)?;
    bytes.push(b'\n');
    if bytes.len() > MAX_FRAME_BYTES {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "RPC frame too large",
        ));
    }
    stream.set_write_timeout(Some(Duration::from_secs(5)))?;
    stream.write_all(&bytes)
}
