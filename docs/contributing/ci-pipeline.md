# CI Pipeline Architecture

This document describes the CI/CD pipeline architecture for AuroraView, optimized for package isolation and efficient builds.

## Overview

AuroraView uses a **package-isolated CI strategy** where each package (Rust crates, SDK, MCP, Gallery, Docs) has its own CI workflow. This approach:

- **Reduces CI time**: Only affected packages are built and tested
- **Improves feedback**: Faster feedback for focused changes
- **Respects dependencies**: Dependency chains trigger downstream tests automatically

## Package Structure

```
AuroraView
├── Rust Crates
│   ├── aurora-signals (standalone)
│   ├── aurora-protect (standalone)
│   ├── auroraview-plugin-core (standalone)
│   ├── auroraview-plugin-fs → plugin-core
│   ├── auroraview-extensions (standalone)
│   ├── auroraview-plugins → plugin-core, plugin-fs, extensions
│   ├── auroraview-core → signals, plugins
│   ├── auroraview-pack → protect (optional)
│   ├── auroraview-cli → core, pack
│   └── auroraview (root) → core, signals
├── Frontend Packages
│   ├── @auroraview/sdk (TypeScript)
│   └── auroraview-gallery → SDK
├── Python Packages
│   └── auroraview (Python bindings)
└── Documentation
    └── docs (VitePress)
```

## Workflow Files

| Workflow | Purpose | Trigger |
|----------|---------|---------|
| `pr-checks.yml` | PR validation | Pull requests |
| `rust-crates-ci.yml` | Rust crate testing | Crate changes |
| `python-ci.yml` | Python testing | Python changes |
| `sdk-ci.yml` | SDK build & test | SDK changes |
| `mcp-ci.yml` | MCP server CI | MCP changes |
| `docs.yml` | Documentation | Docs changes |
| `build-gallery.yml` | Gallery packaging | Release |

## Dependency Chain Detection

When a file changes, the CI automatically detects which packages need to be tested based on the dependency graph.

### Example: `aurora-signals` Change

```
aurora-signals changed
    └── triggers: auroraview-core (depends on signals)
        └── triggers: auroraview-cli (depends on core)
            └── triggers: auroraview (root, depends on core)
```

### Example: `auroraview-plugin-core` Change

```
auroraview-plugin-core changed
    ├── triggers: auroraview-plugin-fs (depends on plugin-core)
    └── triggers: auroraview-plugins (depends on plugin-core)
        └── triggers: auroraview-core (depends on plugins)
            └── triggers: auroraview-cli, auroraview (root)
```

## Local Development Commands

Use `just` commands for package-level testing:

```bash
# Test individual crates
just test-signals          # aurora-signals
just test-protect          # aurora-protect
just test-plugin-core      # auroraview-plugin-core
just test-plugin-fs        # auroraview-plugin-fs
just test-extensions       # auroraview-extensions
just test-plugins          # auroraview-plugins
just test-core             # auroraview-core
just test-pack             # auroraview-pack
just test-cli              # auroraview-cli

# Test groups
just test-standalone       # All standalone crates
just test-python           # Python tests only
just test-python-unit      # Python unit tests
just test-python-integration  # Python integration tests

# SDK and Gallery
just sdk-test              # SDK unit tests
just sdk-ci                # Full SDK CI
just gallery-test          # Gallery E2E tests

# MCP
just mcp-test              # MCP tests
just mcp-ci                # Full MCP CI
```

## Path Filters

The CI uses path filters to determine which workflows to run:

| Category | Paths | Triggers |
|----------|-------|----------|
| `rust` | `src/**`, `crates/**`, `Cargo.*` | Rust builds, wheel builds |
| `python` | `python/**`, `tests/python/**` | Python tests |
| `sdk` | `packages/auroraview-sdk/**` | SDK build |
| `gallery` | `gallery/**` | Gallery E2E |
| `docs` | `docs/**`, `*.md` | Docs build |
| `ci` | `.github/**`, `justfile` | All checks |

## Artifact Reuse

To avoid duplicate builds, artifacts are shared between jobs:

