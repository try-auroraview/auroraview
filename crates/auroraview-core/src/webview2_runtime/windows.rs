//! Windows discovery and bounded, non-elevating Evergreen installer execution.

use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use ::windows::core::{PCWSTR, PWSTR};
use webview2_com::CoTaskMemPWSTR;
use webview2_com::Microsoft::Web::WebView2::Win32::GetAvailableCoreWebView2BrowserVersionString;

use super::{
    prepare, validate_runtime_dir, Architecture, RuntimeError, RuntimeHost, RuntimeOptions,
    INSTALLER_ENV, RUNTIME_DIR_ENV,
};

static SETUP: Mutex<()> = Mutex::new(());
const INSTALL_TIMEOUT: Duration = Duration::from_secs(120);

static RECOVERY: super::RecoverySession = super::RecoverySession::new();

pub(super) fn ensure_interactive() -> Result<(), RuntimeError> {
    // Never hold SETUP across host UI: modal dialogs can reenter startup code.
    let result = ensure();
    let directory = env_path(RUNTIME_DIR_ENV);
    RECOVERY.recover(
        result,
        directory.is_some(),
        std::env::var_os("AURORAVIEW_NO_DIALOGS").is_none() && interactive_desktop(),
        &super::dialog::NativeRecovery,
        || {
            let arch = Architecture::current()?;
            match &directory {
                Some(path) => validate_runtime_dir(path, arch),
                None => WindowsHost(arch).check(),
            }
        },
    )
}

pub(super) fn diagnose(retry: bool) -> Result<(), RuntimeError> {
    let arch = Architecture::current()?;
    let options = runtime_options(arch);
    if retry {
        return match &options.directory {
            Some(directory) => validate_runtime_dir(directory, arch),
            None => WindowsHost(arch).check(),
        };
    }
    prepare(&options, arch, &WindowsHost(arch))
}

fn interactive_desktop() -> bool {
    use ::windows::Win32::Foundation::HANDLE;
    use ::windows::Win32::System::StationsAndDesktops::{
        GetProcessWindowStation, GetUserObjectInformationW, UOI_FLAGS, USEROBJECTFLAGS,
    };
    use ::windows::Win32::UI::WindowsAndMessaging::WSF_VISIBLE;
    let mut flags = USEROBJECTFLAGS::default();
    // SAFETY: the borrowed station is not closed; flags is a correctly sized
    // writable buffer. Failed metadata queries conservatively suppress UI.
    unsafe {
        let Ok(station) = GetProcessWindowStation() else {
            return false;
        };
        GetUserObjectInformationW(
            HANDLE(station.0),
            UOI_FLAGS,
            Some((&mut flags as *mut USEROBJECTFLAGS).cast()),
            std::mem::size_of::<USEROBJECTFLAGS>() as u32,
            None,
        )
        .is_ok()
            && flags.dwFlags & WSF_VISIBLE as u32 != 0
    }
}

pub(super) fn ensure() -> Result<(), RuntimeError> {
    // Serialize concurrent first views/warmup without caching failed attempts.
    let _guard = SETUP
        .lock()
        .map_err(|_| RuntimeError::Installation("runtime setup lock poisoned".into()))?;
    let arch = Architecture::current()?;
    let options = runtime_options(arch);
    prepare(&options, arch, &WindowsHost(arch))
}

fn runtime_options(arch: Architecture) -> RuntimeOptions {
    RuntimeOptions {
        directory: env_path(RUNTIME_DIR_ENV),
        installer: env_path(INSTALLER_ENV).or_else(|| {
            let name = format!(
                "MicrosoftEdgeWebView2RuntimeInstaller{}.exe",
                arch.directory().to_ascii_uppercase()
            );
            std::env::current_exe()
                .ok()?
                .parent()
                .map(|dir| dir.join(name))
                .filter(|path| path.is_file())
        }),
    }
}

fn env_path(name: &str) -> Option<PathBuf> {
    std::env::var_os(name)
        .filter(|value| !value.is_empty())
        .map(PathBuf::from)
}

struct WindowsHost(Architecture);

impl RuntimeHost for WindowsHost {
    fn check(&self) -> Result<(), RuntimeError> {
        let mut raw = PWSTR::null();
        // SAFETY: the loader writes a COM-allocated string into a valid out pointer.
        // The RAII guard frees it on both the success and failure paths.
        let result =
            unsafe { GetAvailableCoreWebView2BrowserVersionString(PCWSTR::null(), &mut raw) };
        let version = CoTaskMemPWSTR::from(raw);
        result.map_err(|err| {
            // Only the loader's explicit not-found result confirms absence.
            if err.code().0 as u32 == 0x8007_0002 {
                RuntimeError::Missing
            } else {
                RuntimeError::Unavailable(format!("WebView2 runtime discovery failed: {err}"))
            }
        })?;
        let version = version.to_string();
        if version.is_empty() {
            return Err(RuntimeError::Unavailable(
                "WebView2 discovery returned an empty version".into(),
            ));
        }

        // Validate the version selected by the loader, including the architecture-
        // specific bridge. Program Files (x86) can contain a valid x64 runtime.
        for variable in [
            "LOCALAPPDATA",
            "ProgramFiles(x86)",
            "ProgramW6432",
            "ProgramFiles",
        ] {
            if let Some(root) = env_path(variable) {
                let path = root
                    .join("Microsoft/EdgeWebView/Application")
                    .join(&version);
                if path.is_dir() {
                    return validate_runtime_dir(&path, self.0);
                }
            }
        }
        // Administrative loader overrides and preview channels can live outside
        // Evergreen's standard roots. Preserve the loader's successful discovery
        // rather than attempting an unrelated Evergreen installation.
        tracing::debug!(%version, "WebView2 discovered outside standard Evergreen directories");
        Ok(())
    }

    fn install(&self, installer: &Path) -> Result<(), RuntimeError> {
        let installer = installer.canonicalize().map_err(|err| {
            RuntimeError::Installation(format!("cannot open {}: {err}", installer.display()))
        })?;
        if !installer.is_file() {
            return Err(RuntimeError::Installation(format!(
                "{} is not a file",
                installer.display()
            )));
        }
        tracing::info!(installer = %installer.display(), "Installing WebView2 runtime");
        // Execute the exact local path without a shell, elevation or console window.
        let mut child = Command::new(&installer)
            .args(["/silent", "/install"])
            .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|err| {
                RuntimeError::Installation(format!("cannot start {}: {err}", installer.display()))
            })?;
        let start = Instant::now();
        loop {
            match child.try_wait() {
                Ok(Some(status)) if status.success() => return Ok(()),
                Ok(Some(status)) => {
                    return Err(RuntimeError::Installation(format!(
                        "{} exited with {status}",
                        installer.display()
                    )))
                }
                Ok(None) if start.elapsed() < INSTALL_TIMEOUT => {
                    std::thread::sleep(Duration::from_millis(100))
                }
                result => {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(RuntimeError::Installation(match result {
                        Err(err) => format!("cannot wait for {}: {err}", installer.display()),
                        _ => format!(
                            "{} exceeded the {} second timeout",
                            installer.display(),
                            INSTALL_TIMEOUT.as_secs()
                        ),
                    }));
                }
            }
        }
    }
}
