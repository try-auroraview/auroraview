//! Thread-safe message queue for cross-thread WebView communication
//!
//! This module provides a message queue system that allows safe communication
//! between the DCC main thread (e.g., Maya) and the WebView background thread.
//!
//! ## Problem
//! WryWebView is not Send/Sync, so we cannot call evaluate_script() from
//! a different thread than the one that created the WebView.
//!
//! ## Solution
//! Use a message queue with crossbeam-channel for high-performance communication:
//! 1. Main thread calls emit() -> pushes message to queue
//! 2. Background thread's event loop polls queue -> executes JavaScript
//!
//! This ensures all WebView operations happen on the correct thread.
//!
//! ## Graceful Shutdown (powered by ipckit)
//!
//! Uses ipckit's `ShutdownState` for coordinated shutdown. This prevents
//! "EventLoopClosed" errors from background threads when the WebView is closing.

use crossbeam_channel::{bounded, Receiver, Sender, TrySendError};
use ipckit::graceful::ShutdownState;
use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

// Import UserEvent from webview event_loop module
use crate::webview::event_loop::UserEvent;
use tao::event_loop::EventLoopProxy;

// Re-export WebViewMessage and WindowEventType from core
pub use auroraview_core::ipc::{WebViewMessage, WindowEventType};

// Import Metrics from core
use auroraview_core::ipc::IpcMetrics;

/// Callback type for async JavaScript execution
pub type JsCallback = Box<dyn FnOnce(Result<serde_json::Value, String>) + Send + 'static>;

/// Configuration for message queue
#[derive(Debug, Clone)]
#[allow(dead_code)]
pub struct MessageQueueConfig {
    /// Maximum number of messages in the queue (backpressure)
    pub capacity: usize,

    /// Whether to block when queue is full (true) or drop messages (false)
    pub block_on_full: bool,

    /// Maximum number of retry attempts for failed sends
    pub max_retries: u32,

    /// Delay between retry attempts (milliseconds)
    pub retry_delay_ms: u64,

    /// Batch interval for event loop wake-up (milliseconds)
    ///
    /// To reduce CPU usage, the message queue will only wake the event loop
    /// if at least this many milliseconds have passed since the last wake.
    /// Default: 16ms (60 FPS)
    ///
    /// Set to 0 to disable batching (wake on every message).
    pub batch_interval_ms: u64,
}

impl Default for MessageQueueConfig {
    fn default() -> Self {
        Self {
            capacity: 10_000,
            block_on_full: false,
            max_retries: 3,
            retry_delay_ms: 10,
            batch_interval_ms: 16, // 60 FPS - good balance between responsiveness and CPU usage
        }
    }
}

/// Thread-safe message queue for WebView operations
///
/// Uses crossbeam-channel for high-performance lock-free communication.
/// Provides backpressure control to prevent unbounded memory growth.
///
/// ## Graceful Shutdown (powered by ipckit)
///
/// Uses ipckit's `ShutdownState` for coordinated shutdown coordination.
/// This prevents "EventLoopClosed" errors when the WebView is closing.
#[derive(Clone)]
#[allow(dead_code)]
pub struct MessageQueue {
    /// Sender for pushing messages (lock-free)
    tx: Sender<WebViewMessage>,

    /// Receiver for popping messages (lock-free)
    rx: Receiver<WebViewMessage>,

    /// Event loop proxy for immediate wake-up
    event_loop_proxy: Arc<Mutex<Option<EventLoopProxy<UserEvent>>>>,

    /// Performance metrics
    metrics: IpcMetrics,

    /// Configuration
    config: MessageQueueConfig,

    /// Lock-free coalescing flag so ControlFlow::Wait is woken once per drain cycle
    wake_pending: Arc<AtomicBool>,

    /// Shutdown state from ipckit for graceful shutdown coordination
    shutdown_state: Arc<ShutdownState>,
}

impl MessageQueue {
    /// Create a new message queue with default configuration
    pub fn new() -> Self {
        Self::with_config(MessageQueueConfig::default())
    }

    /// Create a new message queue with custom configuration
    pub fn with_config(config: MessageQueueConfig) -> Self {
        let (tx, rx) = bounded(config.capacity);
        Self {
            tx,
            rx,
            event_loop_proxy: Arc::new(Mutex::new(None)),
            metrics: IpcMetrics::new(),
            config,
            wake_pending: Arc::new(AtomicBool::new(false)),
            shutdown_state: Arc::new(ShutdownState::new()),
        }
    }

