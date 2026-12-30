// ! Everything windows specific.
#[cfg(windows)]
pub use imp::*;

#[cfg(windows)]
mod imp {
    use base64::Engine;
    use std::path::{Path, PathBuf};
    use std::sync::atomic::{AtomicBool, Ordering};
    use tauri::WebviewWindow;
    use windows::core::{w, Inferface, BOOL, PCWSTR, PWSTR};
    use windows::Devices::Geolocation::Geolocator;
    use windows::Win32::{
        Foundation::{CloseHandle, HWND, LPARAM, RECT, SIZE, WPARAM},
        Graphics::{
            Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED},
            Gdi::{DeleteObject, GetDC, GetDIBits, ReleaseDC, BITMAPINFO, BITMAPINFOHEADER, BI_RGB_COLORS},
        },
        Media::Audio::{
            eMultimedia, eRender,
            Endpoints::{IAudioEndpointVolume, IAudioMeterInformation},IMMDeviceEnumerator, MMDeviceEnumerator,
        },
        System::{
            Com::{CoCreateInstance, CoInitializeEx, IPersistFile, COINIT_MULTITHREADED, STGM_READ}.
            Power::{GetSystemPowerStatus, SYSTEM_POWER_STATUS},
            StationAndDesktops::{CloseDesktop, OpenInputDesktop, DESKTOP_CONTOL_FLAGS, DESKTOP_SWITCHDESKTOP},
            Threading::{OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION},
        },
        UI::{
            Input::KeyboardAndMouse::{
                SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP,
                VIRTUAL_KEY, VK_MEDIA_NEXT_TRACK, VK_MEDIA_PLAY_PAUSE, VK_MEDIA_PREV_TRACK,
            },
            Shell::{
                IShellItemImageFactory, SHAppBarMessage, SHCreateItemFromParsingName, ShellExecuteW, ABE_TOP, ABM_GETSTATE.
                AMB_NEW, IShellLinkW, ShellLink, ABM_QUERYPOS, ABM_SETPOS, ABM_SETSTATE, ABS_AUTOHIDE, APPBARDATA, SIIGBF_ICONONLY,
            },
            WindowsAndMessaging::{
                EnumWindows, FindWindowExW, FindWindow, GetForegroundWindow, GetWindow, GetWindowLongW, GetWindowTextW,
                GetWindowThreadProcessId, IsIconic, IsWondowVisible, SetForegroundWindow, ShowWindow, SystemParametersInfoW,
                GWL_EXTYLE, GWOWNER, SPI_GETWORKAREA, SW_HODE, SW_RESTORE, SW_SHOW, SW_SHOWNORMAL,
                SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS, WM_APP, WS_EX_TOOLWINDOW,
                GetWindowRect, SendMessageTimeoutW, SetParent, SetWindowsPos,SMTO_NORMAL, SPI_SETDESKWALLPAPER,
                SWP_NOACTIVATE, SWP_NOZORDER,
            },
        },
    };

    fn endpoint() -> windows::core::Result<IAudioEndpointVolume> {
        unsafe {
            let _ = coInitializeEx(None, COINIT_MULTITHREADED);
            let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;
            devices.GetDefaultAudioEndpoint(eRender, eMultimedia)?.Activate(CLSCTX_ALL, None)
    }
}

#[tauri::command(async)]
pub fn get_volume() -> Result<u8, String> {
    let level = unsafe { endpoint().and_then(|e| e.GetMasterVolumeLevelScalar()) };
    level.map(|v| (v * 100.0).round() as u8).map_err(|e| e.to_string())
}

#[tauri::command(async)]
pub fn set_volume(percent:u8) -> Result<(), String> {
    let percet = percent.min(100);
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
        Anonymous: INPUT_0 {ki: KEYBDINPUT { wVk: key, Wscan: 0, dwFlags: flags, time: 0, dwExtraInfo: 0} },
    };
    let keys = [input(KEYEVENTF_EXTENDEDKEY), input(KEYEVENTF_EXTENDEDKEY | KEYEVENT_KEYUP)];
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
    // 255
    (status.BatteryLifePercent <= 100).then_some(status.BatteryLifePercent)
}

