# CI Pipeline Architecture

## Selecting checks

`pr-checks.yml` plans each PR and main push once. Run `vx just ci-route` to preview
the jobs for local changes against `origin/main`. Run `vx just test-ci-routing`
to exercise the planner and the PR gate without building native code.

The planner in `scripts/ci/route_changes.py` uses the PR merge base or the full
before-to-after range of a push. It treats a rename as a deletion and an addition.
It combines the checks for all paths and selects the full event plan for shared
CI inputs, workspace locks, unknown inputs, or an unavailable or empty diff.

| Change | PR checks |
| --- | --- |
| README, translations outside the site, images under `assets/images/` | Repository links and package identities |
| VitePress pages, configuration, site assets, generated example sources | One site build with example generation |
| Rust package | Cargo manifest consumers, including optional and platform dependencies. Test-only edits stay with the owning package. |
| Python package | Python and wheel checks, including compatibility and relevant host tests |
| Web SDK | Verify the released client, native scripts and browser bundle |

Every PR runs **Commit Lint** and **PR Ready**. PR Ready checks the plan against
the actual job results and rejects unexpected skips, failures and cancellations.
Targeted host and ABI workflows also guard their own inputs. Main pushes share
the planner for Pages, Rust crate checks and DCC tests. Manual CI and release
builds keep their own matrices.

## Artifact reuse

PRs restore Cargo downloads from main. Build directories and virtual environments
stay on the runner. DCC tests reuse the Linux wheel from the same PR run.
Only the main Pages deployment needs a site artifact. Release reuses wheels only for an identical Git tree with a complete set of artifacts. It checks the Web SDK independently.

## Release Workflow

The release process is handled by `.github/workflows/release.yml`, which manages:

1. **Version Management**: Uses `release-please` to automate version bumps and changelog generation
2. **Wheel Building**: Builds platform-specific wheels for all supported platforms
3. **Package Publishing**: Publishes Python wheels to PyPI and verifies the independent Web SDK release
4. **GitHub Releases**: Uploads CLI binaries, wheels, source and the WebView2 runtime

release-please updates workspace package versions in `Cargo.lock` together with
`Cargo.toml` and `pyproject.toml`. Independently versioned contract and workspace-hack
crates keep their own versions. Strict Cargo checks remain enabled for release PRs.

### Supported Platforms

| Platform | Architecture | Python Wheel | PyPI Upload | GitHub Release |
|----------|-------------|--------------|-------------|----------------|
| Windows | x64 (amd64) | ✅ Yes | ✅ Yes | ✅ Yes |
| macOS | universal2 (x64+ARM64) | ✅ Yes | ✅ Yes | ✅ Yes |
| Linux | x86_64 | ✅ Yes | ❌ No | ✅ Yes |
| Windows | ARM64 | ❌ No | ❌ No | Build from source |
| Linux | ARM64 | ❌ No | ❌ No | Build from source |

**Why no ARM64 Python wheels?**

- **Linux ARM64**: `wry` depends on `webkit2gtk` which requires native ARM64 system libraries (`libwebkit2gtk-4.1-dev`). Cross-compiling from x86_64 requires a complete ARM64 sysroot with these libraries, which is extremely complex and unreliable. `pkg-config` cannot resolve ARM64 library paths without a properly configured cross-compilation sysroot.
- **Windows ARM64**: `maturin` requires a Python interpreter matching the target architecture to determine correct wheel filenames and ABI tags. GitHub Actions runners only provide x86_64 Python interpreters.
- **Workaround**: ARM64 users can build from source (`pip install .` with Rust toolchain).

Note: Linux x86_64 wheels are not uploaded to PyPI because they require system libraries (webkit2gtk) and use non-standard platform tags. Linux users should install from GitHub Releases or build from source.

### NPM Publishing

`@auroraview/sdk` is published by
[auroraview-web-sdk](https://github.com/try-auroraview/auroraview-web-sdk), as
specified in RFC 0020. Its npm trusted publisher belongs to that repository's
`release.yml` workflow and `npm` environment. SDK and Core versions are independent;
Core's release-please configuration does not update the SDK package version.

Core records the version in `.auroraview-sdk-version`. The companion
`.auroraview-sdk-assets.json` holds the publisher commit, npm SHA-512,
injection archive SHA-256 and browser SHA-256. Update both files and all
eight checked-in Rust inputs together. Normal Core builds use those scripts directly.
PR and release workflows run `vx just check-sdk-release` before accepting a pin.
The check downloads the injection archive with `gh`, compares every script,
disables npm install scripts and checks signatures and build provenance.
It exercises the installed ESM, CommonJS and browser clients with both the npm
and Rust event bridges, then stages `target/web-sdk/auroraview.js` for
offline clients such as the Godot companion.

For an offline replay, cache the tools and download both archives into the same
directory. Substitute the pinned version for `VERSION` and an existing directory
for `DIR`. Run the first two commands while online.

```sh
vx gh release download sdk-vVERSION --repo try-auroraview/auroraview-web-sdk --pattern sdk-assets-vVERSION.tar.gz --dir DIR
vx npm@24.22.3 pack @auroraview/sdk@VERSION --ignore-scripts --registry=https://registry.npmjs.org/ --pack-destination DIR
vx --cache-mode offline just check-sdk-artifacts DIR
```

Offline mode checks the pinned digests and runs the same consumer without
rechecking npm signatures. Append `--compare-dist PATH_TO_SDK_DIST` to compare
an independent Web SDK build with every installed dist file. A Node VM check
does not establish native CEF rendering support.

### Gallery

[Gallery](https://github.com/try-auroraview/auroraview-gallery) owns the demo,
AI panel, service tests and standalone packages. It pins the npm dependency
and integrity in its own lockfile. Test both repositories against the same release
when updating the Web SDK.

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

### Check selection

Compare `vx just ci-route` with Detect Changes. Check the workspace manifests
for missing dependency edges and run the routing tests after changing a rule.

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

The ARM64 CLI targets Apple Silicon. Check the assets attached to the selected release.