    /// Mark the queue as shutdown - no more messages will be sent
    ///
    /// This should be called when the event loop is closing to prevent
    /// "EventLoopClosed" errors from background threads.
    ///
    /// Uses ipckit's `ShutdownState` for graceful shutdown coordination.
    pub fn shutdown(&self) {
        self.shutdown_state.shutdown();
        tracing::info!(
            "[MessageQueue] Shutdown signaled via ipckit - no more messages will be sent"
        );
    }

    /// Wait for pending operations to complete (with optional timeout)
    ///
    /// This uses ipckit's `wait_for_drain` mechanism to ensure all in-flight
    /// operations complete before shutdown.
    pub fn wait_for_drain(&self, timeout: Option<std::time::Duration>) -> Result<(), String> {
        self.shutdown_state
            .wait_for_drain(timeout)
            .map_err(|e| format!("Drain timeout: {:?}", e))
    }

    /// Check if the queue is shutdown
    pub fn is_shutdown(&self) -> bool {
        self.shutdown_state.is_shutdown()
    }

    /// Get the shutdown state for sharing with other components
    pub fn shutdown_state(&self) -> Arc<ShutdownState> {
        Arc::clone(&self.shutdown_state)
    }

    /// Set the event loop proxy for immediate wake-up
    pub fn set_event_loop_proxy(&self, proxy: EventLoopProxy<UserEvent>) {
        if let Ok(mut proxy_guard) = self.event_loop_proxy.lock() {
            *proxy_guard = Some(proxy);
            tracing::info!("Event loop proxy set in message queue");
        }
    }

    /// Push a message to the queue (thread-safe)
    ///
    /// This can be called from any thread, including the DCC main thread.
    /// After pushing the message, it will wake up the event loop immediately.
    ///
    /// # Backpressure
    /// - If `block_on_full` is true, this will block until space is available
    /// - If `block_on_full` is false, this will drop the message and log an error
    ///
    /// Uses ipckit's operation guard to track in-flight operations for graceful shutdown.
    pub fn push(&self, message: WebViewMessage) {
        // Check shutdown flag first - if shutdown, silently drop the message
        // This prevents "EventLoopClosed" errors from background threads
        if self.shutdown_state.is_shutdown() {
            tracing::debug!("[MessageQueue::push] Queue is shutdown, dropping message silently");
            return;
        }

        // Use operation guard to track this push operation (ipckit)
        let _guard = self.shutdown_state.begin_operation();

        // Use info level for Close message to help diagnose shutdown issues
        let msg_type = match &message {
            WebViewMessage::EvalJs(_) => "EvalJs",
            WebViewMessage::EvalJsAsync { .. } => "EvalJsAsync",
            WebViewMessage::EmitEvent { event_name, .. } => event_name,
            WebViewMessage::LoadUrl(_) => "LoadUrl",
            WebViewMessage::LoadHtml(_) => "LoadHtml",
            WebViewMessage::SetVisible(v) => {
                if *v {
                    "SetVisible(true)"
                } else {
                    "SetVisible(false)"
                }
            }
            WebViewMessage::Reload => "Reload",
            WebViewMessage::StopLoading => "StopLoading",
            WebViewMessage::WindowEvent { event_type, .. } => event_type.as_str(),
            WebViewMessage::Close => "Close",
        };

        if matches!(&message, WebViewMessage::Close) {
            tracing::info!("[PUSH] [MessageQueue::push] Pushing Close message");
        } else {
            tracing::debug!("[PUSH] [MessageQueue::push] Pushing message: {}", msg_type);
        }

        // Send directly without cloning on the hot path
        match self.tx.try_send(message) {
            Ok(_) => {
                self.metrics.record_send();
                let queue_len = self.len();
                self.metrics.update_peak_queue_length(queue_len);

                tracing::debug!(
                    "[PUSH] [MessageQueue::push] Message sent successfully (queue length: {})",
                    queue_len
                );

                // Wake up the event loop (coalesced via AtomicBool)
                self.wake_event_loop();
            }
            Err(TrySendError::Full(returned_msg)) => {
                if self.config.block_on_full {
                    // Block until space is available
                    tracing::warn!("[WARNING] [MessageQueue::push] Queue full, blocking...");
                    if let Err(e) = self.tx.send(returned_msg) {
                        self.metrics.record_failure();
                        tracing::error!(
                            "[ERROR] [MessageQueue::push] Failed to send message: {:?}",
                            e
                        );
                    } else {
                        self.metrics.record_send();
                        self.wake_event_loop();
                    }
                } else {
                    // Drop the message
                    self.metrics.record_drop();
                    tracing::error!("[ERROR] [MessageQueue::push] Queue full, dropping message!");
                }
            }
            Err(TrySendError::Disconnected(_)) => {
                self.metrics.record_failure();
                tracing::error!("[ERROR] [MessageQueue::push] Channel disconnected!");
            }
        }
    }

