//! vx Tool Manager
//!
//! This module provides functionality to download and manage the vx tool,
//! which is used for managing Python packages via `vx uv pip install`.
//!
//! vx is downloaded from: <https://github.com/loonghao/vx/releases>
//! Latest version is automatically detected from GitHub API.

#![allow(dead_code)]

use crate::{PackError, PackResult};
use std::ffi::OsString;
use std::fs;
use std::io::{Read, Write};

use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime};

/// Default vx version fallback when API is unavailable
const VX_DEFAULT_VERSION: &str = "0.8.4";

/// GitHub API URL for latest release
const VX_GITHUB_API_URL: &str = "https://api.github.com/repos/loonghao/vx/releases/latest";

/// Cache duration for version check (24 hours)
const VERSION_CACHE_DURATION: Duration = Duration::from_secs(24 * 60 * 60);

/// Version cache structure for storing latest version info
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
struct VersionCache {
    version: String,
    download_url: Option<String>,
    timestamp: SystemTime,
}

/// Asset name pattern per platform (matched against GitHub release assets)
#[cfg(target_os = "windows")]
const VX_ASSET_NAME: &str = "vx-x86_64-pc-windows-msvc.zip";

#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
const VX_ASSET_NAME: &str = "vx-x86_64-unknown-linux-gnu.tar.gz";

#[cfg(all(target_os = "linux", target_arch = "aarch64"))]
const VX_ASSET_NAME: &str = "vx-aarch64-unknown-linux-gnu.tar.gz";

#[cfg(all(target_os = "macos", target_arch = "x86_64"))]
const VX_ASSET_NAME: &str = "vx-x86_64-apple-darwin.tar.gz";

#[cfg(all(target_os = "macos", target_arch = "aarch64"))]
const VX_ASSET_NAME: &str = "vx-aarch64-apple-darwin.tar.gz";

/// vx tool manager
///
/// This struct wraps the vx tool for managing Python packages.
pub struct VxTool {
    /// Path to the vx executable
    vx_path: PathBuf,
    /// Version of vx being used
    version: String,
}

impl VxTool {
    /// Create a new VxTool, downloading vx if necessary
    pub fn new() -> PackResult<Self> {
        if let Some(vx_path) = Self::find_system_vx_path() {
            if let Ok(version) = Self::detect_version(&vx_path) {
                tracing::info!(
                    "Using system vx {} from PATH: {}",
                    version,
                    vx_path.display()
                );
                return Ok(Self { vx_path, version });
            }

            tracing::warn!(
                "Found vx on PATH at {}, but version detection failed; falling back to cached/downloaded vx",
                vx_path.display()
            );
        }

        let vx_path = Self::ensure_vx()?;
        let version = Self::detect_version(&vx_path)?;
        Ok(Self { vx_path, version })
    }

    /// Create a VxTool with a custom vx path
    pub fn with_vx_path(path: PathBuf) -> PackResult<Self> {
        if !path.exists() {
            return Err(PackError::Config(format!(
                "vx not found at: {}",
                path.display()
            )));
        }
        let version = Self::detect_version(&path)?;
        Ok(Self {
            vx_path: path,
            version,
        })
    }

    /// Get the path to the vx executable
    pub fn path(&self) -> &Path {
        &self.vx_path
    }

    /// Get the version of vx
    pub fn version(&self) -> &str {
        &self.version
    }

    /// Minimum expected size for vx executable (should be ~7MB)
    const VX_MIN_SIZE: u64 = 1_000_000;

    /// Detect vx version by running `vx --version`
    fn detect_version(vx_path: &Path) -> PackResult<String> {
        let output = Command::new(vx_path)
            .args(["--version"])
            .output()
            .map_err(|e| PackError::Config(format!("Failed to run vx --version: {}", e)))?;

        if output.status.success() {
            let version = String::from_utf8_lossy(&output.stdout).trim().to_string();
            if version.is_empty() {
                Err(PackError::Config(format!(
                    "vx --version returned empty output for {}",
                    vx_path.display()
                )))
            } else {
                Ok(version)
            }
        } else {
            let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
            let stdout = String::from_utf8_lossy(&output.stdout).trim().to_string();
            let detail = if !stderr.is_empty() {
                stderr
            } else if !stdout.is_empty() {
                stdout
            } else {
                format!("process exited with status {}", output.status)
            };

            Err(PackError::Config(format!(
                "vx --version failed for {}: {}",
                vx_path.display(),
                detail
            )))
        }
    }

