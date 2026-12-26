# Web SDK 0.5.17 consumer chain

Core consumes the independently published `try-auroraview/auroraview-web-sdk`
release. The pinned source commit is `87fb07969cc6d64784999fea14f524af1d58d1ff`
and the release tag is `sdk-v0.5.17`.

## Fixed inputs

- SDK asset archive SHA-256
  `85e679574feee68d53aa381fb24a1fe3f7c3e02cee527912ab81b7fc72d4676d`
- npm archive SHA-512
  `9fede82c5f34eff0e3af988cda3da743089030ca2c35d8d8d2cb57d80fa5ae0ba180d8b22188a2e39e62b0ba1db7049f91b89240a4d6f86821eb01a0e3a242b3`
- Browser bundle SHA-256
  `25cd7bbe69f85b7a7a7c24aa7e94af5a063508fbe0f4d56e33677e5166fc7fcd`

The eight embedded injection scripts are checked against the release archive.
The browser export and npm package are checked against their independent release
digests and package exports. The consumer VM exercises both the published event
bridge and the embedded Core bridge.

## Build boundary

Production build recipes use the fixed embedded scripts and run `ci-sdk-assets`
to verify the independent release. They no longer run the legacy in-tree SDK
asset generator. The explicit local SDK asset recipes have a version gate and
refuse to overwrite the fixed assets when the tree-local SDK source is older.

## Verification

Run these commands from the repository root.

```powershell
vx just test-sdk-release
vx just ci-sdk-assets
vx just check-sdk-artifacts <directory-with-pinned-release-archives>
vx cargo test -p auroraview-ue
```

The verified run passed 18 SDK release contract tests, the online consumer and
provenance checks, the offline digest check, 9 Unreal unit tests, and 27 Unreal
integration tests. No application, browser, DCC host, or Unreal editor is
required by these checks.
