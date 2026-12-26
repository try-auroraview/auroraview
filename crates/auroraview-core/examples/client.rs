//! A native Rust application using Core's existing frontend bridge.

#[path = "client/companion.rs"]
mod companion;

use auroraview_core::client::{ClientBuilder, ContentSource, ViewOptions};
use serde_json::json;
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::window::WindowBuilder;

#[derive(Clone, Debug)]
enum UserEvent {
    Dispatch,
    Complete,
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args_os().skip(1);
    let first = args.next();
    let companion_mode = first.as_deref() == Some(std::ffi::OsStr::new("--companion"));
    let (source, title) = if companion_mode {
        let root = args.next().ok_or("Expected a local frontend directory")?;
        (
            ContentSource::Assets(root.into()),
            "AuroraView Host Inspector",
        )
    } else {
        let content = first
            .map(|path| ContentSource::Assets(path.into()))
            .unwrap_or_else(|| ContentSource::Html(include_str!("client.html").into()));
        (content, "AuroraView Rust Client")
    };
    let event_loop = EventLoopBuilder::<UserEvent>::with_user_event().build();
    let mut window = WindowBuilder::new().with_title(title);
    if companion_mode {
        window = window
            .with_inner_size(tao::dpi::LogicalSize::new(432.0, 560.0))
            .with_min_inner_size(tao::dpi::LogicalSize::new(320.0, 400.0));
    }
    let window = window.build(&event_loop)?;
    let wake = event_loop.create_proxy();
    let mut client = ClientBuilder::new(move || {
        let _ = wake.send_event(UserEvent::Dispatch);
    })
    .build(&window, ViewOptions::new(source))?;
    if companion_mode {
        companion::bind(&mut client)?;
    } else {
        client.bind("api.ping", |params, reply| {
            std::thread::spawn(move || {
                let _ = reply.resolve(json!({"runtime":"rust", "params":params}));
            });
        })?;
        let exit = event_loop.create_proxy();
        client.on("client.result", move |value| {
            if let Ok(path) = std::env::var("AURORAVIEW_CLIENT_RECEIPT") {
                if std::fs::write(path, value.to_string()).is_ok() {
                    let _ = exit.send_event(UserEvent::Complete);
                }
            }
        })?;
    }
    event_loop.run(move |event, _, flow| {
        *flow = client
            .next_deadline()
            .map(ControlFlow::WaitUntil)
            .unwrap_or(ControlFlow::Wait);
        match event {
            Event::WindowEvent {
                event: WindowEvent::Resized(size),
                ..
            } => {
                let size = size.to_logical::<u32>(window.scale_factor());
                if size.width > 0 && size.height > 0 {
                    if let Ok(operation) = client.handle().set_bounds(0, 0, size.width, size.height)
                    {
                        drop(operation);
                    }
                }
            }
            Event::UserEvent(UserEvent::Complete)
            | Event::WindowEvent {
                event: WindowEvent::CloseRequested,
                ..
            } => {
                let _ = client.close();
                *flow = ControlFlow::Exit;
            }
            Event::UserEvent(UserEvent::Dispatch)
            | Event::MainEventsCleared
            | Event::NewEvents(_) => {
                if let Err(error) = client.dispatch() {
                    eprintln!("{error}");
                }
            }
            _ => {}
        }
        // A dispatched RPC may have introduced a new deadline.
        if !matches!(*flow, ControlFlow::Exit) {
            *flow = client
                .next_deadline()
                .map(ControlFlow::WaitUntil)
                .unwrap_or(ControlFlow::Wait);
        }
    });
}