    /// Get the cache directory for vx
    fn get_cache_dir() -> PathBuf {
        dirs::cache_dir()
            .unwrap_or_else(|| PathBuf::from("."))
            .join("auroraview")
            .join("tools")
    }

    fn resolve_vx_from_path(path_var: Option<OsString>) -> Option<PathBuf> {
        let path_var = path_var?;
        let executable_names: &[&str] = if cfg!(windows) {
            &["vx.exe", "vx.cmd", "vx.bat", "vx"]
        } else {
            &["vx"]
        };

        for dir in std::env::split_paths(&path_var) {
            for executable_name in executable_names {
                let candidate = dir.join(executable_name);
                if candidate.is_file() {
                    return Some(candidate);
                }
            }
        }

        None
    }

    fn find_system_vx_path() -> Option<PathBuf> {
        if !Self::is_system_vx_available() {
            return None;
        }

        Self::resolve_vx_from_path(std::env::var_os("PATH")).or_else(|| Some(PathBuf::from("vx")))
    }

    /// Get the version cache file path
    fn get_version_cache_path() -> PathBuf {
        Self::get_cache_dir().join("vx_version_cache.json")
    }

    /// Fetch the latest vx version and download URL from GitHub API
    fn fetch_latest_release() -> PackResult<(String, Option<String>)> {
        tracing::info!("Fetching latest vx version from GitHub...");

        let mut response = ureq::get(VX_GITHUB_API_URL)
            .header("User-Agent", "auroraview-pack")
            .call()
            .map_err(|e| PackError::Config(format!("Failed to fetch vx version: {}", e)))?;

        let json: serde_json::Value = {
            let mut buf = Vec::new();
            response
                .body_mut()
                .as_reader()
                .read_to_end(&mut buf)
                .map_err(|e| {
                    PackError::Config(format!("Failed to read vx version response: {}", e))
                })?;
            serde_json::from_slice(&buf).map_err(|e| {
                PackError::Config(format!("Failed to parse vx version response: {}", e))
            })?
        };

        let tag_name = json
            .get("tag_name")
            .and_then(|v| v.as_str())
            .ok_or_else(|| PackError::Config("Missing tag_name in vx release".to_string()))?;

        // Extract version from tag (supports "vx-v0.8.4", "v0.8.4", "0.8.4")
        let version = tag_name
            .trim_start_matches("vx-v")
            .trim_start_matches('v')
            .to_string();

        // Find the matching asset download URL
        let download_url = json
            .get("assets")
            .and_then(|a| a.as_array())
            .and_then(|assets| {
                assets.iter().find_map(|asset| {
                    let name = asset.get("name")?.as_str()?;
                    if name == VX_ASSET_NAME {
                        asset
                            .get("browser_download_url")
                            .and_then(|u| u.as_str())
                            .map(|s| s.to_string())
                    } else {
                        None
                    }
                })
            });

        tracing::info!("Latest vx version: {}", version);
        Ok((version, download_url))
    }

    /// Get the cached or latest vx version and download URL
    fn get_version_info() -> (String, Option<String>) {
        // Check cache first
        let cache_path = Self::get_version_cache_path();
        if let Ok(content) = fs::read_to_string(&cache_path) {
            if let Ok(cache) = serde_json::from_str::<VersionCache>(&content) {
                if let Ok(elapsed) = cache.timestamp.elapsed() {
                    if elapsed < VERSION_CACHE_DURATION {
                        tracing::debug!("Using cached vx version: {}", cache.version);
                        return (cache.version, cache.download_url);
                    }
                }
            }
        }

        // Fetch latest version
        match Self::fetch_latest_release() {
            Ok((version, download_url)) => {
                // Update cache
                let cache = VersionCache {
                    version: version.clone(),
                    download_url: download_url.clone(),
                    timestamp: SystemTime::now(),
                };
                let _ = fs::create_dir_all(cache_path.parent().unwrap_or(Path::new(".")));
                let _ = fs::write(
                    &cache_path,
                    serde_json::to_string_pretty(&cache).unwrap_or_default(),
                );
                (version, download_url)
            }
            Err(e) => {
                tracing::warn!(
                    "Failed to fetch latest vx version: {}, using default {}",
                    e,
                    VX_DEFAULT_VERSION
                );
                (VX_DEFAULT_VERSION.to_string(), None)
            }
        }
    }

