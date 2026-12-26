<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/brand/auroraview-logo-horizontal-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/brand/auroraview-logo-horizontal-light.svg">
    <img src="./assets/brand/auroraview-logo-horizontal-light.svg" alt="AuroraView — Rust-Powered WebView for Python &amp; DCC" width="460">
  </picture>
</p>

<p align="center">
  <strong>A lightweight, Rust-powered WebView framework for Python desktop applications and DCC software.</strong><br>
  Build modern web UIs with React, Vue, or TypeScript for standalone apps and Maya, Houdini, 3ds Max, Blender, Nuke, Unreal Engine, and more.
</p>

<p align="center">
  <a href="./README_zh.md">中文文档</a> •
  <a href="https://try-auroraview.github.io/">Website</a> •
  <a href="https://try-auroraview.github.io/auroraview/">Documentation</a> •
  <a href="https://try-auroraview.github.io/ecosystem/">Host Matrix</a> •
  <a href="https://try-auroraview.github.io/llms.txt">llms.txt</a> •
  <a href="./examples/">Examples</a> •
  <a href="./assets/brand/BRAND.md">Brand Assets</a>
</p>

<p align="center">
  <a href="https://pypi.org/project/auroraview/"><img src="https://img.shields.io/pypi/v/auroraview.svg" alt="PyPI Version"></a>
  <a href="https://pypi.org/project/auroraview/"><img src="https://img.shields.io/pypi/pyversions/auroraview.svg" alt="Python Versions"></a>
  <a href="https://www.rust-lang.org/"><img src="https://img.shields.io/badge/Rust-1.95+-orange.svg" alt="Rust 1.95+"></a>
  <a href="https://github.com/try-auroraview/auroraview/actions/workflows/ci.yml"><img src="https://github.com/try-auroraview/auroraview/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://pepy.tech/project/auroraview"><img src="https://static.pepy.tech/badge/auroraview" alt="Downloads"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="./CODE_OF_CONDUCT.md">Code of Conduct</a> •
  <a href="./SECURITY.md">Security Policy</a> •
  <a href="https://github.com/try-auroraview/auroraview/issues">Issue Tracker</a> •
  <a href="https://github.com/try-auroraview/auroraview/releases">Releases</a>
</p>

> **Development Status**: AuroraView is under active development. APIs may evolve before `v1.0.0`. Windows (WebView2) is the primary production-tested target; macOS (WKWebView) and Linux (WebKitGTK) support is available with ongoing testing.

---

## Quick Try