1. **SDK Assets**: Built once, used by wheel builds and Gallery
2. **Wheels**: Built once per platform, used by Python tests and Gallery pack
3. **CLI**: Built once per platform, used by Gallery pack

## Best Practices

### For Contributors

1. **Focus changes**: Keep PRs focused on specific packages
2. **Run local tests**: Use `just test-<package>` before pushing
3. **Check CI summary**: Review the "Detected Changes" summary in PR checks

### For Maintainers

1. **Monitor CI times**: Track build times per package
2. **Update dependencies**: Keep the dependency graph in sync with `Cargo.toml`
3. **Cache optimization**: Ensure cache keys are package-specific

## Release Workflow

The release process is handled by `.github/workflows/release.yml`, which manages:

1. **Version Management**: Uses `release-please` to automate version bumps and changelog generation
2. **Wheel Building**: Builds platform-specific wheels for all supported platforms
3. **Package Publishing**: Publishes Python wheels to PyPI and verifies the independent Web SDK release
4. **GitHub Releases**: Creates release assets including CLI binaries and Gallery executables

release-please updates workspace package versions in `Cargo.lock` together with
`Cargo.toml` and `pyproject.toml`. Independently versioned contract and workspace-hack
crates keep their own versions. Strict Cargo checks remain enabled for release PRs.

### Supported Platforms

| Platform | Architecture | Python Wheel | PyPI Upload | GitHub Release |
|----------|-------------|--------------|-------------|----------------|
| Windows | x64 (amd64) | ✅ Yes | ✅ Yes | ✅ Yes |
| macOS | universal2 (x64+ARM64) | ✅ Yes | ✅ Yes | ✅ Yes |
| Linux | x86_64 | ✅ Yes | ❌ No | ✅ Yes |
| Windows | ARM64 | ❌ No | ❌ No | CLI/Gallery only |
| Linux | ARM64 | ❌ No | ❌ No | CLI/Gallery only |

**Why no ARM64 Python wheels?**

- **Linux ARM64**: `wry` depends on `webkit2gtk` which requires native ARM64 system libraries (`libwebkit2gtk-4.1-dev`). Cross-compiling from x86_64 requires a complete ARM64 sysroot with these libraries, which is extremely complex and unreliable. `pkg-config` cannot resolve ARM64 library paths without a properly configured cross-compilation sysroot.
- **Windows ARM64**: `maturin` requires a Python interpreter matching the target architecture to determine correct wheel filenames and ABI tags. GitHub Actions runners only provide x86_64 Python interpreters.
- **Workaround**: ARM64 users can build from source (`pip install .` with Rust toolchain), or use the CLI/Gallery ARM64 binaries which are pure Rust builds without Python dependency.

Note: Linux x86_64 wheels are not uploaded to PyPI because they require system libraries (webkit2gtk) and use non-standard platform tags. Linux users should install from GitHub Releases or build from source.

### NPM Publishing

