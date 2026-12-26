# DCC Buddy and AuroraView

An assistant can reuse the Web SDK across editors. The host owns its scene,
renderer and thread. A separate AuroraView can read metadata from a running
DCC Buddy service even when an editor provides no embedded Python or Qt.

## Pick a route

From an environment with this AuroraView build installed, run

```sh
vx python -m auroraview hosts --ecosystem --host unity
vx python -m auroraview hosts --ecosystem
vx python -m auroraview hosts --host maya --probe
```

The first two commands only read integration metadata. The third checks the
current Python process. A catalog entry grants no permission to call tools.
Only an explicit, live service can provide context. Rendering and input need
their own checks on each host version.

| Host | AuroraView route | What still needs a live host |
| --- | --- | --- |
| [Maya](https://github.com/try-auroraview/auroraview-maya), [Houdini](https://github.com/try-auroraview/auroraview-houdini), [3ds Max](https://github.com/try-auroraview/auroraview-3dsmax), [Nuke](https://github.com/try-auroraview/auroraview-nuke) | Host packages handle Qt dispatch and parent lifetime | Check the actual Qt binding, dock, keyboard focus, unload and reopen. |
| [Blender](https://github.com/try-auroraview/auroraview-blender) | Host timers, floating view or optional process-isolated rendering | Check input and cancellation with the installed add-on. |
| [Unity](https://github.com/try-auroraview/auroraview-unity) | Windows x64 Editor, WebView2 and C# | Verify the matching native DLL, assembly reload, selection, Undo and docking. No Player support is implied. |
| [Unreal](https://github.com/try-auroraview/auroraview-unreal) | Native WebBrowser/CEF and GameThread. Editor and Runtime have separate modules. | Build per engine. Check legacy CEF, PIE, GC, teardown and packaged Game separately. |
| [Godot](https://github.com/dcc-mcp/dcc-mcp-godot) | Companion window and authenticated editor bridge | The sample reads a live scene. Native docking is open work. |
| MotionBuilder, Substance 3D Designer | Companion first. Qt embedding is a candidate. | Verify the vendor Qt build, callback removal, undo boundary and parent destruction. |
| Photoshop, ZBrush, SpeedTree | Companion first. Keep the UXP, scripting and Modeler CLI boundaries. | Verify the active document, active tool or licensed operation in each adapter. |

### Windows validation scope

The 2026-12-26 check covered Maya 2022, 2025 and 2026 standalone signals,
Blender 5.2.3 background events, 3ds Max 2024 batch registration and
MotionBuilder 2022 and 2024 synchronous imports. MotionBuilder 2024 also
exercised owner-thread dispatch and service identity with adapter 0.5.1.
Unity 2022.3.62f3c1 loaded both packages and exercised read-only commands.
The Godot 4.7.2 editor supplied six nodes to a separate Rust window.
Unreal Editor and Game plugin builds covered 4.18, 4.26, 5.5, 5.7, 5.8 and
5.9. The 5.9 Development and Shipping runs used NullRHI.

Batch and build checks leave visible interaction open. Houdini, SpeedTree,
Photoshop, ZBrush and Designer were checked through package installation
and entry-point loading only.

## Read one service

The application passes a running local Core service to the trusted Python side.
Use a separate view process so the editor's owner thread never waits for HTTP.
Only the application's own trusted frontend should receive document names.

```python
from auroraview.dcc_mcp import Companion

context = Companion(server, "godot")
with context.bind(view):
    view.show()  # Standalone blocking view. Keep the scope open until close.
```

```javascript
import { createAuroraView } from '@auroraview/sdk'

const client = await createAuroraView().whenReady({ timeoutMs: 5000 })
const metadata = await client.call('host.context', {})
```

The binding reads only the service's published `/v1/context` fields. Its
instance and numeric loopback endpoint are checked before and after each
request. A service restart requires a new binding. The snapshot can lag the
active document. Read the scene through an explicit typed adapter operation
and verify its target before a write. [Shared tools](../guide/dcc-mcp) explains
how an application exposes that operation to both an assistant and a panel.

For an editor in another process, pass a trusted callback that returns fresh
local `dccmcp --gateway local --output json list` data and select the complete
instance ID. [The runnable example](https://github.com/try-auroraview/auroraview/blob/main/examples/dcc_buddy_context.py)
prints a summary without project paths.

```python
reader = Companion.from_registry(inventory, "3dsmax", instance_id)
legacy = Companion.from_registry(inventory, "3dsmax", instance_id, registry_only=True)
```

The first reader rejects HTTP errors. Choose the second explicitly for an
adapter with no context endpoint. Its result includes `metadata_source=registry`,
which describes a registration and may lag scene changes. A missing or duplicate
ID, a different process or an unavailable service invalidates the read.

## Share one SDK between a panel and the assistant

The [Web SDK](https://github.com/try-auroraview/auroraview-web-sdk) publishes the npm client and native injection scripts.
The [Gallery](https://github.com/try-auroraview/auroraview-gallery) sample browser and AI panel
both obtain the client from `@auroraview/sdk/react`. Other frontends can import
`createAuroraView` from `@auroraview/sdk`. Pin the same release in each application's lockfile.

Offline Unity, Unreal and Godot clients can bundle the public `@auroraview/sdk/browser` export.
In Core, `vx just check-sdk-release` stages a verified copy at `target/web-sdk/auroraview.js`.
It exposes `AuroraViewSDK.createAuroraView()`. The injected bridge connects the host.
The browser client handles calls, subscriptions and cancellation. Wait for readiness,
call only the methods bound by the host and dispose subscriptions on close.

The [DCC Buddy host](https://github.com/dcc-mcp/dcc-assistant-host) checks document and
instance identity before connecting the assistant through a scoped client.
Keep scene permissions, main-thread dispatch and window ownership in the host.
Keep general command execution, session credentials and service ports out of the page.

## Godot

Install Godot 4 on PATH or pass its executable to `vx just test-godot`.
The test creates a temporary project, loads the official editor plugin and
checks six nodes in order, including hierarchy depth. It closes only its own
editor and service and checks that stale reads fail. The default test has no
window. Run the optional inspector with a matching wheel and the
[Artwork checkout](https://github.com/dcc-mcp/artwork/tree/29a830a3b32e3745afbcadd706adbb9e85d6ba18).

```sh
vx just test-godot
vx just check-sdk-release
vx just build-wheel
vx just godot-panel PATH_TO_WHEEL PATH_TO_ARTWORK
```

To run the same panel in the native Rust client, build the example and give
the launcher its executable path. Replace `godot` with the editor executable
if it is not on PATH.

```sh
vx just build-companion
vx just godot-panel PATH_TO_WHEEL PATH_TO_ARTWORK godot --native-client PATH_TO_CLIENT
vx just test-companion
```

The default Cargo output is `target/release/examples/client` (`.exe` on
Windows). A custom target directory or target triple changes that path. The
client owns its WebView and uses child-process pipes. It accepts two named
reads with no parameters. A blocked host read cannot stall the window thread.
Invalid IDs and oversized frames end the conversation.

The sample uses a local SDK browser bundle, scoped `host.context` and
`scene.tree` calls and the Godot host colors. It does not install anything
in an existing user's project. The headless bridge test covers neither an
embedded editor panel nor rendering in a running game.

## Update the coverage

`vx just audit-host-routes` uses local GitHub CLI access to compare public,
active [catalog](https://github.com/dcc-mcp/dcc-mcp-core/blob/main/dcc-mcp-catalog.yml)
adapters with **more than five stars**, plus Unity, Godot and Unreal at any
star count. Core, plugin collections and skills such as mGear do not count as
additional hosts. The command reports missing routes without registering
plugins or changing runtime behavior. Nuke remains available independently.
Run `vx just test-host-routes` for offline contracts after caching dependencies.

Add `--published` to compare PyPI requirements with the Core version in
`uv.lock`. This is a dependency check. As of 2026-12-26, the published
[Houdini 0.45.0](https://pypi.org/project/dcc-mcp-houdini/0.45.0/) and
[Unreal 0.3.19](https://pypi.org/project/dcc-mcp-unreal/0.3.19/) require Core
below 0.21. Keep them on a separate 0.20.x environment. The other ten target
packages accept 0.22.7. Do not infer a host's installed version from its
repository or from the static catalog.
