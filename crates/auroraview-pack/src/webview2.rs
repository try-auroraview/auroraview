//! Offline WebView2 bundle collection and extraction before native startup.

use std::fs;
use std::io::Write;
use std::path::{Component, Path};

use crate::common::WebView2BundleConfig;
use crate::{OverlayData, PackError, PackResult};

const PREFIX: &str = "__webview2__/";
const RUNTIME: &str = "__webview2__/runtime/";
const INSTALLER: &str = "__webview2__/installer.exe";

/// Add all runtime files and/or an installer, removing developer input paths.
pub fn bundle(overlay: &mut OverlayData) -> PackResult<()> {
    let config = std::mem::take(&mut overlay.config.webview2);
    if let Some(root) = config.runtime_dir {
        for name in ["msedgewebview2.exe", "msedge.dll"] {
            if !root.join(name).is_file() {
                return Err(PackError::Config(format!(
                    "WebView2 runtime is missing {}",
                    root.join(name).display()
                )));
            }
        }
        for entry in walkdir::WalkDir::new(&root) {
            let entry = entry.map_err(|err| {
                PackError::Config(format!("Cannot collect WebView2 runtime: {err}"))
            })?;
            if entry.file_type().is_symlink() {
                return Err(PackError::Config(format!(
                    "WebView2 bundle must contain regular files: {}",
                    entry.path().display()
                )));
            }
            if entry.file_type().is_file() {
                let relative = entry
                    .path()
                    .strip_prefix(&root)
                    .map_err(|err| PackError::Config(err.to_string()))?;
                let relative = relative
                    .to_str()
                    .ok_or_else(|| PackError::Config("WebView2 bundle paths must be UTF-8".into()))?
                    .replace('\\', "/");
                overlay.add_asset(format!("{RUNTIME}{relative}"), fs::read(entry.path())?);
            }
        }
    }
    if let Some(installer) = config.installer {
        overlay.add_asset(
            INSTALLER,
            fs::read(&installer).map_err(|err| {
                PackError::Config(format!(
                    "Cannot read WebView2 installer {}: {err}",
                    installer.display()
                ))
            })?,
        );
    }
    Ok(())
}

/// Extract only WebView2 assets into a caller-provided content-addressed cache.
/// Missing or truncated cached files are restored on subsequent launches.
pub fn extract(overlay: &OverlayData, cache: &Path) -> PackResult<WebView2BundleConfig> {
    #[cfg(target_os = "windows")]
    let runtime_existed = cache.join("runtime").is_dir();
    let mut result = WebView2BundleConfig::default();
    for (name, data) in &overlay.assets {
        let Some(relative) = name.strip_prefix(PREFIX) else {
            continue;
        };
        if relative.is_empty()
            || relative.contains('\\')
            || !Path::new(relative)
                .components()
                .all(|part| matches!(part, Component::Normal(_)))
        {
            return Err(PackError::Config(format!(
                "Invalid WebView2 bundle path: {name}"
            )));
        }
        if name == INSTALLER {
            result.installer = Some(cache.join(relative));
        } else if name.starts_with(RUNTIME) {
            result.runtime_dir = Some(cache.join("runtime"));
        } else {
            return Err(PackError::Config(format!(
                "Unknown WebView2 bundle asset: {name}"
            )));
        }
        let destination = cache.join(relative);
        if fs::metadata(&destination)
            .is_ok_and(|meta| meta.is_file() && meta.len() == data.len() as u64)
        {
            continue;
        }
        let parent = destination
            .parent()
            .ok_or_else(|| PackError::Config(format!("Invalid WebView2 destination: {name}")))?;
        fs::create_dir_all(parent)?;
        let mut staged = tempfile::NamedTempFile::new_in(parent)?;
        staged.write_all(data)?;
        staged
            .persist(&destination)
            .map_err(|err| PackError::Io(err.error))?;
    }
    #[cfg(target_os = "windows")]
    if let Some(runtime) = &result.runtime_dir {
        let marker = cache.join(".acl-ready");
        if !runtime_existed || !marker.is_file() {
            grant_runtime_access(runtime)?;
            fs::write(marker, b"1")?;
        }
    }
    Ok(result)
}

/// Fixed Version 120+ uses AppContainer on Windows 10. Grant access only to
/// our extracted runtime cache, leaving externally configured directories alone.
#[cfg(target_os = "windows")]
fn grant_runtime_access(runtime: &Path) -> PackResult<()> {
    use std::os::windows::process::CommandExt;
    use std::path::PathBuf;
    use std::process::{Command, Stdio};

    let system_root = std::env::var_os("SystemRoot").ok_or_else(|| {
        PackError::Config("SystemRoot is required to prepare WebView2 access permissions".into())
    })?;
    let output = Command::new(PathBuf::from(system_root).join("System32/icacls.exe"))
        .arg(runtime)
        .args([
            "/grant",
            "*S-1-15-2-2:(OI)(CI)(RX)",
            "/grant",
            "*S-1-15-2-1:(OI)(CI)(RX)",
        ])
        .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
        .stdin(Stdio::null())
        .output()?;
    if !output.status.success() {
        return Err(PackError::Config(format!(
            "Cannot grant WebView2 AppContainer access to {}: {} {}",
            runtime.display(),
            output.status,
            String::from_utf8_lossy(&output.stderr)
        )));
    }
    Ok(())
}