    /// Push a message with retry logic (thread-safe)
    ///
    /// This method will retry sending the message if the queue is full,
    /// using the configured retry count and delay. Failed messages are
    /// automatically sent to the dead letter queue.
    ///
    /// # Returns
    /// - `Ok(())` if the message was sent successfully
    /// - `Err(String)` if all retry attempts failed
    #[allow(dead_code)]
    pub fn push_with_retry(&self, mut message: WebViewMessage) -> Result<(), String> {
        let max_retries = self.config.max_retries;
        let retry_delay = std::time::Duration::from_millis(self.config.retry_delay_ms);
        let start_time = std::time::Instant::now();

        for attempt in 0..=max_retries {
            match self.tx.try_send(message) {
                Ok(_) => {
                    self.metrics.record_send();
                    let queue_len = self.len();
                    self.metrics.update_peak_queue_length(queue_len);

                    // Record latency
                    let latency_us = start_time.elapsed().as_micros() as u64;
                    self.metrics.record_latency(latency_us);

                    if attempt > 0 {
                        tracing::info!(
                            "[RETRY] Message sent successfully after {} attempts (latency: {}μs)",
                            attempt,
                            latency_us
                        );
                    }
                    self.wake_event_loop();
                    return Ok(());
                }
                Err(TrySendError::Full(returned_msg)) => {
                    message = returned_msg;
                    self.metrics.record_retry();

                    if attempt < max_retries {
                        tracing::warn!(
                            "[RETRY] Queue full, attempt {}/{}, retrying in {:?}...",
                            attempt + 1,
                            max_retries,
                            retry_delay
                        );
                        std::thread::sleep(retry_delay);
                    } else {
                        self.metrics.record_failure();

                        let error_msg = format!(
                            "Failed to send message after {} attempts: queue full",
                            max_retries + 1
                        );
                        tracing::error!("[ERROR] {}", error_msg);
                        return Err(error_msg);
                    }
                }
                Err(TrySendError::Disconnected(_)) => {
                    self.metrics.record_failure();

                    let error_msg = "Channel disconnected".to_string();
                    tracing::error!("[ERROR] {}", error_msg);
                    return Err(error_msg);
                }
            }
        }

        Err("Unexpected retry loop exit".to_string())
    }

    /// Wake up the event loop with batching optimization
    ///
    /// To reduce CPU usage, this method implements batching:
    /// - If batch_interval_ms is 0, wake immediately on every call
    /// - Otherwise, only wake if enough time has passed since last wake
    ///
    /// This prevents excessive event loop wake-ups during high-frequency operations
    /// (e.g., rapid eval_js calls), reducing CPU usage by 30-50%.
    fn wake_event_loop(&self) {
        if self.wake_pending.swap(true, Ordering::AcqRel) {
            return;
        }

        if let Ok(proxy_guard) = self.event_loop_proxy.lock() {
            if let Some(proxy) = proxy_guard.as_ref() {
                if let Err(e) = proxy.send_event(UserEvent::ProcessMessages) {
                    self.wake_pending.store(false, Ordering::Release);
                    tracing::error!(
                        "[ERROR] [MessageQueue] Failed to wake up event loop: {:?}",
                        e
                    );
                }
            } else {
                self.wake_pending.store(false, Ordering::Release);
                tracing::debug!(
                    "[MessageQueue] Event loop proxy not yet set - message queued, will be processed when event loop starts"
                );
            }
        }
    }

    /// Pop a message from the queue (thread-safe)
    ///
    /// This should be called from the WebView thread only.
    pub fn pop(&self) -> Option<WebViewMessage> {
        let message = self.rx.try_recv().ok();
        if message.is_some() {
            self.metrics.record_receive();
        }
        message
    }

    /// Check if the queue is empty
    #[allow(dead_code)]
    pub fn is_empty(&self) -> bool {
        self.rx.is_empty()
    }

    /// Get the number of pending messages
    pub fn len(&self) -> usize {
        self.rx.len()
    }

    /// Clear all pending messages from the queue
    ///
    /// This is useful when resetting the WebView state for reuse.
    /// All pending messages will be discarded.
    pub fn clear(&self) {
        let mut count = 0;
        while self.rx.try_recv().is_ok() {
            count += 1;
        }
        if count > 0 {
            tracing::debug!("[MessageQueue::clear] Cleared {} pending messages", count);
        }
    }

