use auroraview_runtime::{read_frame, write_frame, ProxyConfig, RuntimeProxy};
use clap::Parser;
use serde_json::json;
use sidecarkit::{watchdog::is_pid_alive, Guardian, OwnerWatchdog, Sidecar, EXIT_CONFIG_ERROR};
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

#[derive(Parser)]
#[command(about = "Host-bound AuroraView sidecar; no GUI or engine SDK in this process")]
struct Args {
    #[arg(long)]
    host: SocketAddr,
    #[arg(long)]
    listen: SocketAddr,
    #[arg(long)]
    session: String,
    #[arg(long)]
    owner_pid: u32,
    #[arg(long, hide = true)]
    child: bool,
}

fn main() {
    std::process::exit(run());
}

fn run() -> i32 {
    let args = Args::parse();
    if sidecarkit::is_suppressed("AURORAVIEW_RUNTIME") {
        return 0;
    }
    let config = ProxyConfig {
        listen: args.listen,
        host: args.host,
        session: args.session,
        owner_pid: args.owner_pid,
        token: std::env::var("AURORAVIEW_RUNTIME_TOKEN").unwrap_or_default(),
    };
    if config.validate().is_err() || config.listen.port() == 0 {
        eprintln!("Invalid runtime endpoint or missing session token");
        return EXIT_CONFIG_ERROR;
    }
    if !is_pid_alive(config.owner_pid) {
        return 0;
    }
    if args.child {
        let service = format!("auroraview-{}", config.session);
        return Sidecar::new(service, env!("CARGO_PKG_VERSION"), 1)
            .env_prefix("AURORAVIEW_RUNTIME")
            .run(|context| {
                let signal = context.shutdown_signal();
                let _watch = OwnerWatchdog::watch_pid(config.owner_pid, signal.clone());
                let _parent = OwnerWatchdog::watch_parent(signal.clone());
                match RuntimeProxy::bind(config) {
                    Ok(proxy) => proxy.serve(|| signal.is_triggered()).map_or(1, |_| 0),
                    Err(_) => EXIT_CONFIG_ERROR,
                }
            });
    }
    let Ok(executable) = std::env::current_exe() else {
        return EXIT_CONFIG_ERROR;
    };
    let child_args = [
        "--host".to_owned(),
        config.host.to_string(),
        "--listen".to_owned(),
        config.listen.to_string(),
        "--session".to_owned(),
        config.session.clone(),
        "--owner-pid".to_owned(),
        config.owner_pid.to_string(),
        "--child".to_owned(),
    ];
    let owner = config.owner_pid;
    Guardian::supervise(executable, child_args)
        .stop_when(move || !is_pid_alive(owner))
        .startup_grace(Duration::from_millis(500))
        .health_check(Duration::from_millis(500), 3, move || ping(&config))
        .run()
}

fn ping(config: &ProxyConfig) -> bool {
    let timeout = Duration::from_millis(150);
    let Ok(mut stream) = TcpStream::connect_timeout(&config.listen, timeout) else {
        return false;
    };
    let request = json!({"protocol": 1, "session_id": config.session, "token": config.token,
        "id": "guardian", "method": "runtime.sidecar_health", "timeout_ms": 150});
    write_frame(&mut stream, &request).is_ok()
        && read_frame(&mut stream, timeout).is_ok_and(|value| value["ok"] == true)
}
