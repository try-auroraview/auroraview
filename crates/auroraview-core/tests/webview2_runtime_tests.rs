use std::cell::Cell;
use std::fs;
use std::path::Path;

use auroraview_core::webview2_runtime::{
    prepare, validate_runtime_dir, Architecture, RuntimeError, RuntimeHost, RuntimeOptions,
};
use rstest::{fixture, rstest};
use tempfile::TempDir;

#[fixture]
fn runtime() -> TempDir {
    let root = tempfile::tempdir().unwrap();
    fs::write(root.path().join("msedgewebview2.exe"), b"browser").unwrap();
    fs::write(root.path().join("msedge.dll"), b"engine").unwrap();
    for (arch, machine) in [("x86", 0x014c_u16), ("x64", 0x8664), ("arm64", 0xaa64)] {
        let dir = root.path().join("EBWebView").join(arch);
        fs::create_dir_all(&dir).unwrap();
        let mut pe = vec![0_u8; 70];
        pe[..2].copy_from_slice(b"MZ");
        pe[60..64].copy_from_slice(&64_u32.to_le_bytes());
        pe[64..68].copy_from_slice(b"PE\0\0");
        pe[68..70].copy_from_slice(&machine.to_le_bytes());
        fs::write(dir.join("EmbeddedBrowserWebView.dll"), pe).unwrap();
    }
    root
}

#[rstest]
#[case(Architecture::X86)]
#[case(Architecture::X64)]
#[case(Architecture::Arm64)]
fn accepts_complete_runtime(runtime: TempDir, #[case] arch: Architecture) {
    validate_runtime_dir(runtime.path(), arch).unwrap();
}

#[rstest]
#[case("msedgewebview2.exe")]
#[case("msedge.dll")]
#[case("EBWebView/x64/EmbeddedBrowserWebView.dll")]
fn reports_exact_missing_file(runtime: TempDir, #[case] missing: &str) {
    let file = runtime.path().join(missing);
    fs::remove_file(&file).unwrap();
    let error = validate_runtime_dir(runtime.path(), Architecture::X64).unwrap_err();
    assert!(error
        .to_string()
        .replace('\\', "/")
        .contains(&file.display().to_string().replace('\\', "/")));
}

#[rstest]
fn rejects_x86_bridge_in_x64_directory(runtime: TempDir) {
    fs::copy(
        runtime
            .path()
            .join("EBWebView/x86/EmbeddedBrowserWebView.dll"),
        runtime
            .path()
            .join("EBWebView/x64/EmbeddedBrowserWebView.dll"),
    )
    .unwrap();
    let error = validate_runtime_dir(runtime.path(), Architecture::X64).unwrap_err();
    assert!(error.to_string().contains("0x8664"));
}

#[rstest]
#[case(b"".as_slice())]
#[case(b"not a PE binary".as_slice())]
fn rejects_invalid_bridge(runtime: TempDir, #[case] bytes: &[u8]) {
    fs::write(
        runtime
            .path()
            .join("EBWebView/x64/EmbeddedBrowserWebView.dll"),
        bytes,
    )
    .unwrap();
    assert!(validate_runtime_dir(runtime.path(), Architecture::X64).is_err());
}

struct Host {
    available: Cell<bool>,
    repairs: bool,
    install_fails: bool,
    checks: Cell<usize>,
    installs: Cell<usize>,
}

impl Host {
    fn new(available: bool, repairs: bool) -> Self {
        Self {
            available: Cell::new(available),
            repairs,
            install_fails: false,
            checks: Cell::new(0),
            installs: Cell::new(0),
        }
    }
}

impl RuntimeHost for Host {
    fn check(&self) -> Result<(), RuntimeError> {
        self.checks.set(self.checks.get() + 1);
        if self.available.get() {
            Ok(())
        } else {
            Err(RuntimeError::Unavailable("missing x64 bridge".into()))
        }
    }

    fn install(&self, _: &Path) -> Result<(), RuntimeError> {
        self.installs.set(self.installs.get() + 1);
        if self.install_fails {
            return Err(RuntimeError::Installation("exit code 42".into()));
        }
        self.available.set(self.repairs);
        Ok(())
    }
}

fn options() -> RuntimeOptions {
    RuntimeOptions {
        directory: None,
        installer: Some("offline installer.exe".into()),
    }
}

#[rstest]
fn healthy_system_skips_installer() {
    let host = Host::new(true, false);
    prepare(&options(), Architecture::X64, &host).unwrap();
    assert_eq!(host.installs.get(), 0);
}

#[rstest]
fn missing_system_is_installed_and_rechecked() {
    let host = Host::new(false, true);
    prepare(&options(), Architecture::X64, &host).unwrap();
    assert_eq!((host.installs.get(), host.checks.get()), (1, 2));
}

#[rstest]
fn successful_installer_does_not_hide_incomplete_runtime() {
    let host = Host::new(false, false);
    let error = prepare(&options(), Architecture::X64, &host).unwrap_err();
    assert!(error.to_string().contains("still unusable"));
    assert_eq!(host.installs.get(), 1);
}

#[rstest]
fn installer_failure_preserves_exit_information() {
    let mut host = Host::new(false, false);
    host.install_fails = true;
    let error = prepare(&options(), Architecture::X64, &host).unwrap_err();
    assert!(error.to_string().contains("exit code 42"));
}

#[rstest]
fn missing_runtime_without_installer_has_recovery_guidance() {
    let error = prepare(
        &RuntimeOptions::default(),
        Architecture::X64,
        &Host::new(false, false),
    )
    .unwrap_err();
    assert!(error
        .to_string()
        .contains("WEBVIEW2_BROWSER_EXECUTABLE_FOLDER"));
}

#[rstest]
fn complete_fixed_runtime_bypasses_system(runtime: TempDir) {
    let host = Host::new(false, false);
    let mut config = options();
    config.directory = Some(runtime.path().to_path_buf());
    prepare(&config, Architecture::X64, &host).unwrap();
    assert_eq!((host.checks.get(), host.installs.get()), (0, 0));
}

#[rstest]
fn invalid_override_does_not_run_an_unrelated_system_installer(runtime: TempDir) {
    fs::remove_file(
        runtime
            .path()
            .join("EBWebView/x64/EmbeddedBrowserWebView.dll"),
    )
    .unwrap();
    let host = Host::new(true, true);
    let mut config = options();
    config.directory = Some(runtime.path().to_path_buf());
    assert!(prepare(&config, Architecture::X64, &host).is_err());
    assert_eq!((host.checks.get(), host.installs.get()), (0, 0));
}
