# Standalone client

This example packages the web UI, Python backend and Python interpreter into one
client executable. Windows requires the Microsoft WebView2 runtime. End users do
not need a Python installation, the AuroraView source checkout or build tools.

Obtain `auroraview-cli` from an official AuroraView release, then build:

```powershell
vx just pack-tool --runtime path/to/auroraview-cli.exe --config examples/standalone_client/auroraview.pack.toml
```

`auroraview-pack` is a console build tool; `--runtime` must point to the actual
client runtime. The original `auroraview-cli pack` command remains supported.

Copy `target/standalone-client/auroraview-client.exe` to a different directory and
launch it. Click **Check Python connection** to call the packaged backend, or run:

```powershell
./auroraview-client.exe run ping --name smoke
```

The Python path in the result must point to the extracted application runtime.
Network access is needed while building to fetch the interpreter and the pinned
AuroraView wheel; the resulting application can run offline.
