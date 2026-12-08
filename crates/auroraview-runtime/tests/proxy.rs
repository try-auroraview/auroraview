use auroraview_runtime::{read_frame, write_frame, ProxyConfig, RuntimeProxy};
use rstest::rstest;
use serde_json::json;
use sidecarkit::{GuardianConfig, GuardianState, RestartDecision, EXIT_EVICTED};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

fn config(host: std::net::SocketAddr) -> ProxyConfig {
    ProxyConfig {
        listen: "127.0.0.1:0".parse().unwrap(),
        host,
        session: "test-session".to_owned(),
        token: "t".repeat(64),
        owner_pid: std::process::id(),
    }
}

fn deadline() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_millis()
        + 2000
}

#[rstest]
fn relays_a_correlated_request_without_executing_host_work() {
    let host = TcpListener::bind("127.0.0.1:0").unwrap();
    let cfg = config(host.local_addr().unwrap());
    let host_thread = std::thread::spawn(move || {
        let (mut stream, _) = host.accept().unwrap();
        let request = read_frame(&mut stream, Duration::from_secs(2)).unwrap();
        assert_eq!(request["method"], "scene.read");
        write_frame(
            &mut stream,
            &json!({"protocol": 1, "session_id": "test-session",
            "id": request["id"], "ok": true, "result": {"nodes": 3}}),
        )
        .unwrap();
    });
    let proxy = RuntimeProxy::bind(cfg).unwrap();
    let address = proxy.address().unwrap();
    let stop = Arc::new(AtomicBool::new(false));
    let stopped = stop.clone();
    let proxy_thread = std::thread::spawn(move || proxy.serve(|| stopped.load(Ordering::Acquire)));
    let mut client = TcpStream::connect(address).unwrap();
    write_frame(
        &mut client,
        &json!({"protocol": 1, "session_id": "test-session",
        "token": "t".repeat(64), "id": "read-1", "method": "scene.read",
        "params": {}, "timeout_ms": 2000, "deadline_ms": deadline()}),
    )
    .unwrap();
    let result = read_frame(&mut client, Duration::from_secs(2)).unwrap();
    assert_eq!(result["result"]["nodes"], 3);
    stop.store(true, Ordering::Release);
    proxy_thread.join().unwrap().unwrap();
    host_thread.join().unwrap();
}

#[rstest]
fn rejects_an_untrusted_client_before_reaching_the_host() {
    let host = TcpListener::bind("127.0.0.1:0").unwrap();
    host.set_nonblocking(true).unwrap();
    let proxy = RuntimeProxy::bind(config(host.local_addr().unwrap())).unwrap();
    let address = proxy.address().unwrap();
    let stop = Arc::new(AtomicBool::new(false));
    let stopped = stop.clone();
    let worker = std::thread::spawn(move || proxy.serve(|| stopped.load(Ordering::Acquire)));
    let mut client = TcpStream::connect(address).unwrap();
    write_frame(
        &mut client,
        &json!({"protocol": 1, "session_id": "test-session",
        "token": "bad", "id": "1", "method": "mutate"}),
    )
    .unwrap();
    let result = read_frame(&mut client, Duration::from_secs(2)).unwrap();
    assert_eq!(result["error"]["code"], "unauthorized");
    assert!(host.accept().is_err());
    stop.store(true, Ordering::Release);
    worker.join().unwrap().unwrap();
}

#[rstest]
fn configuration_cannot_expose_a_host_on_a_remote_interface() {
    let mut cfg = config("127.0.0.1:1234".parse().unwrap());
    cfg.listen = "0.0.0.0:1234".parse().unwrap();
    assert!(cfg.validate().is_err());
}

#[rstest]
fn guardian_dependency_does_not_resurrect_an_evicted_runtime() {
    let mut state = GuardianState::new(GuardianConfig::default());
    assert_eq!(
        state.on_child_exit(Some(EXIT_EVICTED), Duration::from_secs(1), Instant::now()),
        RestartDecision::StopEvicted
    );
}

#[rstest]
fn accepted_connections_wait_for_a_delayed_frame() {
    let host = TcpListener::bind("127.0.0.1:0").unwrap();
    let proxy = RuntimeProxy::bind(config(host.local_addr().unwrap())).unwrap();
    let address = proxy.address().unwrap();
    let stop = Arc::new(AtomicBool::new(false));
    let stopped = stop.clone();
    let worker = std::thread::spawn(move || proxy.serve(|| stopped.load(Ordering::Acquire)));
    for _ in 0..4 {
        let mut client = TcpStream::connect(address).unwrap();
        std::thread::sleep(Duration::from_millis(30));
        write_frame(
            &mut client,
            &json!({"protocol": 1, "session_id": "test-session",
            "token": "t".repeat(64), "id": "slow-writer", "method": "runtime.sidecar_health"}),
        )
        .unwrap();
        assert_eq!(
            read_frame(&mut client, Duration::from_secs(2)).unwrap()["ok"],
            true
        );
    }
    stop.store(true, Ordering::Release);
    worker.join().unwrap().unwrap();
}
