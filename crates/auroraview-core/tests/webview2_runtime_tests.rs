use std::cell::{Cell, RefCell};
use std::collections::VecDeque;
use std::fs;
use std::path::Path;

use auroraview_core::webview2_runtime::{
    prepare, prepare_with_recovery, validate_runtime_dir, Architecture, RecoveryAction,
    RecoveryDiagnostic, RecoveryKind, RecoverySession, RuntimeError, RuntimeHost, RuntimeOptions,
    RuntimeRecovery, DOWNLOAD_URL,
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

struct Probe {
    results: RefCell<VecDeque<Result<(), RuntimeError>>>,
    installs: Cell<usize>,
    install_fails: bool,
}

impl Probe {
    fn new(results: Vec<Result<(), RuntimeError>>) -> Self {
        Self {
            results: RefCell::new(results.into()),
            installs: Cell::new(0),
            install_fails: false,
        }
    }
}

impl RuntimeHost for Probe {
    fn check(&self) -> Result<(), RuntimeError> {
        self.results
            .borrow_mut()
            .pop_front()
            .expect("unexpected probe")
    }

    fn install(&self, _: &Path) -> Result<(), RuntimeError> {
        self.installs.set(self.installs.get() + 1);
        if self.install_fails {
            Err(RuntimeError::Installation("exit code 42".into()))
        } else {
            Ok(())
        }
    }
}

#[derive(Default)]
struct Presenter {
    diagnostics: RefCell<Vec<RecoveryDiagnostic>>,
    actions: RefCell<VecDeque<RecoveryAction>>,
}

impl RuntimeRecovery for Presenter {
    fn present(&self, diagnostic: &RecoveryDiagnostic) -> RecoveryAction {
        self.diagnostics.borrow_mut().push(diagnostic.clone());
        self.actions
            .borrow_mut()
            .pop_front()
            .unwrap_or(RecoveryAction::Cancel)
    }
}

#[rstest]
#[case(RuntimeError::Missing, RecoveryKind::Missing, "Standalone Installer")]
#[case(RuntimeError::Unavailable("access denied".into()), RecoveryKind::Inconclusive, "does not confirm")]
#[case(RuntimeError::InvalidRuntime { path: "bundle".into(), reason: "wrong architecture".into() }, RecoveryKind::Damaged, "Repair")]
#[case(RuntimeError::Incompatible { detected: "90.0".into(), required: "ICoreWebView2_22".into() }, RecoveryKind::Incompatible, "capability")]
#[case(RuntimeError::Unsupported("required Windows feature unavailable".into()), RecoveryKind::Unsupported, "administrator")]
fn presents_probe_evidence(
    #[case] error: RuntimeError,
    #[case] kind: RecoveryKind,
    #[case] guidance: &str,
) {
    let detail = error.to_string();
    let probe = Probe::new(vec![Err(error)]);
    let presenter = Presenter::default();
    assert!(prepare_with_recovery(
        &RuntimeOptions::default(),
        Architecture::X64,
        &probe,
        true,
        &RecoverySession::new(),
        &presenter
    )
    .is_err());
    let diagnostics = presenter.diagnostics.borrow();
    assert_eq!(diagnostics.len(), 1);
    assert_eq!(diagnostics[0].kind, kind);
    assert_eq!(diagnostics[0].detail, detail);
    assert!(diagnostics[0].guidance.contains(guidance));
    assert!(diagnostics[0].guidance.contains("save your work"));
    assert_eq!(diagnostics[0].download_url, DOWNLOAD_URL);
    assert_eq!(
        serde_json::to_value(&diagnostics[0]).unwrap()["download_url"],
        DOWNLOAD_URL
    );
}

#[rstest]
#[case(false)]
#[case(true)]
fn healthy_runtime_stays_silent_without_a_version_floor(#[case] interactive: bool) {
    // A successful loader probe is authoritative even for an older Runtime.
    let probe = Probe::new(vec![Ok(())]);
    let presenter = Presenter::default();
    prepare_with_recovery(
        &options(),
        Architecture::X64,
        &probe,
        interactive,
        &RecoverySession::new(),
        &presenter,
    )
    .unwrap();
    assert!(presenter.diagnostics.borrow().is_empty());
    assert_eq!(probe.installs.get(), 0);
}

#[rstest]
fn headless_failure_does_not_consume_interactive_prompt() {
    let session = RecoverySession::new();
    let probe = Probe::new(vec![Err(RuntimeError::Missing), Err(RuntimeError::Missing)]);
    let presenter = Presenter::default();
    assert!(prepare_with_recovery(
        &RuntimeOptions::default(),
        Architecture::X64,
        &probe,
        false,
        &session,
        &presenter
    )
    .is_err());
    assert!(presenter.diagnostics.borrow().is_empty());
    assert!(prepare_with_recovery(
        &RuntimeOptions::default(),
        Architecture::X64,
        &probe,
        true,
        &session,
        &presenter
    )
    .is_err());
    assert_eq!(presenter.diagnostics.borrow().len(), 1);
}

#[rstest]
fn repeated_probes_do_not_repeat_cancelled_prompt() {
    let session = RecoverySession::new();
    let probe = Probe::new(vec![Err(RuntimeError::Missing), Err(RuntimeError::Missing)]);
    let presenter = Presenter::default();
    for _ in 0..2 {
        assert!(prepare_with_recovery(
            &RuntimeOptions::default(),
            Architecture::X64,
            &probe,
            true,
            &session,
            &presenter
        )
        .is_err());
    }
    assert_eq!(presenter.diagnostics.borrow().len(), 1);
}

#[rstest]
fn automatic_recovery_success_stays_silent() {
    let probe = Probe::new(vec![Err(RuntimeError::Missing), Ok(())]);
    let presenter = Presenter::default();
    prepare_with_recovery(
        &options(),
        Architecture::X64,
        &probe,
        true,
        &RecoverySession::new(),
        &presenter,
    )
    .unwrap();
    assert_eq!(probe.installs.get(), 1);
    assert!(presenter.diagnostics.borrow().is_empty());
}

#[rstest]
fn reentrant_host_does_not_open_another_prompt() {
    struct Reentrant<'a>(&'a RecoverySession);
    impl RuntimeRecovery for Reentrant<'_> {
        fn present(&self, _: &RecoveryDiagnostic) -> RecoveryAction {
            let presenter = Presenter::default();
            assert!(prepare_with_recovery(
                &RuntimeOptions::default(),
                Architecture::X64,
                &Probe::new(vec![Err(RuntimeError::Missing)]),
                true,
                self.0,
                &presenter
            )
            .is_err());
            assert!(presenter.diagnostics.borrow().is_empty());
            RecoveryAction::Cancel
        }
    }
    let session = RecoverySession::new();
    assert!(prepare_with_recovery(
        &RuntimeOptions::default(),
        Architecture::X64,
        &Probe::new(vec![Err(RuntimeError::Missing)]),
        true,
        &session,
        &Reentrant(&session)
    )
    .is_err());
}

