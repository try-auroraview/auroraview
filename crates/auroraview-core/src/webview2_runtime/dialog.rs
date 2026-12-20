//! Native recovery UI implemented with User32 controls.

use windows::core::{w, PCWSTR};
use windows::Win32::Foundation::{GlobalFree, HANDLE, HWND, LPARAM, LRESULT, WPARAM};
use windows::Win32::Graphics::Gdi::{
    GetStockObject, GetSysColorBrush, COLOR_3DFACE, DEFAULT_GUI_FONT,
};
use windows::Win32::System::DataExchange::{
    CloseClipboard, EmptyClipboard, OpenClipboard, SetClipboardData,
};
use windows::Win32::System::Memory::{GlobalAlloc, GlobalLock, GlobalUnlock, GMEM_MOVEABLE};
use windows::Win32::UI::Shell::ShellExecuteW;
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, DestroyWindow, DispatchMessageW, GetMessageW,
    GetWindowLongPtrW, IsDialogMessageW, PostMessageW, RegisterClassW, SendMessageW,
    SetWindowLongPtrW, ShowWindow, TranslateMessage, BS_DEFPUSHBUTTON, CS_HREDRAW, CS_VREDRAW,
    CW_USEDEFAULT, ES_AUTOHSCROLL, ES_AUTOVSCROLL, ES_MULTILINE, ES_READONLY, GWLP_USERDATA, HMENU,
    IDC_ARROW, MSG, SW_SHOW, WINDOW_EX_STYLE, WINDOW_STYLE, WM_CLOSE, WM_COMMAND, WM_CREATE,
    WM_DESTROY, WM_KEYDOWN, WM_NCDESTROY, WM_NULL, WM_SETFONT, WNDCLASSW, WS_CAPTION, WS_CHILD,
    WS_EX_CLIENTEDGE, WS_EX_DLGMODALFRAME, WS_OVERLAPPED, WS_SYSMENU, WS_TABSTOP, WS_VISIBLE,
    WS_VSCROLL,
};
use windows::Win32::UI::WindowsAndMessaging::{MessageBoxW, MB_ICONWARNING, MB_OK, SW_SHOWNORMAL};

use super::{RecoveryAction, RecoveryDiagnostic, RuntimeRecovery, DOWNLOAD_URL};

const OPEN: usize = 100;
const COPY: usize = 101;
const RETRY: usize = 102;
const CANCEL: usize = 2;

pub(super) struct NativeRecovery;

struct DialogState {
    action: RecoveryAction,
    done: bool,
}

fn wide(value: &str) -> Vec<u16> {
    value.encode_utf16().chain(Some(0)).collect()
}

fn set_font(control: HWND, font: windows::Win32::Graphics::Gdi::HGDIOBJ) {
    // SAFETY: the control and stock font handles are valid for this process-local window.
    unsafe {
        let _ = SendMessageW(
            control,
            WM_SETFONT,
            Some(WPARAM(font.0 as usize)),
            Some(LPARAM(1)),
        );
    }
}

impl RuntimeRecovery for NativeRecovery {
    fn present(&self, diagnostic: &RecoveryDiagnostic) -> RecoveryAction {
        unsafe { present_dialog(diagnostic) }
    }
}

