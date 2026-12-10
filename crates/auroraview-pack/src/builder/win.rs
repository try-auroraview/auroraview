//! Windows Builder

use super::common::{BuildContext, BuildOutput, BuildResult};
use super::traits::{Builder, BuilderCapability};
use crate::bundle::BundleBuilder;
use crate::common::BundleStrategy;
use crate::config::PythonBundleConfig;
use crate::overlay::{OverlayData, OverlayWriter};
use crate::python_standalone::{PythonRuntimeMeta, PythonStandalone, PythonStandaloneConfig};
use crate::{PackConfig, PackError, PackMode};
use std::fs;
use std::path::Path;
use walkdir::WalkDir;

/// Windows platform builder
pub struct WinBuilder {
    /// Use portable mode (no installer)
    portable: bool,
}

impl WinBuilder {
    pub fn new() -> Self {
        Self { portable: false }
    }

    pub fn portable(mut self, value: bool) -> Self {
        self.portable = value;
        self
    }

    fn get_exe_name(ctx: &BuildContext) -> String {
        let name = ctx
            .config
            .target
            .output_name
            .clone()
            .unwrap_or_else(|| ctx.config.app.name.clone());
        // Only append .exe on Windows; on macOS/Linux executables have no extension
        if cfg!(target_os = "windows") {
            if name.ends_with(".exe") {
                name
            } else {
                format!("{}.exe", name)
            }
        } else {
            // Strip .exe suffix if present (e.g., from config)
            name.strip_suffix(".exe").unwrap_or(&name).to_string()
        }
    }
}

impl Default for WinBuilder {
    fn default() -> Self {
        Self::new()
    }
}

impl Builder for WinBuilder {
    fn id(&self) -> &'static str {
        "win"
    }
    fn name(&self) -> &'static str {
        "Windows"
    }
    fn targets(&self) -> &'static [&'static str] {
        &["win", "windows", "win64", "win32"]
    }

    fn capabilities(&self) -> Vec<BuilderCapability> {
        vec![
            BuilderCapability::Standalone,
            BuilderCapability::Portable,
            BuilderCapability::CodeSign,
            BuilderCapability::PythonEmbed,
            BuilderCapability::Extensions,
            BuilderCapability::DevTools,
        ]
    }

    fn is_available(&self) -> bool {
        cfg!(target_os = "windows")
    }

    fn validate(&self, ctx: &BuildContext) -> BuildResult<()> {
        if let Some(ref fe) = ctx.config.frontend {
            match fe {
                super::common::FrontendConfig::Path { path } => {
                    if !path.exists() {
                        return Err(PackError::FrontendNotFound(path.clone()));
                    }
                }
                super::common::FrontendConfig::Url { url } => {
                    if url.is_empty() {
                        return Err(PackError::InvalidUrl("URL cannot be empty".into()));
                    }
                }
            }
        }
        Ok(())
    }

    fn build(&self, ctx: &mut BuildContext) -> BuildResult<BuildOutput> {
        ctx.ensure_temp_dir()?;
        let exe_name = Self::get_exe_name(ctx);
        let output_path = ctx.output_dir.join(&exe_name);

        tracing::info!("Building Windows executable: {}", output_path.display());

        // Build tools and client runtimes may be released independently.
        let runtime = match &ctx.runtime_executable {
            Some(path) => path.clone(),
            None => std::env::current_exe()?,
        };
        let staged = crate::runtime::stage(&runtime, &output_path)?;

        // Build overlay config
        let overlay_config = self.build_overlay_config(ctx);
        let mut overlay = OverlayData::new(overlay_config.clone());

        // Bundle frontend
        if let Some(super::common::FrontendConfig::Path { path }) = &ctx.config.frontend {
            let bundle = BundleBuilder::new(path).build()?;
            for (p, content) in bundle.into_assets() {
                overlay.add_asset(p, content);
            }
        }

        // Add Python runtime for FullStack mode with Standalone strategy
        if let PackMode::FullStack { ref python, .. } = &overlay_config.mode {
            if python.strategy == BundleStrategy::Standalone {
                self.add_python_runtime(&mut overlay, &python.version)?;
            }
            // Add Python source files from include_paths
            self.add_python_files(&mut overlay, python)?;

            // Install pip packages if specified
            if !python.packages.is_empty() {
                super::python_packages::bundle(&mut overlay, python)?;
            }
        }

        // Resolve offline WebView2 before any native runtime startup.
        crate::webview2::bundle(&mut overlay)?;

        // Bundle configured extensions into overlay
        super::extensions::bundle(&mut overlay, &overlay_config)?;

        // Add collected assets
        for (path, content) in &ctx.assets {
            overlay.add_asset(path.clone(), content.clone());
        }

        // RFC 0018 §5: harvest CLI command metadata into the overlay so the
        // runtime `-h`/`list` path is zero-latency. Best-effort — a skip just
        // leaves `cli_commands` empty (see `collect_cli_metadata`).
        if let PackMode::FullStack { ref python, .. } = &overlay_config.mode {
            self.embed_cli_metadata(&mut overlay, python)?;
        }

        // Apply Windows resources
        #[cfg(target_os = "windows")]
        self.apply_resources(ctx, &staged)?;

        // Write overlay
        OverlayWriter::write(&staged, &overlay)?;
        staged
            .persist(&output_path)
            .map_err(|err| PackError::Io(err.error))?;

        // RFC 0018 §3: the packed exe is GUI-subsystem so a double-click never
        // flashes a console. The downside is that cmd.exe / PowerShell do NOT
        // wait for a GUI-subsystem process, so `app.exe run ...` returns to the
        // prompt before the command's output lands. When the pack exposes CLI
        // commands (and isn't already console-subsystem), drop a `<name>.cmd`
        // shim beside the exe that runs it via `start /wait` so terminals block
        // and the exit code propagates. Best-effort: a write failure only logs.
        let console = ctx
            .config
            .platform
            .windows
            .as_ref()
            .map(|w| w.console)
            .unwrap_or(false);
        if !console && !overlay.config.cli_commands.is_empty() {
            if let Err(e) = self.write_cli_shim(&output_path, &exe_name) {
                tracing::warn!("Failed to write CLI .cmd shim: {}", e);
            }
        }

        let size = fs::metadata(&output_path)?.len();
        tracing::info!(
            "Build complete: {} ({:.2} MB)",
            output_path.display(),
            size as f64 / 1_048_576.0
        );

        Ok(BuildOutput::new(output_path, "exe")
            .with_size(size)
            .with_assets(overlay.assets.len())
            .with_duration(ctx.elapsed()))
    }
}

