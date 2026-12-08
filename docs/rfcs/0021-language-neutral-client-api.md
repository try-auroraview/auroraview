# RFC 0021: Language-neutral client API

- Status: Proposed; no new Node.js or C ABI is shipped by this change.
- Date: 2026-12-08
- Related: RFC 0001, RFC 0019, RFC 0020 and [packaging boundary](../design/packaging-boundary.md).

## Problem and current state

Applications need to render an existing frontend and bind their own business
logic, whether that logic lives in Python, Rust, Node.js or C++. A language
binding must not become another renderer, DCC adapter or packaging engine.

`auroraview-contract` already defines `SurfaceSpec`, `RenderSurface`,
`RenderBackend` and `HostAdapter`. `auroraview-core::backend` exposes Rust
backend APIs. These are useful foundations, but they are not a stable foreign
ABI or a complete language-neutral application facade. Some contract backends
only report capabilities and require an actual linked implementation to create
a surface. The browser TypeScript SDK communicates with a running WebView; it
does not give Node.js a native window or host event loop.

Python bindings exist. A native Node.js package, stable C ABI and C++ wrapper
remain to be implemented and validated. Packaging a JavaScript frontend alone
does not require Node.js or Python on the user's machine. Embedding a Node.js
business backend is a separate packaging/runtime feature, not implied here.

## Responsibility boundaries

| Layer | Responsibility | Excludes |
| --- | --- | --- |
| Contract | Capability, content, host and error values | Renderer and language runtimes |
| Core client facade | View lifecycle, RPC routing, event delivery, scheduling | DCC SDK calls and packaging |
| Rust API | Typed facade and owned/borrowed resources | Foreign memory ownership |
| C ABI | Versioned handles, byte buffers, callbacks and error codes | C++ STL types and Rust layout |
| C++ wrapper | RAII handles and typed conveniences over the C ABI | Independent renderer |
| Node.js binding | Node-API objects, promises and event-loop delivery | Python dependency |
| Host adapters | Parent surface and host-owned UI scheduling | Language-specific protocol forks |
| CLI/pack | Build assets and assemble an application/runtime | Embedded host event loop |

Keep bindings thin. All languages use the existing frontend call/event protocol
and the same Core routing; they do not expose arbitrary internal classes.

## Minimum facade

The first implementation should cover only these operations:

1. Create a client with a standalone or externally owned UI scheduler.
2. Create a view from one content source: asset root plus entry, URL, or inline HTML.
3. Bind/unbind a named asynchronous request handler with JSON parameters/results.
4. Emit/subscribe/unsubscribe named JSON events.
5. Navigate, resize, show/hide, query capabilities and close a view.
6. Cancel a request and shut down a client.

Use an explicit `ContentSource` enum instead of independently optional `url`
and `html` fields. Treat unsupported operations as structured errors. Avoid a
generic `execute(command, arbitrary_object)` public API: lifecycle operations
need explicit contracts even though business RPC payloads are JSON.

## UI ownership and worker threads

Creation, native view access and destruction run on the registered UI owner.
In Maya, Maya/Qt owns that loop; no binding starts or pumps a second event loop.
A standalone runner may own its loop explicitly. A sendable client handle
queues work; it does not make a native window safe to access from any thread.

Worker threads handle I/O and business computation. Operations targeting Maya
scene state must dispatch back through the Maya adapter. Node's event loop is
distinct from the native UI owner: a JS callback must be delivered through a
Node-API thread-safe callback mechanism, never called directly by a UI worker.
The UI owner must not synchronously wait for a promise whose completion needs
that same owner. Async completion is the common binding contract.

## Stable C boundary and resource lifetime

Use an opaque, generation-checked handle table for clients, views, subscriptions
and requests. Do not publish Rust pointers, trait objects, `String`, `Vec`,
exceptions or C++ standard library objects across the ABI. Expose a version
query, ABI-versioned entry points and size-tagged option structs so unknown
fields can be rejected or skipped consistently.

Input UTF-8 buffers use pointer plus length and are copied before a function
returns. Output buffers have a matching library-provided release operation.
Borrowed callback data remains valid only for the callback duration. A callback
registration owns its context until unsubscribe/shutdown acknowledges that no
more callbacks can start; define a context-release callback for that point.
Never invoke foreign callbacks while holding Core locks.

Requests use unique IDs, a deadline and exactly one terminal result: success,
structured failure, cancellation or closed. Reject admissions after closing;
discard late results. Closing a view cancels its outstanding requests and
subscriptions. Closing a client waits asynchronously for native destruction and
callback quiescence before releasing foreign contexts. Repeated close/release
must be safe, and stale handles must return `invalid_handle`.

Return numeric status plus structured error data (`code`, `operation`,
`message`, optional capability/remediation). Contain Rust panics at every FFI
entry and prohibit foreign exceptions from crossing callbacks. Provide header
examples specifying calling convention, nullability and ownership for every
argument. Avoid thread-local last-error state for asynchronous operations.

## Delivery order and acceptance

| Increment | Deliverable | Required evidence |
| --- | --- | --- |
| 1 | Rust client facade over a linked backend and host scheduler | Standalone and fake-host contract tests; real native create/call/event/close smoke |
| 2 | Versioned C ABI and generated C header | A C consumer and C++ RAII sample; stale handles, cancellation, callback teardown and allocator tests |
| 3 | Node-API package with TypeScript definitions | Built-frontend example; worker-to-JS handoff; repeated close, pending promises and process-exit tests |
| 4 | Additional languages over the C ABI or generated bindings | The same capability/RPC/lifecycle conformance suite per binding |

Start with Windows/WebView2. Claim other platforms only after their native host
and packaging gates pass. Keep ABI compatibility checks separate from Rust
source compatibility. Ship the header and binding binaries from the same
versioned Core baseline; release the packager independently.

The current implementation increment is packaging separation and the Python
Maya frontend helper. It deliberately does not add speculative ABI symbols or
empty language packages. The next reviewable implementation is increment 1.

## References

- [Node-API ABI stability and lifecycle](https://nodejs.org/api/n-api.html)
- [Node-API thread-safe functions](https://nodejs.org/api/n-api.html#asynchronous-thread-safe-function-calls)
- [Rust foreign calling conventions](https://doc.rust-lang.org/reference/items/external-blocks.html#abi)
