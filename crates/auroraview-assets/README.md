# auroraview-assets

Embedded frontend assets for [AuroraView](https://github.com/try-auroraview/auroraview).

## Overview

`auroraview-assets` embeds the static frontend pages used by AuroraView runtime views (loading, error, and optional desktop browser UI components) at compile time using `rust-embed`.

## Features

- `default = []`: excludes desktop browser UI pages so minimal embedded hosts stay lightweight.
- `browser-pages`: embeds and exposes desktop browser pages (`browser`, `browser-controller`). Re-exported by `auroraview-core` via the `browser-ui` feature.

## Links

- Repository: https://github.com/try-auroraview/auroraview
- Core boundaries: https://github.com/try-auroraview/auroraview/blob/main/docs/design/core-boundaries.md
- License: [MIT](LICENSE)
