use std::ffi::CString;
use std::ptr;

use auroraview_ffi::*;
use rstest::rstest;

#[rstest]
fn unknown_tokens_never_dereference_foreign_memory() {
    assert_eq!(av_abi_version(), 1);
    assert_eq!(
        av_client_features(),
        u32::from(cfg!(all(windows, feature = "native")))
    );
    assert_eq!(av_client_release(u64::MAX), AvStatus::InvalidHandle);
    assert_eq!(av_operation_wait(u64::MAX, 0), AvStatus::InvalidHandle);
    assert_eq!(av_operation_cancel(u64::MAX), AvStatus::InvalidHandle);
    assert_eq!(av_operation_release(u64::MAX), AvStatus::InvalidHandle);
}

#[rstest]
fn invalid_config_clears_output_and_supplies_a_thread_local_error() {
    let mut handle = 99;
    let config = CString::new("{}").unwrap();
    // SAFETY: `config` and `handle` remain valid throughout the call.
    assert_eq!(
        unsafe { av_client_create(config.as_ptr(), &mut handle) },
        AvStatus::InvalidArgument
    );
    assert_eq!(handle, 0);
    // SAFETY: The error string is borrowed on this thread before the next call.
    assert!(!unsafe { std::ffi::CStr::from_ptr(av_last_error()) }.is_empty());
}

#[rstest]
fn null_pointers_and_repeated_empty_event_free_are_safe() {
    // SAFETY: These nulls are explicitly supported as rejected inputs.
    assert_eq!(
        unsafe { av_client_create(ptr::null(), ptr::null_mut()) },
        AvStatus::InvalidArgument
    );
    let mut event = AvEvent::default();
    // SAFETY: The event is initialized storage with no foreign allocations.
    unsafe {
        av_event_free(&mut event);
        av_event_free(&mut event);
        av_event_free(ptr::null_mut());
    }
}
