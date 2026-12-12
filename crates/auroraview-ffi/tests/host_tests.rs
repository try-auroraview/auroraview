use std::cell::RefCell;
use std::rc::Rc;
use std::time::Duration;

use auroraview_core::client::{Error as CoreError, Surface};
use auroraview_ffi::{Config, Error, EventKind, Host, Request, Session, Ticket};
use rstest::{fixture, rstest};
use serde_json::{json, Value};

#[derive(Clone)]
struct LocalSurface(Rc<RefCell<Vec<String>>>);

impl Surface for LocalSurface {
    fn navigate(&self, url: &str) -> Result<(), CoreError> {
        self.0.borrow_mut().push(url.into());
        Ok(())
    }
    fn load_html(&self, html: &str) -> Result<(), CoreError> {
        self.0.borrow_mut().push(html.into());
        Ok(())
    }
    fn eval_js(&self, script: &str) -> Result<(), CoreError> {
        self.0.borrow_mut().push(script.into());
        Ok(())
    }
    fn set_bounds(&self, _: i32, _: i32, _: u32, _: u32) -> Result<(), CoreError> {
        Ok(())
    }
    fn set_visible(&self, _: bool) -> Result<(), CoreError> {
        Ok(())
    }
}

impl Drop for LocalSurface {
    fn drop(&mut self) {
        self.0.borrow_mut().push("destroyed".into());
    }
}

struct Fixture {
    session: Session,
    host: Host<LocalSurface>,
    scripts: Rc<RefCell<Vec<String>>>,
}

#[fixture]
fn fixture() -> Fixture {
    let config = serde_json::from_value::<Config>(json!({
        "content":{"kind":"html","value":""},
        "bindings":["api.echo"],"events":["done"]
    }))
    .unwrap();
    let scripts = Rc::new(RefCell::new(Vec::new()));
    let local = scripts.clone();
    let (session, host) = Host::build(&config, || {}, |b| b.attach(LocalSurface(local))).unwrap();
    Fixture {
        session,
        host,
        scripts,
    }
}

fn wait(ticket: Ticket) -> auroraview_ffi::Result<()> {
    std::thread::spawn(move || ticket.wait(Duration::from_secs(1)))
        .join()
        .unwrap()
}

fn call(host: &Host<LocalSurface>, id: &str) {
    host.handle()
        .receive(
            &json!({"type":"call","id":id,"method":"api.echo","params":{"value":7}}).to_string(),
        )
        .unwrap();
}

#[rstest]
fn owner_dispatch_is_required_and_native_errors_reach_the_worker(mut fixture: Fixture) {
    let operation = fixture
        .session
        .request(Request::Emit {
            event: "notice".into(),
            data: json!(7),
        })
        .unwrap();
    assert!(fixture.scripts.borrow().is_empty());
    fixture.host.dispatch().unwrap();
    wait(operation).unwrap();
    assert_eq!(
        fixture.scripts.borrow()[0],
        "window.auroraview.trigger(\"notice\",7);"
    );
    let bad = fixture
        .session
        .request(Request::SetSize {
            width: 0,
            height: 10,
        })
        .unwrap();
    fixture.host.dispatch().unwrap();
    assert!(matches!(
        wait(bad),
        Err(Error::Core(CoreError::InvalidInput("bounds")))
    ));
}

#[rstest]
fn queued_cancellation_prevents_execution(mut fixture: Fixture) {
    let ticket = fixture
        .session
        .request(Request::Navigate {
            url: "https://example.com".into(),
        })
        .unwrap();
    assert!(ticket.cancel());
    fixture.host.dispatch().unwrap();
    assert!(matches!(wait(ticket), Err(Error::Cancelled)));
    assert!(fixture.scripts.borrow().is_empty());
}

#[rstest]
fn owner_cannot_wait_for_itself(fixture: Fixture) {
    let ticket = fixture.session.request(Request::Close).unwrap();
    assert!(matches!(
        ticket.wait(Duration::ZERO),
        Err(Error::Core(CoreError::OwnerThreadWait))
    ));
}

#[rstest]
fn owner_cannot_block_its_event_poll(fixture: Fixture) {
    assert!(matches!(
        fixture.session.poll(Duration::from_secs(1)),
        Err(Error::Core(CoreError::OwnerThreadWait))
    ));
}