    /// Ensure vx is available, downloading if necessary
    fn ensure_vx() -> PackResult<PathBuf> {
        let cache_dir = Self::get_cache_dir();
        fs::create_dir_all(&cache_dir)?;

        #[cfg(target_os = "windows")]
        let vx_exe_name = "vx.exe";
        #[cfg(not(target_os = "windows"))]
        let vx_exe_name = "vx";

        let vx_path = cache_dir.join(vx_exe_name);

        // Get the version and download URL
        let (version, download_url) = Self::get_version_info();

        // Check if already downloaded and valid (and matches version)
        if vx_path.exists() {
            if let Ok(metadata) = fs::metadata(&vx_path) {
                if metadata.len() >= Self::VX_MIN_SIZE {
                    // Check if version matches
                    if let Ok(detected_version) = Self::detect_version(&vx_path) {
                        if detected_version.contains(&version) {
                            tracing::debug!(
                                "Using cached vx {} at: {}",
                                version,
                                vx_path.display()
                            );
                            return Ok(vx_path);
                        }
                        tracing::info!(
                            "vx version mismatch (cached: {}, required: {}), updating...",
                            detected_version,
                            version
                        );
                    } else {
                        tracing::warn!(
                            "Cached vx at {} failed version detection, re-downloading...",
                            vx_path.display()
                        );
                        let _ = fs::remove_file(&vx_path);
                    }
                } else {
                    tracing::warn!(
                        "Cached vx is too small ({} bytes), re-downloading...",
                        metadata.len()
                    );
                    let _ = fs::remove_file(&vx_path);
                }
            }
        }

        // Build download URL: prefer API-provided URL, fallback to convention
        let url = download_url.unwrap_or_else(|| {
            format!(
                "https://github.com/loonghao/vx/releases/download/v{}/{}",
                version, VX_ASSET_NAME
            )
        });

        // Download vx
        tracing::info!("Downloading vx v{} from: {}", version, url);
        let archive_data = Self::download_file(&url)?;

        // Extract the executable from the archive
        let exe_data = Self::extract_executable(&archive_data)?;

        // Validate downloaded size
        if (exe_data.len() as u64) < Self::VX_MIN_SIZE {
            return Err(PackError::Config(format!(
                "Downloaded vx is too small ({} bytes), expected at least {} bytes",
                exe_data.len(),
                Self::VX_MIN_SIZE
            )));
        }

        let mut file = fs::File::create(&vx_path)?;
        file.write_all(&exe_data)?;

        // Make executable on Unix
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mut perms = fs::metadata(&vx_path)?.permissions();
            perms.set_mode(0o755);
            fs::set_permissions(&vx_path, perms)?;
        }