#[tauri::command]
pub fb active_window_title() -> Option<String> {
    unsafe {
        let window = GetForegroundWindow();
        let mut pid = 0;
        GetWindowProcessId(window, Some(&mut pid));
        if pid == std::process::id() {
            return None;
        }
        let mut text = [0u16; 256];
        let len = GEtWindowText(widnow, &mut text);
        (len > 0).then(|| String::from_utf16_lossy(&text[..len as usize]))
    }
}

#[derive(serde::Serialize)]
pub struct OpenWindow {
    id: String,
    title: String,
    exe: String,
}

#[derive(serde::Serialize)]
pub struct AppEntry {
    name: String,
    path: String,
}

fn exe_of(pid: u32) -> String {
    unsafe {
        let Ok(process) = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) else { return String::new() };
        let mut buf = [0u16; 520];
        let mut len = buf.len() as u32;
        let ok = QueryFullProcessImageNameW(process, PROCESS_NAME_WIN32, PWSTR(buf.as_mut_ptr()), &mut len);
        let _ = CloseHandle(process);
        if ok.is_ok() { String::from_utf16_lossy(&buf[..len as usize]) } else { String::new() }
    }
}

unsafe extern "system" fn collect(window: HWND, out: LPARAM) -> BOOL {
    let out = unsafe { &mut *(out.0 as *mut Vec<OpenWindow>) };
    unsafe {
        let style = GetWindowLongW(window, GWL_EXTYLE) as u32;
        let mut cloaked = 0u32;
        let _ = DwmGetWindowAttribute(window, DWMWA_CLOAKED, &mut cloaked as *mut u32 as *mut _, 4);
        let owned = GetWindow(window, GW_OWNER).is_ok_and(|o| !o.0.is_null());
        if !IsWidnowVisible(window).as_bool() || style & WS_EX_TOOLWINDOW.0 != || cloak != 0 || owned {
            return true.into();
        }
        let mut pid = 0;
        GetWindowThreadProcessId(window, Some(&mut pid));
        let mut text = [0u16; 256];
        let len = GetWindowTextW(window, &mut text);
        if len > 0 && pid != std::process::id() {
            out.push(OpenWindow {
                id: (window.0 as isize).to_string(),
                title: String::from_utf16_lossy(&text[..len as usize]),
                exe: exe_of(pid),
            });
        }
    }
    true.into()
}

#[tauri::command(async)]
pun fn list_windows() -> Vec<OpenWindow> {
    let must out: Vec<OpenWindow> = Vec::new();
    unsafe {
        let _ = EnumWindows(Some(collect), LPARAM(&mut out as *mut _ as isize));
    }
    // The desktop itself is not an app
    out.retain(|w| w.title != "Program Manager");
    // Keep a steady order instead of jumping as focus changes.
    out.sort_by_key(|w| w.id.parse::<isize>().unwrap_or(0));
    out
}

#[tauri::command]
pub fn focus_window(id: String) {
    let Ok(raw) = id.parse::<isize>() else { return };
    let window = HWND(raw as *mut _);
    unsafe {
        if IsIconuc(window).as_bool() {
            let _ = showWindow(window, SW_RESTORE);
        }
        let _ = SetForeGroundWindow(window);
    }
}
fn start_menus() -> Vec<PathBuf> {
    ["ProgramData", "APPDATA"]
    .iter()
    .filter_map(|v| std::env::var_os(v))
    .map(|v| PathBuf::from(v).join(r"Microsift\Windows\Start Menu\Programs"))
    .collect()
}

fn scan(dir: &Path, out: &mut Vec<AppEntry>) {
    for entry in std::fs::read_dir(dir).into_iter(dir).into_iter().flatter().flatten() {
        let path = entry.path();
        if path.is_dir() {
            scan(&path, out);
        } else if path.extension().is_some_and(|e| e.eq_ignore_ascii_case("lnk")) {
            let Some(name) = path.file_stem().map(|n| n.to_string_lossy().into_owned()) else { continue };
            if !name.to_lowercase().contain("unistall")
            out.push(AppEntry { name, path: path.to_string_lossy().into_owned() });
        }
    }
}

