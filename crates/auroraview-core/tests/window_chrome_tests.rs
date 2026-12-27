#![cfg(feature = "window-chrome")]

use auroraview_core::window_chrome::{decode, initialization_script, Action};
use rstest::rstest;
use serde_json::json;

#[rstest]
#[case("n")]
#[case("ne")]
#[case("e")]
#[case("se")]
#[case("s")]
#[case("sw")]
#[case("w")]
#[case("nw")]
fn accepts_all_sdk_resize_edges(#[case] edge: &str) {
    let command =
        json!({"type":"command","cmd":"window.start_resize","payload":{"direction":edge}});
    assert!(matches!(
        decode(&command.to_string(), Some("auroraview.localhost")),
        Some(Action::Resize(_))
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
