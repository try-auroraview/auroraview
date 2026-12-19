//! Native recovery UI. No WebView or remote installer is needed to show it.

use windows::core::{s, w, BOOL, HRESULT, PCWSTR};
use windows::Win32::Foundation::{
    FreeLibrary, GlobalFree, HANDLE, HWND, LPARAM, S_FALSE, S_OK, WPARAM,
};
use windows::Win32::System::DataExchange::{
    CloseClipboard, EmptyClipboard, OpenClipboard, SetClipboardData,
};
use windows::Win32::System::LibraryLoader::{GetProcAddress, LoadLibraryW};
use windows::Win32::System::Memory::{GlobalAlloc, GlobalLock, GlobalUnlock, GMEM_MOVEABLE};
use windows::Win32::UI::Controls::{
    TASKDIALOGCONFIG, TASKDIALOG_BUTTON, TASKDIALOG_NOTIFICATIONS, TDCBF_CANCEL_BUTTON,
    TDF_ALLOW_DIALOG_CANCELLATION, TDF_ENABLE_HYPERLINKS, TDF_SIZE_TO_CONTENT, TDN_BUTTON_CLICKED,
    TDN_HYPERLINK_CLICKED,
};
use windows::Win32::UI::Shell::ShellExecuteW;
use windows::Win32::UI::WindowsAndMessaging::{MessageBoxW, MB_ICONWARNING, MB_OK, SW_SHOWNORMAL};

use super::{RecoveryAction, RecoveryDiagnostic, RuntimeRecovery, DOWNLOAD_URL};

const OPEN: i32 = 100;
const COPY: i32 = 101;
const RETRY: i32 = 102;

type TaskDialogIndirectFn =
    unsafe extern "system" fn(*const TASKDIALOGCONFIG, *mut i32, *mut i32, *mut BOOL) -> HRESULT;

pub(super) struct NativeRecovery;

fn wide(value: &str) -> Vec<u16> {
    value.encode_utf16().chain(Some(0)).collect()
}

impl RuntimeRecovery for NativeRecovery {
    fn present(&self, diagnostic: &RecoveryDiagnostic) -> RecoveryAction {
        let content = wide(&format!(
            "{}\n\n{}\n\n<a href=\"{2}\">{2}</a>",
            diagnostic.guidance, diagnostic.detail, diagnostic.download_url
        ));
        let buttons = [
            TASKDIALOG_BUTTON {
                nButtonID: OPEN,
                pszButtonText: w!("Open Microsoft download page"),
            },
            TASKDIALOG_BUTTON {
                nButtonID: COPY,
                pszButtonText: w!("Copy link"),
            },
            TASKDIALOG_BUTTON {
                nButtonID: RETRY,
                pszButtonText: w!("Retry"),
            },
        ];
        let config = TASKDIALOGCONFIG {
            cbSize: std::mem::size_of::<TASKDIALOGCONFIG>() as u32,
            dwFlags: TDF_ALLOW_DIALOG_CANCELLATION | TDF_ENABLE_HYPERLINKS | TDF_SIZE_TO_CONTENT,
            dwCommonButtons: TDCBF_CANCEL_BUTTON,
            pszWindowTitle: w!("AuroraView - WebView2 Runtime"),
            pszMainInstruction: w!("The window could not start"),
            pszContent: PCWSTR(content.as_ptr()),
            cButtons: buttons.len() as u32,
            pButtons: buttons.as_ptr(),
            nDefaultButton: 2, // Cancel; never open a browser by pressing Enter.
            pfCallback: Some(callback),
            ..Default::default()
        };
        let mut selected = 0;
        // SAFETY: config, UTF-16 content and button storage outlive this modal call.
        // The callback retains no pointers and cannot unwind across the ABI.
        let result = unsafe { show_task_dialog(&config, &mut selected) };
        if result.0 < 0 {
            tracing::warn!(?result, "Cannot display WebView2 recovery dialog");
        }
        if selected == RETRY {
            RecoveryAction::Retry
        } else {
            RecoveryAction::Cancel
        }
    }
}

unsafe fn show_task_dialog(config: &TASKDIALOGCONFIG, selected: &mut i32) -> HRESULT {
    let library = match LoadLibraryW(w!("comctl32.dll")) {
        Ok(library) => library,
        Err(error) => return error.code(),
    };
    let Some(address) = GetProcAddress(library, s!("TaskDialogIndirect")) else {
        let _ = FreeLibrary(library);
        return HRESULT(0x8007_007f_u32 as i32);
    };
    let function: TaskDialogIndirectFn = std::mem::transmute(address);
    let result = function(config, selected, std::ptr::null_mut(), std::ptr::null_mut());
    let _ = FreeLibrary(library);
    result
}

unsafe extern "system" fn callback(
    hwnd: HWND,
    message: TASKDIALOG_NOTIFICATIONS,
    button: WPARAM,
    _: LPARAM,
    _: isize,
) -> HRESULT {
    if message == TDN_HYPERLINK_CLICKED {
        open_download_page(hwnd);
        return S_FALSE;
    }
    if message != TDN_BUTTON_CLICKED {
        return S_OK;
    }
    match button.0 as i32 {
        OPEN => {
            open_download_page(hwnd);
            S_FALSE
        }
        COPY => {
            if copy_link(hwnd).is_err() {
                show_action_error(hwnd, w!("Windows could not copy the link. Select the download URL shown in this dialog or try Copy link again."));
            }
            S_FALSE
        }
        _ => S_OK,
    }
}

fn open_download_page(hwnd: HWND) {
    let url = wide(DOWNLOAD_URL);
    // SAFETY: only the constant official HTTPS URL is passed to the shell.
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
    // SAFETY: constant terminated strings and a live task-dialog owner.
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
    // SAFETY: allocate movable clipboard storage, initialize its entire payload,
    // and transfer ownership only after SetClipboardData succeeds. Close the
    // clipboard on every path after OpenClipboard succeeds.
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
