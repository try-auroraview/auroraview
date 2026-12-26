# Host ownership and shared assistant context

Decision record, 2026-12-26. The Web SDK and runtime have separate versions.
The scope is a trusted local application with one selected host service.

## Decision

Keep three questions separate. The ecosystem catalog answers which integration
to choose. The Python registry answers which adapter can run in this interpreter.
A live DCC Buddy service supplies metadata for one selected session.

```text
Assistant or panel
    ├── Web SDK ── renderer owned by Qt, Blender, Unity, Unreal or a companion
    │      └── host.context ── selected local service ── published metadata
    └── explicitly registered tools ── host dispatcher ── scene or document
```

The catalog has no SDK imports, registry writes, subprocess discovery or
network access. Popularity is evaluated in a separate developer command.
Changing the star count cannot enable an action, remove an installed adapter
or retarget a service. A bridge for an editor with no Python runtime belongs
in that editor's package.

The companion accepts one running service chosen by the application. Its
frontend gets a no-argument read operation. It accepts only a numeric IPv4
loopback endpoint, bounds the HTTP read and projects known fields. No tool
list, filesystem access, service credentials or generic forwarding API are
part of this binding. The application decides whether a document name may be
shown. Reads from an external service belong outside the host UI thread.

Instance checks cannot make a read and a later write atomic. Keep the native
object ID, active document validation and Undo inside the host operation.
On disconnect, reject stale reads and require explicit rebinding. During
shutdown, a failed transport cleanup keeps the adapter reserved until a
successful stop. Recheck the Core 0.22 transport retry workaround when Core
offers a public recovery operation.

## Extraction order

| Priority | Owner and current overlap | Exit condition |
| --- | --- | --- |
| 1 | [Web SDK](https://github.com/try-auroraview/auroraview-web-sdk) owns npm and injection releases. Core still carries a build copy and Gallery still has an in-tree checkout. | Move build consumers to verified releases first. Keep npm provenance, byte checks for all eight Rust inputs, old CEF transforms and browser smoke tests. Retire local sources once release and packaging jobs no longer read them. [SDK cutover](https://github.com/try-auroraview/auroraview/pull/516), [Gallery cutover](https://github.com/try-auroraview/auroraview/pull/559). |
| 2 | [CLI](https://github.com/try-auroraview/auroraview-cli) owns packaging and desktop consumers. Browser, tray, extensions, storage and desktop feature wrappers remain in the Core workspace. | Compare minimal embedding and full desktop builds on each platform. Publish compatible libraries, preserve imports and verify installed Gallery and CLI before changing wheel defaults. [Desktop split](https://github.com/try-auroraview/auroraview/issues/577). |
| 3 | Host packages own concrete dispatch, Qt parenting, subscriptions, Unreal GameThread and Unity Editor lifetimes. Core retains older Python dispatchers, Blender hooks and the experimental UE crate. | Verify both import orders, timeout cancellation, paired registration, uninstall and reopen in each licensed host. Keep `max` and `3dsmax` equivalent. Retire a fallback only after an installed replacement passes. [Host migration](https://github.com/try-auroraview/auroraview/issues/519). |
| 4 | [AuroraView MCP](https://github.com/try-auroraview/auroraview-mcp) owns explicit shared tools. The wheel's optional `dcc_mcp` namespace retains panel inspection and borrowed context. | Keep current callers working. Reuse the same host service and tested tool contracts. Move any new scene commands, lifecycle code and vendor dependencies to the host package. |

## Where to invest next

The [coverage table](../dcc/ecosystem.md) identifies two distinct engineering
costs. MotionBuilder and Designer can reuse the Qt contract after checking
host-owned scheduling and widget lifetime. Photoshop needs a UXP-specific
message boundary. SpeedTree and ZBrush need licensed operation or tool
identity checks. Start these five with read-only companion integration
against the installed adapter. Do not ship a dummy dispatcher to increase
the count.

Godot now has an independent example using its official editor bridge. Keep
the scene projection in the example until a second consumer needs it.
Unity uses a Windows Editor panel. Unreal uses native CEF with explicit
engine builds. Sharing the client lets these integrations retain their own
input, shutdown and renderer policies.

## Checks

* `vx just audit-host-routes` performs the live comparison.
* `vx just test-host-routes` checks host, service and binding contracts.
* `vx just test-godot` exercises a disposable project in a real headless editor.
* `vx just check-sdk-release` verifies the two upstream release artifacts.
* Native build, service readback, real renderer input and close/reopen are
  separate acceptance results. Preserve exact component revisions and build
  receipts. For visible acceptance bind DCC-CUA to the exact window and
  record the whole action with StageCut.
