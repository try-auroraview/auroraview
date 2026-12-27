# Core runtime boundaries

Core owns rendering, the frontend bridge, thread ownership and generic view
lifecycle. Desktop conveniences and DCC-specific scheduling remain optional
consumers of those contracts.

| Capability | Owner | Activation |
| --- | --- | --- |
| Native view, RPC and events | `auroraview-core` | Core API |
| Browser pages | `auroraview-assets` | `browser-pages`; Core re-exports `browser-ui` |
| System tray | Python/desktop runtime | `desktop-shell` |
| Telemetry and Sentry bindings | Python runtime | `telemetry-python`, `sentry-python` |
| Retained-view timers and exit hooks | Host adapter | `RetainedHost` provider |

The default Core dependency graph excludes browser pages, plugins and HTTP
discovery unless explicitly selected. The Python application crate selects the
browser, plugin and discovery capabilities it exposes. `python-bindings` does
not implicitly select telemetry, Sentry or a system tray. Requesting a tray from
a build without `desktop-shell` produces an explicit unsupported-feature error.

Core, assets and signals are excluded from workspace-wide feature unification.
They must not depend on `auroraview-workspace-hack`: that development helper
would otherwise enable unrelated HTTP/MCP stacks and all image codecs for a
minimal library consumer. Full application crates can still use the helper.

Python's package root keeps its existing `__all__`, `from` imports and submodule
attributes. Browser and feature implementations load on first access, so a
consumer that only uses a native view does not initialize those subsystems.

## Host lifecycle

`RetainedWindow(view, host=hooks)` accepts explicit host hooks. Without `host`,
Core resolves a registered provider and then compatibility providers. An
installed `auroraview-blender` provider owns Blender timers and exit handlers;
the bundled implementation remains a fallback for existing installations.
Importing the package does not probe a DCC SDK.

Multiple retained windows can share the same host object. Its exit hook stays
installed until the last such window is cleaned up. Windows belonging to
another host do not prevent cleanup of that object. Host APIs run on the host
thread; the Rust view owner continues to receive marshalled work.

## Validation

`vx just test-core-features` builds each feature combination separately to avoid
workspace feature unification hiding optional dependencies. It also checks both
asset configurations and the checked native-parent-handle boundary.
`vx just test-core-python-boundaries` exercises lazy imports and retained-host
ownership with a freshly built native Python extension.

## Packaging feature alignment (`extension-bundling`)

`crates/auroraview-pack/Cargo.toml` currently differs from the standalone
`try-auroraview/auroraview-cli` repository:

| Repository | `auroraview-extensions` dependency | `extension-bundling` feature |
| --- | --- | --- |
| `try-auroraview/auroraview` | unconditional path dep (`../auroraview-extensions`) | not defined (`default = []`) |
| `try-auroraview/auroraview-cli` | optional pinned git dep (`rev = "92d2be8d8943db5ddd0cd0e55fe398f86f21fd9f"`) | `default = ["extension-bundling"]`, `extension-bundling = ["dep:auroraview-extensions"]` |

Keep this difference explicit until the standalone CLI and packaging crates
share a published dependency baseline; do not assume `extension-bundling`
exists in the main repository's `auroraview-pack` manifest.
