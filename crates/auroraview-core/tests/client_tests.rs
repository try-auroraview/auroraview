//! Contract tests use an actual owner-local (non-Send) surface.

use std::cell::RefCell;
use std::future::Future;
use std::pin::Pin;
use std::rc::Rc;
use std::sync::{Arc, Mutex};
use std::task::{Context, Poll, Wake, Waker};
use std::thread;
use std::time::Duration;

use auroraview_core::client::{
    Client, ClientBuilder, ClientHandle, Error, Reply, Result, RpcError, Surface,
};
use rstest::{fixture, rstest};
use serde_json::{json, Value};

struct LocalSurface {
    calls: Rc<RefCell<Vec<String>>>,
    fail: bool,
}

impl Surface for LocalSurface {
    fn navigate(&self, url: &str) -> Result<()> {
        self.calls.borrow_mut().push(format!("navigate:{url}"));
        Ok(())
    }
    fn load_html(&self, html: &str) -> Result<()> {
        self.calls.borrow_mut().push(format!("html:{html}"));
        Ok(())
    }
    fn eval_js(&self, script: &str) -> Result<()> {
        if self.fail {
            return Err(Error::Surface("evaluation failed".into()));
        }
        self.calls.borrow_mut().push(script.to_string());
        Ok(())
    }
    fn set_bounds(&self, x: i32, y: i32, width: u32, height: u32) -> Result<()> {
        self.calls
            .borrow_mut()
            .push(format!("bounds:{x},{y},{width},{height}"));
        Ok(())
    }
    fn set_visible(&self, visible: bool) -> Result<()> {
        self.calls.borrow_mut().push(format!("visible:{visible}"));
        Ok(())
    }
}

impl Drop for LocalSurface {
    fn drop(&mut self) {
        self.calls.borrow_mut().push("destroyed".into());
    }
}

struct Fixture {
    client: Client<LocalSurface>,
    handle: ClientHandle,
    calls: Rc<RefCell<Vec<String>>>,
}

#[fixture]
fn fixture() -> Fixture {
    let calls = Rc::new(RefCell::new(Vec::new()));
    let client = ClientBuilder::new(|| {})
        .attach(LocalSurface {
            calls: calls.clone(),
            fail: false,
        })
        .unwrap();
    let handle = client.handle();
    Fixture {
        client,
        handle,
        calls,
    }
}

fn call(handle: &ClientHandle, id: &str, method: &str) {
    handle
        .receive(&json!({"type":"call","id":id,"method":method,"params":{"value":7}}).to_string())
        .unwrap();
}

fn payload(script: &str) -> Value {
    let prefix = "window.auroraview.trigger(\"__auroraview_call_result\",";
    serde_json::from_str(
        script
            .strip_prefix(prefix)
            .unwrap()
            .strip_suffix(");")
            .unwrap(),
    )
    .unwrap()
}

#[rstest]
fn worker_commands_run_only_when_the_ui_owner_dispatches(mut fixture: Fixture) {
    let handle = fixture.handle.clone();
    let operation = thread::spawn(move || handle.navigate("https://example.com").unwrap())
        .join()
        .unwrap();
    assert!(fixture.calls.borrow().is_empty());
    fixture.client.dispatch().unwrap();
    thread::spawn(move || operation.wait(Duration::from_secs(1)).unwrap())
        .join()
        .unwrap();
    assert_eq!(*fixture.calls.borrow(), ["navigate:https://example.com"]);
}

#[rstest]
fn the_ui_owner_cannot_block_on_its_own_queue(fixture: Fixture) {
    assert_eq!(
        fixture
            .handle
            .set_visible(true)
            .unwrap()
            .wait(Duration::ZERO),
        Err(Error::OwnerThreadWait)
    );
}

#[rstest]
fn cancellation_prevents_a_queued_mutation(mut fixture: Fixture) {
    let operation = fixture.handle.set_visible(true).unwrap();
    assert!(operation.cancel());
    fixture.client.dispatch().unwrap();
    assert!(fixture.calls.borrow().is_empty());
    assert!(!operation.cancel());
}