impl WinBuilder {
    fn build_overlay_config(&self, ctx: &BuildContext) -> PackConfig {
        // First, try to get the original PackConfig from context metadata
        // This preserves the full configuration including FullStack mode
        if let Some(pack_config) = ctx.get_metadata::<PackConfig>("pack_config") {
            return pack_config;
        }

        // Fallback: build a basic config from BuildContext
        let (mode, mut config) = match &ctx.config.frontend {
            Some(super::common::FrontendConfig::Url { url }) => {
                (PackMode::Url { url: url.clone() }, PackConfig::url(url))
            }
            Some(super::common::FrontendConfig::Path { path }) => (
                PackMode::Frontend { path: path.clone() },
                PackConfig::frontend(path),
            ),
            None => {
                let url = "about:blank";
                (PackMode::Url { url: url.into() }, PackConfig::url(url))
            }
        };

        config.mode = mode;
        config.output_dir = ctx.output_dir.clone();
        if let Some(ref name) = ctx.config.target.output_name {
            config.output_name = name.clone();
        }
        config
    }

    /// Add Python standalone runtime to overlay for FullStack mode
    fn add_python_runtime(&self, overlay: &mut OverlayData, version: &str) -> BuildResult<()> {
        tracing::info!("Adding Python {} standalone runtime...", version);

        let config = PythonStandaloneConfig {
            version: version.to_string(),
            ..Default::default()
        };

        let standalone = PythonStandalone::new(config)?;

        // Download Python distribution
        let archive_bytes = standalone.get_distribution_bytes()?;
        let archive_size = archive_bytes.len();

        tracing::info!(
            "Python runtime downloaded: {:.2} MB",
            archive_size as f64 / 1_048_576.0
        );

        // Create runtime metadata
        let meta = PythonRuntimeMeta {
            version: version.to_string(),
            target: standalone.target().triple().to_string(),
            archive_size: archive_size as u64,
        };

        // Add metadata and archive to overlay
        let meta_json = serde_json::to_vec(&meta).map_err(|e| {
            PackError::Config(format!("Failed to serialize Python runtime meta: {}", e))
        })?;

        overlay.add_asset("python_runtime.json", meta_json);
        overlay.add_asset("python_runtime.tar.gz", archive_bytes);

        tracing::info!("Python runtime added to overlay");
        Ok(())
    }