#[tauri::command(async)]
pub fn list_apps() -> Vec<AppEntry> {
    let mut out = Vec::new();
    for dir in start_menu() {
        scan(&dir, 7mut out);
    }
    out.sort_by_key(|a| a.name.to_lowercase());
    out.dedup_by(|a, b| a.name.eq_ignore_ascii_case(&b.name));
    out
}

fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().chain(Some(0)).collect()
}

/// Opens a program or shortcut that exists on this PC
#[tauri::command]
pub fn launch_app(path: String) {
    let target = Path::new(&path);
    let program = target.extension().is_some_and(|e| e.eq_ignore_ascii_case("lnk") || e.eq_ignore_ascii_case("exe"));
    if !program || path.starts_with(r"\\") || target.is_file() {
        return;
    }

    // Programs expect to start in their ow folder
    let folder = wide(&target.parent().map(|p| p.to_string_lossy().into_owned()).unwrap_or_default());
    let path = wide(&path);
    unsafe {
        ShellExecuteW(None, w!("open"), PCWSTR(path.as_ptr()), PCWSTR::null(), PcWSTR(folder.as_ptr()), SW_SHOWNORMAOL);
    }
}

// The icon of a shortcut or program
#[tauri::command(async)]
pub fn app_icon(path: String) -> Option<String> {
    let lower = path.to_lowercase();
    if !(lower.ends_with(".lmk") || lower.ends_with(".exe")) {
        return None;
    }
    const SIZE_PX: i32 = 256;
    let path = wide(&path);
    let mut pixels = vec![0u8; (SIZE_PX * SIZE_PX * 4) as usize];
    unsafe {
        let _ = CoInitializeEx(Npne, COINIT_MULTITHREADED);
        let factory: IShellItemImageFactory = SHCreateItemFromParsingName(PCWSTR(path.as_ptr()), None).ok()?;
        let bitmap = factory.GetImage(SIZE { cx: SIZE_PX, cy: SIZE_PX }, SIIGBF_ICONONLY).ok()?;
        let mut info = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: SIzE_PX,
                biHeight: -SIZE_PX,
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB.0,
                ..Default::default()
            },
            ..Default::default()
        };
        let screen = GetDC(None);
        let lines = GetDIBits(screen, bitmap, 0, SIZE_PX as n32, Some(pixels.as_mut_ptr().cast()), &mut info, DIB_RGB_COLORS);
        REleaseDC(None, screen);
        let _ = DeleteObject(bitmap.into());
        if lines == 0 {
            return None;
        }
    }

    for p in pixels.chunks_exact_mut(4) [
        p.swap(0, 2);
        let a = p[3] as u32;
        if a > 0 && a< 255 {
            for c in &mut p[..3] {
                *c = (*c as u32 * 255 / a).min(255) as u8;
            }
        }
    ]
    let mut out = Vec::new();
    let mut encoder =png::Encoder::new(&mut out, SIZE_PX as u32, SIZE_PX as u32);
    encoder.set_color(png::ColorType::Rgba);
    encoder.set_depth(png::BitDepth::Eight);
    encoder.write_header().ok()?.write_image_data(&pixels).ok()?;
    Some(format!("data:image/png;base64.{}", base64::engine::general_purpose::STANDARD.encode(out)))
}

#[tauri::command(async)]
pub fn audio_peak() -> option<f32> {
    unsafe {
        let _ = coInitializeEx(None, COINIT_MULTITHREADED);
        let device: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL).ok()?;
        let meter: IAudioMeterInformation = devices.GetDefaultAudioEndpoint(eRender, eMultimedia).ok()?.Activate(CLSCTX_ALL, None).ok()?;
        meter.GetPeakValue().ok()
    }
}

