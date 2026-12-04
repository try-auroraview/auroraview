//! Tray stand-in used when the `desktop-shell` feature is disabled.

use std::path::PathBuf;

use super::{TrayError, TrayEvent};
use crate::webview::config::TrayConfig;

/// System tray manager that cannot create a tray.
pub struct TrayManager;

impl TrayManager {
    /// Succeeds only for a disabled tray configuration.
    pub fn new(config: &TrayConfig, _window_icon: Option<&PathBuf>) -> Result<Self, TrayError> {
        if config.enabled {
            Err(TrayError::Unsupported)
        } else {
            Ok(Self)
        }
    }

    /// Always `false`: there is no tray icon.
    pub fn is_enabled(&self) -> bool {
        false
    }

    /// Never yields an event.
    pub fn poll_tray_event(&self) -> Option<TrayEvent> {
        None
    }

    /// Never yields a menu item.
    pub fn poll_menu_event(&self) -> Option<String> {
        None
    }
}
