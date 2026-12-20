//! WebView2 runtime validation and offline bootstrap, shared by all native hosts.
//!
//! A configured Fixed Version directory is authoritative. Installing Evergreen
//! cannot repair that directory, so invalid overrides fail before installation.

use std::fs::File;
use std::io::{Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};

/// Microsoft's override for the directory containing `msedgewebview2.exe`.
pub const RUNTIME_DIR_ENV: &str = "WEBVIEW2_BROWSER_EXECUTABLE_FOLDER";
/// Optional local Evergreen bootstrapper or standalone installer.
pub const INSTALLER_ENV: &str = "AURORAVIEW_WEBVIEW2_INSTALLER";

/// Architecture of the process embedding WebView2, independent of OS bitness.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Architecture {
    /// 32-bit Intel process.
    X86,
    /// 64-bit Intel process.
    X64,
    /// Native Windows ARM64 process.
    Arm64,
}

impl Architecture {
    /// Bridge directory used by this process architecture.
    pub fn directory(self) -> &'static str {
        match self {
            Self::X86 => "x86",
            Self::X64 => "x64",
            Self::Arm64 => "arm64",
        }
    }

    fn machine(self) -> u16 {
        match self {
            Self::X86 => 0x014c,
            Self::X64 => 0x8664,
            Self::Arm64 => 0xaa64,
        }
    }

    /// Architecture of the currently running executable.
    pub fn current() -> Result<Self, RuntimeError> {
        match std::env::consts::ARCH {
            "x86" => Ok(Self::X86),
            "x86_64" => Ok(Self::X64),
            "aarch64" => Ok(Self::Arm64),
            arch => Err(RuntimeError::Unsupported(format!(
                "Unsupported WebView2 process architecture: {arch}"
            ))),
        }
    }
}

/// Actionable startup failures; a registry entry alone does not prove health.
#[derive(Debug, thiserror::Error)]
pub enum RuntimeError {
    /// Discovery confirmed that no Runtime is installed.
    #[error("Microsoft Edge WebView2 Runtime is not installed")]
    Missing,
    /// A caller established a specific missing capability or version requirement.
    #[error("WebView2 runtime {detected} requires {required}")]
    Incompatible { detected: String, required: String },
    /// A platform requirement cannot be repaired by reinstalling the Runtime.
    #[error("Unsupported Windows configuration: {0}")]
    Unsupported(String),
    /// A configured or discovered runtime is incomplete or incompatible.
    #[error("Invalid WebView2 runtime at {}: {reason}", path.display())]
    InvalidRuntime { path: PathBuf, reason: String },
    /// No usable system runtime was found.
    #[error("{0}. Provide a complete Fixed Version runtime using WEBVIEW2_BROWSER_EXECUTABLE_FOLDER, or an Evergreen installer using AURORAVIEW_WEBVIEW2_INSTALLER")]
    Unavailable(String),
    /// An installer could not finish successfully.
    #[error("WebView2 installation failed: {0}")]
    Installation(String),
    /// Keep the probe result when automatic recovery fails.
    #[error("WebView2 automatic recovery failed: {reason}; {cause}")]
    RecoveryFailed {
        cause: Box<RuntimeError>,
        reason: String,
    },
}

/// Check the required files and the bridge DLL's PE architecture without loading it.
pub fn validate_runtime_dir(path: &Path, arch: Architecture) -> Result<(), RuntimeError> {
    let invalid = |reason: String| RuntimeError::InvalidRuntime {
        path: path.to_path_buf(),
        reason,
    };
    let bridge = path
        .join("EBWebView")
        .join(arch.directory())
        .join("EmbeddedBrowserWebView.dll");
    for file in [
        path.join("msedgewebview2.exe"),
        path.join("msedge.dll"),
        bridge.clone(),
    ] {
        if !file.is_file() {
            return Err(invalid(format!("missing required file {}", file.display())));
        }
    }

    let machine = read_machine(&bridge)
        .map_err(|err| invalid(format!("cannot read {}: {err}", bridge.display())))?;
    if machine != arch.machine() {
        return Err(invalid(format!(
            "{} has PE machine 0x{machine:04x}; the {} process requires 0x{:04x}",
            bridge.display(),
            arch.directory(),
            arch.machine()
        )));
    }
    Ok(())
}