        tracing::info!(
            "vx v{} downloaded to: {} ({} bytes)",
            version,
            vx_path.display(),
            exe_data.len()
        );
        Ok(vx_path)
    }

    /// Execute a vx command with args
    pub fn exec(&self, args: &[&str]) -> PackResult<std::process::Output> {
        Command::new(&self.vx_path)
            .args(args)
            .output()
            .map_err(|e| PackError::Config(format!("Failed to run vx: {}", e)))
    }

    /// Execute a vx uv pip install command
    pub fn uv_pip_install(
        &self,
        packages: &[String],
        target_dir: &Path,
        no_deps: bool,
    ) -> PackResult<bool> {
        if packages.is_empty() {
            return Ok(true);
        }

        let mut args = vec![
            "uv".to_string(),
            "pip".to_string(),
            "install".to_string(),
            "--target".to_string(),
            target_dir.to_string_lossy().to_string(),
            "--no-compile".to_string(),
        ];

        if no_deps {
            args.push("--no-deps".to_string());
        }

        let status = Command::new(&self.vx_path)
            .args(&args)
            .args(packages)
            .status()
            .map_err(|e| PackError::Config(format!("Failed to run vx uv pip: {}", e)))?;

        Ok(status.success())
    }

    /// Execute vx uv pip install from requirements file
    pub fn uv_pip_install_requirements(
        &self,
        requirements_file: &Path,
        target_dir: &Path,
    ) -> PackResult<bool> {
        if !requirements_file.exists() {
            return Ok(true);
        }

        let status = Command::new(&self.vx_path)
            .args([
                "uv".to_string(),
                "pip".to_string(),
                "install".to_string(),
                "--target".to_string(),
                target_dir.to_string_lossy().to_string(),
                "--no-compile".to_string(),
                "-r".to_string(),
                requirements_file.to_string_lossy().to_string(),
            ])
            .status()
            .map_err(|e| PackError::Config(format!("Failed to run vx uv pip: {}", e)))?;

        Ok(status.success())
    }

    /// Create a virtual environment using vx uv
    pub fn uv_venv(&self, venv_path: &Path, python_version: Option<&str>) -> PackResult<bool> {
        let mut args = vec!["uv".to_string(), "venv".to_string()];

        if let Some(version) = python_version {
            args.push(format!("--python={}", version));
        }

        args.push(venv_path.to_string_lossy().to_string());

        let status = Command::new(&self.vx_path)
            .args(&args)
            .status()
            .map_err(|e| PackError::Config(format!("Failed to create venv with vx uv: {}", e)))?;

        Ok(status.success())
    }

    /// Download a file from URL using ureq (cross-platform, no external dependencies)
    fn download_file(url: &str) -> PackResult<Vec<u8>> {
        tracing::debug!("Downloading: {}", url);

        let mut response = ureq::get(url)
            .header("User-Agent", "auroraview-pack")
            .call()
            .map_err(|e| {
                PackError::Download(format!("Failed to download vx from {}: {}", url, e))
            })?;

        let mut data = Vec::new();
        response
            .body_mut()
            .as_reader()
            .read_to_end(&mut data)
            .map_err(|e| PackError::Download(format!("Failed to read download response: {}", e)))?;

        tracing::debug!("Downloaded {} bytes", data.len());
        Ok(data)
    }

    /// Extract the vx executable from the downloaded archive
    fn extract_executable(archive_data: &[u8]) -> PackResult<Vec<u8>> {
        #[cfg(target_os = "windows")]
        {
            // Windows: ZIP archive
            use std::io::{Cursor, Read};
            let cursor = Cursor::new(archive_data);
            let mut archive = zip::ZipArchive::new(cursor)
                .map_err(|e| PackError::Config(format!("Failed to open zip archive: {}", e)))?;

            for i in 0..archive.len() {
                let mut file = archive
                    .by_index(i)
                    .map_err(|e| PackError::Config(format!("Failed to read zip entry: {}", e)))?;

                let name = file.name().to_string();
                if name.ends_with("vx.exe") || name == "vx.exe" {
                    let mut data = Vec::new();
                    file.read_to_end(&mut data).map_err(|e| {
                        PackError::Config(format!("Failed to extract vx.exe: {}", e))
                    })?;
                    return Ok(data);
                }
            }

            Err(PackError::Config("vx.exe not found in archive".to_string()))
        }

        #[cfg(not(target_os = "windows"))]
        {
            // Unix: tar.gz archive
            use flate2::read::GzDecoder;
            use std::io::{Cursor, Read};
            use tar::Archive;

            let cursor = Cursor::new(archive_data);
            let gz = GzDecoder::new(cursor);
            let mut archive = Archive::new(gz);

            for entry in archive
                .entries()
                .map_err(|e| PackError::Config(format!("Failed to read tar archive: {}", e)))?
            {
                let mut entry = entry
                    .map_err(|e| PackError::Config(format!("Failed to read tar entry: {}", e)))?;

                let path = entry
                    .path()
                    .map_err(|e| PackError::Config(format!("Failed to get entry path: {}", e)))?;

                let name = path.to_string_lossy();
                if name.ends_with("/vx") || name == "vx" {
                    let mut data = Vec::new();
                    entry
                        .read_to_end(&mut data)
                        .map_err(|e| PackError::Config(format!("Failed to extract vx: {}", e)))?;
                    return Ok(data);
                }
            }

            Err(PackError::Config("vx not found in archive".to_string()))
        }
    }

    /// Install packages using vx uv pip install (backward compatible alias)
    pub fn pip_install(&self, packages: &[String], target_dir: &Path) -> PackResult<bool> {
        self.uv_pip_install(packages, target_dir, false)
    }

    /// Run a generic command through vx (e.g., "vx npm install", "vx go build")
    pub fn run(&self, tool: &str, args: &[&str]) -> PackResult<bool> {
        let mut cmd_args = vec![tool.to_string()];
        cmd_args.extend(args.iter().map(|&s| s.to_string()));

        let status = Command::new(&self.vx_path)
            .args(&cmd_args)
            .status()
            .map_err(|e| PackError::Config(format!("Failed to run vx {}: {}", tool, e)))?;

        Ok(status.success())
    }

    /// Ensure required tools are available via vx before pack continues.
    pub fn ensure_tools(&self, tools: &[String]) -> PackResult<()> {
        for tool in tools {
            self.ensure_tool(tool)?;
        }
        Ok(())
    }

    fn ensure_tool(&self, spec: &str) -> PackResult<()> {
        let (tool, probe_args) = Self::probe_command_for_tool(spec);

        tracing::info!(
            "Ensuring tool via vx: {} (probe: vx {} {})",
            spec,
            tool,
            probe_args.join(" ")
        );

        let status = Command::new(&self.vx_path)
            .arg(&tool)
            .args(&probe_args)
            .status()
            .map_err(|e| {
                PackError::VxEnsureFailed(format!("Failed to run vx command for '{}': {}", spec, e))
            })?;

        if !status.success() {
            return Err(PackError::VxEnsureFailed(format!(
                "Tool ensure failed for '{}' via `vx {}` (exit code {:?})",
                spec,
                tool,
                status.code()
            )));
        }

        Ok(())
    }

    fn probe_command_for_tool(spec: &str) -> (String, Vec<String>) {
        let base = spec.split_once('@').map_or(spec, |(name, _)| name).trim();

        match base {
            "go" => ("go".to_string(), vec!["version".to_string()]),
            "rust" | "rustc" => ("rustc".to_string(), vec!["--version".to_string()]),
            "rcedit" => ("rcedit".to_string(), vec![]),
            "python" | "python3" | "uv" | "node" | "npm" | "npx" | "cargo" | "just" | "git" => {
                (base.to_string(), vec!["--version".to_string()])
            }
            _ => (base.to_string(), vec!["--version".to_string()]),
        }
    }

    /// Check if vx is available in the system PATH
    pub fn is_system_vx_available() -> bool {
        Command::new("vx")
            .args(["--version"])
            .output()
            .is_ok_and(|o| o.status.success())
    }

    /// Get the latest vx version (public API)
    pub fn latest_version() -> String {
        Self::get_version_info().0
    }

    /// Force update to latest version (ignore cache)
    pub fn update_to_latest() -> PackResult<Self> {
        // Clear version cache
        let cache_path = Self::get_version_cache_path();
        let _ = fs::remove_file(&cache_path);

        // Remove existing vx executable to force re-download
        let vx_path = Self::get_cache_dir().join(if cfg!(target_os = "windows") {
            "vx.exe"
        } else {
            "vx"
        });
        if vx_path.exists() {
            let _ = fs::remove_file(&vx_path);
        }

        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::VxTool;
    use std::path::{Path, PathBuf};

    // Execute checked-in fixtures so a parallel child cannot inherit a writable
    // handle to a script between its creation and exec on Unix.
    fn version_fixture(stem: &str) -> PathBuf {
        let extension = if cfg!(windows) { "cmd" } else { "sh" };
        Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("tests/fixtures/vx")
            .join(stem)
            .with_extension(extension)
    }

    #[test]
    fn resolve_vx_from_path_returns_none_when_path_missing() {
        assert_eq!(VxTool::resolve_vx_from_path(None), None);
    }

    #[test]
    fn resolve_vx_from_path_finds_vx_binary() {
        let dir = tempfile::tempdir().expect("tempdir");
        let executable_name = if cfg!(windows) { "vx.exe" } else { "vx" };
        let vx_path = dir.path().join(executable_name);

        std::fs::write(&vx_path, b"vx").expect("write vx test file");

        let path_var = std::env::join_paths([dir.path()]).expect("join path");
        assert_eq!(VxTool::resolve_vx_from_path(Some(path_var)), Some(vx_path));
    }

    #[test]
    fn detect_version_reads_stdout_from_valid_executable() {
        let vx_path = version_fixture("vx-version-ok");

        assert_eq!(
            VxTool::detect_version(&vx_path).expect("detect version"),
            "0.8.4"
        );
    }

    #[test]
    fn detect_version_returns_error_on_nonzero_exit() {
        let vx_path = version_fixture("vx-version-fail");

        let error = VxTool::detect_version(&vx_path).expect_err("non-zero exit should fail");
        let message = error.to_string();
        assert!(message.contains("vx --version failed"), "{message}");
        assert!(message.contains("missing runtime"), "{message}");
    }
}
