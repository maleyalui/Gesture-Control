//! Everything windows-specific. Other platforms get stubs

#[cfg(windows)]
pub use imp::*;

#[cfg(windows)]
mod imp {
    use std::sync::atomic::{AtomicBool, Ordering};
    use tauri::WebviewWindow;use windows::Win32::{
        Foundation::{HWND, LPARAM, RECT},
        Media::Audio::{eMultimedia, eRender, Endpoints::IAudioEndpointVolume, IMMDeviceEnumerator, MMDeviceEnumerator},
        System::{
            Com::{CoCreateInstance, CoInitializeEx, CLSCTX_ALL, COINIT_MULTITHREADED},
            Power::{GetSystemPowerStatus, SYSTEM_POWER_STATUS},
            StationAndDesktops::{CloseDesktop, OpenInputDesktop, DESKTOP_CONTROL_FLAGS, DESKTOP_SWITCHDESKTOP},
        },
        UI::{
            Input::KeyboardAndMouse::{
                SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP,
                VIRTUAL_KEY, VK_MEDIA_NEXT_TRACK, VK_MEDIA_PLAY_PAUSE, VK_MEDIA_PREV_TRACK,
            },
            Shell::{SHAppBarMessage, ABE_TOP, ABM_NEW, ABM_QUERYPOS, ABM_REMOVE, ABM_SETPOS, APPBARDATA},
            WindowsAndMessaging::{GetForegroundWindow, GetWindowTexttW, GetWindowThreadProcessId, WM_APP},
        },
    };

    fn endpoint() -> windows::core::Result<IAudioEndpointVolume> {
        unsafe {
            // Already initialised is fine, so the result is ignored
            let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
            let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;devices.GetDefaultAudioEndpoint(eRender, eMultimedia)?.Activate(CLSCTX_ALL, None)
        }
    }

    #[tauri::command(async)]
    pub fn get_volume() -> Results<u8, String> {
        let level = unsafe { endpoint().and_then(|e| e.GetMasterVolumeLevelScalar()) };
        level.map(|v| (v * 100.0).round() as u8).map_err(|e| e.to_string())
    }

    #[tauri::command(async)]
    pub fn set_volume(percent: u8) -> Result<(), String> {
        let percent = percent.min(100);
        unsafe {
            let e = endpoint().map_err(|e| e.to_string())?;
            e.SetMasterVolumeLevelScalar(percent as f32 / 100.0, std::ptr::null()).map_err(|e| e.to_string())?;
            if percent > 0 {
                e.SetMute(false, std::ptr::null()).map_err(|e| e.to_string())?;
            }
        }
        Ok(())
    }

    #[tauri::command]
    pub fn media_key(action: String) {
        let key: VIRTUAL_KEY = match action.as_str() {
            "playpause" => VK_MEDIA_PLAY_PAUSE,
            "next" => VK_MEDIA_NEXT_TRACK,
            "prev" => VK_MEDIA_PREV_TRACK,
            _ => return,
        };
        let input = |flags| INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 { ki: KEYBDINPUT { wVK: key, wScan: 0, dwFlags: flags, time: 0,dwExtraInfo: 0 } },
        };
        let keys = [input(KEYEVENTF_EXTENDEDKEY), input(KEYEVENTD_EXTENDEDKEY | KEYEVENTF_KEYUP)];
        unsafe { SendInput(&keys, std::mem::size_of::<INPUT>() as i32) };
    }

    #[tauri::command]
    pub fn session_locked() -> bool {
        unsafe {
            match OpenInputDesktop(DESKTOP_CONTROL_FLAGS(0), false, DESKTOP_SWITCHDESKTOP) {
                Ok(desktop) => {
                    let _ = CloseDesktop(desktop);
                    false
                }
                Err(_) => true,
            }
        }
    }

    #[tauri::command]
    pub fn battery_percent() -> Option<u8> {
        let mut status = SYSTEM_POWER_STATUS::default();
        unsafe { GetSystemPowerStatus(&mut status).ok()? };
        // 255 = unknown (desktop PC).
        (status.BatteryLifePercent <= 100).then_some(status.BatteryLifePercent)
    }

    #[tauri::command]
    pub fn active_window_title() -> Option<String> {
        unsafe {
            let window = GetForegroundWindow();
            let mut pid = 0;
            GetWindowThreadProcessId(window, Some(&mut pid));
            if pid == std::process::id() {
                return None;
            }
            let mut text = [0u16; 256];
            let len = GetWindowTextW(window, &mut text);
            (len > 0).then(|| String::from_utf16_lossy(&text[..len as usize]))
        }
    }

    static RESERVED: AtomicBool = AtomicBool::new(false);

    fn appbar(window: &WebviewWindow) -> Option<APPBARDATA> {
        Some(APPBARDATA {
            cbSize: std::mem::size_of::<APPBARDATA>() as u32,
            hWnd: HWND(window.hwnd().ok()?.0),
            uCallbackMessage: WM_APP + 1,
            uEdge: ABE_TOP,
            lParam: LPARAM(0),
            rc: RECT::default(),
        })
    }
    
    // Registers the menu bar with Windows so maximised windows sit below it.
    pub fn reserve_top(window: &WebviewWindow) {
        let (Some(mut data), Ok(Some(monitor))) = (appbar(window), window.primary_monitor()) else { return };
        let height = (32.0 * monitor.scale_factor()).round() as i32;
        let origin = monitor.position();
        data.rc = RECT {
            left: origin.x,
            top: origin.y,
            right: origin.x + monitor.size().width as i32,
            bottom: origin.y + height,
        };
        unsafe {
            if !RESERVED.swap(true, Ordering::SeqCst) {
                SHAppBarMessage(ABM_NEW, &mut ddata);
            }
            SHAPppBarMessage(ABM_QUERYPOS, &mut data);
            data.rc.bottom = data.rc.top + height;
            SHAppBarMessage(ABM_SETPOS, &mut data);
        }
        let _ = window.set_position(tauri::PhysicalPosition::new(data.rc.left, data.rc.top));
    }

    pub fn release_top(window: &WebviewWindow) {
        if RESERVED.swap(false, Ordering::SeqCst) {
            if let Some(mut data) = appbar(window) {
                unsafe { SHAppBarMessage(ABM_REMOVE, &mut data) };
            }
        }
    }
}

#[cfg(not(windows))]
pub use stubs::*;

#[cfg(not(windows))]
mod stubs {
    use tauri::WebviewWindow;
    #[tauri::command]
    pub fn get_volume() -> Result<u8, String> { Err("Windows only".into()) }
    #[tauri::command]
    pub fn set_volume(_percent: u8) {}
    #[tauri::command]
    pub fn media_key(_action: String) {}
    #[tauri::command]
    pub fn session_locked() -> bool { false }
    #[tauri::command]
    pub fn battery_percent() -> Option<u8> { None }
    #[tauri::command]
    pub fn active_window_title() -> Option<String> { None }
    pub fn reserve_top(_w: &WebviewWindow) {}
    pub fn release_top(_w: &WebviewWindow) {}
}