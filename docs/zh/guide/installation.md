# 安装

## 系统要求

- **Python**: 3.7 或更高版本
- **操作系统**: Windows、macOS 或 Linux

## 基本安装

### Windows 和 macOS

```bash
pip install auroraview
```

### Windows WebView2 运行时

创建视图前，AuroraView 会检查标准目录中的 Evergreen 安装和显式指定的运行时目录，
包括**当前进程架构**所需的桥接 DLL。
仅有安装记录或 `msedgewebview2.exe` 不能说明安装完整。64 位进程还需要
`msedge.dll` 和 `EBWebView/x64/EmbeddedBrowserWebView.dll`。
安装目录名 `Program Files (x86)` 本身不能说明运行时架构。

可以在启动 DCC 或 AuroraView 进程前，通过环境变量指定完整解压的 **Fixed Version**
运行时，从而绕过缺失或损坏的系统安装：

```powershell
$env:WEBVIEW2_BROWSER_EXECUTABLE_FOLDER = 'D:\Runtimes\WebView2'
```

变量指向包含 `msedgewebview2.exe` 的目录，不能指向安装器 EXE 或 CAB。
AuroraView 会检查必需文件和桥接 DLL 的 PE 架构。显式指定的目录不完整时，
错误信息会给出缺少文件的路径。

也可以提供本地 Evergreen 安装器：

```powershell
$env:AURORAVIEW_WEBVIEW2_INSTALLER = 'D:\Installers\MicrosoftEdgeWebView2RuntimeInstallerX64.exe'
```

未指定运行时目录且系统运行时缺失或不完整时，AuroraView 会执行安装器的
`/silent /install`，最多等待 120 秒，再次验证运行时。也会自动发现应用 EXE
旁名称匹配当前架构的 Standalone Installer。已有完整运行时时跳过安装。
AuroraView 不会下载或主动提权；安装器按微软规则决定用户级或系统级安装，
由管理员启动的进程可能触发系统级安装。

即使安装器返回成功，仍缺少桥接 DLL 时也会终止启动并提示修复。
此时可以指定完整的 Fixed Version 目录，绕过损坏的系统安装。
安装器和 Fixed Version 包请从[微软官方页面](https://developer.microsoft.com/microsoft-edge/webview2/)
获取；离线分发见[打包指南](./packing.md#webview2-离线-bundle)。
Fixed Version 不会随 Evergreen 自动更新，需要随应用维护升级。

### 带 Qt 支持

对于基于 Qt 的 DCC 应用程序（Maya、Houdini、Nuke、3ds Max）：

```bash
pip install auroraview[qt]
```

这会安装 QtPy 作为中间层来处理 DCC 应用程序中不同的 Qt 版本。

### Linux

Linux 需要 webkit2gtk 系统依赖：

::: code-group

```bash [Debian/Ubuntu]
sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev
pip install auroraview
```

```bash [Fedora/CentOS]
sudo dnf install gtk3-devel webkit2gtk3-devel
pip install auroraview
```

```bash [Arch Linux]
sudo pacman -S webkit2gtk
pip install auroraview
```

:::

## 使用 uvx（无需安装）

你可以使用 `uvx` 运行 AuroraView 而无需安装：

```bash
uvx auroraview --url https://example.com
```

## 开发安装

从源码构建：

```bash
# 克隆仓库
git clone https://github.com/try-auroraview/auroraview.git
cd auroraview

# 安装 Rust（如果尚未安装）
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# 构建并安装
pip install -e .
```

## 验证安装

```python
import auroraview
print(auroraview.__version__)
```

或使用 CLI：

```bash
auroraview --version
```