fn read_machine(path: &Path) -> std::io::Result<u16> {
    let mut file = File::open(path)?;
    let mut dos = [0_u8; 64];
    file.read_exact(&mut dos)?;
    if &dos[..2] != b"MZ" {
        return Err(std::io::Error::new(
            std::io::ErrorKind::InvalidData,
            "invalid DOS header",
        ));
    }
    let offset = u32::from_le_bytes([dos[60], dos[61], dos[62], dos[63]]);
    file.seek(SeekFrom::Start(u64::from(offset)))?;
    let mut header = [0_u8; 6];
    file.read_exact(&mut header)?;
    if &header[..4] != b"PE\0\0" {
        return Err(std::io::Error::new(
            std::io::ErrorKind::InvalidData,
            "invalid PE header",
        ));
    }
    Ok(u16::from_le_bytes([header[4], header[5]]))
}

/// Explicit paths used by the bootstrap policy. Neither path causes a download.
#[derive(Debug, Default)]
pub struct RuntimeOptions {
    /// Fixed Version runtime directory; takes precedence over system detection.
    pub directory: Option<PathBuf>,
    /// Local installer, used only when system detection fails.
    pub installer: Option<PathBuf>,
}

/// OS operations kept separate from the bootstrap policy for host integration.
pub trait RuntimeHost {
    /// Verify that the system runtime can serve the current process.
    fn check(&self) -> Result<(), RuntimeError>;
    /// Run the supplied installer synchronously with a bounded timeout.
    fn install(&self, installer: &Path) -> Result<(), RuntimeError>;
}

/// Validate an override, or install a missing system runtime and verify it again.
/// A failed post-install check is returned even when the installer reports success.
pub fn prepare(
    options: &RuntimeOptions,
    arch: Architecture,
    host: &impl RuntimeHost,
) -> Result<(), RuntimeError> {
    if let Some(directory) = &options.directory {
        return validate_runtime_dir(directory, arch);
    }
    let Err(before) = host.check() else {
        return Ok(());
    };
    if matches!(before, RuntimeError::Unsupported(_)) {
        return Err(before);
    }
    let Some(installer) = &options.installer else {
        return Err(before);
    };
    host.install(installer)
        .map_err(|error| RuntimeError::RecoveryFailed {
            cause: Box::new(before),
            reason: error.to_string(),
        })?;
    host.check().map_err(|after| RuntimeError::RecoveryFailed {
        reason: format!(
        "{} completed but the runtime is still unusable: {after}. The system installation may need repair; a complete Fixed Version bundle can bypass it",
        installer.display()
        ),
        cause: Box::new(after),
    })
}

/// Prepare WebView2 before warmup or view creation. Native Windows hosts enable
/// `webview2-runtime` (included in `wry-builder`); other builds are a no-op.
pub fn ensure() -> Result<(), RuntimeError> {
    #[cfg(all(target_os = "windows", feature = "webview2-runtime"))]
    {
        windows::ensure()
    }
    #[cfg(not(all(target_os = "windows", feature = "webview2-runtime")))]
    {
        Ok(())
    }
}

#[cfg(all(target_os = "windows", feature = "webview2-runtime"))]
mod windows;

#[cfg(all(target_os = "windows", feature = "webview2-runtime"))]
mod dialog;

mod recovery;
pub use recovery::{
    prepare_with_recovery, RecoveryAction, RecoveryDiagnostic, RecoveryKind, RecoverySession,
    RuntimeRecovery, DOWNLOAD_URL,
};

/// Explicit GUI startup entry. Embedded hosts and command-line tools should use
/// `ensure()` or `prepare_with_recovery()` with their own presentation policy.
/// `AURORAVIEW_NO_DIALOGS` suppresses the native prompt when present.
pub fn ensure_interactive() -> Result<(), RuntimeError> {
    #[cfg(all(target_os = "windows", feature = "webview2-runtime"))]
    {
        windows::ensure_interactive()
    }
    #[cfg(not(all(target_os = "windows", feature = "webview2-runtime")))]
    {
        ensure()
    }
}

/// Run the startup probe, optionally skipping the local installer for a retry.
pub fn diagnose(retry: bool) -> Result<(), RuntimeError> {
    #[cfg(all(target_os = "windows", feature = "webview2-runtime"))]
    {
        windows::diagnose(retry)
    }
    #[cfg(not(all(target_os = "windows", feature = "webview2-runtime")))]
    {
        let _ = retry;
        ensure()
    }
}
