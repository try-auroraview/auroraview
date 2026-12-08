# Native language clients

Status: implemented, C ABI version 1; standalone runner currently Windows only.

`auroraview-ffi` adapts the existing Rust client for C, C++ and Node.js. It does
not load Python. A standalone application ships its executable or Node addon
alongside `auroraview_ffi.dll` and its frontend assets. WebView2 Runtime remains
a platform prerequisite.

## Decision: one runtime and one frontend protocol

The C ABI is the shared binary boundary. C++ links it through the provided
header; the Node-API addon links the same library and marshals events onto the
Node thread. Both reuse Core's `Client`, `Surface`, asset confinement and
`window.auroraview` bridge. A second RPC protocol or embedded Python interpreter
would duplicate ownership, error handling and distribution work.

The DLL owns its standalone window thread. DCC integrations continue using
their host loop; they must not run this standalone loop inside Maya. Rust hosts
can attach `Host::build` to their own `Surface` and scheduler. Exporting a native
host-window attachment ABI is a separate extension to this contract.

## Ownership and failure

- ABI handles are checked integer tokens, never caller-dereferenced Rust
  pointers. Expired, consumed and wrong-kind handles return an error. Tokens
  are not recycled; the handle table is bounded at 4096 entries.
- Commands and events each have 256 slots. Full command admission reports
  `AV_BUSY`. Overflowing notification events produce an explicit overflow
  event. Calls that cannot be delivered to the host reject with `BUSY`.
- Submission returns an operation. Waiting consumes it, including on timeout;
  a timeout ends observation but does not cancel work. Cancel succeeds only
  before owner-side execution begins. Release detaches observation.
- Replies are single-use tokens. Navigation, deadlines and close invalidate
  them; stale replies cannot target a later document. RPC errors preserve their
  application code and message.
- `av_client_release` stops admission, wakes the owner and waits for native
  destruction. Node environment cleanup aborts callback delivery before joining
  its reader. No JavaScript executes on the renderer thread.
- Event strings are allocated by the DLL and released with `av_event_free`.
  Input strings remain caller-owned. Errors are thread-local and must be copied
  before another failed ABI call on that thread.

The initial release intentionally uses JSON payloads and one event consumer per
client. This keeps language adapters thin at the cost of serialization and an
extra owner queue. It does not promise a zero-copy data path or native runners
for Linux/macOS. Those platforms can exercise the renderer-free host contracts.

## Build and verify

```powershell
vx just test-client-bindings
vx just build-client-runtime
vx just test-client-cpp C:/path/to/auroraview/target/debug
vx just build-client-node C:/path/to/auroraview/target/debug
vx just test-client-node
```

The CMake.js build uses Node 22 and the npm bundled with that runtime. Runtime
loading uses Node-API 8. The addon and DLL must be distributed together; this
source package does not yet download prebuilt binaries or publish them to npm.

Tests cover ABI errors, cancellation, bounded admission, host-thread ownership,
stale replies and teardown. Windows C++ and Node tests load the same static HTML
fixture, resolve an API call, reject another, and exchange an event in both
directions. Node also tests worker termination with a live native client.

## Node.js

```javascript
import { createClient } from '@auroraview/node';

const client = await createClient({
  content: { kind: 'assets', value: 'C:/my-app/dist' },
  bindings: {
    'api.lookup': async ({ query }) => ({ query, source: 'node' }),
  },
});
await client.send('host.ready', { version: 1 });
// Later, during application shutdown:
await client.close();
```

The frontend calls `window.auroraview.call('api.lookup', { query: 'example' })`
after `window.auroraview.whenReady()`. `content.kind` also accepts `html` and
`url`. Use relative paths/hash routing for built static frontends.

## C++

Link the `auroraview_cpp` CMake target and include `auroraview.hpp`. `Client` and
`Operation` are move-only RAII types. Configure initial bindings before the
frontend loads, poll for `AV_CALL`, and resolve or reject its token:

```cpp
auto event = client.poll(100);
if (event && event->kind == AV_CALL) {
    client.resolve(event->id, event->json).wait();
}
```

Payloads remain JSON strings, so applications can choose their own JSON
library. See `bindings/cpp/tests/contract.cpp` for a complete executable using
static assets and no external C++ dependency.
