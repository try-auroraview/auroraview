# Packaging boundary

Status: implemented build/runtime boundary; repository cutover follows RFC 0020.

The client runtime, packaging engine and host adapters have separate responsibilities.
`auroraview-cli` owns client startup and its window/event loop. `auroraview-pack`
owns manifest resolution, dependency collection, platform resources and overlays.
DCC packages own their SDK calls and register with Core's generic registries.

## Build and runtime executables

`auroraview-pack` has an optional `cli` feature and a standalone console binary.
It consumes the client runtime explicitly:

```powershell
vx just pack-tool --runtime path/to/auroraview-cli.exe --config auroraview.pack.toml
```

`PackManager::with_runtime(path)` provides the same boundary to library users.
The runtime path is a build input, never an overlay field. The original
`auroraview-cli pack` API delegates to this command and retains its default of
using the current executable. An already-packed executable cannot be used as a
new runtime, and output cannot overwrite its input runtime.

The packaging frontend depends on no WebView, Qt, PyO3 or DCC SDK. The CLI parser
and its regression tests live with the packer. RFC 0020's repository owner is
`auroraview-cli`, containing the CLI, pack and protect crates; native Core and
desktop libraries are consumed through pinned dependencies during extraction.

## Complete applications and failed builds

Standalone Python packages are resolved against the embedded interpreter,
including its Python version and native wheel ABI. Each collection uses its own
temporary directory. Missing dependencies fail the build. The final executable
is replaced only after asset collection, resource updates and overlay writing
all succeed; failed builds leave the previous client intact.

Extension collection and Python package collection are separate builder modules.
The native executable builder coordinates them and does not own their details.

The runnable example is `examples/standalone_client`. Validate it after packing:

```powershell
vx just verify-standalone-client target/standalone-client/auroraview-client.exe
```

This copies only the executable to an empty working directory, removes external
Python environment variables and Python from PATH, and invokes the packaged
backend. GUI use requires the platform WebView runtime (WebView2 on Windows).

## DCC registration

`register_dispatcher_backend(..., name="Maya")` installs lazy builtins and replaces
that named slot without probing availability or importing a host SDK. Repeated
registration is idempotent, invalidates the selected backend cache, and preserves
other hosts. External adapters no longer need an eager discovery call before
registration. This is the same name-based replacement contract as HostRegistry.

Checks: `vx just pack-tool-test`, `vx just pack-tool-lint`, and
`vx just test-host-registration`.
