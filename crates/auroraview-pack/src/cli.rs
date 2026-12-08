//! Pack command - Package applications into standalone executables

use crate::progress::{PackProgress, ProgressExt};
use anyhow::{Context, Result};
use clap::Parser;
use std::path::{Path, PathBuf};

/// Arguments for the 'pack' subcommand
#[derive(Parser, Debug)]
pub struct PackArgs {
    /// Path to manifest file (auroraview.pack.toml)
    /// If provided, other options will override manifest values
    #[arg(short, long)]
    pub config: Option<PathBuf>,

    /// Client runtime executable to package (defaults to this executable)
    #[arg(long)]
    pub runtime: Option<PathBuf>,

    /// URL to pack into standalone app (e.g., www.baidu.com)
    #[arg(long, conflicts_with_all = ["frontend", "backend"])]
    pub url: Option<String>,

    /// Frontend directory or HTML file to embed
    #[arg(long)]
    pub frontend: Option<PathBuf>,

    /// Python backend entry point (e.g., "myapp.main:run")
    /// Embeds Python only when a backend is requested; static HTML needs none
    #[arg(long, requires = "frontend")]
    pub backend: Option<String>,

    /// Output executable name (without extension)
    #[arg(short, long)]
    pub output: Option<String>,

    /// Output directory
    #[arg(long)]
    pub output_dir: Option<PathBuf>,

    /// Window title for the packed app
    #[arg(short, long)]
    pub title: Option<String>,

    /// Window width
    #[arg(long)]
    pub width: Option<u32>,

    /// Window height
    #[arg(long)]
    pub height: Option<u32>,

    /// Enable debug mode in packed app
    #[arg(short, long)]
    pub debug: bool,

    /// Build the generated project after generation
    #[arg(long)]
    pub build: bool,

    /// Make window frameless (no title bar)
    #[arg(long)]
    pub frameless: bool,

    /// Make window always on top
    #[arg(long)]
    pub always_on_top: bool,

    /// Disable window resizing
    #[arg(long)]
    pub no_resize: bool,

    /// Custom user agent string
    #[arg(long)]
    pub user_agent: Option<String>,

    /// Clean up build directory after successful build (only with --build)
    #[arg(long)]
    pub clean: bool,

    /// Path to custom icon file (.ico on Windows)
    /// Overrides the icon specified in manifest
    #[arg(long)]
    pub icon: Option<PathBuf>,

    /// Show console window when running the packed app (Windows only)
    /// By default, console is hidden for GUI applications
    #[arg(long)]
    pub console: bool,

    /// Hide console window (default behavior, can be used to override manifest)
    #[arg(long, conflicts_with = "console")]
    pub no_console: bool,

    /// Force-enable `[security].capture_file_drop` in the packed overlay
    /// (RFC 0015). See `--no-capture-file-drop` for the inverse.
    #[arg(
        long = "capture-file-drop",
        action = clap::ArgAction::SetTrue,
        overrides_with = "no_capture_file_drop"
    )]
    pub capture_file_drop: bool,

    /// Force-disable `[security].capture_file_drop` in the packed overlay,
    /// even when the manifest sets it to `true` (RFC 0015).
    ///
    /// Both flags use `SetTrue`. Although the action label is "set true",
    /// it stores `true` for `no_capture_file_drop` and is interpreted by
    /// `resolve_capture_file_drop` as "user asked for false". Using
    /// `SetFalse` here would be wrong: clap's `SetFalse` defaults to
    /// `true` when the flag is *absent*, which inverts the entire
    /// resolver. See RFC 0015 §4.2.1 erratum.
    #[arg(
        long = "no-capture-file-drop",
        action = clap::ArgAction::SetTrue,
        overrides_with = "capture_file_drop"
    )]
    pub no_capture_file_drop: bool,
}