#[rstest]
#[case(false)]
#[case(true)]
fn retry_rechecks_after_failed_automatic_recovery(#[case] install_fails: bool) {
    let mut results = vec![Err(RuntimeError::Missing)];
    if !install_fails {
        results.push(Err(RuntimeError::Missing));
    }
    results.push(Ok(()));
    let mut probe = Probe::new(results);
    probe.install_fails = install_fails;
    let presenter = Presenter::default();
    presenter
        .actions
        .borrow_mut()
        .push_back(RecoveryAction::Retry);
    prepare_with_recovery(
        &options(),
        Architecture::X64,
        &probe,
        true,
        &RecoverySession::new(),
        &presenter,
    )
    .unwrap();
    assert_eq!(probe.installs.get(), 1);
    assert!(probe.results.borrow().is_empty());
    assert_eq!(
        presenter.diagnostics.borrow()[0].kind,
        RecoveryKind::Missing
    );
    assert!(presenter.diagnostics.borrow()[0]
        .detail
        .contains("automatic recovery failed"));
}

#[rstest]
fn retry_failure_updates_diagnostic() {
    let probe = Probe::new(vec![
        Err(RuntimeError::Missing),
        Err(RuntimeError::Unsupported("platform feature".into())),
    ]);
    let presenter = Presenter::default();
    presenter
        .actions
        .borrow_mut()
        .push_back(RecoveryAction::Retry);
    assert!(prepare_with_recovery(
        &RuntimeOptions::default(),
        Architecture::X64,
        &probe,
        true,
        &RecoverySession::new(),
        &presenter
    )
    .is_err());
    let diagnostics = presenter.diagnostics.borrow();
    assert_eq!(diagnostics.len(), 2);
    assert_eq!(diagnostics[1].kind, RecoveryKind::Unsupported);
}

#[rstest]
fn unsupported_platform_does_not_attempt_installation() {
    let probe = Probe::new(vec![Err(RuntimeError::Unsupported(
        "Windows feature".into(),
    ))]);
    assert!(prepare(&options(), Architecture::X64, &probe).is_err());
    assert_eq!(probe.installs.get(), 0);
}

#[rstest]
fn invalid_override_is_preserved_and_rechecked(runtime: TempDir) {
    fs::remove_file(runtime.path().join("msedge.dll")).unwrap();
    struct Repair<'a>(&'a Path, Cell<usize>);
    impl RuntimeRecovery for Repair<'_> {
        fn present(&self, diagnostic: &RecoveryDiagnostic) -> RecoveryAction {
            self.1.set(self.1.get() + 1);
            assert!(diagnostic.fixed_version);
            assert!(diagnostic.guidance.contains("override will be preserved"));
            fs::write(self.0.join("msedge.dll"), b"repaired").unwrap();
            RecoveryAction::Retry
        }
    }
    let host = Host::new(false, false);
    let config = RuntimeOptions {
        directory: Some(runtime.path().to_path_buf()),
        installer: Some("offline.exe".into()),
    };
    let repair = Repair(runtime.path(), Cell::new(0));
    prepare_with_recovery(
        &config,
        Architecture::X64,
        &host,
        true,
        &RecoverySession::new(),
        &repair,
    )
    .unwrap();
    assert_eq!(
        (host.checks.get(), host.installs.get(), repair.1.get()),
        (0, 0, 1)
    );
    assert_eq!(config.directory.as_deref(), Some(runtime.path()));
}
