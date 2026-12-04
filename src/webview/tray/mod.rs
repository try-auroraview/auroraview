//! System tray support for desktop mode.
//!
//! The native implementation is built on `tray-icon` and is compiled in through
//! the `desktop-shell` feature. Without it, [`TrayManager`] reports
//! [`TrayError::Unsupported`] so callers fail explicitly instead of silently
//! losing the tray.

mod event;
#[cfg(feature = "desktop-shell")]
mod native;
#[cfg(not(feature = "desktop-shell"))]
mod unsupported;

pub use event::{TrayError, TrayEvent};
#[cfg(feature = "desktop-shell")]
pub use native::TrayManager;
#[cfg(not(feature = "desktop-shell"))]
pub use unsupported::TrayManager;
