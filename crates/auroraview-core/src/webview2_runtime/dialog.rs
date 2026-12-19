//! Native recovery UI implemented with User32 controls.

use windows::core::{w, PCWSTR};
use windows::Win32::Foundation::{GlobalFree, HANDLE, HWND, LPARAM, LRESULT, WPARAM};
use windows::Win32::System::DataExchange::{
    CloseClipboard, EmptyClipboard, OpenClipboard, SetClipboardData,
};
use windows::Win32::System::Memory::{GlobalAlloc, GlobalLock, GlobalUnlock, GMEM_MOVEABLE};
use windows::Win32::UI::Shell::ShellExecuteW;
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, DestroyWindow, DispatchMessageW, GetMessageW,
    GetWindowLongPtrW, PostQuitMessage, RegisterClassW, SetWindowLongPtrW, ShowWindow,
    TranslateMessage, CS_HREDRAW, CS_VREDRAW, CW_USEDEFAULT, ES_AUTOHSCROLL, ES_READONLY,
    GWLP_USERDATA, HMENU, MSG, SW_SHOW, WINDOW_EX_STYLE, WINDOW_STYLE, WM_CLOSE, WM_COMMAND,
    WM_CREATE, WM_DESTROY, WM_NCDESTROY, WNDCLASSW, WS_CAPTION, WS_CHILD, WS_EX_CLIENTEDGE,
    WS_EX_DLGMODALFRAME, WS_OVERLAPPED, WS_SYSMENU, WS_TABSTOP, WS_VISIBLE,
};
use windows::Win32::UI::WindowsAndMessaging::{MessageBoxW, MB_ICONWARNING, MB_OK, SW_SHOWNORMAL};

use super::{RecoveryAction, RecoveryDiagnostic, RuntimeRecovery, DOWNLOAD_URL};

const OPEN: usize = 100;
const COPY: usize = 101;
const RETRY: usize = 102;
const CANCEL: usize = 103;

pub(super) struct NativeRecovery;

struct DialogState {
    action: RecoveryAction,
}

fn wide(value: &str) -> Vec<u16> {
    value.encode_utf16().chain(Some(0)).collect()
}

impl RuntimeRecovery for NativeRecovery {
    fn present(&self, diagnostic: &RecoveryDiagnostic) -> RecoveryAction {
        unsafe { present_dialog(diagnostic) }
    }
}

