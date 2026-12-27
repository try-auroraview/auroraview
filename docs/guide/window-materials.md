# Standalone windows

Local applications can use AuroraView's glass title bar, native move and resize gestures, and a material loading screen. The operating system keeps its caption during startup until the document has mounted visible controls. Native control requests go through the Web SDK's existing command channel. The launcher routes them to its window owner.

| Context | Window owner |
| --- | --- |
| Standalone local HTML with automatic frame policy | AuroraView supplies the glass toolbar and sends gestures to the native event loop |
| Web URL, transparent tool, embedded view or host-owned DCC panel | Existing platform or host policy |
| Python `frame=True` | System title bar |
| Python `frame=False` or packed `frameless=true` | Application controls its own frame |
| `AURORAVIEW_WINDOW_FRAME=native` | Use the system frame for automatically managed windows |

A document can retain native decorations with `<meta name="auroraview-window" content="native">`.
Position fixed navigation below `var(--av-titlebar-height, 0px)`. The title bar is outside the application root and owns only its own controls. Configure a custom title through the host instead of replacing text in the shadow tree.

The glass effect blurs in-app content where supported. It does not sample other windows or require a translucent operating-system surface. High contrast, reduced transparency and reduced motion settings use simpler presentation. Check keyboard focus and resize edges on each target platform.

## Design inputs

The source is [DCC Buddy Studio 0.2.0-rc.1](https://github.com/dcc-mcp/artwork/tree/29a830a3b32e3745afbcadd706adbb9e85d6ba18).
Use the following SHA-256 digests to verify the inputs when updating these materials.

| Input | SHA-256 |
| --- | --- |
| `studio/system.json` | `61b17ee077983f508677704f4c7c2b9d21bb7b165eb5ef31b9f7512eafbc52d6` |
| `studio/ui/tokens.css` | `e7608365c29d3410247bbb59c4cf671ce18bda3542c6b9a8ecee434884bc0649` |
| `studio/ui/hosts/profiles.json` | `81d6c9b9827cd7f1555f905634cba81936ce7d347f32ccc5e488b86bfea2584a` |
| `studio/brand/README.md` | `8a04db19a3d92adbe4cfe5d6483110d2ba9fab3a2e081490bf52005d25ca5081` |

The accent and foreground colors come from Studio. The application retains
its own AuroraView mark. Translucent navigation and solid reading surfaces follow
[Apple's material guidance](https://developer.apple.com/design/human-interface-guidelines/materials).
Interactive controls stay outside drag regions following the
[Windows title bar guidance](https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/title-bar).
