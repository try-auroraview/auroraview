//! Exercise operator overrides in subprocesses without mutating the test runner.

use std::collections::HashMap;
use std::process::Command;

use auroraview_cli::inject_environment_variables;
use auroraview_core::webview2_runtime::{INSTALLER_ENV, RUNTIME_DIR_ENV};
use rstest::rstest;

#[rstest]
#[case(RUNTIME_DIR_ENV, None)]
#[case(RUNTIME_DIR_ENV, Some(""))]
#[case(RUNTIME_DIR_ENV, Some("operator runtime"))]
#[case(INSTALLER_ENV, None)]
#[case(INSTALLER_ENV, Some(""))]
#[case(INSTALLER_ENV, Some("operator installer.exe"))]
fn operator_override_precedes_manifest(#[case] name: &str, #[case] value: Option<&str>) {
    let mut child = Command::new(std::env::current_exe().unwrap());
    child
        .args(["--exact", "environment_child", "--nocapture"])
        .env("AURORAVIEW_TEST_ENV_KEY", name)
        .env(
            "AURORAVIEW_TEST_ENV_EXPECTED",
            value
                .filter(|value| !value.is_empty())
                .unwrap_or("manifest path"),
        );
    match value {
        Some(value) => {
            child.env(name, value);
        }
        None => {
            child.env_remove(name);
        }
    }
    let output = child.output().unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stdout)
    );
}

#[rstest]
fn environment_child() {
    let Ok(name) = std::env::var("AURORAVIEW_TEST_ENV_KEY") else {
        return;
    };
    inject_environment_variables(&HashMap::from([(
        name.clone(),
        "manifest path".to_string(),
    )]));
    assert_eq!(
        std::env::var(name).unwrap(),
        std::env::var("AURORAVIEW_TEST_ENV_EXPECTED").unwrap()
    );
}
