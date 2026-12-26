//! Explicit interactive preflight; embedded hosts should use `ensure()` instead.

fn main() {
    let arguments: Vec<_> = std::env::args_os().skip(1).collect();
    if !arguments.is_empty() {
        if arguments.len() != 2 || arguments[0] != "--runtime-dir" {
            eprintln!("Usage: runtime_recovery [--runtime-dir DIRECTORY]");
            std::process::exit(2);
        }
        // This harness changes only its own process, before starting any threads.
        std::env::set_var(
            auroraview_core::webview2_runtime::RUNTIME_DIR_ENV,
            &arguments[1],
        );
    }
    if let Err(error) = auroraview_core::webview2_runtime::ensure_interactive() {
        eprintln!("{error}");
        std::process::exit(1);
    }
}
