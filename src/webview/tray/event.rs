//! Tray events and errors shared by every tray implementation.

/// Pointer interaction with the tray icon.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TrayEvent {
    /// Left click on the tray icon.
    Click,
    /// Left double click on the tray icon.
    DoubleClick,
}

/// Tray error types
#[derive(Debug, thiserror::Error)]
pub enum TrayError {
    #[error("Failed to load tray icon: {0}")]
    IconLoadFailed(String),
    #[error("Failed to build tray: {0}")]
    BuildFailed(String),
    #[error("Failed to build menu: {0}")]
    MenuBuildFailed(String),
    #[error("System tray requires a build with the `desktop-shell` feature")]
    Unsupported,
}
