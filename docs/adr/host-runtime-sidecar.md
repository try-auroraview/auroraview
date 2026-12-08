# Host execution and supervised sidecars

Status: implemented source contract; real-host acceptance remains separate.

## Decision

Core owns `HostRuntime`, resource scopes, shared Qt bindings and the local RPC
contract. Host packages supply the existing dispatcher and SDK-specific
operations. A standalone `auroraview-runtime` Rust executable forwards requests
and uses sidecarkit for election, supervision and owner liveness.

The request path is:

    caller -> local sidecar -> host RPC -> HostRuntime -> host SDK

Network threads never call a host SDK. The host keeps its event loop, objects,
native parent handles and thread affinity. No renderer or adapter registry is
introduced by the runtime, and importing it starts no listener or process.

## Execution and ownership

- `HostRuntime.call()` runs inline on the owner and otherwise submits to the
  existing host scheduler. The queue is bounded and waiting has a deadline.
- Wire requests include an absolute deadline. Receivers convert the remaining budget to a monotonic deadline, and the owner checks expiry again before execution.
- A timeout cancels a queued operation before it can mutate host state. An
  already-running operation cannot safely be interrupted; the caller receives
  an indeterminate result and must inspect state before any deliberate retry.
- Closing a runtime rejects new calls and invalidates its pending operations.
  Opening a new RPC server creates a new session identity and token.
- `ResourceScope` releases owned resources once in reverse order. All cleanups
  are attempted even when one raises. GUI cleanup is scheduled on its owner.
- A borrowed widget is detached from an owned container before that container
  is destroyed. Native close and explicit close share the same panel session.
- Core RPC bindings use stable native routing stubs and removable Python
  callables. Unbinding checks callable identity so an older bridge cannot remove
  its replacement. Queued calls resolve the current binding at execution time.

## Sidecar contract

The optional binary depends on sidecarkit revision
`3cf82d5224e53e12a698ded548f10a0798a24a79`. It uses the Rust API; the host does
not require sidecarkit's Python binding. A paired sidecarkit change provides a
Python 3.7 stable-ABI wheel for applications needing its in-process control API. The workspace's shared ipckit dependency
is resolved to 0.1.14 to match sidecarkit.

There is one authenticated, loopback-only endpoint per host session. Requests
and results contain bounded JSON values, correlation IDs, a protocol version
and a session identity. Only an explicitly supplied mapping of named callables
is exposed; there is no remote eval or serialization of Qt/SDK objects.

The sidecar applies 256 KiB frame and 32-connection limits. Host admission has
its own 256-call limit. The local control-plane health route requires no host
tick. Health proves endpoint liveness, not scene readiness or successful SDK
execution. Invalid sessions, shutdown, deadline expiry and invalid results are
explicit failures. Neither transport layer retries a mutating request.

The sidecarkit guardian owns exponential backoff and the crash-loop circuit
breaker. Its clean exit, configuration error and eviction exit codes stop
supervision. The child watches both its bound host and supervisor, avoiding an
orphan if either exits. No second Python restart loop is introduced.

## Maya and Unreal

Maya uses `MayaDispatcherBackend` and `maya.utils` to execute accepted work.
The sidecar survives a transport crash independently of the native UI, while
native UI operations continue to obey Maya's thread rules.

Unreal requires a live GameThread pump. DCC-MCP already demonstrates two valid
providers: Python's Slate post-tick callback and its native Unreal plugin's
`FTSTicker` queue. An Unreal integration can implement this same runtime
execution contract over the existing `auroraview-ue` GameThread queue or a
native plugin. That queue still requires a real editor tick consumer; its
placeholder Slate handles are not native integration proof. The sidecar cannot replace that provider, make UObjects remotely
callable, or assume that a running Editor is currently ticking.

This change does not install or certify an Unreal plugin. That adapter needs
separate acceptance for editor shutdown, PIE transitions, modal dialogs, GC and
GameThread stalls. Such a provider belongs to the Unreal adapter, not Maya.

Reference implementations:

- [DCC-MCP HostExecutionBridge](https://github.com/dcc-mcp/dcc-mcp-core/blob/main/python/dcc_mcp_core/_server/inprocess_executor.py)
- [DCC-MCP Unreal dispatcher](https://github.com/dcc-mcp/dcc-mcp-unreal/blob/main/src/dcc_mcp_unreal/server.py)
- [sidecarkit](https://github.com/loonghao/sidecarkit/tree/3cf82d5224e53e12a698ded548f10a0798a24a79)
- [Unreal AsyncTask](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/Async/AsyncTask)

## Verification and rollout

Run `vx just test-host-runtime`, `vx just test-runtime-sidecar`, then
`vx just build-runtime-sidecar`. Run `vx just smoke-runtime-sidecar <executable>`
against that exact binary to exercise real loopback IPC, owner-thread dispatch,
late-call cancellation and guardian crash recovery without a GUI.

Merge and release Core's public Qt/runtime APIs before updating the adapter's
released GUI compatibility floor. Base host/dispatcher compatibility and the
historical migration provenance remain distinct from this new feature gate.
Keep sidecar startup explicit until native Maya and Unreal acceptance is complete.
