# WebView2 startup recovery on Windows

Packed GUI applications and the tab browser show a native recovery prompt if
existing Runtime validation and configured offline recovery fail. The prompt
offers **Open Microsoft download page**, **Copy link**, **Retry**, and **Cancel**.
Opening or copying the link keeps the prompt open. Retry checks availability
again without rerunning an installer. Cancel returns the startup error.

The download action opens Microsoft's
[WebView2 Runtime page](https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download).
It does not download or execute an installer. Offline computers can use the
Evergreen Standalone Installer supplied by an administrator. Installing the Edge
browser is not the recovery action.

Diagnostics distinguish confirmed absence from inconclusive discovery, damaged
or wrong-architecture bundles, a known version or capability requirement, and
unsupported Windows configurations. No arbitrary minimum Runtime version is
enforced. A successful probe remains silent, including for older runtimes.
Existing Fixed Version overrides remain authoritative. Repair or replace that
bundle rather than installing an unrelated Evergreen Runtime.

## Embedded hosts and unattended execution

Background warmup, CLI execution and embedded creation use the silent `ensure()`
entry. Native dialogs require an explicit `ensure_interactive()` call on an
interactive Windows desktop. Set `AURORAVIEW_NO_DIALOGS` to suppress default
dialogs, including when launching a packed GUI application from automation.
Repeated probes in the same launch do not repeat a cancelled recovery prompt.

Python hosts can present the shared diagnostic in their own Qt or native UI:

```python
from auroraview.webview2 import startup_diagnostic

diagnostic = startup_diagnostic()
if diagnostic is not None:
    # Render guidance, detail and download_url using the host's own UI.
    print(diagnostic["guidance"])
    print(diagnostic["detail"])
    print(diagnostic["download_url"])
```

Call `startup_diagnostic(retry=True)` when the user chooses Retry. It returns
`None` when ready and never shows a default dialog. Windows builds expose this
diagnostic API by default. The retry path only probes and does not run the
installer again; the first call may use an existing configured local installer.
This API does not add a network download.

Rust hosts can use `RecoveryDiagnostic::new()` with the returned `RuntimeError`,
or implement `RuntimeRecovery` and call `prepare_with_recovery()` with a shared
`RecoverySession`. Returning `Cancel` suppresses default presentation. Version
or capability requirements established by a host can be represented with
`RuntimeError::Incompatible`; platform requirements use `RuntimeError::Unsupported`.
Unknown discovery errors must not be reported as confirmed absence.

Retry does not restart a host or discard work. If an installer or host requires
a restart, save work before closing the host; the prompt includes this reminder.

## Native diagnostic harness

Build the minimal preflight example with `vx just build-webview2-recovery`. It
uses the normal Runtime environment and creates no WebView. Healthy installations
exit silently. This harness can be used to inspect the native recovery prompt
with a deliberately invalid process-local Fixed Version override, without
changing the user's persistent configuration.
Use `runtime_recovery --runtime-dir unavailable-runtime` to select a deliberately
missing bundle for that process only.
