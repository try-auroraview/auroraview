//! Native controls for AuroraView-owned standalone windows.
//!
//! Keep the native frame until the document acknowledges a visible toolbar.
//! Embedded hosts, transparent overlays and app-provided frames stay in control.

use serde_json::{json, Value};
use tao::window::{ResizeDirection, Window};

const SCRIPT: &str = include_str!("window_chrome/toolbar.js");
const STYLE: &str = include_str!("window_chrome/toolbar.css");

/// The OS frame is an explicit compatibility option for desktop launchers.
pub fn enabled() -> bool {
    !matches!(
        std::env::var("AURORAVIEW_WINDOW_FRAME").as_deref(),
        Ok("native" | "system")
    )
}

/// Decode only commands from the local application origin. Blank origins
/// are used by WebView2 for a locally supplied HTML string.
pub fn decode(body: &str, host: Option<&str>) -> Option<Action> {
    if body.len() > 512 || !body.contains("window.") {
        return None;
    }
    let message: Value = serde_json::from_str(body).ok()?;
    let action = Action::from_message(&message)?;
    if matches!(action, Action::Native)
        || matches!(host, None | Some("localhost" | "auroraview.localhost"))
    {
        Some(action)
    } else {
        None
    }
}

/// Generate the same isolated toolbar for the packed and Python launchers.
pub fn initialization_script(title: &str, resizable: bool) -> String {
    let config = json!({ "title": title, "resizable": resizable });
    SCRIPT
        .replace(
            "__AURORA_FRAME_STYLE__",
            &Value::String(STYLE.into()).to_string(),
        )
        .replace("__AURORA_FRAME_CONFIG__", &config.to_string())
}

/// The only operations the toolbar may request. No window identifiers cross IPC.
#[derive(Debug, Clone, Copy)]
pub enum Action {
    /// The title bar is mounted and has a non-zero height.
    Ready,
    /// The new document requests ordinary system decorations.
    Native,
    /// Minimize the current top-level window.
    Minimize,
    /// Toggle maximize when permitted by the host.
    ToggleMaximize,
    /// Enter the operating system's move loop.
    Drag,
    /// Start a native resize at the selected edge.
    Resize(ResizeDirection),
    /// Use the host's existing close and shutdown path.
    Close,
}

impl Action {
    /// Decode the command envelope used by the public Web SDK.
    pub fn from_message(message: &Value) -> Option<Self> {
        if message.get("type")?.as_str()? != "command" {
            return None;
        }
        Some(match message.get("cmd")?.as_str()? {
            "window.chrome_ready" => Self::Ready,
            "window.chrome_native" => Self::Native,
            "window.close" => Self::Close,
            "window.minimize" => Self::Minimize,
            "window.toggle_maximize" => Self::ToggleMaximize,
            "window.start_drag" => Self::Drag,
            "window.start_resize" => {
                Self::Resize(match message.get("payload")?.get("direction")?.as_str()? {
                    "n" => ResizeDirection::North,
                    "ne" => ResizeDirection::NorthEast,
                    "e" => ResizeDirection::East,
                    "se" => ResizeDirection::SouthEast,
                    "s" => ResizeDirection::South,
                    "sw" => ResizeDirection::SouthWest,
                    "w" => ResizeDirection::West,
                    "nw" => ResizeDirection::NorthWest,
                    _ => return None,
                })
            }
            _ => return None,
        })
    }

    /// Perform a non-closing action on the thread that owns the native window.
    pub fn apply(self, window: &Window) -> Result<(), tao::error::ExternalError> {
        match self {
            Self::Ready if window.is_decorated() => window.set_decorations(false),
            Self::Native if !window.is_decorated() => window.set_decorations(true),
            Self::Minimize => window.set_minimized(true),
            Self::ToggleMaximize if window.is_resizable() && window.is_maximizable() => {
                window.set_maximized(!window.is_maximized());
            }
            Self::Drag if window.fullscreen().is_none() => window.drag_window()?,
            Self::Resize(edge) if window.is_resizable() && !window.is_maximized() => {
                window.drag_resize_window(edge)?;
            }
            _ => {}
        }
        Ok(())
    }
}

/// Report actual state following native resize and maximize notifications.
pub fn state_script(maximized: bool) -> String {
    format!("window.auroraview && window.auroraview.trigger('window:chrome', {{maximized:{maximized}}});")
}
