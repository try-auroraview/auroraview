//! Native asset resolution runs without creating a window.

use auroraview_core::client::FrontendAssets;
use http::{Request, StatusCode};
use rstest::rstest;
use std::fs;

#[rstest]
fn built_assets_keep_relative_paths_and_encoded_names() {
    let root = tempfile::tempdir().unwrap();
    fs::write(
        root.path().join("index.html"),
        "<script src='./app.js'></script>",
    )
    .unwrap();
    fs::write(root.path().join("app.js"), "window.ready = true;").unwrap();
    fs::write(root.path().join("file with spaces.txt"), "encoded").unwrap();
    let assets = FrontendAssets::open(root.path()).unwrap();
    let result = assets.response(
        Request::get("https://auroraview.localhost/app.js?v=1")
            .body(vec![])
            .unwrap(),
    );
    assert_eq!(result.status(), StatusCode::OK);
    assert_eq!(result.body().as_ref(), b"window.ready = true;");
    let encoded = assets.response(
        Request::get("https://auroraview.localhost/file%20with%20spaces.txt")
            .body(vec![])
            .unwrap(),
    );
    assert_eq!(encoded.body().as_ref(), b"encoded");
}

#[rstest]
#[case("/../outside.txt")]
#[case("/%2e%2e/outside.txt")]
#[case("/C:/outside.txt")]
fn asset_requests_cannot_escape_the_declared_root(#[case] path: &str) {
    let root = tempfile::tempdir().unwrap();
    fs::write(root.path().join("index.html"), "entry").unwrap();
    let assets = FrontendAssets::open(root.path()).unwrap();
    let result = assets.response(
        Request::get(format!("https://auroraview.localhost{path}"))
            .body(vec![])
            .unwrap(),
    );
    assert_ne!(result.status(), StatusCode::OK);
}

#[rstest]
fn missing_entry_is_rejected_before_creating_a_view() {
    let root = tempfile::tempdir().unwrap();
    assert!(FrontendAssets::open(root.path()).is_err());
}

#[rstest]
fn html_filename_is_encoded_in_the_entry_url() {
    let root = tempfile::tempdir().unwrap();
    let html = root.path().join("my panel.html");
    fs::write(&html, "entry").unwrap();
    assert!(FrontendAssets::open(&html)
        .unwrap()
        .entry_url()
        .ends_with("my%20panel.html"));
}

#[rstest]
fn literal_percent_in_a_filename_is_not_decoded_as_a_path_separator() {
    let root = tempfile::tempdir().unwrap();
    let html = root.path().join("page%2Fname.html");
    fs::write(&html, "entry").unwrap();
    let assets = FrontendAssets::open(&html).unwrap();
    assert!(assets.entry_url().ends_with("page%252Fname.html"));
    let result = assets.response(Request::get(assets.entry_url()).body(vec![]).unwrap());
    assert_eq!(result.status(), StatusCode::OK);
    assert_eq!(result.body().as_ref(), b"entry");
}

#[cfg(unix)]
#[rstest]
fn symlink_target_outside_the_asset_root_is_denied() {
    let root = tempfile::tempdir().unwrap();
    let outside = tempfile::NamedTempFile::new().unwrap();
    fs::write(root.path().join("index.html"), "entry").unwrap();
    std::os::unix::fs::symlink(outside.path(), root.path().join("escape.txt")).unwrap();
    let assets = FrontendAssets::open(root.path()).unwrap();
    let result = assets.response(
        Request::get("https://auroraview.localhost/escape.txt")
            .body(vec![])
            .unwrap(),
    );
    assert_eq!(result.status(), StatusCode::FORBIDDEN);
}