    /// Write a `<name>.cmd` shim beside the packed exe (RFC 0018 §3).
    ///
    /// A GUI-subsystem exe doesn't make the shell wait, so terminal users get
    /// the prompt back before output appears. The shim forces synchronous
    /// execution and forwards every argument and the exit code:
    ///
    /// ```bat
    /// @echo off
    /// start "" /wait /b "%~dp0app.exe" %*
    /// exit /b %ERRORLEVEL%
    /// ```
    ///
    /// `%~dp0` is the shim's own directory (trailing slash included), so the
    /// shim resolves the exe relative to itself regardless of the caller's CWD.
    fn write_cli_shim(&self, exe_path: &Path, exe_name: &str) -> BuildResult<()> {
        let stem = exe_name.strip_suffix(".exe").unwrap_or(exe_name);
        let shim_path = exe_path.with_file_name(format!("{stem}.cmd"));

        // CRLF line endings: this is a Windows batch file.
        let contents = format!(
            "@echo off\r\n\
             start \"\" /wait /b \"%~dp0{exe_name}\" %*\r\n\
             exit /b %ERRORLEVEL%\r\n"
        );

        fs::write(&shim_path, contents)?;
        tracing::info!("Wrote CLI shim: {}", shim_path.display());
        Ok(())
    }

    /// Collect CLI command metadata and embed it into the overlay config
    /// (RFC 0018 §5). Best-effort: a skip leaves `cli_commands` empty and only
    /// logs a warning; a §12.4 alias conflict in a successful dump is fatal.
    fn embed_cli_metadata(
        &self,
        overlay: &mut OverlayData,
        python: &PythonBundleConfig,
    ) -> BuildResult<()> {
        match crate::collect_cli_metadata(overlay, python) {
            Ok(crate::CliDumpOutcome::Collected(commands)) => {
                tracing::info!("Embedded {} CLI command(s) into overlay", commands.len());
                overlay.config.cli_commands = commands;
                Ok(())
            }
            Ok(crate::CliDumpOutcome::Skipped(reason)) => {
                tracing::warn!(
                    "Skipped CLI metadata collection ({reason}); \
                     `-h`/`list` will list no commands until repacked"
                );
                Ok(())
            }
            Err(conflict) => Err(PackError::Config(format!(
                "CLI command alias conflict: {conflict}"
            ))),
        }
    }

    /// Add Python source files from include_paths to overlay
    fn add_python_files(
        &self,
        overlay: &mut OverlayData,
        python: &PythonBundleConfig,
    ) -> BuildResult<()> {
        if python.include_paths.is_empty() {
            tracing::debug!("No Python include_paths specified, skipping Python file collection");
            return Ok(());
        }

        tracing::info!(
            "Collecting Python files from {} include paths...",
            python.include_paths.len()
        );

        let mut total_files = 0;
        let mut total_size: u64 = 0;

        for include_path in &python.include_paths {
            if !include_path.exists() {
                tracing::warn!(
                    "Python include_path does not exist: {}",
                    include_path.display()
                );
                continue;
            }

            tracing::debug!("Scanning Python path: {}", include_path.display());

            for entry in WalkDir::new(include_path)
                .follow_links(true)
                .into_iter()
                .filter_entry(|e| {
                    let name = e.file_name().to_string_lossy();
                    // Skip common excluded directories
                    !matches!(
                        name.as_ref(),
                        "__pycache__"
                            | ".git"
                            | ".venv"
                            | "venv"
                            | "node_modules"
                            | ".tox"
                            | ".pytest_cache"
                            | ".mypy_cache"
                            | "dist"
                            | "build"
                            | "*.egg-info"
                    )
                })
            {
                let entry = match entry {
                    Ok(e) => e,
                    Err(e) => {
                        tracing::warn!("Failed to read directory entry: {}", e);
                        continue;
                    }
                };

                if !entry.file_type().is_file() {
                    continue;
                }

                let path = entry.path();
                let ext = path.extension().and_then(|e| e.to_str()).unwrap_or("");

                // Include Python files and common data files
                if !matches!(
                    ext,
                    "py" | "pyd" | "so" | "json" | "yaml" | "yml" | "toml" | "txt" | "md"
                ) {
                    continue;
                }

                // Skip excluded patterns
                let file_name = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
                let should_exclude = python.exclude.iter().any(|pattern| {
                    // Simple glob matching
                    if let Some(stripped) = pattern.strip_prefix('*') {
                        file_name.ends_with(stripped)
                    } else if pattern.ends_with('*') {
                        file_name.starts_with(&pattern[..pattern.len() - 1])
                    } else {
                        file_name == pattern || path.to_string_lossy().contains(pattern)
                    }
                });

                if should_exclude {
                    continue;
                }

                // Read file content
                let content = match fs::read(path) {
                    Ok(c) => c,
                    Err(e) => {
                        tracing::warn!("Failed to read file {}: {}", path.display(), e);
                        continue;
                    }
                };

                // Get relative path from include_path
                let relative = match path.strip_prefix(include_path) {
                    Ok(r) => r,
                    Err(_) => continue,
                };

                // Add to overlay with "python/" prefix so extraction knows where to put it
                let asset_path =
                    format!("python/{}", relative.to_string_lossy().replace('\\', "/"));

                tracing::debug!(
                    "Adding Python file: {} ({} bytes)",
                    asset_path,
                    content.len()
                );
                total_size += content.len() as u64;
                total_files += 1;

                overlay.add_asset(asset_path, content);
            }
        }

        tracing::info!(
            "Added {} Python files ({:.2} KB) to overlay",
            total_files,
            total_size as f64 / 1024.0
        );

        Ok(())
    }

