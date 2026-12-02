//! User Events Module
//!
//! This module provides platform-agnostic user event types for WebView
//! communication across different modes (standalone, CLI, DCC embedded).
//!
//! ## Event Categories
//!
//! - **Core Events**: Common events used by all implementations
//! - **Window Events**: Window lifecycle and state changes
//! - **Plugin Events**: Plugin-related notifications

use crate::builder::ResizeDirection;

/// Low-latency native window commands dispatched from JS or internal runtime.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum WindowCommand {
    /// Close the window
    Close,
    /// Show the window
    Show,
    /// Hide the window
    Hide,
    /// Start native interactive window drag (move)
    StartDrag,
    /// Start native interactive window resize along a specific edge/corner
    StartResize(ResizeDirection),
    /// Toggle native window decorations
    SetDecorations(bool),
    /// Toggle window resizability
    SetResizable(bool),
    /// Minimize the window
    Minimize,
    /// Maximize the window
    Maximize,
    /// Unmaximize (restore) the window
    Unmaximize,
    /// Toggle maximized state
    ToggleMaximize,
}

/// Parse a window command from either canonical `command` names (`window.start_drag`,
/// `window.start_resize`, `window.close`, `window.show`, `window.hide`, `minimize`,
/// `maximize`, etc.) or legacy `__internal` action names (`drag_window`, `drag_resize_window`).
pub fn parse_window_command(action: &str, payload: &serde_json::Value) -> Option<WindowCommand> {
    match action {
        "drag_window" | "window.start_drag" | "start_drag" => Some(WindowCommand::StartDrag),
        "drag_resize_window" | "window.start_resize" | "start_resize" => {
            let dir_str = payload
                .get("direction")
                .or_else(|| payload.get("dir"))
                .and_then(|v| v.as_str())?;
            ResizeDirection::parse(dir_str).map(WindowCommand::StartResize)
        }
        "window.close" | "close_window" | "close" => Some(WindowCommand::Close),
        "window.show" | "show_window" | "show" => Some(WindowCommand::Show),
        "window.hide" | "hide_window" | "hide" => Some(WindowCommand::Hide),
        "window.minimize" | "minimize" => Some(WindowCommand::Minimize),
        "window.maximize" | "maximize" => Some(WindowCommand::Maximize),
        "window.unmaximize" | "unmaximize" => Some(WindowCommand::Unmaximize),
        "window.toggle_maximize" | "toggle_maximize" => Some(WindowCommand::ToggleMaximize),
        "window.set_decorations" => payload
            .get("decorations")
            .and_then(|v| v.as_bool())
            .map(WindowCommand::SetDecorations),
        "window.set_resizable" => payload
            .get("resizable")
            .and_then(|v| v.as_bool())
            .map(WindowCommand::SetResizable),
        _ => None,
    }
}

/// Core user event types (platform-agnostic)
///
/// These events are used for communication between threads and the WebView
/// event loop. They are the common denominator across all implementations.
#[derive(Debug, Clone)]
pub enum CoreUserEvent {
    /// Wake up the event loop to process pending messages
    ProcessMessages,

    /// Request to close the window
    CloseWindow,

    /// Plugin event to be forwarded to WebView
    PluginEvent {
        /// Event name
        event: String,
        /// JSON-encoded event data
        data: String,
    },

    /// Request to start native window drag
    DragWindow,

    /// Request to start native window edge/corner resize
    DragResizeWindow(ResizeDirection),

    /// Unified native window command
    WindowCommand(WindowCommand),
}

/// Extended user events for standalone/CLI mode
///
/// These events are specific to standalone applications and CLI packed mode,
/// not used in DCC embedded scenarios.
#[derive(Debug, Clone)]
pub enum ExtendedUserEvent {
    /// Python backend is ready, notify frontend
    /// Contains list of registered API handlers
    PythonReady { handlers: Vec<String> },

    /// Python response to be sent to WebView
    PythonResponse(String),

    /// Loading screen is ready (DOM rendered)
    LoadingScreenReady,

    /// Navigate to application (triggered by frontend)
    NavigateToApp,

    /// Page ready event (triggered when new page loads)
    PageReady,

    /// Loading screen update
    LoadingUpdate {
        progress: Option<i32>,
        text: Option<String>,
        step_id: Option<String>,
        step_text: Option<String>,
        step_status: Option<String>,
    },

    /// Backend error from Python stderr
    BackendError {
        message: String,
        /// Error source: "stderr", "startup", "crash"
        source: String,
    },

    /// Set HTML content for WebView
    SetHtml { html: String, title: Option<String> },

    /// Show error page with full diagnostics
    ShowError {
        code: u16,
        title: String,
        message: String,
        details: Option<String>,
        source: String,
    },

    /// Tray menu item clicked
    TrayMenuClick(String),

    /// Tray icon clicked
    TrayIconClick,

    /// Tray icon double-clicked
    TrayIconDoubleClick,

    /// Request to create a new child WebView window
    CreateChildWindow {
        url: String,
        width: u32,
        height: u32,
    },
}
