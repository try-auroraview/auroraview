use auroraview_cli::packed::startup::{read_ready, PongDeadline, StartupState};
use rstest::rstest;
use std::io::{BufRead, Cursor};
use std::process::{Command, Stdio};
use std::sync::{mpsc, Arc};
use std::time::{Duration, Instant};

fn python_command() -> &'static str {
    if Command::new("python3")
        .arg("--version")
        .output()
        .map(|output| output.status.success())
        .unwrap_or(false)
    {
        "python3"
    } else {
        "python"
    }
}

#[rstest]
#[case(r#"{"type":"ready","handlers":[]}"#, true)]
#[case(r#"{"type":"ready","handlers":["echo"]}"#, true)]
#[case(r#"{"type":"other","handlers":[]}"#, false)]
#[case(r#"{"type":"ready","handlers":[1]}"#, false)]
#[case(r#"{"type":"ready"}"#, false)]
#[case("invalid JSON", false)]
#[case("", false)]
fn handshake_validation(#[case] line: &str, #[case] valid: bool) {
    assert_eq!(read_ready(&mut Cursor::new(line)).is_ok(), valid);
}

#[rstest]
fn handshake_preserves_responses() {
    let mut reader = Cursor::new("{\"type\":\"ready\",\"handlers\":[]}\nresponse\n");
    assert!(read_ready(&mut reader).unwrap().is_empty());
    let mut next = String::new();
    reader.read_line(&mut next).unwrap();
    assert_eq!(next, "response\n");
}

#[rstest]
fn handshake_read_error_fails() {
    struct Broken;
    impl std::io::Read for Broken {
        fn read(&mut self, _: &mut [u8]) -> std::io::Result<usize> {
            Err(std::io::Error::from(std::io::ErrorKind::BrokenPipe))
        }
    }
    assert!(read_ready(&mut std::io::BufReader::new(Broken)).is_err());
}

#[rstest]
fn slow_start_becomes_ready_once() {
    let state = StartupState::default();
    // A slow-start warning leaves the state pending.
    assert!(!state.is_ready());
    assert!(state.ready());
    assert!(state.is_ready());
    assert!(!state.ready());
    assert!(!state.fail());
}

#[rstest]
fn failed_start_cannot_be_revived() {
    let state = StartupState::default();
    assert!(state.fail());
    assert!(!state.ready());
    assert!(!state.fail());
    assert!(!state.is_ready());
}

#[rstest]
#[case(7)]
#[case(9)]
#[case(11)]
fn pong_window_starts_at_handshake(#[case] startup_seconds: u64) {
    let spawned = Instant::now();
    let ready = spawned + Duration::from_secs(startup_seconds);
    let mut deadline = PongDeadline::default();
    assert!(!deadline.expired(ready));
    deadline.refresh(ready);
    let pong = ready + Duration::from_millis(200);
    assert!(!deadline.expired(pong));
    deadline.refresh(pong);
    assert!(!deadline.expired(pong + Duration::from_millis(7999)));
    assert!(deadline.expired(pong + Duration::from_secs(8)));
}

#[rstest]
fn startup_result_has_one_winner() {
    let state = StartupState::default();
    std::thread::scope(|scope| {
        let ready = scope.spawn(|| state.ready());
        let failed = scope.spawn(|| state.fail());
        assert_ne!(ready.join().unwrap(), failed.join().unwrap());
    });
}

#[rstest]
#[case(false)]
#[case(true)]
fn quiet_child_can_only_complete_pending_startup(#[case] deadline_expired: bool) {
    let mut child = Command::new(python_command())
        .args([
            "-u",
            "-c",
            "import time; time.sleep(11); print('{\"type\":\"ready\",\"handlers\":[]}')",
        ])
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .spawn()
        .unwrap();
    let stdout = child.stdout.take().unwrap();
    let state = Arc::new(StartupState::default());
    let worker_state = state.clone();
    let (tx, rx) = mpsc::channel();
    let worker = std::thread::spawn(move || {
        let handlers = read_ready(&mut std::io::BufReader::new(stdout));
        let accepted = handlers.is_ok() && worker_state.ready();
        let _ = tx.send((handlers, accepted));
    });
    let slow = rx.recv_timeout(Duration::from_secs(10));
    let still_starting = state.is_starting();
    if deadline_expired {
        state.fail();
    }
    let result = rx.recv_timeout(Duration::from_secs(25));
    // Always reap the controlled child, including assertion failures.
    let _ = child.kill();
    let _ = child.wait();
    worker.join().unwrap();
    assert!(matches!(slow, Err(mpsc::RecvTimeoutError::Timeout)));
    assert!(still_starting);
    let (handlers, accepted) = result.unwrap();
    assert!(handlers.unwrap().is_empty());
    assert_eq!(accepted, !deadline_expired);
    assert_eq!(state.is_ready(), !deadline_expired);
    assert!(!state.ready());
}
