//! Host-owned diagnostics and one recovery conversation per launch.

use std::sync::atomic::{AtomicBool, Ordering};

use super::{
    prepare, validate_runtime_dir, Architecture, RuntimeError, RuntimeHost, RuntimeOptions,
};

/// Official Microsoft Runtime page, shared by open-link and clipboard actions.
pub const DOWNLOAD_URL: &str =
    "https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download";

/// Only report what a probe can establish; discovery failure is not absence.
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum RecoveryKind {
    Missing,
    Inconclusive,
    Damaged,
    Incompatible,
    Unsupported,
}

/// A host can serialize this diagnostic and render it without a working WebView.
#[derive(Debug, Clone, serde::Serialize)]
pub struct RecoveryDiagnostic {
    pub kind: RecoveryKind,
    pub guidance: String,
    pub detail: String,
    pub download_url: &'static str,
    pub fixed_version: bool,
}

impl RecoveryDiagnostic {
    pub fn new(error: &RuntimeError, fixed_version: bool) -> Self {
        let cause = match error {
            RuntimeError::RecoveryFailed { cause, .. } => cause.as_ref(),
            other => other,
        };
        let (kind, guidance) = match cause {
            RuntimeError::Missing => (RecoveryKind::Missing,
                "This tool needs Microsoft Edge WebView2 Runtime to display its window. Install the Runtime from Microsoft, then choose Retry. If this computer is offline, ask your administrator for the Evergreen Standalone Installer."),
            RuntimeError::InvalidRuntime { .. } if fixed_version => (RecoveryKind::Damaged,
                "The selected Fixed Version WebView2 bundle is incomplete, damaged, or has the wrong process architecture. Repair or replace that bundle, then choose Retry. The selected override will be preserved; installing Evergreen cannot repair it."),
            RuntimeError::InvalidRuntime { .. } => (RecoveryKind::Damaged,
                "The WebView2 Runtime is damaged or has the wrong process architecture. Repair the Runtime or ask your administrator for the matching Evergreen Standalone Installer, then choose Retry."),
            RuntimeError::Incompatible { .. } => (RecoveryKind::Incompatible,
                "The detected WebView2 Runtime cannot provide a required version or capability. See the detected and required details below. Update the selected Runtime or contact your administrator, then choose Retry."),
            RuntimeError::Unsupported(_) => (RecoveryKind::Unsupported,
                "This Windows configuration cannot support the required WebView2 feature. Contact your administrator about the platform requirement below. Reinstalling the Runtime repeatedly will not resolve it."),
            _ => (RecoveryKind::Inconclusive,
                "WebView2 Runtime availability could not be established. This does not confirm that the Runtime is missing. Check the diagnostic below or contact your administrator before repairing the Runtime, then choose Retry."),
        };
        Self {
            kind,
            guidance: format!("{guidance}\n\nRetry rechecks availability. If Windows or your host requires a restart after repair, save your work before closing the host."),
            detail: error.to_string(),
            download_url: DOWNLOAD_URL,
            fixed_version,
        }
    }
}

/// Open and copy actions are handled by the presenter without closing its UI.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RecoveryAction {
    Retry,
    Cancel,
}

/// Embedded hosts may provide their own UI, or suppress it by returning Cancel.
pub trait RuntimeRecovery {
    fn present(&self, diagnostic: &RecoveryDiagnostic) -> RecoveryAction;
}

/// Reuse for every probe in a launch. Claims remain set after cancellation to
/// prevent duplicate prompts, including concurrent and reentrant calls.
#[derive(Debug, Default)]
pub struct RecoverySession(AtomicBool);

impl RecoverySession {
    pub const fn new() -> Self {
        Self(AtomicBool::new(false))
    }
}

/// Run existing offline recovery first, then optionally ask the host for help.
/// Retry probes again without rerunning the installer or altering an override.
pub fn prepare_with_recovery(
    options: &RuntimeOptions,
    arch: Architecture,
    host: &impl RuntimeHost,
    interactive: bool,
    session: &RecoverySession,
    presenter: &impl RuntimeRecovery,
) -> Result<(), RuntimeError> {
    session.recover(
        prepare(options, arch, host),
        options.directory.is_some(),
        interactive,
        presenter,
        || match &options.directory {
            Some(directory) => validate_runtime_dir(directory, arch),
            None => host.check(),
        },
    )
}

impl RecoverySession {
    pub(super) fn recover(
        &self,
        result: Result<(), RuntimeError>,
        fixed_version: bool,
        interactive: bool,
        presenter: &impl RuntimeRecovery,
        mut probe: impl FnMut() -> Result<(), RuntimeError>,
    ) -> Result<(), RuntimeError> {
        let mut error = match result {
            Ok(()) => return Ok(()),
            Err(error) => error,
        };
        if !interactive || self.0.swap(true, Ordering::AcqRel) {
            return Err(error);
        }
        loop {
            let diagnostic = RecoveryDiagnostic::new(&error, fixed_version);
            if presenter.present(&diagnostic) == RecoveryAction::Cancel {
                return Err(error);
            }
            match probe() {
                Ok(()) => return Ok(()),
                Err(after) => error = after,
            }
        }
    }
}
