use std::fs;

use auroraview_pack::{webview2, Manifest, OverlayData, OverlayReader, PackConfig, PackManager};
use rstest::{fixture, rstest};
use tempfile::TempDir;

#[fixture]
fn source() -> TempDir {
    let source = tempfile::tempdir().unwrap();
    let runtime = source.path().join("fixed runtime");
    fs::create_dir_all(runtime.join("EBWebView/x64")).unwrap();
    for file in [
        "msedgewebview2.exe",
        "msedge.dll",
        "EBWebView/x64/EmbeddedBrowserWebView.dll",
    ] {
        fs::write(runtime.join(file), file.as_bytes()).unwrap();
    }
    fs::write(source.path().join("installer.exe"), b"offline installer").unwrap();
    source
}

fn overlay(source: &TempDir) -> OverlayData {
    let mut config = PackConfig::url("https://example.com");
    config.webview2.runtime_dir = Some(source.path().join("fixed runtime"));
    config.webview2.installer = Some(source.path().join("installer.exe"));
    let mut overlay = OverlayData::new(config);
    webview2::bundle(&mut overlay).unwrap();
    overlay
}

#[rstest]
fn bundle_preserves_nested_bridge_and_omits_source_paths(source: TempDir) {
    let overlay = overlay(&source);
    assert!(overlay
        .assets
        .iter()
        .any(|(name, _)| name == "__webview2__/runtime/EBWebView/x64/EmbeddedBrowserWebView.dll"));
    let config = serde_json::to_string(&overlay.config).unwrap();
    assert!(!config.contains("fixed runtime"));
    assert!(overlay.config.webview2.runtime_dir.is_none());
}

#[rstest]
fn extracted_bundle_is_independent_of_original_files(source: TempDir) {
    let overlay = overlay(&source);
    let cache = tempfile::tempdir().unwrap();
    drop(source);
    let extracted = webview2::extract(&overlay, cache.path()).unwrap();
    assert!(extracted
        .runtime_dir
        .unwrap()
        .join("EBWebView/x64/EmbeddedBrowserWebView.dll")
        .is_file());
    assert_eq!(
        fs::read(extracted.installer.unwrap()).unwrap(),
        b"offline installer"
    );
}

#[rstest]
fn missing_and_truncated_cache_entries_are_restored(source: TempDir) {
    let overlay = overlay(&source);
    let cache = tempfile::tempdir().unwrap();
    let first = webview2::extract(&overlay, cache.path()).unwrap();
    let bridge = first
        .runtime_dir
        .unwrap()
        .join("EBWebView/x64/EmbeddedBrowserWebView.dll");
    fs::remove_file(&bridge).unwrap();
    fs::write(first.installer.as_ref().unwrap(), b"truncated").unwrap();
    let second = webview2::extract(&overlay, cache.path()).unwrap();
    assert!(bridge.is_file());
    assert_eq!(
        fs::read(second.installer.unwrap()).unwrap(),
        b"offline installer"
    );
}

#[rstest]
#[case("__webview2__/../escape.exe")]
#[case("__webview2__/runtime/../../escape.exe")]
#[case("__webview2__/runtime/..\\escape.exe")]
#[case("__webview2__//escape.exe")]
fn rejects_paths_outside_bundle(#[case] name: &str) {
    let mut overlay = OverlayData::new(PackConfig::url("https://example.com"));
    overlay.add_asset(name, b"bad".to_vec());
    let cache = tempfile::tempdir().unwrap();
    assert!(webview2::extract(&overlay, cache.path()).is_err());
}

#[rstest]
fn unconfigured_bundle_does_not_create_cache() {
    let overlay = OverlayData::new(PackConfig::url("https://example.com"));
    let cache = tempfile::tempdir().unwrap();
    let unused = cache.path().join("unused");
    let result = webview2::extract(&overlay, &unused).unwrap();
    assert!(result.runtime_dir.is_none() && result.installer.is_none());
    assert!(!unused.exists());
}

#[rstest]
fn manifest_paths_resolve_relative_to_manifest_directory(source: TempDir) {
    let manifest: Manifest = toml::from_str(
        r#"
        [package]
        name = "runtime-test"
        [frontend]
        url = "https://example.com"
        [bundle.windows.webview2]
        runtime_dir = "fixed runtime"
        installer = "installer.exe"
    "#,
    )
    .unwrap();
    let config = PackConfig::from_manifest(&manifest, source.path()).unwrap();
    assert_eq!(
        config.webview2.runtime_dir,
        Some(source.path().join("fixed runtime"))
    );
    assert_eq!(
        config.webview2.installer,
        Some(source.path().join("installer.exe"))
    );
}

#[rstest]
#[case(false)]
#[case(true)]
fn pack_manager_embeds_dependencies_in_executable(source: TempDir, #[case] fixed: bool) {
    let output = tempfile::tempdir().unwrap();
    let mut config = PackConfig::url("https://example.com")
        .with_output("webview2-test")
        .with_output_dir(output.path());
    config.webview2.installer = Some(source.path().join("installer.exe"));
    if fixed {
        config.webview2.runtime_dir = Some(source.path().join("fixed runtime"));
    }
    let packed = PackManager::new()
        .with_runtime(std::env::current_exe().unwrap())
        .pack(&config)
        .unwrap();
    let overlay = OverlayReader::read(&packed.executable).unwrap().unwrap();
    let cache = tempfile::tempdir().unwrap();
    let extracted = webview2::extract(&overlay, cache.path()).unwrap();
    assert!(extracted.installer.unwrap().is_file());
    assert_eq!(extracted.runtime_dir.is_some(), fixed);
    assert!(overlay.config.webview2.installer.is_none());
}
