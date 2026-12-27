# auroraview-contract

Host-adapter and render-backend contracts for [AuroraView](https://github.com/try-auroraview/auroraview).

## Overview

`auroraview-contract` is the zero-dependency leaf crate of the AuroraView dependency graph. Both `auroraview-core` and external host adapter crates depend on it so the dependency direction stays `core <- adapter` by construction.

It defines:

- **Host adapter contract**: `HostAdapter`, `HostRegistry`, `HostInfo`, `UiFramework`, `ThreadModel`, and `EmbedMode`.
- **Render backend contract**: `RenderBackend`, `RenderSurface`, `SurfaceSpec`, `BackendRegistry`, `BackendFamily`, `Features`, and `CapabilitySupport`.

## Versioning

This crate is versioned independently (`1.x`) from the rest of the AuroraView workspace. `1.0` releases are additive-only to prevent duplicate `dyn HostAdapter` or `dyn RenderBackend` trait copies across host repositories.

Consumers that already depend on `auroraview-core` should import the re-exported path `auroraview_core::contract` instead of depending on `auroraview-contract` directly.

## Links

- Repository: https://github.com/try-auroraview/auroraview
- Design document: https://github.com/try-auroraview/auroraview/blob/main/docs/design/adapter-contract.md
- License: [MIT](LICENSE)
