//! The standalone companion only accepts bounded, correlated result objects.

#[path = "../examples/client/companion/protocol.rs"]
mod protocol;

use rstest::rstest;
use serde_json::{json, Value};
use std::io::Cursor;

#[rstest]
fn reads_correlated_metadata() {
    let mut input = Cursor::new(b"{\"id\":2,\"ok\":true,\"result\":{\"scene\":\"Dock\"}}\n");
    let mut output = Vec::new();
    let result = protocol::exchange(&mut input, &mut output, 2, "host.context").unwrap();
    assert_eq!(result, Some(json!({"scene": "Dock"})));
    assert_eq!(
        serde_json::from_slice::<Value>(&output).unwrap(),
        json!({"id":2,"method":"host.context"})
    );
}

#[rstest]
#[case(b"")]
#[case(b"{\"id\":1,\"ok\":true,\"result\":{}}")]
#[case(b"{\"id\":2,\"ok\":true,\"result\":{}}\n")]
#[case(b"{\"id\":1,\"ok\":true,\"result\":[]}\n")]
#[case(b"{\"id\":1,\"ok\":0}\n")]
fn refuses_invalid_replies(#[case] data: &[u8]) {
    assert!(protocol::exchange(&mut Cursor::new(data), &mut Vec::new(), 1, "scene.tree").is_err());
}

#[rstest]
fn refuses_oversized_frames() {
    let input = format!("{{\"id\":1,\"ok\":false}}{}\n", " ".repeat(256 * 1024));
    assert!(protocol::exchange(&mut Cursor::new(input), &mut Vec::new(), 1, "scene.tree").is_err());
}

#[rstest]
fn accepts_an_explicit_error_without_disclosing_details() {
    let mut input = Cursor::new(b"{\"id\":0,\"ok\":false,\"error\":\"host detail\"}\n");
    assert_eq!(
        protocol::exchange(&mut input, &mut Vec::new(), 0, "scene.tree").unwrap(),
        None
    );
}