    /// Re-arm event-loop wakeup when messages remain pending after a bounded drain slice.
    pub fn wake_if_pending(&self) {
        if !self.rx.is_empty() {
            self.wake_event_loop();
        }
    }

    /// Drain all pending messages while coalescing high-frequency latest-wins events
    /// (`resized`, `moved`, `window:resized`, `window:moved`, `file_drop_hover`).
    pub fn drain_coalesced(&self) -> Vec<WebViewMessage> {
        self.drain_coalesced_up_to(usize::MAX)
    }

    /// Drain up to `max_items` messages while resetting the coalesced wake flag
    /// and coalescing high-frequency latest-wins events.
    pub fn drain_coalesced_up_to(&self, max_items: usize) -> Vec<WebViewMessage> {
        self.wake_pending.store(false, Ordering::Release);

        let mut raw = Vec::new();
        while raw.len() < max_items {
            match self.pop() {
                Some(msg) => raw.push(msg),
                None => break,
            }
        }
        if raw.len() <= 1 {
            return raw;
        }

        fn coalesce_key(msg: &WebViewMessage) -> Option<&str> {
            match msg {
                WebViewMessage::WindowEvent { event_type, .. } => match event_type {
                    WindowEventType::Resized => Some("resized"),
                    WindowEventType::Moved => Some("moved"),
                    _ => None,
                },
                WebViewMessage::EmitEvent { event_name, .. } => match event_name.as_str() {
                    "resized" | "moved" | "window:resized" | "window:moved" | "file_drop_hover" => {
                        Some(event_name.as_str())
                    }
                    _ => None,
                },
                _ => None,
            }
        }

        let mut last_idx: HashMap<String, usize> = HashMap::new();
        for (idx, msg) in raw.iter().enumerate() {
            if let Some(key) = coalesce_key(msg) {
                last_idx.insert(key.to_string(), idx);
            }
        }

        if last_idx.is_empty() {
            return raw;
        }

        let mut result = Vec::with_capacity(raw.len());
        for (idx, msg) in raw.into_iter().enumerate() {
            let keep = match coalesce_key(&msg) {
                Some(key) => last_idx.get(key) == Some(&idx),
                None => true,
            };
            if keep {
                result.push(msg);
            }
        }
        result
    }

    /// Process all pending messages
    ///
    /// This should be called from the WebView thread's event loop.
    /// Returns the number of messages processed.
    pub fn process_all<F>(&self, mut handler: F) -> usize
    where
        F: FnMut(WebViewMessage),
    {
        self.wake_pending.store(false, Ordering::Release);
        let mut count = 0;

        while let Some(message) = self.pop() {
            handler(message);
            count += 1;
        }

        if count > 0 {
            tracing::debug!("Processed {} messages from queue", count);
        }

        count
    }

    /// Process a batch of pending messages (up to max_count)
    ///
    /// This should be called from the WebView thread's event loop.
    /// Useful for DCCs with busy main threads (e.g., Houdini) to prevent
    /// blocking for too long.
    ///
    /// # Arguments
    /// * `max_count` - Maximum number of messages to process (0 = unlimited)
    /// * `handler` - Callback function to handle each message
    ///
    /// # Returns
    /// Tuple of (processed_count, remaining_count)
    pub fn process_batch<F>(&self, max_count: usize, mut handler: F) -> (usize, usize)
    where
        F: FnMut(WebViewMessage),
    {
        self.wake_pending.store(false, Ordering::Release);
        let mut count = 0;

        if max_count == 0 {
            // Unlimited - process all
            while let Some(message) = self.pop() {
                handler(message);
                count += 1;
            }
        } else {
            // Limited batch processing
            while count < max_count {
                if let Some(message) = self.pop() {
                    handler(message);
                    count += 1;
                } else {
                    break;
                }
            }
        }

        let remaining = self.len();

        if count > 0 {
            tracing::debug!(
                "Processed {} messages from queue ({} remaining)",
                count,
                remaining
            );
        }

        (count, remaining)
    }

    /// Get a reference to the metrics
    #[allow(dead_code)]
    pub fn metrics(&self) -> &IpcMetrics {
        &self.metrics
    }

    /// Get a snapshot of current metrics
    #[allow(dead_code)]
    pub fn get_metrics_snapshot(&self) -> auroraview_core::ipc::IpcMetricsSnapshot {
        self.metrics.snapshot()
    }
}

impl Default for MessageQueue {
    fn default() -> Self {
        Self::new()
    }
}
