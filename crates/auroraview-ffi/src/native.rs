use std::rc::Rc;
use std::sync::mpsc;
use std::time::Duration;

use auroraview_core::client::{ContentSource, FixedAssets, Surface, ViewOptions};
use tao::dpi::LogicalSize;
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::platform::run_return::EventLoopExtRunReturn;
use tao::platform::windows::EventLoopBuilderExtWindows;
use tao::window::{Window, WindowBuilder};

use crate::{Config, Content, Error, Host, Result, Session};

struct NativeSurface {
    // Drop the WebView before its parent window.
    view: wry::WebView,
    window: Rc<Window>,
}

impl Surface for NativeSurface {
    fn navigate(&self, url: &str) -> auroraview_core::client::Result<()> {
        Surface::navigate(&self.view, url)
    }
    fn load_html(&self, html: &str) -> auroraview_core::client::Result<()> {
        Surface::load_html(&self.view, html)
    }
    fn eval_js(&self, script: &str) -> auroraview_core::client::Result<()> {
        Surface::eval_js(&self.view, script)
    }
    fn set_bounds(
        &self,
        x: i32,
        y: i32,
        width: u32,
        height: u32,
    ) -> auroraview_core::client::Result<()> {
        let size = LogicalSize::new(width, height);
        if self
            .window
            .inner_size()
            .to_logical::<u32>(self.window.scale_factor())
            != size
        {
            self.window.set_inner_size(size);
        }
        Surface::set_bounds(&self.view, x, y, width, height)
    }
    fn set_visible(&self, visible: bool) -> auroraview_core::client::Result<()> {
        self.window.set_visible(visible);
        Surface::set_visible(&self.view, visible)
    }
}

pub(crate) fn start(config: Config) -> Result<Session> {
    let (ready, receiver) = mpsc::sync_channel(1);
    let thread = std::thread::Builder::new()
        .name("auroraview-ui".into())
        .spawn(move || run(config, ready))
        .map_err(|e| Error::Runtime(e.to_string()))?;
    let session =
        receiver
            .recv_timeout(Duration::from_secs(30))
            .map_err(|error| match error {
                mpsc::RecvTimeoutError::Timeout => Error::Timeout,
                mpsc::RecvTimeoutError::Disconnected => {
                    Error::Runtime("native owner exited during startup".into())
                }
            })??;
    *session.thread.lock() = Some(thread);
    Ok(session)
}

fn run(config: Config, ready: mpsc::SyncSender<Result<Session>>) {
    let initialized = (|| -> Result<_> {
        let mut builder = EventLoopBuilder::<()>::with_user_event();
        builder.with_any_thread(true);
        let event_loop = builder.build();
        let window = Rc::new(
            WindowBuilder::new()
                .with_title(&config.title)
                .with_visible(config.visible)
                .with_inner_size(LogicalSize::new(config.width, config.height))
                .build(&event_loop)
                .map_err(|e| Error::Runtime(e.to_string()))?,
        );
        let wake = event_loop.create_proxy();
        let parent = window.clone();
        let (session, host) = Host::build(
            &config,
            move || {
                let _ = wake.send_event(());
            },
            |builder| {
                let wrap = |view| NativeSurface {
                    view,
                    window: parent.clone(),
                };
                let content = match &config.content {
                    Content::Url(url) => ContentSource::Url(url.clone()),
                    Content::Html(html) => ContentSource::Html(html.clone()),
                    Content::Assets(path) => ContentSource::Assets(path.into()),
                    Content::FixedAssets { entry, resources } => {
                        let assets = FixedAssets::open(std::path::Path::new(entry), resources)?;
                        return builder.build_fixed_assets_with(&*parent, assets, wrap);
                    }
                };
                let options = ViewOptions {
                    content,
                    dev_tools: config.dev_tools,
                };
                builder.build_with(&*parent, options, wrap)
            },
        )?;
        Ok((event_loop, window, session, host))
    })();
    let (mut event_loop, window, session, mut host) = match initialized {
        Ok(value) => value,
        Err(error) => {
            let _ = ready.send(Err(error));
            return;
        }
    };
    if ready.send(Ok(session)).is_err() {
        return;
    }
    event_loop.run_return(|event, _, flow| {
        match event {
            Event::WindowEvent {
                event: WindowEvent::CloseRequested,
                ..
            } => {
                let _ = host.close();
            }
            Event::WindowEvent {
                event: WindowEvent::Resized(size),
                ..
            } => {
                let size = size.to_logical::<u32>(window.scale_factor());
                if size.width != 0 && size.height != 0 {
                    let _ = host.handle().set_bounds(0, 0, size.width, size.height);
                }
            }
            Event::UserEvent(()) | Event::MainEventsCleared | Event::NewEvents(_) => {
                if let Err(error) = host.dispatch() {
                    host.report(&error);
                }
            }
            _ => {}
        }
        *flow = if host.is_closed() {
            ControlFlow::Exit
        } else {
            host.next_deadline()
                .map(ControlFlow::WaitUntil)
                .unwrap_or(ControlFlow::Wait)
        };
    });
    let _ = host.close();
    drop(host);
    drop(window);
}
