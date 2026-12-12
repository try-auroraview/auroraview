//! Thin Wry adapter; the host continues to own its window and event loop.

use std::path::PathBuf;

use raw_window_handle::HasWindowHandle;

use super::{Client, ClientBuilder, Error, FrontendAssets, Result, Surface};

/// Exactly one initial frontend source.
#[derive(Debug, Clone)]
pub enum ContentSource {
    /// A development or hosted frontend URL.
    Url(String),
    /// Inline HTML, without a filesystem asset root.
    Html(String),
    /// An HTML file, or a built directory containing `index.html`.
    Assets(PathBuf),
}

/// Native view settings; the host owns window size, title and scheduling.
#[derive(Debug, Clone)]
pub struct ViewOptions {
    /// Initial frontend content.
    pub content: ContentSource,
    /// Enable the native inspector explicitly.
    pub dev_tools: bool,
}

impl ViewOptions {
    /// Create a view configuration with the inspector disabled.
    pub fn new(content: ContentSource) -> Self {
        Self {
            content,
            dev_tools: false,
        }
    }
}

impl ClientBuilder {
    /// Build a Windows WebView2 client for a single verified HTML document.
    /// WebView2 supplies the source of each top-level web message to Wry.
    /// Child frames, popups, downloads and later navigations are disallowed.
    /// Use a fresh client rather than navigating this view to another page.
    #[cfg(windows)]
    pub fn build_fixed_assets_with<W: HasWindowHandle, S: Surface>(
        self,
        window: &W,
        assets: super::FixedAssets,
        wrap: impl FnOnce(wry::WebView) -> S,
    ) -> Result<Client<S>> {
        use std::rc::Rc;
        use wry::WebViewBuilderExtWindows;
        crate::webview2_runtime::ensure().map_err(|err| Error::Surface(err.to_string()))?;
        let location = assets.entry_url();
        let document = Rc::new(super::fixed::Document::new(assets.document_url()));
        let nav = document.clone();
        let source = document.clone();
        let ipc = self.handle();
        let lifetime = self.handle();
        let script = format!(
            "if (window.top === window && location.href === {}) {{\n{}\n}}",
            serde_json::Value::String(assets.document_url()),
            self.initialization_script()
        );
        let surface = wry::WebViewBuilder::new()
            .with_https_scheme(true)
            .with_incognito(true)
            .with_devtools(false)
            .with_default_context_menus(false)
            .with_browser_accelerator_keys(false)
            .with_general_autofill_enabled(false)
            .with_download_started_handler(|_, _| false)
            .with_new_window_req_handler(|_, _| wry::NewWindowResponse::Deny)
            .with_initialization_script(script)
            .with_navigation_handler(move |uri| nav.admit(&uri))
            .with_on_page_load_handler(move |event, uri| {
                if matches!(event, wry::PageLoadEvent::Started) && !document.started(&uri) {
                    let _ = lifetime.close();
                }
            })
            .with_ipc_handler(move |request| {
                if request.body().len() <= 2 * 1024 * 1024
                    && source.accepts(&request.uri().to_string())
                {
                    let _ = ipc.receive(request.body());
                }
            })
            .with_custom_protocol("auroraview".into(), move |_, request| {
                assets.response(request)
            })
            .with_url(location)
            .build(window)
            .map_err(native_error)?;
        self.attach(wrap(surface))
    }

    /// Build a real Wry view in an existing native window. The caller must
    /// continue driving that window's UI event loop and call `dispatch()`.
    pub fn build<W: HasWindowHandle>(
        self,
        window: &W,
        options: ViewOptions,
    ) -> Result<Client<wry::WebView>> {
        self.build_with(window, options, std::convert::identity)
    }

    /// Build the same native view and wrap it in a host-specific surface.
    /// This keeps asset serving and bridge initialization in Core while the
    /// host can coordinate viewport operations with its parent window.
    pub fn build_with<W: HasWindowHandle, S: Surface>(
        self,
        window: &W,
        options: ViewOptions,
        wrap: impl FnOnce(wry::WebView) -> S,
    ) -> Result<Client<S>> {
        crate::webview2_runtime::ensure().map_err(|err| Error::Surface(err.to_string()))?;
        let ipc = self.handle();
        let navigation = self.handle();
        let mut builder = wry::WebViewBuilder::new()
            .with_devtools(options.dev_tools)
            .with_initialization_script(self.initialization_script())
            .with_ipc_handler(move |request| {
                if let Err(error) = ipc.receive(request.body()) {
                    tracing::warn!(%error, "Client IPC admission failed");
                }
            })
            .with_on_page_load_handler(move |event, _| {
                if matches!(event, wry::PageLoadEvent::Started) {
                    let _ = navigation.navigation_started();
                }
            });
        builder = match options.content {
            ContentSource::Url(url) => {
                url::Url::parse(&url).map_err(|_| Error::InvalidInput("url"))?;
                builder.with_url(url)
            }
            ContentSource::Html(html) => builder.with_html(html),
            ContentSource::Assets(source) => {
                let root = FrontendAssets::open(&source)?;
                let url = root.entry_url().to_string();
                builder
                    .with_custom_protocol("auroraview".into(), move |_, request| {
                        root.response(request)
                    })
                    .with_url(url)
            }
        };
        let surface = builder.build(window).map_err(native_error)?;
        self.attach(wrap(surface))
    }
}

fn native_error(error: wry::Error) -> Error {
    Error::Surface(error.to_string())
}

impl Surface for wry::WebView {
    fn navigate(&self, url: &str) -> Result<()> {
        self.load_url(url).map_err(native_error)
    }
    fn load_html(&self, html: &str) -> Result<()> {
        self.load_html(html).map_err(native_error)
    }
    fn eval_js(&self, script: &str) -> Result<()> {
        self.evaluate_script(script).map_err(native_error)
    }
    fn set_bounds(&self, x: i32, y: i32, width: u32, height: u32) -> Result<()> {
        self.set_bounds(wry::Rect {
            position: wry::dpi::LogicalPosition::new(f64::from(x), f64::from(y)).into(),
            size: wry::dpi::LogicalSize::new(f64::from(width), f64::from(height)).into(),
        })
        .map_err(native_error)
    }
    fn set_visible(&self, visible: bool) -> Result<()> {
        self.set_visible(visible).map_err(native_error)
    }
}
