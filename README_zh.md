<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/brand/auroraview-logo-horizontal-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/brand/auroraview-logo-horizontal-light.svg">
    <img src="./assets/brand/auroraview-logo-horizontal-light.svg" alt="AuroraView — Rust-Powered WebView for Python &amp; DCC" width="460">
  </picture>
</p>

<p align="center">
  <strong>基于 Rust 构建的轻量级 WebView 框架，面向 Python 桌面应用与 DCC 软件嵌入。</strong><br>
  使用 React、Vue 或 TypeScript 快速构建独立桌面应用以及 Maya、Houdini、3ds Max、Blender、Nuke、Unreal Engine 等现代化工具界面。
</p>

<p align="center">
  中文文档 •
  <a href="./README.md">English</a> •
  <a href="https://try-auroraview.github.io/zh/">官网</a> •
  <a href="https://try-auroraview.github.io/auroraview/zh/">中文文档站</a> •
  <a href="https://try-auroraview.github.io/zh/ecosystem/">宿主支持矩阵</a> •
  <a href="https://try-auroraview.github.io/llms.txt">llms.txt</a> •
  <a href="./examples/">示例代码</a> •
  <a href="./assets/brand/BRAND.md">品牌规范</a>
</p>

<p align="center">
  <a href="https://pypi.org/project/auroraview/"><img src="https://img.shields.io/pypi/v/auroraview.svg" alt="PyPI 版本"></a>
  <a href="https://pypi.org/project/auroraview/"><img src="https://img.shields.io/pypi/pyversions/auroraview.svg" alt="Python 版本"></a>
  <a href="https://www.rust-lang.org/"><img src="https://img.shields.io/badge/Rust-1.95+-orange.svg" alt="Rust 1.95+"></a>
  <a href="https://github.com/try-auroraview/auroraview/actions/workflows/ci.yml"><img src="https://github.com/try-auroraview/auroraview/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://pepy.tech/project/auroraview"><img src="https://static.pepy.tech/badge/auroraview" alt="下载量"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="./CODE_OF_CONDUCT.md">行为准则</a> •
  <a href="./SECURITY.md">安全策略</a> •
  <a href="https://github.com/try-auroraview/auroraview/issues">问题追踪</a> •
  <a href="https://github.com/try-auroraview/auroraview/releases">版本发布</a>
</p>

> **开发状态**：本项目处于积极开发阶段，`v1.0.0` 发布前部分 API 可能持续演进。Windows（WebView2）为主要生产验证平台，macOS（WKWebView）与 Linux（WebKitGTK）支持持续完善中。

---

## 快速体验