Try AuroraView instantly without installation using [`uvx`](https://docs.astral.sh/uv/):

```bash
uvx auroraview --url https://example.com
```

---

## Overview

AuroraView delivers a modern web-based UI layer for both **standalone Python desktop applications** and **professional DCC tools** (Maya, 3ds Max, Houdini, Blender, Nuke, Photoshop, Unreal Engine). Built with Rust (`wry` / `tao` / `webview2-com`) and PyO3 (`abi3` wheels), it ships as a single native extension with zero third-party Python dependencies.

### Key Highlights

- **Lightweight**: ~5 MB wheel vs ~120 MB for Electron, using the OS native WebView engine
- **Zero Python Dependencies**: Ships as a single PyO3 `abi3` extension supporting Python 3.7–3.13
- **Desktop & DCC Ready**: First-class standalone desktop apps (`run_desktop`), Qt widget embedding (`QtWebView`), and HWND integration (`AuroraView`)
- **Modern Web Stack**: Use React, Vue, Svelte, Tailwind, or vanilla HTML/CSS/JS with a TypeScript SDK (`@auroraview/sdk`)
- **Bidirectional IPC**: High-performance Python ↔ JavaScript RPC (`auroraview.api.*` / `auroraview.call`), push events, shared state, and streaming channels
- **MCP and AI** Share explicitly registered host tools through the independent [MCP adapter](https://github.com/try-auroraview/auroraview-mcp).
- **Standalone Packaging**: Bundle frontend + Python backend into a single offline executable via `auroraview-cli pack`

See the **[DCC Integration Guide](./docs/dcc/index.md)** and **[Getting Started Guide](./docs/guide/getting-started.md)** for full walkthroughs.

For DCC Buddy, compare [host coverage and engine integration paths](./docs/dcc/ecosystem.md)
or run `vx python -m auroraview hosts --ecosystem` in an installed environment.
The catalog includes Unity, Godot and Unreal separately from in-process Python probes.

---

## Architecture

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/brand/auroraview-architecture-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/brand/auroraview-architecture-light.svg">
    <img src="./assets/images/architecture.png" alt="AuroraView Architecture — Desktop, DCC Hosts, Python Layer, Rust Core, System Native WebView, and Frontend UI" width="100%">
  </picture>
</p>

### Technical Stack

- **Core Stack**: Rust 1.95+, PyO3 (abi3), `wry` 0.54, `tao` 0.34, `windows-rs` / `webview2-com`

Rust 1.95 is the minimum toolchain for this workspace. Its locked `dcc-mcp-protocols` 0.15 dependency participates in workspace checks, tests, and benchmarks. The minimum-version CI check uses Rust 1.95 and the committed dependency lock. Strict Clippy uses 1.98 because `async-trait` 0.1.89 triggers a macro-generated `double_must_use` diagnostic on Clippy 1.99; this toolchain exception does not change the minimum build version.
- **Web Engines**: Windows (`WebView2`), macOS (`WKWebView`), Linux (`WebKitGTK`)
- **Packaging**: `maturin` wheels — `cp38-abi3` per platform for Python 3.8–3.13, plus dedicated `cp37` wheels on Windows/Linux
- **Event Loop**: Qt hosts own the event loop (Rust marshals UI work to the UI thread via task queues); standalone desktop apps run a managed native event loop
- **IPC Bridge**: Unified `window.auroraview` bridge — `auroraview.api.*` / `auroraview.call()` for RPC, `auroraview.send_event()` / `webview.emit()` for events, and `window.auroraview.trigger()` for Rust-to-JS event dispatch
- **Custom Protocols**: Sandboxed `auroraview://` (`asset_root`) and custom DCC protocols (e.g. `maya://`, `fbx://`) without CORS restrictions
- **Embedding**: Native `QtWebView` (`QWidget` / `QDockWidget`), direct HWND/parent embedding (`owner` / `child` modes), and automatic parent lifecycle cleanup
- **Performance Targets**: <150 ms first paint (local HTML), <50 MB baseline RSS

---

## Features

### Core & IPC
- **Native WebView Engine**: System WebView2 / WKWebView / WebKitGTK for minimal footprint
- **Bidirectional IPC**: Async/await RPC (`auroraview.api.*`, `auroraview.call`), push events (`emit` / `on`), shared state, and streaming channels
- **Custom Protocol Handler**: Load local and DCC-project assets via `auroraview://` or custom schemes
- **Event System**: Node.js-style EventEmitter (`on`, `once`, `off`, `emit`) with cancellable events and debounce/throttle utilities
- **Multi-Window Support**: `WindowManager` for creating and coordinating multiple windows with cross-window events
- **Thread-Safe Core**: Rust memory safety and UI-thread marshaling

### Storage, Window & Navigation
- **Storage & Cookies**: Full `localStorage` / `sessionStorage`, cookie CRUD, and `clear_browsing_data()`
- **Native Dialogs**: `open_file`, `save_file`, `select_folder`, `select_folders`, `confirm`, `alert`, `error`, `ok_cancel`
- **Navigation Control**: `go_back`, `go_forward`, `reload`, `stop`, `can_go_back`, `can_go_forward`
- **Window Lifecycle Events**: `on_shown`, `on_hidden`, `on_focused`, `on_blurred`, `on_resized`, `on_moved`, `on_closing`, `on_fullscreen_changed`
- **File Drop Events**: Native OS drag-and-drop with full file paths (`file_drop`, `file_drop_hover`, `file_drop_cancelled`, `file_paste`). Off by default (`capture_file_drop=False`) to preserve HTML5 `dragover`/`drop`; opt-in via `AuroraView(capture_file_drop=True)` when absolute OS paths are required — see [`docs/zh/guide/file-drop.md`](./docs/zh/guide/file-drop.md) and [`examples/desktop_app_capture_file_drop.py`](./examples/desktop_app_capture_file_drop.py).

### DCC & Desktop Features
- **Qt Backend (`QtWebView`)**: True `QWidget` supporting `QDockWidget`, layouts, signals/slots, and automatic cleanup when parent closes
- **WebView2 Warmup**: Automatic WebView2 pre-warming (`WebViewPool`) reducing subsequent creation time by ~50%
- **System Tray**: Tray icon with context menu, hide-to-tray, and click-to-restore
- **Floating Tool Windows**: Frameless, transparent, always-on-top panels with `tool_window=True` (`WS_EX_TOOLWINDOW`) and `mode="owner"`
- **Performance Monitoring**: `get_performance_metrics()` and `get_ipc_stats()`

### Plugin System & Chrome Extension Compatibility
- **Rust Plugins**: Built-in `process` (stdout/stderr streaming), `fs`, `dialog`, `shell`, and `clipboard` plugins
- **25+ Chrome Extension APIs**: Polyfill layer covering `chrome.storage` (`local`/`sync`/`session`), `bookmarks`, `history`, `downloads`, `cookies`, `notifications`, `tts`, `idle`, `power`, and WXT compatibility
- **Security**: CSP configuration, CORS control, and fine-grained permission rules

### MCP and AI integration

[auroraview-mcp](https://github.com/try-auroraview/auroraview-mcp) owns the Rust CDP adapter and Python tool contracts.
[auroraview-ai](https://github.com/try-auroraview/auroraview-ai) owns the AI runtime.
See [shared tools](./docs/guide/dcc-mcp.md) for integration with an existing service.

---

## Installation

### Windows and macOS

**Basic installation** (Native backend for desktop apps & non-Qt hosts):
```bash
pip install auroraview
```

**With Qt support** (for Qt-based DCCs like Maya, Houdini, Nuke, 3ds Max):
```bash
pip install "auroraview[qt]"
```

> **Note for Qt DCCs**: The `[qt]` extra installs `QtPy` as a thin compatibility layer across PySide2, PySide6, PyQt5, and PyQt6.

### Windows: missing or damaged WebView2

If startup reports a missing WebView2 runtime or
`EBWebView/x64/EmbeddedBrowserWebView.dll`, download the portable dependency ZIP
from the [latest release](https://github.com/try-auroraview/auroraview/releases/latest)
or choose a version from [all releases](https://github.com/try-auroraview/auroraview/releases).
The name identifies both versions and the platform:
`auroraview-webview2-<auroraview-version>-runtime-<webview2-version>-windows-x64.zip`.
Choose the architecture of the **Python/UE process**; the current bundle is Windows x64.

1. Extract the entire ZIP into a writable local directory, such as `D:\ToolDeps\WebView2`.
2. Run `setup.cmd` to validate the runtime and set the Windows user environment.
3. Restart UE, your editor, or its launcher, then run the tool again.

You can also set the runtime directory before launching the tool:

```powershell
$env:WEBVIEW2_BROWSER_EXECUTABLE_FOLDER = 'D:\ToolDeps\WebView2\runtime'
```

Point this variable to the complete runtime directory, not an installer EXE.
Run `fix.cmd` to restore missing or damaged files. No system installation or
administrator access is required; the AuroraView Python wheel is installed separately.
See the [setup, Python integration, and offline repair guide](./docs/guide/installation.md#portable-webview2)
for process-only configuration and repair from an original ZIP. Fixed Version
runtimes require updates through a newer bundle; they do not update automatically.

### Linux

Linux wheels are distributed via [GitHub Releases](https://github.com/try-auroraview/auroraview/releases) due to system WebKitGTK dependencies:

```bash
# Install system dependencies
sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev  # Debian/Ubuntu
# sudo dnf install gtk3-devel webkit2gtk3-devel      # Fedora/RHEL
# sudo pacman -S webkit2gtk                          # Arch Linux

# Install wheel from GitHub Releases (Python 3.8+: cp38-abi3, Python 3.7: cp37-cp37m)
pip install https://github.com/try-auroraview/auroraview/releases/latest/download/auroraview-{version}-cp38-abi3-linux_x86_64.whl
```

Or build from source:
```bash
pip install auroraview --no-binary :all:
```

---

## Quick Start

### Choosing the Right API

| API | Mode | Best For | Docking / Embedding |
|-----|------|----------|---------------------|
| **`run_desktop()`** / **`run_standalone()`** | Standalone | Desktop applications & quick tools | Standalone window |
| **`QtWebView`** | Qt Native | Maya, Houdini, Nuke, 3ds Max | `QDockWidget` & Qt layouts |
| **`AuroraView`** | HWND / Unified | Unreal Engine, Blender, non-Qt apps, class-based tools | Direct HWND / owner mode |
| `auroraview.core.WebView` | Low-level | Advanced customization & custom protocols | Manual control |

### 1. Standalone Desktop App (One-Liner)

```python
from auroraview import run_desktop

# Launch a standalone desktop app (blocks until closed)
run_desktop(
    title="My App",
    url="http://localhost:3000",
    width=1024,
    height=768,
)
```

### 2. Qt Native Mode (`QtWebView` — Maya / Houdini / Nuke / 3ds Max)

Creates a true `QWidget` that integrates with `QDockWidget`, Qt layouts, and automatic parent-child cleanup:

```python
from auroraview import QtWebView
from qtpy.QtWidgets import QDialog, QVBoxLayout

dialog = QDialog(maya_main_window())
layout = QVBoxLayout(dialog)

webview = QtWebView(parent=dialog, width=800, height=600)
layout.addWidget(webview)
webview.load_url("http://localhost:3000")

dialog.show()
webview.show()  # Non-blocking; closes automatically with parent
```

**Houdini:**
```python
from auroraview import QtWebView
import hou

webview = QtWebView(parent=hou.qt.mainWindow(), url="http://localhost:3000")
webview.show()
```

**Nuke:**
```python
from auroraview import QtWebView
from qtpy import QtWidgets

webview = QtWebView(parent=QtWidgets.QApplication.activeWindow(), url="http://localhost:3000")
webview.show()
```

### 3. HWND Mode (`AuroraView` — Unreal Engine & Non-Qt Hosts)

```python
from auroraview import AuroraView

webview = AuroraView(url="http://localhost:3000", api=my_api_object)
webview.show()

hwnd = webview.get_hwnd()
if hwnd:
    import unreal
    unreal.parent_external_window_to_slate(hwnd)
```

### Command-Line Interface

```bash
# Load a URL
auroraview --url https://example.com

# Load a local HTML file
auroraview --html /path/to/file.html

# Custom window configuration
auroraview --url https://example.com --title "My App" --width 1024 --height 768

# Run without installing
uvx auroraview --url https://example.com
```

> **Python 3.7 on Windows**: Due to a [uv/uvx limitation](https://github.com/astral-sh/uv/issues/10165), invoke via `python -m auroraview`:
> ```bash
> uvx --python 3.7 --from auroraview python -m auroraview --url https://example.com
> ```

See the **[CLI Documentation](./docs/guide/cli.md)** for all options.

### Custom Window Icon

AuroraView uses the AuroraView icon by default. Pass any square PNG, ICO, JPEG, BMP, or GIF via `icon`:

```python
from auroraview import run_desktop

run_desktop(
    title="My App",
    url="http://localhost:3000",
    icon="path/to/my-icon.png",
)
```

| Property | Recommendation |
|----------|----------------|
| **Format** | PNG (recommended) or multi-resolution ICO |
| **Sizes** | `32×32` (taskbar), `64×64` (Alt+Tab), `256×256` (high-DPI) |
| **Color Depth** | 32-bit RGBA with transparency |

---

## Usage Patterns

### Pattern 1: `AuroraView` with an API Object (Simplest)

Best for **quick prototypes, desktop utilities, and one-off tools**.

```python
from auroraview import AuroraView

class MyAPI:
    def get_data(self) -> dict:
        """JS: await auroraview.api.get_data()"""
        return {"items": [1, 2, 3], "count": 3}

    def save_file(self, path: str = "", content: str = "") -> dict:
        """JS: await auroraview.api.save_file({path: "/tmp/a.txt", content: "hello"})"""
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return {"ok": True, "path": path}

view = AuroraView(url="http://localhost:3000", api=MyAPI())
view.show()
```

```javascript
const data = await auroraview.api.get_data();
const result = await auroraview.api.save_file({ path: "/tmp/test.txt", content: "Hello" });

auroraview.on("data_updated", (payload) => {
    console.log("Data updated:", payload);
});
```

### Pattern 2: `QtWebView` Subclass for DCC Production Tools (Recommended)

Best for **Maya, Houdini, Nuke, and 3ds Max tools**.

```python
from auroraview import QtWebView

class SceneTool(QtWebView):
    def __init__(self, parent=None):
        super().__init__(
            parent=parent,
            url="http://localhost:3000",
            width=420,
            height=640,
        )
        self.bind_api(self)

    def on_ready(self):
        self.emit("tool_ready", {"version": "1.0"})

    def get_selection(self) -> dict:
        return {"items": ["hero_mesh", "camera1"]}

tool = SceneTool(parent=maya_main_window())
tool.show()
```

### Pattern 3: Explicit Binding & Signals (Advanced / Extensible Systems)

Best for **dynamic plugin hosts, custom protocols, and fine-grained runtime wiring**.

```python
from auroraview.core import WebView
from auroraview import Signal

class OutlinerTool(WebView):
    selection_changed = Signal(list)

    def __init__(self):
        super().__init__(title="Outliner Tool", url="http://localhost:3000", width=400, height=600)
        self.bind_api(self, namespace="api")

        @self.on("item_selected")
        def handle_selection(data: dict):
            self.selection_changed.emit(data.get("items", []))

        self.selection_changed.connect(lambda items: print("Selected:", items))

    def get_hierarchy(self, root: str = None) -> dict:
        return {"children": ["group1", "mesh_cube", "camera1"], "count": 3}

tool = OutlinerTool()
# Dynamic runtime binding is also supported:
tool.bind_call("export_data", lambda fmt="json": {"ok": True, "format": fmt})
tool.show()
```

| Aspect | Pattern 1 (`api=`) | Pattern 2 (`QtWebView`) | Pattern 3 (Explicit / Low-level) |
|--------|---------------------|-------------------------|----------------------------------|
| **Complexity** | Simple | Medium | Advanced |
| **Best For** | Prototypes & desktop tools | Production DCC tools | Plugin hosts & custom protocols |
| **Qt Docking** | Optional | Native (`QWidget`) | Manual |
| **Auto-binding** | Yes (`api=`) | Via `bind_api()` | Manual `bind_call()` |

See [examples/](./examples/) for complete runnable scripts.

---

## Bidirectional Communication

### Communication API Reference

| Direction | JavaScript API | Python API | Use Case |
|-----------|----------------|------------|----------|
| JS → Python | `await auroraview.api.method(params)` | `AuroraView(api=obj)` / `bind_api()` | Auto-bound RPC with return value |
| JS → Python | `await auroraview.call(method, params)` | `@webview.bind_call("method")` | Explicit RPC with return value |
| JS → Python | `auroraview.send_event(event, data)` | `@webview.on(event)` | Fire-and-forget events |
| Python → JS | `auroraview.on(event, handler)` | `webview.emit(event, data)` | Push notifications from Python |
| JS local only | `auroraview.trigger(event, data)` | — | Local JS dispatch (not sent to Python) |

> **Important**: `auroraview.trigger()` dispatches events locally in JavaScript (used internally by the Rust bridge). To send events from JS to Python, always use `auroraview.send_event()` or `auroraview.call()`.

### Python ↔ JavaScript Examples

**Python → JS (Push Events):**
```python
webview.emit("selection_changed", {"items": ["mesh1", "mesh2"]})
```
```javascript
window.auroraview.on("selection_changed", (data) => {
    highlightItems(data.items);
});
```

**JS → Python (Events):**
```javascript
window.auroraview.send_event("export_scene", { path: "/tmp/scene.fbx", format: "fbx" });
```
```python
@webview.on("export_scene")
def handle_export(data):
    print(f"Exporting to: {data['path']}")
```

**JS → Python (RPC with Return Value):**
```javascript
const result = await window.auroraview.call("api.rename_object", {
    old_name: "cube1",
    new_name: "hero_cube",
});
```
```python
@webview.bind_call("api.rename_object")
def rename_object(old_name: str, new_name: str) -> dict:
    return {"ok": True, "old": old_name, "new": new_name}
```

---

## Advanced Usage

### Window Events & Controls

```python
from auroraview import WebView
from auroraview.core.events import WindowEventData

webview = WebView(title="My App", width=800, height=600)

@webview.on_shown
def on_shown(data: WindowEventData):
    print("Window visible")

@webview.on_resized
def on_resized(data: WindowEventData):
    print(f"Resized to {data.width}x{data.height}")

@webview.on_closing
def on_closing(data: WindowEventData):
    return True  # Return False to cancel close

webview.resize(1024, 768)
webview.move(100, 100)
webview.toggle_fullscreen()
```

### Callback Deregistration (`EventTimer`)

```python
from auroraview import EventTimer

timer = EventTimer(webview, interval_ms=16)
timer.on_close(on_close_handler)
timer.off_close(on_close_handler)  # Also supports off_tick(handler)
```

### Shared State

```python
webview = WebView.create("My App", width=800, height=600)
webview.state["theme"] = "dark"
webview.state["count"] = 0

@webview.state.on_change
def on_state_change(key: str, value, old_value):
    print(f"{key}: {old_value} -> {value}")

# JavaScript: window.auroraview.state.theme = "light";
```

### Command System & Channel Streaming

```python
@webview.command("add_numbers")
def add(x: int, y: int) -> int:
    return x + y

# JS: const sum = await auroraview.invoke("add_numbers", { x: 1, y: 2 });

with webview.create_channel() as channel:
    for i in range(100):
        channel.send({"progress": i})
```

### Custom Protocols & Local Assets

Use `asset_root` with the built-in `auroraview://` protocol to load local files safely without CORS issues:

```python
from auroraview import WebView

webview = WebView.create(title="My App", asset_root="./assets")
webview.load_html("""
<html>
  <head><link rel="stylesheet" href="./css/style.css"></head>
  <body><img src="./images/logo.png"></body>
</html>
""")
```

Or register domain-specific DCC protocols:

```python
def handle_fbx_protocol(uri: str) -> dict:
    path = uri.replace("fbx://", "")
    try:
        with open(f"C:/maya_projects/current/{path}", "rb") as f:
            return {"data": f.read(), "mime_type": "application/octet-stream", "status": 200}
    except FileNotFoundError:
        return {"data": b"Not Found", "mime_type": "text/plain", "status": 404}

webview.register_protocol("fbx", handle_fbx_protocol)
```

| Method | Security | Recommendation |
|--------|----------|----------------|
| `auroraview://` with `asset_root` | High (directory-sandboxed, `.localhost` RFC 6761) | **Recommended** |
| Local dev HTTP server | High (controlled scope) | Recommended for dev HMR |
| `allow_file_protocol=True` | Low (unrestricted filesystem access) | Use with caution |

See **[Custom Protocol Guide](./docs/guide/custom-protocol.md)**, **[Local Resources Guide](./docs/guide/local-resources.md)**, and [examples/local_assets_example.py](./examples/local_assets_example.py).

### WebView2 Pre-warming (`QtWebView`)

`QtWebView` automatically pre-warms WebView2 on first creation (~50% faster subsequent windows). For explicit startup control (e.g. in Maya `userSetup.py`):

```python
from auroraview.integration.qt import WebViewPool, QtWebView

WebViewPool.prewarm()
webview = QtWebView(parent=maya_main_window(), auto_prewarm=False)
```

### System Tray & Floating Tool Windows

```python
from auroraview import run_desktop, WebView

# System tray app
run_desktop(
    title="Background Utility",
    html=my_html,
    width=400,
    height=300,
    system_tray=True,
    hide_on_close=True,
)

# Frameless transparent floating panel (follows parent window)
panel = WebView.create(
    title="AI Assistant",
    html=panel_html,
    width=320,
    height=400,
    frame=False,
    transparent=True,
    always_on_top=True,
    tool_window=True,
    parent=parent_hwnd,
    mode="owner",
)
panel.show()
```

---

## Gallery, CLI & Application Packaging

### Interactive Gallery

[Gallery](https://github.com/try-auroraview/auroraview-gallery) owns its frontend, Python host, packages and releases. It uses the same [`@auroraview/sdk`](https://github.com/try-auroraview/auroraview-web-sdk) as DCC panels. Run these commands in the Gallery checkout.

```bash
vx just install
vx just build
vx just test-sdk
vx just pack
vx just verify-pack
```

### Install `auroraview-cli`

**Linux / macOS:**
```bash
curl -fsSL https://raw.githubusercontent.com/try-auroraview/auroraview/main/scripts/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/try-auroraview/auroraview/main/scripts/install.ps1 | iex
```

Pre-built binaries are also available on [GitHub Releases](https://github.com/try-auroraview/auroraview/releases).

### Application Packaging

Bundle a URL, frontend build, or fullstack Python + Web app into a standalone executable:

```bash
auroraview-cli pack --url https://example.com --output myapp
auroraview-cli pack --frontend ./dist --output myapp
auroraview-cli pack --config auroraview.pack.toml
```

**Example `auroraview.pack.toml`:**
```toml
[package]
name = "my-app"
version = "1.0.0"

[app]
title = "My Application"
frontend_path = "./dist"

[window]
width = 1200
height = 800
resizable = true

[bundle]
# Accepts PNG, JPG, or ICO (auto-converts PNG/JPG to multi-res Windows ICO)
icon = "./assets/my-app-icon.png"

[bundle.platform.windows]
console = false

[python]
entry_point = "main:main"
include_paths = ["./backend"]
strategy = "standalone"  # standalone | embedded | portable | pyoxidizer
```

| Strategy | Offline | Approx. Size | Notes |
|----------|---------|--------------|-------|
| `standalone` (default) | Yes | ~50–80 MB | Embeds Python runtime, extracts on first run |
| `embedded` | No | ~15 MB | Uses system Python |
| `portable` | Yes | ~50–80 MB | Portable directory bundle |
| `pyoxidizer` | Yes | ~30–50 MB | Requires PyOxidizer |

See **[Packing Guide](./docs/guide/packing.md)** and [examples/pack-example.toml](./examples/pack-example.toml).

---

## DCC Software Support

| DCC Software | Integration Mode | Status | Guide |
|--------------|------------------|--------|-------|
| **Maya** | `QtWebView` (`QDockWidget`) | Supported | [Maya Guide](./docs/dcc/maya.md) • [Maya Outliner Example](https://github.com/try-auroraview/auroraview-maya-outliner) |
| **Houdini** | `QtWebView` | Supported | [Houdini Guide](./docs/dcc/houdini.md) |
| **3ds Max** | `QtWebView` / HWND | Supported | [3ds Max Guide](./docs/dcc/3dsmax.md) |
| **Blender** | Standalone / Floating Window | Supported | [Blender Guide](./docs/dcc/blender.md) |
| **Nuke** | `QtWebView` | Supported | [DCC Overview](./docs/dcc/index.md) |
| **Unity Editor** | Win64 WebView2 and C# | Editor preview | [Unity adapter](https://github.com/try-auroraview/auroraview-unity) |
| **Godot** | External inspector | Read-only sample | [Godot check](./docs/dcc/ecosystem.md#godot) |
| **Unreal Engine** | Unreal WebBrowser/CEF | Native plugin, version-specific | [Unreal Guide](./docs/dcc/unreal.md) |
| **MotionBuilder, Designer, Photoshop, ZBrush, SpeedTree** | External companion | Published service context only, per-host acceptance pending | [Host coverage](./docs/dcc/ecosystem.md) |
| **Substance Painter** | Qt plugin | Experimental | [Substance Painter](./docs/dcc/substance-painter.md) |

---

## Documentation

- [Getting Started](./docs/guide/getting-started.md) — Installation & first app
- [Architecture](./docs/guide/architecture.md) — Core Rust/Python/WebView design
- [Communication Guide](./docs/guide/communication.md) — IPC, events, RPC, and state sync
- [Qt Integration](./docs/guide/qt-integration.md) — Docking & `QtWebView` lifecycle
- [DCC Integration Guides](./docs/dcc/index.md) — Per-DCC setup & best practices
- [MCP integration](./docs/mcp/index.md)
- [CLI & Packaging](./docs/guide/packing.md) — Standalone executable bundling
- [TypeScript SDK](./docs/guide/typescript-sdk.md) — `@auroraview/sdk` frontend API
- [Headless Testing](./docs/guide/headless-testing.md) — Automated WebView testing
- [Brand & Logo Guidelines](./assets/brand/BRAND.md) — Lossless SVG masters & export workflow

---

## Ecosystem Repositories

- **Core & SDK**: [`auroraview`](https://github.com/try-auroraview/auroraview) · [`auroraview-web-sdk`](https://github.com/try-auroraview/auroraview-web-sdk) · [`auroraview-cli`](https://github.com/try-auroraview/auroraview-cli) · [`auroraview-offscreen`](https://github.com/try-auroraview/auroraview-offscreen)
- **AI & Agent Stack**: [`auroraview-mcp`](https://github.com/try-auroraview/auroraview-mcp) · [`auroraview-ai`](https://github.com/try-auroraview/auroraview-ai) · [`auroraview-agent-ui`](https://github.com/try-auroraview/auroraview-agent-ui)
- **Host Adapters**: [`auroraview-maya`](https://github.com/try-auroraview/auroraview-maya) · [`auroraview-houdini`](https://github.com/try-auroraview/auroraview-houdini) · [`auroraview-3dsmax`](https://github.com/try-auroraview/auroraview-3dsmax) · [`auroraview-nuke`](https://github.com/try-auroraview/auroraview-nuke) · [`auroraview-blender`](https://github.com/try-auroraview/auroraview-blender) · [`auroraview-unreal`](https://github.com/try-auroraview/auroraview-unreal) · [`auroraview-unity`](https://github.com/try-auroraview/auroraview-unity)
- **Showcases & Apps**: [`auroraview-gallery`](https://github.com/try-auroraview/auroraview-gallery) · [`auroraview-dcc-shelves`](https://github.com/try-auroraview/auroraview-dcc-shelves) · [`auroraview-maya-outliner`](https://github.com/try-auroraview/auroraview-maya-outliner) · [`pyblish-auroraview`](https://github.com/try-auroraview/pyblish-auroraview)
- **Portal & Machine-Readable Index**: [`try-auroraview.github.io`](https://try-auroraview.github.io/) · [`llms.txt`](https://try-auroraview.github.io/llms.txt)

---

## Development

### Prerequisites

- [`vx`](https://github.com/vx-org/vx) (universal tool/runtime manager)
- Git

> AuroraView uses **`vx + justfile`** as the canonical development harness for both local development and CI.

### Build & Validate

```bash
git clone https://github.com/try-auroraview/auroraview.git
cd auroraview

# Bootstrap tools from vx.toml
vx setup

# Install Python deps and build
vx just install
vx just build

# Fast local verification / full CI-aligned verification
vx just harness-quick
vx just harness-verify

# Verify the independent Web SDK release
vx just test-sdk-release
vx just check-sdk-release
```

### Project Structure

```text
auroraview/
├── crates/
│   ├── auroraview-core/        # Core protocols, RPC, event bus, icon/asset utilities
│   ├── auroraview-cli/         # CLI binary, packager entrypoint & embedded skills
│   ├── auroraview-desktop/     # Standalone desktop runtime, tray & window builder
│   ├── auroraview-dcc/         # DCC host integration layer
│   ├── auroraview-pack/        # Standalone executable bundler
│   ├── auroraview-plugins/     # Native plugin architecture (fs, process, dialog, shell, clipboard)
│   ├── auroraview-extensions/  # Chrome Extension API compatibility layer
│   ├── auroraview-browser/     # Multi-tab browser & devtools/tabs/bookmarks/history crates
│   ├── auroraview-ue/          # Unreal Engine integration crate
│   └── auroraview-testing/     # Rust testing utilities
├── python/auroraview/          # Python package (AuroraView, QtWebView, run_desktop, testing)
├── packages/
│   └── auroraview-node/        # Node.js binding
├── examples/                   # Runnable Python & DCC examples
├── assets/brand/               # Lossless SVG brand masters & export pipeline
├── docs/                       # VitePress documentation site (EN & ZH)
└── tests/                      # Rust & Python test suites
```

---

## Testing

### `HeadlessWebView` Unified Testing Framework

```python
from auroraview.testing import HeadlessWebView

# Auto-detect best backend (Playwright recommended)
with HeadlessWebView.auto() as webview:
    webview.goto("https://example.com")
    webview.click("#button")
    assert webview.text("#result") == "Success"
```

| Backend | Method | Platform | Use Case |
|---------|--------|----------|----------|
| Playwright | `HeadlessWebView.playwright()` | All | Recommended for CI/CD |
| Xvfb | `HeadlessWebView.virtual_display()` | Linux | Real WebView testing |
| WebView2 CDP | `HeadlessWebView.webview2_cdp(url)` | Windows | Real WebView2 testing |

```bash
# Unified harness tasks (recommended)
vx just harness-quick
vx just harness-verify

# Nox sessions via vx
vx uvx nox -s pytest
vx uvx nox -s pytest-qt
vx uvx nox -s lint
```

---

## Contributing

Contributions are welcome! Please read the [Contributing Guide](./CONTRIBUTING.md) before submitting a pull request.

## License

MIT License — see [LICENSE](./LICENSE) for details.

## Acknowledgments

- [Wry](https://github.com/tauri-apps/wry) — Cross-platform WebView library
- [PyO3](https://github.com/PyO3/pyo3) — Rust bindings for Python
- [Tauri](https://tauri.app/) — Architecture inspiration and ecosystem

## Contact

- **Author**: Hal Long
- **Email**: hal.long@outlook.com
- **GitHub**: [@loonghao](https://github.com/loonghao)
