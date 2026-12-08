# Static client: HTML and JavaScript only

A single HTML file with inline CSS/JavaScript can be packaged directly:

```powershell
vx just pack-tool --runtime path/to/auroraview-cli.exe --frontend examples/static_client/index.html --output static-notes
```

With the standalone packager:

```powershell
auroraview-pack --runtime ./auroraview-cli.exe --frontend ./index.html --output static-notes
```

For a built React/Vue/Vite application, use `--frontend ./dist` with an
`index.html` at its root; CSS, JavaScript and other assets are bundled with it.
A single-file entry must inline its assets. No Python interpreter or package
installation is performed. Local storage, calculations and ordinary browser APIs
work in JavaScript; add a Python backend only when native business logic needs it.
Windows clients require WebView2. The packaging tool and client runtime are separate
executables, so users need neither Rust nor Python to build from downloaded binaries.
