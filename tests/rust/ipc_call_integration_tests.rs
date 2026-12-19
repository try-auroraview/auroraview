//! Call dispatch failures must settle the requesting promise without replay.

use _core::ipc::{IpcHandler, IpcMessage, MessageQueue, WebViewMessage};
use rstest::rstest;
use serde_json::{json, Value};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

fn call(id: Option<&str>) -> IpcMessage {
    IpcMessage {
        event: "probe.neverBound".to_string(),
        data: json!({"id": id, "params": {}}),
        id: id.map(str::to_string),
    }
}

fn response(queue: &MessageQueue) -> Value {
    match queue
        .pop()
        .expect("a dispatch failure must produce a response")
    {
        WebViewMessage::EmitEvent { event_name, data } => {
            assert_eq!(event_name, "__auroraview_call_result");
            assert!(
                queue.is_empty(),
                "a failed call must receive exactly one response"
            );
            data
        }
        other => panic!("expected a call result event, got {other:?}"),
    }
}

#[rstest]
#[case("call-1")]
#[case("call-'\\\"-\u{2028}")]
fn missing_method_returns_original_id(#[case] id: &str) {
    let handler = IpcHandler::new();
    let queue = MessageQueue::new();
    handler.handle_call(call(Some(id)), &queue);
    assert_eq!(
        response(&queue),
        json!({
            "type": "call_result", "id": id, "ok": false,
            "error": {
                "name": "MethodNotFound", "code": "METHOD_NOT_FOUND",
                "message": "No handler registered for event: probe.neverBound"
            }
        })
    );
}

#[rstest]
fn calls_without_id_and_events_do_not_emit_results() {
    let handler = IpcHandler::new();
    let queue = MessageQueue::new();
    handler.handle_call(call(None), &queue);
    assert!(handler.handle_message(call(Some("event-id"))).is_err());
    assert!(queue.is_empty());
}

#[rstest]
fn registration_does_not_replay_rejected_call() {
    let handler = IpcHandler::new();
    let queue = MessageQueue::new();
    handler.handle_call(call(Some("old")), &queue);
    assert_eq!(response(&queue)["id"], "old");

    let calls = Arc::new(AtomicUsize::new(0));
    let seen = calls.clone();
    handler.on("probe.neverBound", move |message| {
        assert_eq!(message.id.as_deref(), Some("new"));
        seen.fetch_add(1, Ordering::SeqCst);
        Ok(json!({"status": "accepted"}))
    });
    assert_eq!(calls.load(Ordering::SeqCst), 0);
    handler.handle_call(call(Some("new")), &queue);
    assert_eq!(calls.load(Ordering::SeqCst), 1);
    assert!(
        queue.is_empty(),
        "accepted calls own their asynchronous completion"
    );
}

#[rstest]
#[case("callback failed")]
#[case("No handler registered for event: probe.neverBound")]
fn callback_failure_is_not_reported_as_missing_method(#[case] error: &str) {
    let handler = IpcHandler::new();
    let queue = MessageQueue::new();
    let message = error.to_string();
    handler.on("probe.neverBound", move |_| Err(message.clone()));
    handler.handle_call(call(Some("failed")), &queue);
    let result = response(&queue);
    assert_eq!(result["id"], "failed");
    assert_eq!(result["ok"], false);
    assert_eq!(result["error"]["code"], "IPC_DISPATCH_ERROR");
    assert_eq!(result["error"]["message"], error);
}

#[rstest]
fn control_call_after_missing_method_still_completes() {
    let handler = IpcHandler::new();
    let queue = Arc::new(MessageQueue::new());
    let reply_queue = queue.clone();
    handler.on("control", move |message| {
        reply_queue.push(WebViewMessage::EmitEvent {
            event_name: "__auroraview_call_result".to_string(),
            data: json!({"id": message.id, "ok": true, "result": "pong"}),
        });
        Ok(Value::Null)
    });
    handler.handle_call(call(Some("missing")), &queue);
    assert_eq!(response(&queue)["ok"], false);
    handler.handle_call(
        IpcMessage {
            event: "control".to_string(),
            data: Value::Null,
            id: Some("control-id".to_string()),
        },
        &queue,
    );
    assert_eq!(
        response(&queue),
        json!({"id": "control-id", "ok": true, "result": "pong"})
    );
}