/// Resolve the user's `--capture-file-drop` / `--no-capture-file-drop`
/// choice into a tri-state value used during the pack-time merge:
///
/// - both flags absent → `None` (defer to manifest / code default)
/// - `--capture-file-drop` only → `Some(true)`
/// - `--no-capture-file-drop` only → `Some(false)`
pub fn resolve_capture_file_drop(args: &PackArgs) -> Option<bool> {
    match (args.capture_file_drop, args.no_capture_file_drop) {
        (false, false) => None,
        (true, false) => Some(true),
        (false, true) => Some(false),
        (true, true) => {
            debug_assert!(
                false,
                "clap overrides_with should make (true, true) impossible"
            );
            Some(true)
        }
    }
}

fn format_path(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}

/// Run the pack command
pub fn run_pack(args: PackArgs) -> Result<()> {
    use crate::{Manifest, PackConfig, PackManager};

    // Resolve drag-drop tri-state up-front so we don't borrow `args` after
    // it has been partially moved during config construction.
    let capture_file_drop_override = resolve_capture_file_drop(&args);

    let progress = PackProgress::new();
    let spinner = progress.spinner("Loading configuration...");

    // Track manifest and base_dir for running before_build commands
    let mut manifest_opt: Option<Manifest> = None;
    let mut base_dir_opt: Option<PathBuf> = None;

    // Create pack configuration - either from manifest or CLI args
    let mut config = if let Some(config_path) = &args.config {
        // Load from manifest file
        let manifest_path = if config_path.is_absolute() {
            config_path.clone()
        } else {
            std::env::current_dir()?.join(config_path)
        };

        if !manifest_path.exists() {
            let manifest_path_str = format_path(&manifest_path);
            spinner.finish_error(&format!("Config file not found: {}", manifest_path_str));
            anyhow::bail!("Config file not found: {}", manifest_path_str);
        }

        let manifest = Manifest::from_file(&manifest_path)
            .with_context(|| format!("Failed to load manifest: {}", format_path(&manifest_path)))?;

        manifest
            .validate()
            .with_context(|| "Invalid manifest configuration")?;

        let base_dir = manifest_path
            .parent()
            .unwrap_or(Path::new("."))
            .to_path_buf();
        spinner.finish_success(&format!(
            "Loaded manifest from: {}",
            format_path(&manifest_path)
        ));

        let config = PackConfig::from_manifest(&manifest, &base_dir)?;
        manifest_opt = Some(manifest);
        base_dir_opt = Some(base_dir);
        config
    } else if let Some(url) = args.url {
        spinner.finish_success(&format!("Packing URL: {}", url));
        PackConfig::url(url)
    } else if let Some(frontend) = args.frontend {
        if let Some(backend) = args.backend {
            spinner.finish_success("Packing fullstack application");
            PackConfig::fullstack(frontend, backend)
        } else {
            spinner.finish_success("Packing frontend application");
            PackConfig::frontend(frontend)
        }
    } else {
        // Try to find manifest in current directory
        if let Some(manifest_path) = Manifest::find_in_dir(".") {
            let manifest = Manifest::from_file(&manifest_path).with_context(|| {
                format!("Failed to load manifest: {}", format_path(&manifest_path))
            })?;

            manifest
                .validate()
                .with_context(|| "Invalid manifest configuration")?;

            let base_dir = manifest_path
                .parent()
                .unwrap_or(Path::new("."))
                .to_path_buf();
            spinner.finish_success(&format!(
                "Found manifest at: {}",
                format_path(&manifest_path)
            ));

            let config = PackConfig::from_manifest(&manifest, &base_dir)?;
            manifest_opt = Some(manifest);
            base_dir_opt = Some(base_dir);
            config
        } else {
            spinner.finish_error("No configuration provided");
            anyhow::bail!(
                "No configuration provided.\n\n\
                Options:\n  \
                1. Use --config to specify a manifest file:\n     \
                   auroraview pack --config auroraview.pack.toml --build\n\n  \
                2. Use --url to wrap a website:\n     \
                   auroraview pack --url www.baidu.com --output my-app\n\n  \
                3. Use --frontend to bundle local assets:\n     \
                   auroraview pack --frontend ./dist --output my-app\n\n  \
                4. Create an auroraview.pack.toml in the current directory"
            );
        }
    };

    // Run [vx].ensure before [build].before so that tools like bun/node are
    // available when before_build commands execute.
    if let Some(ref manifest) = manifest_opt {
        if let Some(ref vx_config) = manifest.vx {
            if vx_config.enabled && !vx_config.ensure.is_empty() {
                let vx_spinner = progress.spinner("Ensuring vx-managed tools...");
                match crate::VxTool::new() {
                    Ok(vx) => match vx.ensure_tools(&vx_config.ensure) {
                        Ok(()) => {
                            vx_spinner.finish_success(&format!(
                                "vx tools ensured ({})",
                                vx_config.ensure.join(", ")
                            ));
                        }
                        Err(e) => {
                            vx_spinner.finish_error(&format!("vx ensure failed: {}", e));
                            tracing::warn!("vx ensure failed (non-fatal): {}", e);
                        }
                    },
                    Err(e) => {
                        vx_spinner.finish_error(&format!("vx not available: {}", e));
                        tracing::warn!("vx not available (non-fatal): {}", e);
                    }
                }
            }
        }
    }

    let before_build_vx_dir = manifest_opt
        .as_ref()
        .and_then(|manifest| manifest.vx.as_ref())
        .filter(|vx_config| vx_config.enabled)
        .and_then(|_| crate::VxTool::new().ok())
        .and_then(|vx| vx.path().parent().map(|parent| parent.to_path_buf()));

    // Run before commands if manifest has them
    if let (Some(ref manifest), Some(ref base_dir)) = (&manifest_opt, &base_dir_opt) {
        if !manifest.build.before.is_empty() {
            let total = manifest.build.before.len();
            let build_spinner = progress.spinner("Running before build commands...");
            for (index, cmd) in manifest.build.before.iter().enumerate() {
                let (shell, shell_flag) = if cfg!(windows) {
                    ("cmd", "/C")
                } else {
                    ("sh", "-c")
                };
                let command_line = format!("{} {} {}", shell, shell_flag, cmd);
                let cwd = format_path(base_dir);

                progress.info(&format!(
                    "[before_build {}/{}] cwd={} cmd={}",
                    index + 1,
                    total,
                    cwd,
                    command_line
                ));
                tracing::info!("Running before build: {}", command_line);

                // Run command in the base_dir (manifest directory)
                let mut command = std::process::Command::new(shell);
                command.args([shell_flag, cmd]).current_dir(base_dir);

                if let Some(ref vx_dir) = before_build_vx_dir {
                    let path_var = std::env::var_os("PATH").unwrap_or_default();
                    let mut paths = vec![vx_dir.clone()];
                    paths.extend(std::env::split_paths(&path_var));
                    let joined = std::env::join_paths(paths)
                        .context("Failed to construct PATH for before_build command")?;
                    command.env("PATH", joined);
                }

                let status = command.status().with_context(|| {
                    format!("Failed to run before build command: {}", command_line)
                })?;

                if !status.success() {
                    let exit_code = status
                        .code()
                        .map(|code| code.to_string())
                        .unwrap_or_else(|| "terminated by signal".to_string());
                    build_spinner.finish_error(&format!(
                        "before_build command failed ({}/{})",
                        index + 1,
                        total
                    ));
                    anyhow::bail!(
                        "before_build command failed\n  cwd: {}\n  command: {}\n  exit_code: {}",
                        cwd,
                        command_line,
                        exit_code
                    );
                }
            }
            build_spinner.finish_success(&format!(
                "before_build commands completed ({} commands)",
                total
            ));
        }
    }

    // Override with CLI arguments if provided
    if let Some(output) = args.output {
        config = config.with_output(&output);
    }
    if let Some(title) = args.title {
        config = config.with_title(&title);
    }
    if let Some(width) = args.width {
        config.window.width = width;
    }
    if let Some(height) = args.height {
        config.window.height = height;
    }
    if args.debug {
        config = config.with_debug(true);
    }
    if args.frameless {
        config = config.with_frameless(true);
    }
    if args.always_on_top {
        config = config.with_always_on_top(true);
    }
    if args.no_resize {
        config = config.with_resizable(false);
    }
    if let Some(user_agent) = args.user_agent {
        config = config.with_user_agent(user_agent);
    }
    if let Some(output_dir) = args.output_dir {
        config.output_dir = output_dir;
    }

    // Apply Windows resource overrides from CLI
    if let Some(icon) = args.icon {
        let icon_path = if icon.is_absolute() {
            icon
        } else {
            std::env::current_dir()?.join(icon)
        };
        config.windows_resource.icon = Some(icon_path);
    }
    if args.console {
        config.windows_resource.console = true;
    }
    if args.no_console {
        config.windows_resource.console = false;
    }

    // RFC 0015 §4.2 merge rule: CLI tri-state takes precedence over the
    // manifest. Both flags absent → CLI returns `None` → keep whatever
    // `PackConfig::from_manifest` already collapsed into `bool` (manifest
    // value, defaulting to `false` when absent). Either flag set → the
    // CLI override unconditionally wins, including over a manifest `true`
    // when the user passes `--no-capture-file-drop`.
    //
    // Note: `PackConfig::from_manifest` already applies `unwrap_or(false)`
    // to the manifest `Option<bool>`, so the "manifest set false" vs
    // "manifest absent" distinction is already lost when we get here.
    // That is acceptable for the current code default (`false`) but a
    // future change of default would need `PackConfig.capture_file_drop`
    // to become `Option<bool>` itself; tracked as follow-up.
    if let Some(value) = capture_file_drop_override {
        config.capture_file_drop = value;
    }

    let output_dir = config.output_dir.clone();
    let output_name = config.output_name.clone();

    // Pack the application with progress
    let pack_spinner = progress.spinner("Packing application...");
    let mut manager = PackManager::new();
    if let Some(runtime) = args.runtime {
        manager = manager.with_runtime(runtime);
    }
    let output = match manager.pack(&config) {
        Ok(o) => {
            pack_spinner.finish_success("Pack completed");
            o
        }
        Err(e) => {
            pack_spinner.finish_error(&format!("Pack failed: {}", e));
            return Err(e.into());
        }
    };

    // Display success message based on mode
    let size_mb = output.size as f64 / (1024.0 * 1024.0);

    println!();
    progress.success("Pack completed successfully!");
    println!();
    println!("  Mode: {}", output.mode);
    println!("  Output: {}", format_path(&output.executable));

    println!("  Size: {:.2} MB", size_mb);

    if output.asset_count > 0 {
        println!("  Assets: {} files", output.asset_count);
    }
    if output.python_file_count > 0 {
        println!("  Python: {} files", output.python_file_count);
    }

    // For portable/system modes, show additional info
    if output.mode.contains("portable") || output.mode.contains("system") {
        let _app_dir = output_dir.join(&output_name);
        println!();
        println!("  The application directory contains:");
        println!(
            "    - {} (launcher)",
            output
                .executable
                .file_name()
                .unwrap_or_default()
                .to_string_lossy()
        );
        println!("    - frontend/ (web assets)");
        println!("    - backend/ (Python code)");
        if output.mode.contains("portable") {
            println!("    - lib/ (Python packages)");
        } else {
            println!("    - requirements.txt (install with: pip install -r requirements.txt)");
        }
        println!();
        println!("  Run the application:");
        println!("    {}", format_path(&output.executable));
    } else {
        println!();
        println!("  Run the application:");
        println!("    {}", format_path(&output.executable));
    }

    Ok(())
}