#[rstest]
fn native_failure_reaches_the_operation_instead_of_reporting_success() {
    let mut client = ClientBuilder::new(|| {})
        .attach(LocalSurface {
            calls: Rc::default(),
            fail: true,
        })
        .unwrap();
    let operation = client.handle().emit("event", Value::Null).unwrap();
    client.dispatch().unwrap();
    assert_eq!(
        thread::spawn(move || operation.wait(Duration::from_secs(1)))
            .join()
            .unwrap(),
        Err(Error::Surface("evaluation failed".into()))
    );
}

#[rstest]
fn named_api_uses_existing_wire_format_and_json_results(mut fixture: Fixture) {
    fixture
        .client
        .bind("api.echo", |value, reply| reply.resolve(value).unwrap())
        .unwrap();
    call(&fixture.handle, "1", "api.echo");
    fixture.client.dispatch().unwrap();
    assert_eq!(
        payload(&fixture.calls.borrow()[0]),
        json!({"id":"1","ok":true,"result":{"value":7}})
    );
}

#[rstest]
fn an_async_reply_can_return_from_a_worker(mut fixture: Fixture) {
    fixture
        .client
        .bind("api.echo", |value, reply| {
            thread::spawn(move || reply.resolve(value).unwrap())
                .join()
                .unwrap();
        })
        .unwrap();
    call(&fixture.handle, "1", "api.echo");
    fixture.client.dispatch().unwrap();
    assert_eq!(payload(&fixture.calls.borrow()[0])["ok"], true);
}

#[rstest]
fn dropped_and_unknown_handlers_reject_instead_of_hanging(mut fixture: Fixture) {
    fixture.client.bind("drop", |_value, _reply| {}).unwrap();
    call(&fixture.handle, "1", "missing");
    call(&fixture.handle, "2", "drop");
    fixture.client.dispatch().unwrap();
    let results: Vec<_> = fixture
        .calls
        .borrow()
        .iter()
        .map(|script| payload(script)["error"]["code"].clone())
        .collect();
    assert_eq!(results, [json!("METHOD_NOT_FOUND"), json!("CANCELLED")]);
}

#[rstest]
fn a_business_error_retains_its_code_and_message(mut fixture: Fixture) {
    fixture
        .client
        .bind("fail", |_, reply| {
            reply
                .reject(RpcError::new("BUSINESS", "Invalid selection"))
                .unwrap()
        })
        .unwrap();
    call(&fixture.handle, "1", "fail");
    fixture.client.dispatch().unwrap();
    assert_eq!(
        payload(&fixture.calls.borrow()[0])["error"],
        json!({"code":"BUSINESS","message":"Invalid selection"})
    );
}

#[rstest]
fn navigation_cannot_deliver_a_stale_reply_to_a_reused_js_id(mut fixture: Fixture) {
    let replies: Arc<Mutex<Vec<Reply>>> = Arc::default();
    let captured = replies.clone();
    fixture
        .client
        .bind("defer", move |_, reply| {
            captured.lock().unwrap().push(reply)
        })
        .unwrap();
    call(&fixture.handle, "same-id", "defer");
    fixture.client.dispatch().unwrap();
    fixture.handle.navigation_started().unwrap();
    fixture.client.dispatch().unwrap();
    call(&fixture.handle, "same-id", "defer");
    fixture.client.dispatch().unwrap();
    let newer = replies.lock().unwrap().pop().unwrap();
    let older = replies.lock().unwrap().pop().unwrap();
    older.resolve(json!("old")).unwrap();
    newer.resolve(json!("new")).unwrap();
    fixture.client.dispatch().unwrap();
    assert_eq!(fixture.calls.borrow().len(), 2);
    assert_eq!(payload(&fixture.calls.borrow()[1])["result"], "new");
}

#[rstest]
fn close_settles_pending_work_and_destroys_the_surface_once(mut fixture: Fixture) {
    let operation = fixture.handle.set_visible(true).unwrap();
    fixture.client.close().unwrap();
    fixture.client.close().unwrap();
    assert!(fixture.handle.is_closed());
    assert!(matches!(
        fixture.handle.emit("event", Value::Null),
        Err(Error::Closed)
    ));
    assert_eq!(
        thread::spawn(move || operation.wait(Duration::from_secs(1)))
            .join()
            .unwrap(),
        Err(Error::Closed)
    );
    drop(fixture.client);
    assert_eq!(*fixture.calls.borrow(), ["destroyed"]);
}