使用 [`uvx`](https://docs.astral.sh/uv/) 无需安装即可立即体验 AuroraView：

```bash
uvx auroraview --url https://example.com
```

---

## 概述

AuroraView 同时服务于 **独立 Python 桌面应用** 与 **专业 DCC 软件嵌入**（Maya、3ds Max、Houdini、Blender、Nuke、Photoshop、Unreal Engine）。核心采用 Rust（`wry` / `tao` / `webview2-com`）与 PyO3（`abi3` wheel）构建，仅以单个原生扩展发布，**零第三方 Python 依赖**。

### 核心亮点

- **极致轻量**：约 5 MB 安装包体积（对比 Electron 约 120 MB），复用系统原生 WebView 引擎
- **零第三方 Python 依赖**：单个 PyO3 `abi3` 原生扩展，覆盖 Python 3.7–3.13（兼容老版本 DCC 环境）
- **桌面与 DCC 全场景支持**：支持独立桌面应用（`run_desktop`）、Qt 控件无缝嵌入（`QtWebView`）以及原生 HWND 嵌入（`AuroraView`）
- **现代 Web 技术栈**：自由使用 React、Vue、Svelte、Tailwind 与 TypeScript SDK（`@auroraview/sdk`）
- **高性能双向 IPC**：支持 Python ↔ JavaScript 异步 RPC（`auroraview.api.*` / `auroraview.call`）、事件推送、共享状态同步与流式通道
- **MCP 与 AI** 通过独立的 [MCP 适配器](https://github.com/try-auroraview/auroraview-mcp) 共享显式注册的宿主工具。
- **独立应用打包**：通过 `auroraview-cli pack` 将前端与 Python 后端打包为单文件离线可执行程序

查看 **[DCC 集成指南](./docs/zh/dcc/index.md)** 与 **[快速开始文档](./docs/zh/guide/getting-started.md)** 获取完整教程。

在安装当前构建的环境执行 `vx python -m auroraview hosts --ecosystem` 可离线查询
DCC Buddy 的接入方式。详见[宿主覆盖与验收](./docs/zh/dcc/ecosystem.md)。

---

## 架构概览

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/brand/auroraview-architecture-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/brand/auroraview-architecture-light.svg">
    <img src="./assets/images/architecture.png" alt="AuroraView 架构图 — 独立桌面与 DCC 宿主、Python 适配层、Rust 核心、系统原生 WebView 与现代前端" width="100%">
  </picture>
</p>

### 技术栈与设计要点

- **核心技术栈**：Rust 1.95+、PyO3（abi3）、`wry` 0.54、`tao` 0.34、`windows-rs` / `webview2-com`
- **系统 Web 引擎**：Windows（`WebView2`）、macOS（`WKWebView`）、Linux（`WebKitGTK`）
- **打包分发**：`maturin` 构建各平台 `cp38-abi3` wheel（Python 3.8–3.13），Windows/Linux 额外提供 `cp37` 专用 wheel
- **事件循环**：Qt 宿主模式下由 Qt 接管主事件循环（Rust 通过任务队列将 UI 操作调度到 UI 线程）；独立桌面模式运行托管原生事件循环
- **统一 IPC 桥**：`window.auroraview` 提供 `auroraview.api.*` / `auroraview.call()` RPC、`auroraview.send_event()` / `webview.emit()` 事件通信，以及 Rust 侧统一的 `window.auroraview.trigger()` 分发机制
- **自定义协议**：目录沙箱化的 `auroraview://`（`asset_root`）与自定义 DCC 协议（如 `maya://`、`fbx://`），彻底避免 CORS 限制
- **宿主嵌入**：支持原生 `QtWebView`（`QWidget` / `QDockWidget`）、直接 HWND 嵌入（`owner` / `child` 模式）及父窗口生命周期自动清理
- **性能目标**：本地 HTML 首屏 < 150 ms，基线内存 < 50 MB

---

## 核心特性

### 核心能力与 IPC
- **系统原生 WebView**：直接复用 WebView2 / WKWebView / WebKitGTK，体积小、启动快
- **双向通信**：支持 `async/await` RPC（`auroraview.api.*`、`auroraview.call`）、事件推送（`emit` / `on`）、共享状态与流式通道
- **自定义协议处理器**：安全加载本地静态资源与 DCC 工程资源（`auroraview://` 及自定义协议）
- **事件系统**：Node.js 风格 EventEmitter（`on`、`once`、`off`、`emit`），支持可取消事件与防抖/节流工具
- **多窗口管理**：`WindowManager` 统一管理多窗口生命周期与跨窗口事件广播
- **线程安全核心**：Rust 内存安全保障与 UI 线程安全调度

### 存储、窗口与导航
- **存储与 Cookie**：完整支持 `localStorage` / `sessionStorage`、Cookie 增删查清及 `clear_browsing_data()`
- **原生对话框**：`open_file`、`save_file`、`select_folder`、`select_folders`、`confirm`、`alert`、`error`、`ok_cancel`
- **导航控制**：`go_back`、`go_forward`、`reload`、`stop`、`can_go_back`、`can_go_forward`
- **窗口生命周期事件**：`on_shown`、`on_hidden`、`on_focused`、`on_blurred`、`on_resized`、`on_moved`、`on_closing`、`on_fullscreen_changed`
- **原生文件拖放事件**：支持获取系统绝对路径（`file_drop`、`file_drop_hover`、`file_drop_cancelled`、`file_paste`）。默认关闭（`capture_file_drop=False`）以保留网页 HTML5 `dragover`/`drop`；需要 OS 绝对路径时通过 `AuroraView(capture_file_drop=True)` 显式开启，详见 [`docs/zh/guide/file-drop.md`](./docs/zh/guide/file-drop.md) 与 [`examples/desktop_app_capture_file_drop.py`](./examples/desktop_app_capture_file_drop.py)。

### DCC 与桌面特性
- **Qt 后端（`QtWebView`）**：标准 `QWidget`，支持 `QDockWidget` 停靠、Qt 布局、信号槽，随父窗口关闭自动释放
- **WebView2 预热**：首次创建 `QtWebView` 自动预热（`WebViewPool`），后续窗口创建时间降低约 50%
- **系统托盘**：支持托盘图标、右键菜单、关闭最小化到托盘与点击恢复
- **悬浮工具窗**：无边框、透明背景、置顶与 `tool_window=True`（隐藏任务栏/Alt+Tab），适合 AI 助手与浮动面板
- **性能监控**：内置 `get_performance_metrics()` 与 `get_ipc_stats()`

### 插件系统与 Chrome 扩展兼容
- **Rust 原生插件**：内置 `process`（实时 stdout/stderr 流）、`fs`、`dialog`、`shell`、`clipboard` 插件
- **25+ Chrome 扩展 API 兼容层**：覆盖 `chrome.storage`（`local`/`sync`/`session`）、`bookmarks`、`history`、`downloads`、`cookies`、`notifications`、`tts`、`idle`、`power` 并兼容 WXT 框架
- **安全机制**：支持 CSP 配置、CORS 控制与细粒度权限管理

### MCP 与 AI 集成

[auroraview-mcp](https://github.com/try-auroraview/auroraview-mcp) 维护 Rust CDP 适配器与 Python 工具契约。
[auroraview-ai](https://github.com/try-auroraview/auroraview-ai) 维护 AI 运行时。
接入已有服务请参考[共享工具指南](./docs/zh/guide/dcc-mcp.md)。

---

## 安装指南

### Windows 与 macOS

**基础安装**（桌面应用与非 Qt 宿主）：
```bash
pip install auroraview
```

**含 Qt 支持**（用于 Maya、Houdini、Nuke、3ds Max 等 Qt 系 DCC）：
```bash
pip install "auroraview[qt]"
```

> **Qt 系 DCC 说明**：`[qt]` 可选依赖会自动安装 `QtPy`，统一适配不同 DCC 内置的 PySide2 / PySide6 / PyQt5 / PyQt6。

### Windows：缺少或损坏的 WebView2

如果启动提示缺少 WebView2 运行时或
`EBWebView/x64/EmbeddedBrowserWebView.dll`，可从[最新 Release](https://github.com/try-auroraview/auroraview/releases/latest)
下载便携依赖 ZIP，也可在[全部 Release](https://github.com/try-auroraview/auroraview/releases)
中选择历史版本。文件名包含 AuroraView 版本、WebView2 版本、平台和架构：
`auroraview-webview2-<auroraview-version>-runtime-<webview2-version>-windows-x64.zip`。
请按 **Python/UE 进程架构**选择；当前提供 Windows x64 包。

1. 将整个 ZIP 解压到可写的本地目录，例如 `D:\ToolDeps\WebView2`。
2. 运行 `setup.cmd`，校验运行时并配置 Windows 用户级环境变量。
3. 重启 UE、编辑器或其启动器，再运行工具。

也可在启动工具前直接指定运行时目录：

```powershell
$env:WEBVIEW2_BROWSER_EXECUTABLE_FOLDER = 'D:\ToolDeps\WebView2\runtime'
```

环境变量应指向完整运行时目录，不能指向安装器 EXE。文件缺失或损坏时运行
`fix.cmd` 即可修复。无需系统安装或管理员权限，AuroraView Python wheel 仍随工具安装。
当前进程配置、Python 调用和原始 ZIP 离线修复方法见[部署与修复指南](./docs/zh/guide/installation.md#portable-webview2)。
Fixed Version 运行时不会自动更新，后续需通过新版依赖包升级。

### Linux

由于系统 WebKitGTK 依赖限制，Linux 预编译 wheel 通过 [GitHub Releases](https://github.com/try-auroraview/auroraview/releases) 分发：

```bash
# 先安装系统依赖
sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev  # Debian/Ubuntu
# sudo dnf install gtk3-devel webkit2gtk3-devel      # Fedora/RHEL
# sudo pacman -S webkit2gtk                          # Arch Linux

# 从 GitHub Releases 安装（Python 3.8+: cp38-abi3，Python 3.7: cp37-cp37m）
pip install https://github.com/try-auroraview/auroraview/releases/latest/download/auroraview-{version}-cp38-abi3-linux_x86_64.whl
```

或从源码构建：
```bash
pip install auroraview --no-binary :all:
```

---

## 快速开始

### 选择合适的 API

| API | 运行模式 | 适用场景 | 停靠 / 嵌入能力 |
|-----|----------|----------|-----------------|
| **`run_desktop()`** / **`run_standalone()`** | 独立模式 | Python 桌面应用、快捷工具 | 独立窗口 |
| **`QtWebView`** | Qt 原生 | Maya、Houdini、Nuke、3ds Max | 支持 `QDockWidget` 与 Qt 布局 |
| **`AuroraView`** | HWND / 统一基类 | Unreal Engine、Blender、非 Qt 应用、类继承开发 | 直接 HWND / `owner` 跟随模式 |
| `auroraview.core.WebView` | 底层 API | 高度定制与自定义协议 | 手动控制 |

### 1. 独立桌面应用（一行代码启动）

```python
from auroraview import run_desktop

# 启动独立桌面应用（阻塞直到窗口关闭）
run_desktop(
    title="My App",
    url="http://localhost:3000",
    width=1024,
    height=768,
)
```

### 2. Qt 原生模式（`QtWebView` — Maya / Houdini / Nuke / 3ds Max）

创建标准 `QWidget`，支持 `QDockWidget` 停靠、布局管理及随父窗口自动关闭：

```python
from auroraview import QtWebView
from qtpy.QtWidgets import QDialog, QVBoxLayout

dialog = QDialog(maya_main_window())
layout = QVBoxLayout(dialog)

webview = QtWebView(parent=dialog, width=800, height=600)
layout.addWidget(webview)
webview.load_url("http://localhost:3000")

dialog.show()
webview.show()  # 非阻塞，随父窗口自动释放
```

**Houdini：**
```python
from auroraview import QtWebView
import hou

webview = QtWebView(parent=hou.qt.mainWindow(), url="http://localhost:3000")
webview.show()
```

**Nuke：**
```python
from auroraview import QtWebView
from qtpy import QtWidgets

webview = QtWebView(parent=QtWidgets.QApplication.activeWindow(), url="http://localhost:3000")
webview.show()
```

### 3. HWND 嵌入模式（`AuroraView` — Unreal Engine 与非 Qt 宿主）

```python
from auroraview import AuroraView

webview = AuroraView(url="http://localhost:3000", api=my_api_object)
webview.show()

hwnd = webview.get_hwnd()
if hwnd:
    import unreal
    unreal.parent_external_window_to_slate(hwnd)
```

### 命令行工具（CLI）

```bash
# 打开网页
auroraview --url https://example.com

# 加载本地 HTML
auroraview --html /path/to/file.html

# 自定义标题与窗口尺寸
auroraview --url https://example.com --title "My App" --width 1024 --height 768

# 无需安装直接运行
uvx auroraview --url https://example.com
```

> **Windows 下的 Python 3.7 说明**：受 [uv/uvx 限制](https://github.com/astral-sh/uv/issues/10165) 影响，请通过 `python -m auroraview` 启动：
> ```bash
> uvx --python 3.7 --from auroraview python -m auroraview --url https://example.com
> ```

更多参数详见 **[CLI 文档](./docs/zh/guide/cli.md)**。

### 自定义窗口图标

```python
from auroraview import run_desktop

run_desktop(
    title="My App",
    url="http://localhost:3000",
    icon="path/to/my-icon.png",
)
```

| 属性 | 推荐规范 |
|------|----------|
| **格式** | PNG（推荐）或多分辨率 ICO |
| **尺寸** | `32×32`（任务栏）、`64×64`（Alt+Tab）、`256×256`（高 DPI） |
| **色深** | 32-bit RGBA（支持透明背景） |

---

## 常用开发模式

### 模式 1：`AuroraView` + API 对象（最简上手）

适合 **快速原型、独立桌面小工具、一次性脚本**。

```python
from auroraview import AuroraView

class MyAPI:
    def get_data(self) -> dict:
        """JS 调用: await auroraview.api.get_data()"""
        return {"items": [1, 2, 3], "count": 3}

    def save_file(self, path: str = "", content: str = "") -> dict:
        """JS 调用: await auroraview.api.save_file({path: "/tmp/a.txt", content: "hello"})"""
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
    console.log("数据更新:", payload);
});
```

### 模式 2：继承 `QtWebView` 开发 DCC 生产工具（推荐）

适合 **Maya、Houdini、Nuke、3ds Max 正式生产插件**。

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

### 模式 3：显式绑定与信号系统（进阶 / 插件宿主）

适合 **动态插件系统、自定义协议与精细生命周期控制**。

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

        self.selection_changed.connect(lambda items: print("当前选中:", items))

    def get_hierarchy(self, root: str = None) -> dict:
        return {"children": ["group1", "mesh_cube", "camera1"], "count": 3}

tool = OutlinerTool()
# 运行时动态绑定函数
tool.bind_call("export_data", lambda fmt="json": {"ok": True, "format": fmt})
tool.show()
```

| 维度 | 模式 1（`api=`） | 模式 2（`QtWebView`） | 模式 3（显式 / 底层） |
|------|------------------|-----------------------|-----------------------|
| **上手复杂度** | 简单 | 适中 | 进阶 |
| **最佳场景** | 原型与桌面小工具 | DCC 生产级插件 | 插件宿主与深度定制 |
| **Qt 停靠支持** | 可选 | 原生 `QWidget` | 手动控制 |
| **自动绑定** | 支持（`api=`） | 通过 `bind_api()` | 手动 `bind_call()` |

完整可运行示例请见 [examples/](./examples/) 目录。

---

## 双向通信

### 通信 API 速查表

| 方向 | JavaScript API | Python API | 使用场景 |
|------|----------------|------------|----------|
| JS → Python | `await auroraview.api.method(params)` | `AuroraView(api=obj)` / `bind_api()` | 自动绑定 RPC（带返回值） |
| JS → Python | `await auroraview.call(method, params)` | `@webview.bind_call("method")` | 显式 RPC（带返回值） |
| JS → Python | `auroraview.send_event(event, data)` | `@webview.on(event)` | 单向触发事件 |
| Python → JS | `auroraview.on(event, handler)` | `webview.emit(event, data)` | Python 向前端推送消息 |
| 仅 JS 本地 | `auroraview.trigger(event, data)` | — | JS 本地事件分发（不回传 Python） |

> **注意**：`auroraview.trigger()` 仅用于 JS 侧本地分发（由 Rust 桥内部调用）。从前端向 Python 发送消息请始终使用 `auroraview.send_event()` 或 `auroraview.call()`。

### Python ↔ JavaScript 示例

**Python → JS（推送事件）：**
```python
webview.emit("selection_changed", {"items": ["mesh1", "mesh2"]})
```
```javascript
window.auroraview.on("selection_changed", (data) => {
    highlightItems(data.items);
});
```

**JS → Python（单向事件）：**
```javascript
window.auroraview.send_event("export_scene", { path: "/tmp/scene.fbx", format: "fbx" });
```
```python
@webview.on("export_scene")
def handle_export(data):
    print(f"导出路径: {data['path']}")
```

**JS → Python（带返回值的 RPC）：**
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

## 进阶用法

### 窗口事件与控制

```python
from auroraview import WebView
from auroraview.core.events import WindowEventData

webview = WebView(title="My App", width=800, height=600)

@webview.on_shown
def on_shown(data: WindowEventData):
    print("窗口已显示")

@webview.on_resized
def on_resized(data: WindowEventData):
    print(f"窗口缩放为 {data.width}x{data.height}")

@webview.on_closing
def on_closing(data: WindowEventData):
    return True  # 返回 False 可阻止关闭

webview.resize(1024, 768)
webview.move(100, 100)
webview.toggle_fullscreen()
```

### 回调注销（`EventTimer`）

```python
from auroraview import EventTimer

timer = EventTimer(webview, interval_ms=16)
timer.on_close(on_close_handler)
timer.off_close(on_close_handler)  # 同时支持 off_tick(handler)
```

### 共享状态同步

```python
webview = WebView.create("My App", width=800, height=600)
webview.state["theme"] = "dark"
webview.state["count"] = 0

@webview.state.on_change
def on_state_change(key: str, value, old_value):
    print(f"{key}: {old_value} -> {value}")

# JavaScript: window.auroraview.state.theme = "light";
```

### 命令系统与流式通道

```python
@webview.command("add_numbers")
def add(x: int, y: int) -> int:
    return x + y

# JS: const sum = await auroraview.invoke("add_numbers", { x: 1, y: 2 });

with webview.create_channel() as channel:
    for i in range(100):
        channel.send({"progress": i})
```

### 自定义协议与本地资源加载

推荐使用内置 `auroraview://` 协议配合 `asset_root`，安全加载本地静态资源并避免 CORS 限制：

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

也可注册面向 DCC 资产的自定义协议：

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

| 加载方式 | 安全性 | 推荐程度 |
|----------|--------|----------|
| `auroraview://` + `asset_root` | 高（严格限制目录范围，`.localhost` 遵循 RFC 6761） | **生产推荐** |
| 本地开发 HTTP 服务 | 高（开发期可控） | 开发期热更新推荐 |
| `allow_file_protocol=True` | 低（可访问任意本地文件） | 谨慎使用 |

详见 **[自定义协议指南](./docs/zh/guide/custom-protocol.md)**、**[本地资源加载](./docs/zh/guide/local-resources.md)** 与 [examples/local_assets_example.py](./examples/local_assets_example.py)。

### WebView2 预热（`QtWebView`）

`QtWebView` 首次实例化会自动触发 WebView2 预热（后续窗口创建速度提升约 50%），也支持在 DCC 启动脚本（如 Maya `userSetup.py`）中显式预热：

```python
from auroraview.integration.qt import WebViewPool, QtWebView

WebViewPool.prewarm()
webview = QtWebView(parent=maya_main_window(), auto_prewarm=False)
```

### 系统托盘与悬浮工具窗

```python
from auroraview import run_desktop, WebView

# 系统托盘应用
run_desktop(
    title="Background Utility",
    html=my_html,
    width=400,
    height=300,
    system_tray=True,
    hide_on_close=True,
)

# 无边框透明悬浮窗（跟随父窗口最小化/恢复）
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

## Gallery、CLI 与应用打包

### 交互式 Gallery 示例中心

[Gallery](https://github.com/try-auroraview/auroraview-gallery) 单独维护界面、Python 宿主、打包和发布。它和 DCC 面板共用 [`@auroraview/sdk`](https://github.com/try-auroraview/auroraview-web-sdk)。在 Gallery 仓库中运行以下命令。

```bash
vx just install
vx just build
vx just test-sdk
vx just pack
vx just verify-pack
```

### 安装 `auroraview-cli`

**Linux / macOS：**
```bash
curl -fsSL https://raw.githubusercontent.com/try-auroraview/auroraview/main/scripts/install.sh | bash
```

**Windows（PowerShell）：**
```powershell
irm https://raw.githubusercontent.com/try-auroraview/auroraview/main/scripts/install.ps1 | iex
```

也可直接从 [GitHub Releases](https://github.com/try-auroraview/auroraview/releases) 下载各平台预编译二进制文件。

### 独立应用打包

将 URL、前端工程或全栈 Python + Web 应用打包为独立可执行程序：

```bash
auroraview-cli pack --url https://example.com --output myapp
auroraview-cli pack --frontend ./dist --output myapp
auroraview-cli pack --config auroraview.pack.toml
```

**`auroraview.pack.toml` 配置示例：**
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
# 统一图标配置（支持 PNG/JPG/ICO，自动转换为多分辨率 Windows ICO）
icon = "./assets/my-app-icon.png"

[bundle.platform.windows]
console = false

[python]
entry_point = "main:main"
include_paths = ["./backend"]
strategy = "standalone"  # standalone | embedded | portable | pyoxidizer
```

| 打包策略 | 离线运行 | 预估体积 | 说明 |
|----------|----------|----------|------|
| `standalone`（默认） | 支持 | ~50–80 MB | 内嵌 Python 运行时，首次运行自动解压 |
| `embedded` | 否 | ~15 MB | 复用系统 Python 环境 |
| `portable` | 支持 | ~50–80 MB | 便携目录结构 |
| `pyoxidizer` | 支持 | ~30–50 MB | 需本地安装 PyOxidizer |

详见 **[应用打包指南](./docs/zh/guide/packing.md)** 与 [examples/pack-example.toml](./examples/pack-example.toml)。

---

## DCC 软件支持矩阵

| DCC 软件 | 集成方式 | 支持状态 | 集成文档 |
|----------|----------|----------|----------|
| **Maya** | `QtWebView`（`QDockWidget`） | 已支持 | [Maya 指南](./docs/zh/dcc/maya.md) • [Maya Outliner 示例](https://github.com/try-auroraview/auroraview-maya-outliner) |
| **Houdini** | `QtWebView` | 已支持 | [Houdini 指南](./docs/zh/dcc/houdini.md) |
| **3ds Max** | `QtWebView` / HWND | 已支持 | [3ds Max 指南](./docs/zh/dcc/3dsmax.md) |
| **Blender** | 独立 / 悬浮工具窗 | 已支持 | [Blender 指南](./docs/zh/dcc/blender.md) |
| **Nuke** | `QtWebView` | 已支持 | [DCC 总览](./docs/zh/dcc/index.md) |
| **Unity Editor** | Win64 WebView2 与 C# | 编辑器预览 | [Unity 适配器](https://github.com/try-auroraview/auroraview-unity) |
| **Godot** | 独立场景检查窗口 | 只读示例 | [Godot 验证](./docs/zh/dcc/ecosystem.md#godot) |
| **Unreal Engine** | 原生 WebBrowser/CEF | 按引擎版本构建插件 | [Unreal 指南](./docs/zh/dcc/unreal.md) |
| **MotionBuilder、Designer、Photoshop、ZBrush、SpeedTree** | 独立窗口 | 仅限服务公开的上下文，待逐宿主验收 | [宿主覆盖](./docs/zh/dcc/ecosystem.md) |
| **Substance Painter** | Qt 插件 | 实验性 | [Substance Painter](./docs/zh/dcc/substance-painter.md) |

---

## 文档导航

- [快速开始](./docs/zh/guide/getting-started.md) — 安装与第一个应用
- [系统架构](./docs/zh/guide/architecture.md) — Rust / Python / WebView 核心架构设计
- [双向通信指南](./docs/zh/guide/communication.md) — IPC、事件、RPC 与状态同步
- [Qt 集成指南](./docs/zh/guide/qt-integration.md) — 停靠面板与 `QtWebView` 生命周期
- [DCC 集成指南](./docs/zh/dcc/index.md) — 各 DCC 软件集成最佳实践
- [MCP 集成](./docs/mcp/index.md)
- [应用打包指南](./docs/zh/guide/packing.md) — 单文件可执行程序构建
- [TypeScript SDK](./docs/zh/guide/typescript-sdk.md) — `@auroraview/sdk` 前端开发接口
- [无头测试框架](./docs/zh/guide/headless-testing.md) — 自动化 WebView 测试
- [品牌与 Logo 规范](./assets/brand/BRAND.md) — 无损 SVG 源文件与多分辨率导出工作流

---

## 生态仓库

- **核心与 SDK**：[`auroraview`](https://github.com/try-auroraview/auroraview) · [`auroraview-web-sdk`](https://github.com/try-auroraview/auroraview-web-sdk) · [`auroraview-cli`](https://github.com/try-auroraview/auroraview-cli) · [`auroraview-offscreen`](https://github.com/try-auroraview/auroraview-offscreen)
- **AI 与 Agent 技术栈**：[`auroraview-mcp`](https://github.com/try-auroraview/auroraview-mcp) · [`auroraview-ai`](https://github.com/try-auroraview/auroraview-ai) · [`auroraview-agent-ui`](https://github.com/try-auroraview/auroraview-agent-ui)
- **宿主适配器**：[`auroraview-maya`](https://github.com/try-auroraview/auroraview-maya) · [`auroraview-houdini`](https://github.com/try-auroraview/auroraview-houdini) · [`auroraview-3dsmax`](https://github.com/try-auroraview/auroraview-3dsmax) · [`auroraview-nuke`](https://github.com/try-auroraview/auroraview-nuke) · [`auroraview-blender`](https://github.com/try-auroraview/auroraview-blender) · [`auroraview-unreal`](https://github.com/try-auroraview/auroraview-unreal) · [`auroraview-unity`](https://github.com/try-auroraview/auroraview-unity)
- **示例与应用**：[`auroraview-gallery`](https://github.com/try-auroraview/auroraview-gallery) · [`auroraview-dcc-shelves`](https://github.com/try-auroraview/auroraview-dcc-shelves) · [`auroraview-maya-outliner`](https://github.com/try-auroraview/auroraview-maya-outliner) · [`pyblish-auroraview`](https://github.com/try-auroraview/pyblish-auroraview)
- **官网与机器可读索引**：[`try-auroraview.github.io`](https://try-auroraview.github.io/zh/) · [`llms.txt`](https://try-auroraview.github.io/llms.txt)

---

## 本地开发

### 环境要求

- [`vx`](https://github.com/vx-org/vx)（统一工具与运行时管理器）
- Git

> 本项目统一使用 **`vx + justfile`** 编排本地开发与 CI 流程。

### 构建与验证

```bash
git clone https://github.com/try-auroraview/auroraview.git
cd auroraview

# 安装 vx.toml 声明的工具链
vx setup

# 安装 Python 依赖并构建
vx just install
vx just build

# 快速本地校验 / 完整 CI 对齐校验
vx just harness-quick
vx just harness-verify

# 校验独立发布的 Web SDK
vx just test-sdk-release
vx just check-sdk-release
```

### 目录结构

```text
auroraview/
├── crates/
│   ├── auroraview-core/        # 核心协议、RPC、事件总线、图标与资源工具
│   ├── auroraview-cli/         # CLI 工具、打包入口与内嵌 Skills
│   ├── auroraview-desktop/     # 独立桌面运行时、托盘与窗口构建
│   ├── auroraview-dcc/         # DCC 宿主集成层
│   ├── auroraview-pack/        # 独立可执行文件打包系统
│   ├── auroraview-plugins/     # 原生插件架构（fs / process / dialog / shell / clipboard）
│   ├── auroraview-extensions/  # Chrome 扩展 API 兼容层
│   ├── auroraview-browser/     # 多标签浏览器及 devtools/tabs/bookmarks/history crates
│   ├── auroraview-ue/          # Unreal Engine 集成 crate
│   └── auroraview-testing/     # Rust 测试工具
├── python/auroraview/          # Python 包（AuroraView、QtWebView、run_desktop、testing）
├── packages/
│   └── auroraview-node/        # Node.js 绑定
├── examples/                   # 可运行的 Python 与 DCC 示例
├── assets/brand/               # 无损 SVG 品牌源文件与自动导出管线
├── docs/                       # VitePress 中英文文档站
└── tests/                      # Rust 与 Python 测试套件
```

---

## 自动化测试

### `HeadlessWebView` 统一测试框架

```python
from auroraview.testing import HeadlessWebView

# 自动选择最佳后端（推荐 Playwright）
with HeadlessWebView.auto() as webview:
    webview.goto("https://example.com")
    webview.click("#button")
    assert webview.text("#result") == "Success"
```

| 后端 | 调用方法 | 支持平台 | 适用场景 |
|------|----------|----------|----------|
| Playwright | `HeadlessWebView.playwright()` | 全平台 | CI/CD 推荐 |
| Xvfb | `HeadlessWebView.virtual_display()` | Linux | 真实 WebView 测试 |
| WebView2 CDP | `HeadlessWebView.webview2_cdp(url)` | Windows | 真实 WebView2 测试 |

```bash
# 统一验证任务（推荐）
vx just harness-quick
vx just harness-verify

# 通过 vx 运行 Nox 会话
vx uvx nox -s pytest
vx uvx nox -s pytest-qt
vx uvx nox -s lint
```

---

## 参与贡献

欢迎提交 Issue 和 Pull Request！提交前请先阅读 [贡献指南](./CONTRIBUTING.md)。

## 开源协议

基于 MIT 协议开源，详见 [LICENSE](./LICENSE)。

## 致谢

- [Wry](https://github.com/tauri-apps/wry) — 跨平台 WebView 库
- [PyO3](https://github.com/PyO3/pyo3) — Rust 的 Python 绑定框架
- [Tauri](https://tauri.app/) — 架构灵感与生态参考

## 联系方式

- **作者**：Hal Long
- **邮箱**：hal.long@outlook.com
- **GitHub**：[@loonghao](https://github.com/loonghao)