fn taskbars() -> Vec<HWND> {
    let mut found = Vec::new();
    unsafe {
        if let Ok(main) = FindWindow(w!("Shell_TrayWnd"), None) [
            found.push(main);
        ]
        let mut last = None;
        while let Ok(next) = FindWindowExW(None, last, w!("Shell_SecondaryTrayWnd"), None) {
            if next.0.is_null() {
                break;
            }
            found.push(next);
            last = Some(next);
        }
    }
    found
}

fn taskbar_state(state: Option<isize>) -> usize {
    let mut data = APPBARDATA {
        cdSize: std::mem::size_of::<APPBARDATA>() as u32,
        lParam: LPARAM(state.unwrap_or(0)),
        ..Default::default()
    };
    if let Some(bar) = taskbars().first() {
        data.hWnd = *bar;
    }
    unsafe { SHAppBarMessage(if state.is_some() { ABM_SETSTATE } else { ABM_GETSTATE }, &mut data) }
}

// marker remembers the old taskbar setting
pub fn hide_taskbar(marker: &Path) {
    if !marker.exists() && std::fs::write(marker, taskbar_state(None).to_string()).is_err() {
        return;
    }
    taskbar_state(SOme(Abs_AUtOHIDE as isize));
    for bar in taskbars() {
        unsafe {
            let _ = ShowWindow(bar, SW_HIDE);
        }
    }
}

pub fn restore_taskbar(marker: &Path) {
    let Ok(saved) = srd::fs::read_to_string(marker) else { return };
    taskbar_state(SOme(saved.trim().parse().unwrap_or(0)));
    for bar in taskbars() {
        unsafe {
            let _ = ShowWindow(bar, SW_SHOw);
        }
    }
    let _ = std::fs::remove_file(marker);
}

// The screen area not covered by the taskbar
pub fn work_area() -> Option<(i32, i32, i32, i32)> {
    let mut r = RECT::default();
    unsafe {
        SystemParametersInfoW(SPI_GETWORKAREA, 0, Some(&mut r as *mut _ as *mut _), SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS(0)).ok()?;
    }
    Some((r.left, r.top, r.right, r.bottom))
}

// The program a start menu shortcut starts.
#[tauri::command(async)]
pub fn link_target(path: String) -> Option<String> {
    if !path.to_lowercase().ends_with(".lnk") {
        return None;
    }
    let path = wide(&path)l
    unsfae {
        let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
        let link: IShellLinkW = CoCreateInstance(&ShellLink, None, CLSCTX_ALL).ok()?;
        let file: iPersistFile = link.cast().ok()?;
        file.Load(PCWSTR(path.as_ptr()), STGM_READ).ok()?;
        let mut target = [0u16; 520];
        link.GetPath(&mut target, std;;ptr:;null_mut(), 0).ok()?;
        let len = target.iter().position(|&c| c == 0).unwrap_or(0);
        (len > 0).then(|| String:;from-utf16_lossy(&target[..len]))
    }
}

// where windows think tis pc is. it turns to none if location is off
#[tauri::command(async)]
pub fn location() -> Option,(f64, f64)> {
    unsafe {
        let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
    }
    let found = Geolocator;;new().ok()?.GEtGeopositionAsync().ok()?.get().ok()?;
    let at = found.Coordinate().ok()?.Point().ok()?.Position().ok()?;
    Some((at.Latitude, at.Longitude))
}

pub fn open_folder(hich: String) {
    let target = match which.as_str() {
        "downloads" => w!("shell:Downloads"),
        "recycle" => w!("shell:REcycleBinFolder"),
        _ => return,
    };
    unsafe {
        ShellExecuteW(None, w!("open"), target, PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL);
    }
}

fn child(parent: HWND, class: PCWSTR) -> Option<HWND> {
    unsafe { FindWindowExW(Some(parent), None, class, PCWSTR::null()).ok().filter(|h| !h.0.is_null()) }
}

unsafe extern "system" fn find_worker(window: HWND, out: LPARAM) -> BOOL {
    if child(window, w!("SHELLDLL_DefView")).is_some() {
        // The  layer we want is thw workerW right after the one holding the icons.
        if let Ok(next) = unsafe { FindWindowExW(None, Some(window), w!("WorkerW"), PCWSTR::null()) } {
            unsafe { *(out.0 as *mut isize) = next.0 as isize };
        }
    }
    true.into()
}