    #[cfg(target_os = "windows")]
    fn normalize_windows_version(version: &str) -> Option<String> {
        let core = version.split(['-', '+']).next().unwrap_or(version);
        let mut parts = [0u16; 4];
        let mut has_numeric_part = false;

        for (idx, segment) in core.split('.').take(4).enumerate() {
            if segment.is_empty() {
                continue;
            }

            match segment.parse::<u16>() {
                Ok(value) => {
                    parts[idx] = value;
                    has_numeric_part = true;
                }
                Err(_) => break,
            }
        }

        if !has_numeric_part {
            return None;
        }

        Some(format!(
            "{}.{}.{}.{}",
            parts[0], parts[1], parts[2], parts[3]
        ))
    }

    #[cfg(target_os = "windows")]
    fn apply_resources(&self, ctx: &BuildContext, exe_path: &std::path::Path) -> BuildResult<()> {
        use crate::resource_editor::{ResourceConfig, ResourceEditor};

        let mut res = ResourceConfig::default();
        if let Some(ref icon) = ctx.config.app.icon {
            res.icon = Some(icon.clone());
        }
        res.product_name = Some(ctx.config.app.name.clone());
        res.file_description = ctx.config.app.description.clone();

        if let Some(win_version) = Self::normalize_windows_version(&ctx.config.app.version) {
            res.file_version = Some(win_version.clone());
            res.product_version = Some(win_version);
        } else {
            tracing::warn!(
                "Skipping Windows version resource update: invalid version '{}'. Expected numeric format like 1.2.3.4",
                ctx.config.app.version
            );
        }

        if res.has_modifications() {
            let editor = ResourceEditor::new()?;
            if let Err(err) = editor.apply_config(exe_path, &res) {
                let is_debug_pack = ctx.config.debug.devtools
                    || ctx.config.debug.hot_reload
                    || ctx.config.debug.verbose;
                if is_debug_pack {
                    tracing::warn!(
                        "Skipping Windows resource edit in debug pack due to error: {}",
                        err
                    );
                } else {
                    return Err(err);
                }
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn shim_runs_exe_via_start_wait_and_forwards_exit_code() {
        let dir = tempdir().unwrap();
        let exe_path = dir.path().join("packed-cli-demo.exe");
        WinBuilder::new()
            .write_cli_shim(&exe_path, "packed-cli-demo.exe")
            .unwrap();

        let shim = dir.path().join("packed-cli-demo.cmd");
        assert!(shim.exists(), "shim should be written beside the exe");

        let body = fs::read_to_string(&shim).unwrap();
        // Synchronous launch so the terminal waits for the GUI-subsystem exe.
        assert!(body.contains("start \"\" /wait /b \"%~dp0packed-cli-demo.exe\" %*"));
        // Exit code propagation and CRLF line endings (it's a .bat-style file).
        assert!(body.contains("exit /b %ERRORLEVEL%"));
        assert!(body.contains("\r\n"));
    }

    #[test]
    fn shim_path_drops_exe_suffix() {
        let dir = tempdir().unwrap();
        let exe_path = dir.path().join("myapp.exe");
        WinBuilder::new()
            .write_cli_shim(&exe_path, "myapp.exe")
            .unwrap();
        assert!(dir.path().join("myapp.cmd").exists());
    }
}
