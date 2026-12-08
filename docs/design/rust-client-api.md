# Host-driven Rust client

`auroraview_core::client` provides a Rust application layer over the existing
AuroraView frontend bridge. A real Wry view is optional (`wry-builder`); the
command queue and protocol tests need neither a renderer nor Python.

This is the Rust layer for RFC 0021. It is not a stable binary interface;
the separate [native language bindings](./native-language-bindings.md) expose
a versioned C ABI with C++ and Node.js wrappers over this client.

## Ownership

`Client<S>` owns one view on the thread that created its builder. It is neither
`Send` nor `Sync`. `ClientHandle`, `Operation` and `Reply` can move to workers.
No unsafe thread trait implementation or second event loop is involved.

The owner-side `Surface` driver accepts genuinely thread-local native views.
It is distinct from the existing sendable `RenderSurface` contract: that
contract describes an already-marshalled backend proxy. Existing registries
and Python bindings remain unchanged. The new builder creates a real Wry
view; it does not use the state-only `backend::WryBackend` as a renderer.

```rust,ignore
let mut client = ClientBuilder::new(move || {
    let _ = event_proxy.send_event(UserEvent::Dispatch);
}).build(&window, ViewOptions::new(ContentSource::Assets("dist".into())))?;

client.bind("api.lookup", |params, reply| {
    std::thread::spawn(move || {
        let _ = reply.resolve(params);
    });
})?;
```

JavaScript uses the existing API:

```javascript
await window.auroraview.whenReady();
const result = await window.auroraview.call("api.lookup", { query: "example" });
```

The host calls `client.dispatch()` when its wake notification arrives and at
`client.next_deadline()`. Each batch is bounded. The callback supplied to the
builder must schedule the owner, never synchronously re-enter it. In a DCC,
use the host's scheduler; do not start a standalone runner inside Maya.

## Worker commands and completion

Commands return an `Operation` that implements `Future` without choosing an
async runtime. Worker code may also use `operation.wait(timeout)`. Blocking
waits from the UI owner fail immediately. Successful command submission means
admission; the operation reports the actual native result.

Dropping an operation detaches observation. Explicit cancellation wins only
before execution starts. The queue and pending API calls are bounded at 256;
full admission returns `QueueFull`. A failed or abandoned builder and client
shutdown settle queued operations, rather than leaving waiters blocked.

API handlers run on the owner and may move their single-use `Reply` to a worker.
An abandoned reply rejects its JS promise. Missing methods, API deadlines and
shutdown produce structured errors through `__auroraview_call_result`.
Generation-independent internal request tokens discard old replies after
navigation even when JavaScript reuses a call ID. Closing is idempotent and
destroys the native view on the owner. Applications should close before dropping
the host window.

## Content and native validation

`ContentSource` selects one URL, inline HTML, or local asset source. Local
sources use the AuroraView custom protocol; requests remain beneath a canonical
root, including after resolving symlinks. Use a relative frontend base and
hash routing for bundled SPAs.

```powershell
vx just test-client
vx just test-client-native
vx just run-client
```

The sample creates a native window, calls `api.ping` from HTML, resolves on a
Rust worker and sends a JS event back to Rust. `AURORAVIEW_CLIENT_RECEIPT` may
name a local JSON receipt: after the round trip the sample writes that file
and closes its owned view/window. The sample owns its standalone event loop;
the library does not.