#[rstest]
fn queue_admission_is_bounded_and_never_blocks_a_worker(fixture: Fixture) {
    for _ in 0..256 {
        drop(fixture.handle.set_visible(true).unwrap());
    }
    assert!(matches!(
        fixture.handle.set_visible(true),
        Err(Error::QueueFull)
    ));
}

#[rstest]
fn events_do_not_interpolate_unescaped_javascript(mut fixture: Fixture) {
    let name = "a'\"\n";
    drop(
        fixture
            .handle
            .emit(name, json!({"text":"'\"\\\n"}))
            .unwrap(),
    );
    fixture.client.dispatch().unwrap();
    assert_eq!(
        fixture.calls.borrow()[0],
        format!(
            "window.auroraview.trigger({},{});",
            serde_json::to_string(name).unwrap(),
            json!({"text":"'\"\\\n"})
        )
    );
}

#[rstest]
fn frontend_events_run_on_the_owner_and_can_be_unsubscribed(mut fixture: Fixture) {
    let seen = Rc::new(RefCell::new(Vec::new()));
    let captured = seen.clone();
    fixture
        .client
        .on("select", move |value| captured.borrow_mut().push(value))
        .unwrap();
    fixture
        .handle
        .receive(r#"{"type":"event","event":"select","detail":42}"#)
        .unwrap();
    fixture.client.dispatch().unwrap();
    assert!(fixture.client.off("select"));
    fixture
        .handle
        .receive(r#"{"type":"event","event":"select","detail":43}"#)
        .unwrap();
    fixture.client.dispatch().unwrap();
    assert_eq!(*seen.borrow(), [json!(42)]);
}

#[rstest]
fn deadline_expiry_rejects_an_unfinished_api_call() {
    let calls = Rc::new(RefCell::new(Vec::new()));
    let mut client = ClientBuilder::new(|| {})
        .with_call_timeout(Duration::ZERO)
        .attach(LocalSurface {
            calls: calls.clone(),
            fail: false,
        })
        .unwrap();
    let replies: Rc<RefCell<Vec<Reply>>> = Rc::default();
    let captured = replies.clone();
    client
        .bind("defer", move |_, reply| captured.borrow_mut().push(reply))
        .unwrap();
    call(&client.handle(), "1", "defer");
    client.dispatch().unwrap();
    assert_eq!(payload(&calls.borrow()[0])["error"]["code"], "TIMEOUT");
    replies
        .borrow_mut()
        .pop()
        .unwrap()
        .resolve(json!(true))
        .unwrap();
    client.dispatch().unwrap();
    assert_eq!(calls.borrow().len(), 1);
}

#[rstest]
fn abandoned_builder_closes_handles_and_settles_queued_commands() {
    let builder = ClientBuilder::new(|| {});
    let handle = builder.handle();
    let operation = handle.set_visible(true).unwrap();
    drop(builder);
    assert!(handle.is_closed());
    assert_eq!(
        thread::spawn(move || operation.wait(Duration::from_secs(1)))
            .join()
            .unwrap(),
        Err(Error::Closed)
    );
}

struct ReenterWake(ClientHandle);

impl Wake for ReenterWake {
    fn wake(self: Arc<Self>) {
        drop(self.0.emit("awake", Value::Null).unwrap());
    }
}

#[rstest]
fn async_completion_wakes_outside_internal_locks(mut fixture: Fixture) {
    let mut operation = fixture.handle.set_visible(true).unwrap();
    let waker = Waker::from(Arc::new(ReenterWake(fixture.handle.clone())));
    let mut context = Context::from_waker(&waker);
    assert!(Pin::new(&mut operation).poll(&mut context).is_pending());
    fixture.client.dispatch().unwrap();
    assert!(matches!(
        Pin::new(&mut operation).poll(&mut context),
        Poll::Ready(Ok(()))
    ));
    assert_eq!(fixture.calls.borrow().len(), 2);
}

#[rstest]
fn worker_types_are_sendable_without_the_native_view() {
    fn send<T: Send>() {}
    fn sync<T: Sync>() {}
    send::<ClientHandle>();
    sync::<ClientHandle>();
    send::<Reply>();
    send::<auroraview_core::client::Operation>();
}
