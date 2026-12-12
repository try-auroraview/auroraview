use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::{Error, Result};

/// Exactly one initial frontend source.
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(tag = "kind", content = "value", rename_all = "snake_case")]
pub enum Content {
    /// An absolute frontend URL.
    Url(String),
    /// An inline HTML document.
    Html(String),
    /// A built frontend directory or an HTML file.
    Assets(String),
    /// Single top-level HTML entry plus an immutable list of relative files.
    /// The host is responsible for verifying their provenance before launch.
    FixedAssets {
        entry: String,
        resources: Vec<String>,
    },
}

fn title() -> String {
    "AuroraView".into()
}
fn width() -> u32 {
    960
}
fn height() -> u32 {
    640
}
fn visible() -> bool {
    true
}
fn timeout() -> u32 {
    30_000
}

/// Standalone window configuration. Bindings are installed before dispatch.
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Config {
    /// Initial frontend source.
    pub content: Content,
    /// Native window title.
    #[serde(default = "title")]
    pub title: String,
    /// Logical window width.
    #[serde(default = "width")]
    pub width: u32,
    /// Logical window height.
    #[serde(default = "height")]
    pub height: u32,
    /// Whether the standalone window starts visible.
    #[serde(default = "visible")]
    pub visible: bool,
    /// Whether to enable the native inspector.
    #[serde(default)]
    pub dev_tools: bool,
    /// Maximum lifetime of a frontend API request.
    #[serde(default = "timeout")]
    pub call_timeout_ms: u32,
    /// Initial frontend API names.
    #[serde(default)]
    pub bindings: Vec<String>,
    /// Initial frontend event subscriptions.
    #[serde(default)]
    pub events: Vec<String>,
}

impl Config {
    /// Validate resource limits before starting a native thread.
    pub fn validate(&self) -> Result<()> {
        if self.width == 0 || self.height == 0 || self.width > 16_384 || self.height > 16_384 {
            return Err(Error::InvalidArgument("window dimensions".into()));
        }
        if self.call_timeout_ms == 0 || self.call_timeout_ms > 300_000 {
            return Err(Error::InvalidArgument("call_timeout_ms".into()));
        }
        if self.bindings.len() > 256 || self.events.len() > 256 {
            return Err(Error::Busy);
        }
        if let Content::FixedAssets { entry, resources } = &self.content {
            if self.dev_tools || entry.is_empty() || resources.len() > 512 {
                return Err(Error::InvalidArgument("invalid fixed asset window".into()));
            }
        }
        for name in self.bindings.iter().chain(&self.events) {
            validate_name(name)?;
        }
        Ok(())
    }
}

/// A command submitted to the owner thread. Payloads use JSON, as in Core.
#[derive(Debug, Deserialize, Serialize)]
#[serde(tag = "command", rename_all = "snake_case", deny_unknown_fields)]
pub enum Request {
    /// Navigate to an absolute URL.
    Navigate { url: String },
    /// Replace the current HTML document.
    LoadHtml { html: String },
    /// Send a frontend event.
    Emit { event: String, data: Value },
    /// Resize the standalone window in logical pixels.
    SetSize { width: u32, height: u32 },
    /// Show or hide the standalone window.
    SetVisible { visible: bool },
    /// Forward frontend calls with this method name to the event stream.
    Bind { method: String },
    /// Stop forwarding a method.
    Unbind { method: String },
    /// Forward a frontend event to the event stream.
    On { event: String },
    /// Stop forwarding an event.
    Off { event: String },
    /// Resolve a single frontend call.
    Resolve {
        #[serde(deserialize_with = "reply_id")]
        id: u64,
        value: Value,
    },
    /// Reject a single frontend call.
    Reject {
        #[serde(deserialize_with = "reply_id")]
        id: u64,
        code: String,
        message: String,
    },
    /// Close the renderer and its standalone window.
    Close,
}

fn reply_id<'de, D: serde::Deserializer<'de>>(
    deserializer: D,
) -> std::result::Result<u64, D::Error> {
    #[derive(Deserialize)]
    #[serde(untagged)]
    enum Id {
        Number(u64),
        Text(String),
    }
    match Id::deserialize(deserializer)? {
        Id::Number(value) => Ok(value),
        Id::Text(value) => value.parse().map_err(serde::de::Error::custom),
    }
}

pub(crate) fn validate_name(name: &str) -> Result<()> {
    if name.trim().is_empty() || name.contains('\0') {
        Err(Error::InvalidArgument("empty or invalid name".into()))
    } else {
        Ok(())
    }
}
