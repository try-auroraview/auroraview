//! Shared C ABI and host-driven runtime for C++ and Node.js clients.
//!
//! The standalone native runner currently supports Windows. The host driver
//! and bridge contracts are platform independent and do not require Python.

mod abi;
mod config;
mod events;
mod host;
#[cfg(all(feature = "native", windows))]
mod native;

pub use abi::*;
pub use config::{Config, Content, Request};
pub use events::{Event, EventKind};
pub use host::{Host, Session, Ticket};

/// Errors shared by the ABI and its host driver.
#[derive(Debug, thiserror::Error)]
pub enum Error {
    /// The supplied handle has expired or has another resource type.
    #[error("Invalid or expired handle")]
    InvalidHandle,
    /// A required value or JSON document is invalid.
    #[error("Invalid argument: {0}")]
    InvalidArgument(String),
    /// The observer's deadline elapsed; admitted work is not cancelled.
    #[error("Operation timed out")]
    Timeout,
    /// Admission or the event stream has closed.
    #[error("Client is closed")]
    Closed,
    /// A bounded queue or handle table is full.
    #[error("Client capacity exceeded")]
    Busy,
    /// Cancellation won before owner-side execution started.
    #[error("Operation was cancelled")]
    Cancelled,
    /// The current build has no standalone native runner for this platform.
    #[error("Standalone native clients require Windows and the native feature")]
    Unsupported,
    /// A renderer operation failed.
    #[error(transparent)]
    Core(#[from] auroraview_core::client::Error),
    /// A failure occurred at a native or foreign boundary.
    #[error("Native runtime error: {0}")]
    Runtime(String),
}

/// Runtime result.
pub type Result<T> = std::result::Result<T, Error>;
