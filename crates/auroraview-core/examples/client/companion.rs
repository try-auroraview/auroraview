//! Only the two read operations are reachable through this example's private pipes.

#[path = "companion/protocol.rs"]
mod protocol;

use auroraview_core::client::{Client, Reply, RpcError, Surface};
use std::io;
use std::sync::mpsc::{sync_channel, TrySendError};

pub fn bind<S: Surface>(client: &mut Client<S>) -> Result<(), Box<dyn std::error::Error>> {
    let (tx, rx) = sync_channel::<(&'static str, Reply)>(2);
    for method in ["host.context", "scene.tree"] {
        let requests = tx.clone();
        client.bind(method, move |params, reply| {
            if !params.is_null() && !params.as_object().is_some_and(|args| args.is_empty()) {
                let _ = reply.reject(RpcError::new("INVALID_PARAMS", "Expected no arguments"));
                return;
            }
            if let Err(error) = requests.try_send((method, reply)) {
                let (reply, code) = match error {
                    TrySendError::Full((_, reply)) => (reply, "BUSY"),
                    TrySendError::Disconnected((_, reply)) => (reply, "CLOSED"),
                };
                let _ = reply.reject(RpcError::new(code, "Host reader is unavailable"));
            }
        })?;
    }
    // One reader serializes the two calls. Neither pipe blocks the window owner.
    std::thread::Builder::new()
        .name("host-context".into())
        .spawn(move || {
            let mut input = io::stdin().lock();
            let mut output = io::stdout().lock();
            for (id, (method, reply)) in rx.into_iter().enumerate() {
                match protocol::exchange(&mut input, &mut output, id, method) {
                    Ok(Some(value)) => {
                        let _ = reply.resolve(value);
                    }
                    Ok(None) => {
                        let _ = reply.reject(RpcError::new("UNAVAILABLE", "Host read failed"));
                    }
                    Err(_) => {
                        let _ = reply.reject(RpcError::new("CLOSED", "Host connection closed"));
                        break;
                    }
                }
            }
        })?;
    Ok(())
}