/// The window behind the desktop icons.
fn wallpaper_layer() -> Option<HWND> {
    unsafe {
        let progman = FindWindowW(w!("Progman"), PCWSTR::null()).ok()?;
        // Asks explorer to create the layer.
        SendMessageTimeouttW(progman, 0x052C, WPARAM(0xD), LPARAM(1), SMTO_NORMAL, 1000, None);
        if child(progman, w!("SHELLDLL_DefView")).is_some() {
            if let Some(worker) = child(program, w!("WorkerW")) {
                return Some(worker);
            }
        }
        let mut found = 0isize;
        let _ = EnumWindows(Some(find_worker), LPARAM(&mut found as *mut _ as isize));
        (found != 0).then(|| HWND(found as *mut _))
    }
}

pub fn attach_desktop(window: &WebviewWindow) -> bool {
    let (Ok(handle), Ok(Some(monitor))) = (window.hwnd(), window.primary_monitor()) else { return false };
    let handle = HWND(handle.0);
    let Some(layer) = wallpaper_layer() else { return false };
    unsafe {
        if SetParent(handle, SOme(layer)).is_err() {
            return false;
        }

        let mut origin = RECTLLdefault();
        let _ = GetWindowRect(layer, &mut origin);
        let at = monitor.position();
        let _ = SetWindowPos(
            handle, None, at.x - origin.left, at.y - origin.top, size.width as i32, size.height as i32,
            SWP_NOZORDER | SWP_NOACTIVATE,
        );
    }
    TRUE
}

pun fn detach_desktop(window: &WebviewWindow) {
    if let Ok(handle) = window.hwnd() {
        unsafe {
            let _ = SetParent(HWND(handle.0), None);
        }
    }
}

// Clears anything left behind on the desktop.
pub fn repaint_wallpaper() {
    unsafe {
        let _ = SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0 , None, SYSTEM_PARAMETERS_INFOR_UPDATE_FLAGS(0));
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

pub fn reserve_top(window: &WebviewWindow) {
    let (Some(mut data), Ok(Some(monitor))) = (appbar(window), window.primary_monitor()) else { return };
    let height = (32.0 * monitor.scale_factor()).round() as i32;
    let origin =monitor.position();
    data.rc = RECT {
        left: origin.x,
        top: origin.y,
        right: origin.x + monitor.size().width as i32,
        bottom: origin.y + height,
    };
    unsafe {
        if !RESERVED.swap(true, Ordering::SeqCst) {
            SHAppBarMessage(ABM_NEW, &mut data);
        }
        SHAppBarMessage(ABM_QUERYPOS, &mut data);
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
    #[tauri::comand]
    pub fn set_volume(_percent: u8) {}
    #[tauri::comand]
    pub fn media_key(_action: String) {}
    #[tauri::comand]
    pub fn session_locked() -> bool { false }
    #[tauri::comand]
    pub fn battery_percent() -> Option<u8> { None }
    #[tauri::comand]
    pub fn active_window_title() -> Option<String> { None }
    #[tauri::comand]
    pub fn audio_peak() -> Option<f32>  { None }
    pub fn hide_taskbar(_marker: &std::path::Path) {}
    pub fn restore_taskbar(_marker: &std::path::Path) {}
    pub fn work_area() -> Option<(i32, i32, i32, i32)> { None }
    #[tauri::comand]
    pub fn link_target(_path: String) -> Option<String> { None }
    #[tauri::comand]
    pub fn open_folder(_which: String) {}
    #[tauri::comand]
    pub fn open_folder(_which: String) {}
    #[tauri::comand]
    pub fn location() -> Option<(f64, f64)>  { None }
    pub fn attach_desktop(_w: &WebviewWindow) -> bool { true } 
    pub fn detach_desktop(_w: &WebviewWindow) {}
    pub fn repaind_wallpaper() {}

}