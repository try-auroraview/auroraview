# Installation

## Requirements

- **Python**: 3.7 or higher
- **Operating System**: Windows, macOS, or Linux

## Basic Installation

### Windows and macOS

```bash
pip install auroraview
```

### WebView2 on Windows

Before creating a view, AuroraView checks standard Evergreen installations and
explicit runtime directories, including the bridge DLL for the **current process
architecture**. An installed version or an existing
`msedgewebview2.exe` alone is insufficient. For an x64 process, the runtime must
also contain `msedge.dll` and `EBWebView/x64/EmbeddedBrowserWebView.dll`.
The `Program Files (x86)` directory name does not indicate runtime architecture.

To use a complete, extracted **Fixed Version** runtime without depending on the
system installation, set this before launching the DCC or AuroraView process:

```powershell
$env:WEBVIEW2_BROWSER_EXECUTABLE_FOLDER = 'D:\Runtimes\WebView2'
```

The value is the directory containing `msedgewebview2.exe`, not an installer or
CAB file. AuroraView validates required files and the bridge's PE architecture.
An invalid explicit directory produces an error with the missing file path.

Alternatively, provide a local Evergreen installer:

```powershell
$env:AURORAVIEW_WEBVIEW2_INSTALLER = 'D:\Installers\MicrosoftEdgeWebView2RuntimeInstallerX64.exe'
```

When no runtime directory override is active and the system runtime is missing
or incomplete, AuroraView runs this installer with `/silent /install`, waits up
to 120 seconds, then checks the runtime again. A matching standalone installer
beside the application executable is also discovered automatically. A healthy
runtime skips installation. AuroraView does not download an installer or request
elevation; an elevated launcher can cause Microsoft's installer to install per
machine, while a normal launcher uses Microsoft's per-user installation rules.

If an installer reports success but the bridge is still missing, startup fails
with repair guidance. A complete Fixed Version runtime can bypass that damaged
system installation. Download installers and Fixed Version packages from
[Microsoft](https://developer.microsoft.com/microsoft-edge/webview2/), and see
[offline packaging](./packing.md#webview2-offline-bundles) for distribution.
Fixed Version bundles need to be updated with your application; they do not
receive Evergreen updates.

### With Qt Support

For Qt-based DCC applications (Maya, Houdini, Nuke, 3ds Max):

```bash
pip install auroraview[qt]
```

This installs QtPy as a middleware layer to handle different Qt versions across DCC applications.

### Linux

Linux requires webkit2gtk system dependencies:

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

## Using uvx (No Installation)

You can run AuroraView without installing using `uvx`:

```bash
uvx auroraview --url https://example.com
```

## Development Installation

To build from source:

```bash
# Clone the repository
git clone https://github.com/try-auroraview/auroraview.git
cd auroraview

# Install Rust (if not already installed)
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# Build and install
pip install -e .
```

## Verify Installation

```python
import auroraview
print(auroraview.__version__)
```

Or using CLI:

```bash
auroraview --version
```