unsafe fn present_dialog(diagnostic: &RecoveryDiagnostic) -> RecoveryAction {
    // SAFETY: all User32 handles and UTF-16 buffers are owned by this modal call.
    let class_name = w!("AuroraViewWebView2Recovery");
    let instance =
        windows::Win32::System::LibraryLoader::GetModuleHandleW(None).unwrap_or_default();
    let class = WNDCLASSW {
        hInstance: instance.into(),
        lpszClassName: class_name,
        lpfnWndProc: Some(window_proc),
        style: CS_HREDRAW | CS_VREDRAW,
        hCursor: windows::Win32::UI::WindowsAndMessaging::LoadCursorW(None, IDC_ARROW)
            .unwrap_or_default(),
        hbrBackground: GetSysColorBrush(COLOR_3DFACE),
        ..Default::default()
    };
    let _ = RegisterClassW(&class);
    let mut state = Box::new(DialogState {
        action: RecoveryAction::Cancel,
        done: false,
    });
    let state_ptr = (&mut *state) as *mut DialogState;
    let window = CreateWindowExW(
        WINDOW_EX_STYLE(WS_EX_DLGMODALFRAME.0),
        class_name,
        w!("AuroraView - WebView2 Runtime"),
        WINDOW_STYLE(WS_OVERLAPPED.0 | WS_CAPTION.0 | WS_SYSMENU.0),
        CW_USEDEFAULT,
        CW_USEDEFAULT,
        680,
        410,
        None,
        None,
        Some(instance.into()),
        Some(state_ptr.cast()),
    )
    .ok();
    let Some(window) = window else {
        return RecoveryAction::Cancel;
    };
    let message =
        wide(&format!("{}\n\n{}", diagnostic.guidance, diagnostic.detail).replace('\n', "\r\n"));
    let url = wide(diagnostic.download_url);
    let font = GetStockObject(DEFAULT_GUI_FONT);
    let text = CreateWindowExW(
        WS_EX_CLIENTEDGE,
        w!("EDIT"),
        PCWSTR(message.as_ptr()),
        WINDOW_STYLE(
            WS_CHILD.0
                | WS_VISIBLE.0
                | ES_MULTILINE as u32
                | ES_READONLY as u32
                | ES_AUTOVSCROLL as u32
                | WS_VSCROLL.0,
        ),
        20,
        20,
        630,
        180,
        Some(window),
        None,
        Some(instance.into()),
        None,
    );
    if let Ok(text) = text {
        set_font(text, font);
    }
    let url_box = CreateWindowExW(
        WS_EX_CLIENTEDGE,
        w!("EDIT"),
        PCWSTR(url.as_ptr()),
        WINDOW_STYLE(
            WS_CHILD.0 | WS_VISIBLE.0 | WS_TABSTOP.0 | ES_READONLY as u32 | ES_AUTOHSCROLL as u32,
        ),
        20,
        215,
        630,
        25,
        Some(window),
        None,
        Some(instance.into()),
        None,
    );
    if let Ok(url_box) = url_box {
        set_font(url_box, font);
    }
    for (id, label, x, width) in [
        (OPEN, "Open Microsoft download page", 20, 220),
        (COPY, "Copy link", 252, 118),
        (RETRY, "Retry", 382, 134),
        (CANCEL, "Cancel", 528, 122),
    ] {
        let label = wide(label);
        let button_style = WS_CHILD.0
            | WS_VISIBLE.0
            | WS_TABSTOP.0
            | if id == CANCEL {
                BS_DEFPUSHBUTTON as u32
            } else {
                0
            };
        let button = CreateWindowExW(
            WINDOW_EX_STYLE(0),
            w!("BUTTON"),
            PCWSTR(label.as_ptr()),
            WINDOW_STYLE(button_style),
            x,
            310,
            width,
            36,
            Some(window),
            Some(HMENU(id as *mut core::ffi::c_void)),
            Some(instance.into()),
            None,
        );
        if let Ok(button) = button {
            set_font(button, font);
        }
    }
    let _ = ShowWindow(window, SW_SHOW);
    let mut message = MSG::default();
    loop {
        if state.done {
            break;
        }
        let result = GetMessageW(&mut message, None, 0, 0);
        if result.0 > 0 {
            if IsDialogMessageW(window, &message).as_bool() {
                continue;
            }
            let _ = TranslateMessage(&message);
            DispatchMessageW(&message);
        } else if result.0 == 0 {
            if !state.done {
                DestroyWindow(window).ok();
                windows::Win32::UI::WindowsAndMessaging::PostQuitMessage(message.wParam.0 as i32);
            }
            break;
        } else {
            DestroyWindow(window).ok();
            break;
        }
    }
    state.action
}

unsafe extern "system" fn window_proc(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    // SAFETY: User32 invokes this callback with a live window and message payload.
    if message == WM_CREATE {
        let create = &*(lparam.0 as *const windows::Win32::UI::WindowsAndMessaging::CREATESTRUCTW);
        SetWindowLongPtrW(window, GWLP_USERDATA, create.lpCreateParams as isize);
    }
    let state = GetWindowLongPtrW(window, GWLP_USERDATA) as *mut DialogState;
    match message {
        WM_COMMAND if !state.is_null() && ((wparam.0 >> 16) & 0xffff) == 0 => {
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
        WM_KEYDOWN if wparam.0 == 0x1b => {
            if !state.is_null() {
                (*state).action = RecoveryAction::Cancel;
            }
            DestroyWindow(window).ok();
            LRESULT(0)
        }
        WM_DESTROY => {
            if !state.is_null() {
                (*state).done = true;
            }
            let _ = PostMessageW(None, WM_NULL, WPARAM(0), LPARAM(0));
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
    // SAFETY: only the fixed official HTTPS URL is passed to ShellExecuteW.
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
    // SAFETY: the owner window and null-terminated static message are valid.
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
    // SAFETY: clipboard ownership is transferred only after successful SetClipboardData.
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
        let result = (|| {
            OpenClipboard(Some(hwnd))?;
            let result = EmptyClipboard()
                .and_then(|()| SetClipboardData(13, Some(HANDLE(memory.0))).map(|_| ()));
            let _ = CloseClipboard();
            result
        })();
        if result.is_err() {
            let _ = GlobalFree(Some(memory));
        }
        result
    }
}