#[rstest]
fn fixed_client_rejects_document_replacement_and_extra_capabilities() {
    let mut config: Config = serde_json::from_value(json!({
        "content":{"kind":"fixed_assets","value":{"entry":"C:/example/entry.html","resources":["app.js"]}},
        "bindings":["api.echo"]
    })).unwrap();
    let local = LocalSurface(Rc::new(RefCell::new(Vec::new())));
    let (session, mut host) = Host::build(&config, || {}, |b| b.attach(local)).unwrap();
    for request in [
        Request::LoadHtml { html: "".into() },
        Request::Navigate {
            url: "https://example.invalid".into(),
        },
        Request::On {
            event: "upload".into(),
        },
        Request::Bind {
            method: "other".into(),
        },
    ] {
        assert!(matches!(
            session.request(request),
            Err(Error::InvalidArgument(_))
        ));
    }
    call(&host, "first");
    host.dispatch().unwrap();
    host.close().unwrap();
    assert!(matches!(session.poll(Duration::ZERO), Err(Error::Closed)));
    config.dev_tools = true;
    assert!(config.validate().is_err());
}

#[rstest]
fn protocol_calls_round_trip_with_single_use_tokens(mut fixture: Fixture) {
    call(&fixture.host, "js-1");
    fixture.host.dispatch().unwrap();
    let event = fixture.session.poll(Duration::ZERO).unwrap();
    assert_eq!(event.kind, EventKind::Call);
    assert_eq!(event.data, json!({"value":7}));
    let ticket = fixture
        .session
        .request(Request::Resolve {
            id: event.id,
            value: event.data,
        })
        .unwrap();
    fixture.host.dispatch().unwrap();
    wait(ticket).unwrap();
    assert!(fixture.scripts.borrow()[0].contains("\"result\":{\"value\":7}"));
    let duplicate = fixture
        .session
        .request(Request::Resolve {
            id: event.id,
            value: Value::Null,
        })
        .unwrap();
    fixture.host.dispatch().unwrap();
    assert!(matches!(wait(duplicate), Err(Error::InvalidHandle)));
}

#[rstest]
fn navigation_invalidates_host_reply_tokens(mut fixture: Fixture) {
    call(&fixture.host, "same");
    fixture.host.dispatch().unwrap();
    let event = fixture.session.poll(Duration::ZERO).unwrap();
    let navigation = fixture
        .session
        .request(Request::LoadHtml {
            html: "next".into(),
        })
        .unwrap();
    fixture.host.dispatch().unwrap();
    wait(navigation).unwrap();
    let stale = fixture
        .session
        .request(Request::Resolve {
            id: event.id,
            value: json!("stale"),
        })
        .unwrap();
    fixture.host.dispatch().unwrap();
    assert!(matches!(wait(stale), Err(Error::InvalidHandle)));
    assert!(!fixture
        .scripts
        .borrow()
        .iter()
        .any(|script| script.contains("stale")));
}

#[rstest]
fn capacity_rejects_more_work_without_losing_admitted_commands(mut fixture: Fixture) {
    let tickets: Vec<_> = (0..256)
        .map(|_| {
            fixture
                .session
                .request(Request::SetVisible { visible: true })
                .unwrap()
        })
        .collect();
    assert!(matches!(
        fixture.session.request(Request::Close),
        Err(Error::Busy)
    ));
    fixture.host.dispatch().unwrap();
    for ticket in tickets {
        wait(ticket).unwrap();
    }
}

#[rstest]
fn close_destroys_on_owner_and_settles_queued_work(mut fixture: Fixture) {
    let ticket = fixture
        .session
        .request(Request::SetVisible { visible: true })
        .unwrap();
    fixture.host.close().unwrap();
    assert!(matches!(wait(ticket), Err(Error::Closed)));
    assert!(matches!(
        fixture.session.poll(Duration::ZERO),
        Err(Error::Closed)
    ));
    assert_eq!(*fixture.scripts.borrow(), ["destroyed"]);
}

#[rstest]
fn event_overflow_is_reported_instead_of_silently_discarded(mut fixture: Fixture) {
    for _ in 0..257 {
        fixture
            .host
            .handle()
            .receive(r#"{"type":"event","event":"done","data":true}"#)
            .unwrap();
        fixture.host.dispatch().unwrap();
    }
    let event = fixture.session.poll(Duration::ZERO).unwrap();
    assert_eq!(event.kind, EventKind::Overflow);
    assert_eq!(event.data, json!({"dropped":1}));
}

#[rstest]
#[case(json!({"content":{"kind":"html","value":""},"width":0}))]
#[case(json!({"content":{"kind":"html","value":""},"call_timeout_ms":0}))]
#[case(json!({"content":{"kind":"html","value":""},"bindings":[""]}))]
fn invalid_config_is_rejected_before_building(#[case] config: Value) {
    assert!(serde_json::from_value::<Config>(config)
        .unwrap()
        .validate()
        .is_err());
}

#[rstest]
fn javascript_decimal_reply_tokens_preserve_all_64_bits() {
    let request: Request =
        serde_json::from_value(json!({"command":"resolve","id":u64::MAX.to_string(),"value":null}))
            .unwrap();
    assert!(matches!(request, Request::Resolve { id: u64::MAX, .. }));
}
