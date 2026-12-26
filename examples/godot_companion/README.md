# Godot companion

Run `vx just test-godot` from the AuroraView root with Godot 4 on PATH.
This creates a temporary project and checks the editor's real scene tree.
The official DCC Buddy plugin is installed into that project alone. A separate
process serves the local metadata. Closing the inspector ends the test.

For the optional native or Python window, follow the
[local build instructions](../../docs/dcc/ecosystem.md#godot). Use the exact
[Artwork revision](https://github.com/dcc-mcp/artwork/tree/29a830a3b32e3745afbcadd706adbb9e85d6ba18)
and run `vx just check-sdk-release` to stage the verified browser export.
For offline builds, use `vx just check-sdk-artifacts <archive-directory>` with
both release archives. The asset checks in `panel.py` keep the brand
mark, shared theme tokens, Godot profile and SDK browser script together.
No artwork or fonts are redistributed by this example.

The Godot-specific reader projects at most 200 nodes in scene order and
discards native paths and scripts. A changed scene or service invalidates
the result. Applications can use the same `Companion` metadata reader with
another service. Implement scene operations with that service's typed API.
