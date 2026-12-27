#![cfg(feature = "window-chrome")]

use auroraview_core::window_chrome::{
    decode, enabled, initialization_script, state_script, Action,
};
use rstest::rstest;
use serde_json::json;
use tao::window::ResizeDirection;

#[rstest]
#[case("n", ResizeDirection::North)]
#[case("ne", ResizeDirection::NorthEast)]
#[case("e", ResizeDirection::East)]
#[case("se", ResizeDirection::SouthEast)]
#[case("s", ResizeDirection::South)]
#[case("sw", ResizeDirection::SouthWest)]
#[case("w", ResizeDirection::West)]
#[case("nw", ResizeDirection::NorthWest)]
fn accepts_all_sdk_resize_edges(#[case] edge: &str, #[case] expected: ResizeDirection) {
    let command =
        json!({"type":"command","cmd":"window.start_resize","payload":{"direction":edge}});
    assert!(matches!(
        decode(&command.to_string(), Some("auroraview.localhost")),
        Some(Action::Resize(dir)) if dir == expected
    ));
}

#[rstest]
#[case("window.start_resize")]
#[case("window.reload")]
#[case("window.destroy")]
#[case("window.start_resize.extra")]
#[case("window.move_to")]
fn rejects_unknown_or_incomplete_commands(#[case] command: &str) {
    let request = json!({"type":"command","cmd":command,"payload":{"direction":"invalid"}});
    assert!(decode(&request.to_string(), None).is_none());
}

#[rstest]
fn only_application_commands_can_remove_the_native_frame() {
    let command = json!({"type":"command","cmd":"window.chrome_ready","payload":{}}).to_string();
    assert!(matches!(
        decode(&command, Some("localhost")),
        Some(Action::Ready)
    ));
    assert!(decode(&command, Some("other.example")).is_none());
    assert!(decode(&command.replace("command", "event"), None).is_none());
    assert!(decode("not json", None).is_none());
}

#[rstest]
fn escapes_title_as_data() {
    let title = "AuroraView \"panel\"\n第二行";
    let script = initialization_script(title, false);
    assert!(script.contains(&json!(title).to_string()));
    assert!(!script.contains("__AURORA_FRAME_"));
}

#[rstest]
#[case("window.minimize")]
#[case("window.toggle_maximize")]
#[case("window.start_drag")]
#[case("window.close")]
#[case("window.chrome_native")]
fn decodes_all_window_control_commands(#[case] cmd: &str) {
    let payload = json!({"type":"command","cmd":cmd,"payload":{}}).to_string();
    let action = decode(&payload, Some("auroraview.localhost"));
    assert!(action.is_some());
    match cmd {
        "window.minimize" => assert!(matches!(action, Some(Action::Minimize))),
        "window.toggle_maximize" => assert!(matches!(action, Some(Action::ToggleMaximize))),
        "window.start_drag" => assert!(matches!(action, Some(Action::Drag))),
        "window.close" => assert!(matches!(action, Some(Action::Close))),
        "window.chrome_native" => assert!(matches!(action, Some(Action::Native))),
        _ => unreachable!(),
    }
}

#[rstest]
fn allows_native_fallback_for_cross_origin_and_rejects_oversized_messages() {
    let native = json!({"type":"command","cmd":"window.chrome_native","payload":{}}).to_string();
    assert!(matches!(
        decode(&native, Some("external.example")),
        Some(Action::Native)
    ));
    let oversized = format!(
        r#"{{"type":"command","cmd":"window.close","payload":{{"pad":"{}"}}}}"#,
        "x".repeat(520)
    );
    assert!(oversized.len() > 512);
    assert!(decode(&oversized, Some("localhost")).is_none());
}

#[rstest]
fn enabled_respects_env_override() {
    let prev = std::env::var_os("AURORAVIEW_WINDOW_FRAME");
    std::env::remove_var("AURORAVIEW_WINDOW_FRAME");
    assert!(enabled());
    std::env::set_var("AURORAVIEW_WINDOW_FRAME", "native");
    assert!(!enabled());
    std::env::set_var("AURORAVIEW_WINDOW_FRAME", "system");
    assert!(!enabled());
    match prev {
        Some(v) => std::env::set_var("AURORAVIEW_WINDOW_FRAME", v),
        None => std::env::remove_var("AURORAVIEW_WINDOW_FRAME"),
    }
}

#[rstest]
#[case(true)]
#[case(false)]
fn state_script_reports_maximized_flag(#[case] maximized: bool) {
    let script = state_script(maximized);
    assert!(script.contains("window.auroraview.trigger('window:chrome'"));
    assert!(script.contains(&format!("{{maximized:{maximized}}}")));
}
