//! Operations performed exclusively on the host's UI owner thread.

use super::Result;

/// A locally owned native view, which need not implement `Send` or `Sync`.
///
/// This is the owner-side driver, not a new backend registry. The public
/// [`super::ClientHandle`] queues work for it. Dropping the driver must release
/// the native view on this same thread.
pub trait Surface {
    /// Navigate the view to a URL.
    fn navigate(&self, url: &str) -> Result<()>;
    /// Replace the document with inline HTML.
    fn load_html(&self, html: &str) -> Result<()>;
    /// Evaluate bridge JavaScript.
    fn eval_js(&self, script: &str) -> Result<()>;
    /// Set bounds in the host's logical pixel coordinates.
    fn set_bounds(&self, x: i32, y: i32, width: u32, height: u32) -> Result<()>;
    /// Set view visibility.
    fn set_visible(&self, visible: bool) -> Result<()>;
}
