# auroraview-core

Core runtime utilities, assets, and contracts for [AuroraView](https://github.com/try-auroraview/auroraview).

## Overview

`auroraview-core` provides shared protocol handling, asset embedding, signal primitives, service discovery, window utilities, and the re-exported host-adapter / render-backend contracts (`auroraview_core::contract`).

## Features

- `default = []`: excludes optional browser pages, plugins, HTTP discovery, and renderer builders so minimal embedded hosts only pay for what they enable.
- `wry-builder`: enables wry-based builder extensions.
- `webview2-runtime`: enables native Windows WebView2 runtime checks independently of the Wry renderer.
- `client-example`: enables `wry-builder` and `tao` for the standalone client example.
- `plugins`: re-exports the native plugin system as `auroraview_core::plugins`.
- `browser-ui`: enables desktop browser UI pages (`auroraview-assets/browser-pages`).
- `http-discovery`: enables the HTTP discovery endpoint (`service_discovery::HttpDiscovery`).

## Links

- Repository: https://github.com/try-auroraview/auroraview
- Core boundaries: https://github.com/try-auroraview/auroraview/blob/main/docs/design/core-boundaries.md
- Adapter contract: https://github.com/try-auroraview/auroraview/blob/main/docs/design/adapter-contract.md
- License: [MIT](LICENSE)