`@auroraview/sdk` is published by
[auroraview-web-sdk](https://github.com/try-auroraview/auroraview-web-sdk), as
specified in RFC 0020. Its npm trusted publisher belongs to that repository's
`release.yml` workflow and `npm` environment. SDK and Core versions are independent;
Core's release-please configuration does not update the SDK package version.

Core pins the SDK version in `.auroraview-sdk-version` and the independent commit,
npm SHA-512 and GitHub archive SHA-256 in `.auroraview-sdk-assets.json`. Update
both files together. Before uploading Core release assets, `verify-sdk-release.yml`
runs `vx just check-sdk-release`. It uses `gh` to download the injection archive,
compares all eight scripts with the Rust inputs, installs the public npm package
with lifecycle scripts disabled and verifies npm signatures and provenance.
The isolated Node consumer exercises ESM/CJS, signals and the browser bundle.
The check leaves the in-tree build and embedded scripts unchanged.

For an offline replay, cache the tools and download both archives into the same
directory. Substitute the pinned version for `VERSION` and an existing directory
for `DIR`. Run the first two commands while online.

```sh
vx gh release download sdk-vVERSION --repo try-auroraview/auroraview-web-sdk --pattern sdk-assets-vVERSION.tar.gz --dir DIR
vx npm@24.22.3 pack @auroraview/sdk@VERSION --ignore-scripts --registry=https://registry.npmjs.org/ --pack-destination DIR
vx --cache-mode offline just check-sdk-artifacts DIR
```

Offline mode checks the pinned digests and runs the same consumer without
rechecking npm signatures. After `vx just sdk-build-all`, append `--compare-dist`
to compare every local SDK output with the installed release byte for byte.
Node VM checks do not establish native CEF compatibility.

### macOS Intel Gallery

Gallery uses `macos-15-intel` for the x64 executable. Some Python dependencies,
including cryptography 49+, no longer publish Intel macOS wheels. The native
runner builds these extensions against architecture-checked OpenSSL static
libraries so the resulting bundle does not depend on the runner's Homebrew installation.

### PyPI Publishing

The Python package is published to PyPI as `auroraview`. Key considerations:

1. **File Size Limit**: PyPI has a 100MB limit per file. Source distributions (sdist) often exceed this due to bundled assets, so they are built separately for GitHub Releases only.
2. **Platform Tags**: Only Windows and macOS wheels are uploaded to PyPI. Linux wheels use non-standard tags and are excluded.
3. **ABI3 Support**: Python 3.8+ uses abi3 (stable ABI) for a single wheel per platform. Python 3.7 requires separate non-abi3 builds; CI publishes dedicated `cp37` wheels for Linux/Windows, while macOS 3.7 users should build from source.

### Independent package checks

[auroraview-mcp](https://github.com/try-auroraview/auroraview-mcp) owns Rust
adapter benchmarks and the Python tool contracts. Its offline schema suite
and Core integration suite run separately. Previous Core preview wheels remain
pinned in the [migration guide](../guide/dcc-mcp.md).
[Offscreen](https://github.com/try-auroraview/auroraview-offscreen) owns the
renderer transport and its portable bundle checks. Core builds the IPC benchmark.

## Troubleshooting

### CI runs all checks unexpectedly

- Check if `.github/**` or `justfile` was modified (triggers all checks)
- Verify path filters are correctly configured

### Dependency not detected

- Ensure the dependency is listed in the workflow's dependency chain computation
- Check `rust-crates-ci.yml` for the dependency graph logic

### Cache misses

- Cache keys are based on `Cargo.lock` hash
- Different packages may have different cache keys

### NPM publish fails with 404

Error: `404 Not Found - PUT https://registry.npmjs.org/@auroraview%2fsdk`

Publishing belongs to `try-auroraview/auroraview-web-sdk`, workflow `release.yml`,
environment `npm`. Check the package's trusted publisher in that repository.
Core must not add a second publisher or publish its legacy SDK copy. For a Core
verification failure, check the pinned `.auroraview-sdk-version`, public registry
availability, npm signatures, provenance, and package repository metadata.

### PyPI publish fails with "File too large"

Error: `400 File too large. Limit for project 'auroraview' is 100 MB`

**Solution**:
- This is expected for source distributions (sdist) containing Rust code and assets
- The CI workflow automatically excludes sdist from PyPI uploads
- sdist is built separately and uploaded to GitHub Releases only
- Users needing source can download from GitHub Releases

### ARM64 builds fail

ARM64 Python wheel builds have been removed from CI due to fundamental cross-compilation limitations:

- **Linux ARM64**: `wry`/`webkit2gtk` cannot be cross-compiled without a complete ARM64 sysroot. The `pkg-config` tool fails with "not been configured to support cross-compilation" because ARM64 development libraries are not available on x86_64 runners.
- **Windows ARM64**: `maturin` cannot find a matching Python interpreter. Error: "Need a Python interpreter to compile for Windows without PyO3's generate-import-lib feature". Even with `generate-import-lib`, maturin still needs an interpreter for wheel packaging metadata.

CLI and Gallery ARM64 binaries (pure Rust, no Python) are still built via cross-compilation and available in GitHub Releases.