unsafe fn present_dialog(diagnostic: &RecoveryDiagnostic) -> RecoveryAction {
    let class_name = w!("AuroraViewWebView2Recovery");
    let instance =
        windows::Win32::System::LibraryLoader::GetModuleHandleW(None).unwrap_or_default();
    let class = WNDCLASSW {
        hInstance: instance.into(),
        lpszClassName: class_name,
        lpfnWndProc: Some(window_proc),
        style: CS_HREDRAW | CS_VREDRAW,
        ..Default::default()
    };
    let _ = RegisterClassW(&class);
    let mut state = Box::new(DialogState {
        action: RecoveryAction::Cancel,
    });
    let state_ptr = (&mut *state) as *mut DialogState;
    let window = CreateWindowExW(
        WINDOW_EX_STYLE(WS_EX_DLGMODALFRAME.0),
        class_name,
        w!("AuroraView - WebView2 Runtime"),
        WINDOW_STYLE(WS_OVERLAPPED.0 | WS_CAPTION.0 | WS_SYSMENU.0),
        CW_USEDEFAULT,
        CW_USEDEFAULT,
        620,
        330,
        None,
        None,
        Some(instance.into()),
        Some(state_ptr.cast()),
    )
    .ok();
    let Some(window) = window else {
        return RecoveryAction::Cancel;
    };
    let message = wide(&format!("{}\n\n{}", diagnostic.guidance, diagnostic.detail));
    let url = wide(diagnostic.download_url);
    let _ = CreateWindowExW(
        WINDOW_EX_STYLE(0),
        w!("STATIC"),
        PCWSTR(message.as_ptr()),
        WINDOW_STYLE(WS_CHILD.0 | WS_VISIBLE.0),
        20,
        20,
        570,
        130,
        Some(window),
        None,
        Some(instance.into()),
        None,
    );
    let _ = CreateWindowExW(
        WS_EX_CLIENTEDGE,
        w!("EDIT"),
        PCWSTR(url.as_ptr()),
        WINDOW_STYLE(WS_CHILD.0 | WS_VISIBLE.0 | WS_TABSTOP.0 | ES_READONLY as u32 | ES_AUTOHSCROLL as u32),
        20,
        165,
        570,
        25,
        Some(window),
        None,
        Some(instance.into()),
        None,
    );
    for (id, label, x) in [
        (OPEN, "Open download page", 20),
        (COPY, "Copy link", 165),
        (RETRY, "Retry", 310),
        (CANCEL, "Cancel", 455),
    ] {
        let label = wide(label);
        let _ = CreateWindowExW(
            WINDOW_EX_STYLE(0),
            w!("BUTTON"),
            PCWSTR(label.as_ptr()),
            WINDOW_STYLE(WS_CHILD.0 | WS_VISIBLE.0 | WS_TABSTOP.0),
            x,
            220,
            130,
            32,
            Some(window),
            Some(HMENU(id as *mut core::ffi::c_void)),
            Some(instance.into()),
            None,
        );
    }
    let _ = ShowWindow(window, SW_SHOW);
    let mut message = MSG::default();
    while GetMessageW(&mut message, None, 0, 0).as_bool() {
        let _ = TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    state.action
}

unsafe extern "system" fn window_proc(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    if message == WM_CREATE {
        let create = &*(lparam.0 as *const windows::Win32::UI::WindowsAndMessaging::CREATESTRUCTW);
        SetWindowLongPtrW(window, GWLP_USERDATA, create.lpCreateParams as isize);
    }
    let state = GetWindowLongPtrW(window, GWLP_USERDATA) as *mut DialogState;
    match message {
        WM_COMMAND if !state.is_null() => {
            match wparam.0 & 0xffff {
                OPEN => open_download_page(window),
                COPY => {
                    if copy_link(window).is_err() {
                        show_action_error(window, w!("Windows could not copy the link."));
                    }
                }
                RETRY => (*state).action = RecoveryAction::Retry,
                CANCEL => (*state).action = RecoveryAction::Cancel,
                _ => return DefWindowProcW(window, message, wparam, lparam),
            }
            if (wparam.0 & 0xffff) == RETRY || (wparam.0 & 0xffff) == CANCEL {
                DestroyWindow(window).ok();
            }
            LRESULT(0)
        }
        WM_CLOSE => {
            if !state.is_null() {
                (*state).action = RecoveryAction::Cancel;
            }
            DestroyWindow(window).ok();
            LRESULT(0)
        }
        WM_DESTROY => {
            PostQuitMessage(0);
            LRESULT(0)
        }
        WM_NCDESTROY => {
            SetWindowLongPtrW(window, GWLP_USERDATA, 0);
            DefWindowProcW(window, message, wparam, lparam)
        }
        _ => DefWindowProcW(window, message, wparam, lparam),
    }
}

fn open_download_page(hwnd: HWND) {
    let url = wide(DOWNLOAD_URL);
    let result = unsafe {
        ShellExecuteW(
            Some(hwnd),
            w!("open"),
            PCWSTR(url.as_ptr()),
            PCWSTR::null(),
            PCWSTR::null(),
            SW_SHOWNORMAL,
        )
    };
    if result.0 as isize <= 32 {
        show_action_error(
            hwnd,
            w!("Windows could not open the browser. Copy the link and open it manually."),
        );
    }
}

fn show_action_error(hwnd: HWND, message: PCWSTR) {
    unsafe {
        MessageBoxW(
            Some(hwnd),
            message,
            w!("WebView2 Runtime"),
            MB_OK | MB_ICONWARNING,
        );
    }
}

fn copy_link(hwnd: HWND) -> windows::core::Result<()> {
    let value = wide(DOWNLOAD_URL);
    unsafe {
        let memory = GlobalAlloc(GMEM_MOVEABLE, value.len() * 2)?;
        let pointer = GlobalLock(memory).cast::<u16>();
        if pointer.is_null() {
            let error = windows::core::Error::from_thread();
            let _ = GlobalFree(Some(memory));
            return Err(error);
        }
        std::ptr::copy_nonoverlapping(value.as_ptr(), pointer, value.len());
        let _ = GlobalUnlock(memory);
        OpenClipboard(Some(hwnd))?;
        let result = EmptyClipboard()
            .and_then(|()| SetClipboardData(13, Some(HANDLE(memory.0))).map(|_| ()));
        let _ = CloseClipboard();
        if result.is_err() {
            let _ = GlobalFree(Some(memory));
        }
        result
    }
}
