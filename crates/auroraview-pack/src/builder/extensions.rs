//! Collect extension sources independently of the native executable builder.

use std::fs;
use std::path::Path;

use auroraview_extensions::{
    archive_suffix_from_url, extract_crx_archive, find_extension_root,
    resolve_extension_source_url, validate_extension_dir, ExtensionSourceKind,
    ResolvedExtensionSource,
};
use tempfile::TempDir;
use walkdir::WalkDir;

use crate::config::ExtensionRemoteSource;
use crate::{Downloader, OverlayData, PackConfig, PackError, PackResult};
type BuildResult<T> = PackResult<T>;

pub(super) fn bundle(overlay: &mut OverlayData, config: &PackConfig) -> BuildResult<()> {
    if !config.extensions.bundle {
        return Ok(());
    }

    if config.extensions.local.is_empty() && config.extensions.remote.is_empty() {
        tracing::info!("Extensions bundle enabled, but no local/remote extensions configured");
        return Ok(());
    }

    let mut bundled_files = 0usize;
    let mut bundled_exts = 0usize;

    for ext_path in &config.extensions.local {
        if !ext_path.exists() || !ext_path.is_dir() {
            tracing::warn!(
                "Skipping extension path (not a directory): {}",
                ext_path.display()
            );
            continue;
        }

        if let Err(e) = validate_extension_dir(ext_path) {
            tracing::warn!(
                "Skipping extension path (invalid extension): {} ({})",
                ext_path.display(),
                e
            );
            continue;
        }

        let extension_id = ext_path
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("extension")
            .to_string();

        let file_count = bundle_directory(overlay, ext_path, &extension_id)?;
        if file_count > 0 {
            bundled_exts += 1;
            bundled_files += file_count;
        }
    }

    for remote in &config.extensions.remote {
        match bundle_remote(overlay, remote) {
            Ok(file_count) if file_count > 0 => {
                bundled_exts += 1;
                bundled_files += file_count;
            }
            Ok(_) => {}
            Err(e) => tracing::warn!(
                "Failed to bundle remote extension '{}' from {}: {}",
                remote.id,
                remote.url,
                e
            ),
        }
    }

    tracing::info!(
        "Bundled {} extension(s), {} file(s) into overlay",
        bundled_exts,
        bundled_files
    );

    Ok(())
}

fn bundle_directory(
    overlay: &mut OverlayData,
    ext_root: &Path,
    extension_id: &str,
) -> BuildResult<usize> {
    let mut bundled_files = 0usize;
    tracing::info!(
        "Bundling extension '{}' from {}",
        extension_id,
        ext_root.display()
    );

    for entry in WalkDir::new(ext_root)
        .follow_links(true)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
    {
        let path = entry.path();
        let relative = match path.strip_prefix(ext_root) {
            Ok(r) => r,
            Err(_) => continue,
        };

        let content = match fs::read(path) {
            Ok(c) => c,
            Err(e) => {
                tracing::warn!("Failed to read extension file {}: {}", path.display(), e);
                continue;
            }
        };

        let asset_path = format!(
            "extensions/{}/{}",
            extension_id,
            relative.to_string_lossy().replace('\\', "/")
        );
        overlay.add_asset(asset_path, content);
        bundled_files += 1;
    }

    Ok(bundled_files)
}

fn bundle_remote(overlay: &mut OverlayData, remote: &ExtensionRemoteSource) -> BuildResult<usize> {
    if remote.id.trim().is_empty() {
        return Err(PackError::Config(
            "Remote extension id cannot be empty".to_string(),
        ));
    }

    if remote.url.trim().is_empty() {
        return Err(PackError::Config(format!(
            "Remote extension '{}' url cannot be empty",
            remote.id
        )));
    }

    let resolved = resolve_extension_source_url(&remote.url)
        .map_err(|e| PackError::Config(format!("Failed to resolve extension source: {}", e)))?;

    let cache_dir = std::env::temp_dir()
        .join("auroraview-pack")
        .join("extensions-cache");
    let downloader = Downloader::new(&cache_dir);

    let archive_name = build_remote_archive_name(remote, &resolved);
    let archive_path = downloader.download(
        &archive_name,
        &resolved.download_url,
        remote.checksum.as_deref(),
    )?;

    let temp_dir = TempDir::new().map_err(|e| {
        PackError::Config(format!(
            "Failed to create temporary dir for extension '{}': {}",
            remote.id, e
        ))
    })?;

    match resolved.kind {
        ExtensionSourceKind::Crx => extract_crx_archive(&archive_path, temp_dir.path())
            .map_err(|e| PackError::Config(format!("Failed to extract CRX: {}", e)))?,
        ExtensionSourceKind::Archive => {
            downloader.extract(&archive_path, temp_dir.path(), remote.strip_components)?
        }
    }

    let ext_root = find_extension_root(temp_dir.path()).ok_or_else(|| {
        PackError::Config(format!(
            "No manifest.json found after extracting remote extension '{}'",
            remote.id
        ))
    })?;

    validate_extension_dir(&ext_root)
        .map_err(|e| PackError::Config(format!("Invalid extension manifest: {}", e)))?;

    bundle_directory(overlay, &ext_root, &remote.id)
}

fn build_remote_archive_name(
    remote: &ExtensionRemoteSource,
    resolved: &ResolvedExtensionSource,
) -> String {
    let suffix = archive_suffix_from_url(&resolved.download_url, resolved.kind);
    format!("{}-remote.{}", remote.id, suffix)
}
