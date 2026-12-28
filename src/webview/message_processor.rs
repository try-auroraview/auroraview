//! Message processing utilities for WebView
//!
//! This module provides a unified message processor used by both
//! `process_events()` and `process_ipc_only()` in `webview_inner.rs`.

use crate::ipc::WebViewMessage;
use crate::webview::js_assets;
use std::sync::{Arc, Mutex};
use wry::WebView as WryWebView;

/// Process a single WebView message
///
/// This is the unified message handler used by both `process_events()` and
/// `process_ipc_only()`. It handles all message types consistently.
///
/// # Arguments
/// * `webview` - Reference to the locked WebView
/// * `message` - The message to process
/// * `context` - A string identifying the caller (for logging)
// Used by `process_message_queue` below
#[allow(dead_code)]
pub fn process_message(webview: &WryWebView, message: WebViewMessage, context: &str) {
    match message {
        WebViewMessage::EvalJs(script) => {
            tracing::debug!("[{}] Processing EvalJs: {}", context, script);
            if let Err(e) = webview.evaluate_script(&script) {
                tracing::error!("[{}] Failed to execute JavaScript: {}", context, e);
            }
        }
        WebViewMessage::EmitEvent { event_name, data } => {
            tracing::debug!(
                "[OK] [{}] Emitting event: {} with data: {}",
                context,
                event_name,
                data
            );
            // JSON is already valid JavaScript literal, no escaping needed
            let json_str = data.to_string();
            let script = js_assets::build_emit_event_script(&event_name, &json_str);
            if let Err(e) = webview.evaluate_script(&script) {
                tracing::error!("[{}] Failed to emit event: {}", context, e);
            } else {
                tracing::debug!("[OK] [{}] Event emitted successfully", context);
            }
        }
        WebViewMessage::LoadUrl(url) => {
            // Use native WebView load_url() instead of JavaScript window.location.href
            // This is more reliable, especially after splash screen loading
            tracing::info!("[{}] Loading URL via native API: {}", context, url);
            if let Err(e) = webview.load_url(&url) {
                tracing::error!("[{}] Failed to load URL: {}", context, e);
            }
        }
        WebViewMessage::LoadHtml(html) => {
            tracing::debug!("[{}] Processing LoadHtml ({} bytes)", context, html.len());
            if let Err(e) = webview.load_html(&html) {
                tracing::error!("[{}] Failed to load HTML: {}", context, e);
            }
        }
        WebViewMessage::WindowEvent { event_type, data } => {
            let event_name = event_type.as_str();
            // JSON is already valid JavaScript literal, no escaping needed
            let json_str = data.to_string();
            let script = js_assets::build_emit_event_script(event_name, &json_str);
            tracing::debug!(
                "[WINDOW_EVENT] [{}] Emitting window event: {}",
                context,
                event_name
            );
            if let Err(e) = webview.evaluate_script(&script) {
                tracing::error!("[{}] Failed to emit window event: {}", context, e);
            }
        }
        WebViewMessage::SetVisible(_) => {
            // SetVisible is handled at window level, not in message processing
        }
        WebViewMessage::EvalJsAsync {
            script,
            callback_id,
        } => {
            let async_script = js_assets::build_eval_js_async_script(&script, callback_id);
            if let Err(e) = webview.evaluate_script(&async_script) {
                tracing::error!(
                    "[{}] Failed to execute async JavaScript (id={}): {}",
                    context,
                    callback_id,
                    e
                );
            }
        }
        WebViewMessage::Reload => {
            if let Err(e) = webview.evaluate_script("location.reload()") {
                tracing::error!("[{}] Failed to reload: {}", context, e);
            }
        }
        WebViewMessage::StopLoading => {
            if let Err(e) = webview.evaluate_script("window.stop()") {
                tracing::error!("[{}] Failed to stop loading: {}", context, e);
            }
        }
        WebViewMessage::Close => {
            // Close is handled at event loop level, not in message processing
            tracing::debug!(
                "[{}] Close message received (handled at event loop level)",
                context
            );
        }
    }
}

/// Drain coalesced messages from `message_queue` and dispatch them to `webview`,
/// merging consecutive `EmitEvent` / `WindowEvent` entries into a single JS batch call.
///
/// `on_control` is invoked for `SetVisible` and `Close` control messages so callers
/// (event loop vs embedded host) can act on the window/lifecycle.
pub fn drain_and_dispatch_with<F>(
    message_queue: &crate::ipc::MessageQueue,
    webview: &WryWebView,
    context: &str,
    native_load_url: bool,
    mut on_control: F,
) -> usize
where
    F: FnMut(&WebViewMessage),
{
    let messages = message_queue.drain_coalesced();
    let total = messages.len();
    if total == 0 {
        return 0;
    }

    let mut pending_events: Vec<(String, serde_json::Value)> = Vec::new();

    let flush_events = |events: &mut Vec<(String, serde_json::Value)>| {
        if events.is_empty() {
            return;
        }
        let script = js_assets::build_emit_batch_script(events);
        if !script.is_empty() {
            if let Err(e) = webview.evaluate_script(&script) {
                tracing::error!(
                    "[{}] Failed to emit event batch ({}): {}",
                    context,
                    events.len(),
                    e
                );
            }
        }
        events.clear();
    };

    for message in messages {
        match message {
            WebViewMessage::EmitEvent { event_name, data } => {
                pending_events.push((event_name, data));
            }
            WebViewMessage::WindowEvent { event_type, data } => {
                pending_events.push((event_type.as_str().to_string(), data));
            }
            WebViewMessage::LoadUrl(url) => {
                flush_events(&mut pending_events);
                if native_load_url {
                    if let Err(e) = webview.load_url(&url) {
                        tracing::error!("[{}] Failed to load URL: {}", context, e);
                    }
                } else {
                    let script = js_assets::build_load_url_script(&url);
                    if let Err(e) = webview.evaluate_script(&script) {
                        tracing::error!("[{}] Failed to load URL: {}", context, e);
                    }
                }
            }
            other => {
                flush_events(&mut pending_events);
                on_control(&other);
                process_message(webview, other, context);
            }
        }
    }

    flush_events(&mut pending_events);
    total
}

/// Process all messages in a queue using the unified handler.
///
/// Returns `(processed_count, close_requested)`.
///
/// Note: `WebViewMessage::Close` is a *control* message. We don't execute any JS
/// here, but we do surface it to the caller so mode-specific code (event loop,
/// embedded/Qt host, etc.) can perform the correct shutdown.
// Used by `webview_inner.rs` process_events() and process_ipc_only()
#[allow(dead_code)]
pub fn process_message_queue(
    webview: &Arc<Mutex<WryWebView>>,
    message_queue: &crate::ipc::MessageQueue,
    context: &str,
) -> (usize, bool) {
    if let Ok(webview_guard) = webview.lock() {
        let mut close_requested = false;
        let count =
            drain_and_dispatch_with(message_queue, &webview_guard, context, true, |message| {
                if matches!(message, WebViewMessage::Close) {
                    close_requested = true;
                }
            });

        if count > 0 {
            tracing::debug!("[{}] processed {} messages from queue", context, count);
        } else {
            tracing::trace!("[{}] no messages in queue", context);
        }

        (count, close_requested)
    } else {
        tracing::error!("[{}] failed to lock WebView", context);
        (0, false)
    }
}
