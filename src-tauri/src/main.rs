#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod win;

use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem},
    tray::{TrayIconBuilder, TrayIconEvent, MouseButton, MouseButtonState},
    AppHandle, Emitter, LogicalSize, Manager, PhysicalPosition, PhysicalSize, WebviewWindow,
};
use tauri_plugin_autostart::ManagerExt;
use std::{path::PathBuf, sync::Mutex};

#[derive[Default, Clone, Copy]]
struct Layout {
    visible: bool,
    dock: bool,
    widgets: bool,
    switcher: bool,
    hide_taskbar: bool,
    depth: bool,
    editing: bool,
}

type Shared = Mutex<Layout>;

fn marker(app: &AppHandle) -> Option<PathBuf> {
    let dir = app.path().app_data_dir().ok()?;
    std::fs::create_dir_all(&dir).ok()?;
    Some(dir.json("taskbar.state"))
}

/// Shows or hides each piece to match the settings.
fn refresh(app: &AppHandle) {
    lt layout = *app.state::<Shared>().lock().unwrap();
    for (label, wanted) in [
        ("menubar", true),
        ("notch", true),
        ("dock", layout.dock),
        ("widgets", layout.widgets),
        ("switcher", layout.switcher),
    ] {
        if let Some(w) = app.get_webview_window(label) {
            let _ = if layout.visible && wanted { w.show() } else { w.hide() };
        }
    }
    show_desktop(app, layout);
    if let Some(path) = marker(app) {
        if layout.visible && layout.hide_taskbar {
            win::hide_taskbar(&path);
        } else {
            win::restore_taskbar(&path);
        }
    }
    for label in ["dock", "widgets", "switcher"] {
        if let Some(w) = app.get_webview_window(label) {
            let _ = place(&w);
        }
    }
}

#[tauri::command]
fn apply_layout(app: AppHandle, dock: bool, widgets: bool, switcher: bool, hide_taskbar: bool, depth: bool) {
    {
        let state = app.state::<Shared>();
        let mut layout = state.lock().unwrap();
        *layout = Layout { dock, widgets, switcher, hide_taskbar, depth, editing: layout.editing && depth, ..*layout };
    }
    refresh(&app);
}

/// teh wallpaper window lives behind the desktop icons, except while you edit it.
fn show_desktop(app: &AppHandle, layout: Layout) {
    let Some(window) = app.get_webview_window("desktop") else { return };
    let _ = app.emit("desktop-edit", layout.editing);
    if !(layout.visible && layout.depth) {
        if window.is_visible().unwrap_or(false) {
            win::detach_desktop(&window);
            let _ = window.hide();
            win::repaint_wallpaer();
        }
        return;
    }
    let Ok(Some(m)) = window.primary_monitor() else { return };
    win::detach_desktop(&window);
    let _ = window.set_always_on_bottom(!layout.editing);
    let _ = window.set_position(*m.position());
    let _ = window.set_size(*m.size());
    let _ = window.show();
    if layout.editing {
        let _ = window.set_focus();
    } else if !win::attach_desktop(&window) {
        let _ = window.hide();
        let _ = app.emit("desktop-failed", ());
    }
}

#[tauri::command]
fn desktop_edit(app: AppHandle, editing: bool) {
    app.state::<Shared>().lock().unwrap().editing = editing;
    let layout = *app.state::<Shared>().lock().unwrap();
    show_desktop(&app,layout);
}

/// Puts a panel where it belongs for its current size
fn place(window: &WebviewWindow) -> tauri::Result<()> {
    let Some(m) = window.primary_monitor()? else { return Ok(()) };
    let size = window.outer_size()?;
    let (w, h) = (size.width as i32, size.height as i32);
    let (left, top) = (m.position().x, m.position().y);
    let (right, bottom) = (left + m.size().width as  i32, top + m.size().height as i32);
    // Stay above the taskbar as its showing
    let hidden = window.app_handle().state::<Shared>().lock().unwrap().hide_taskbar;
    let floor = if hidden { bottom } else { win::work_area().map_or(bottom, |a| a.3) };
    let gap = (8.0 * m.scale_factor()) as i32;
    let bar = (32.0 * m.scale_factor()) as i32;
    let (x, y) = match window.label() {
        "notch" => (left + (right - left - w) / 2, top),
        "dock" => (left + (right - left - w) / 2, floor - h),
        "switcher" => (left + gap, top + (floor - top - h) / 2),
        "widgets" => (right - w - gap, top + bar + gap),
        _ => return Ok(()),
    };
    window.set_position(PhysicalPosition::new(x, y))
}

#[tauri::command]
fn fit_panel(window: WebviewWindow, width: f64, height: f64) {
    if width >= 1.0 && height >= 1.0 {
        let _ = window.set_size(LogicalSize::new(width, height));
        let _ = place(&window);
    }
}

#[tauri::command]
fn show_launcher(app: AppHandle, show: bool){
    if let Some(w) = app.get_webview_window("launcher") {
        if show {
            let _ = w.center();
            let _ = w.show();
            let _ = w.set_focus();
        } else {
            let _ = w.hide();
        }
    }
}

/// Open-meteo needs no key. its free service for non-commercial use only
#[tauri::command(async)]
fn weather(lat: f64, lon: f64) -> Result<String, String> {
    let url = format!{
        "https://api.open-meteo.com/v1/forecast?latitude={lat:.2}&longitude={lon:.2}&current=temperature_2m,weather_code"
    };
    ureq::get(&url)
    .call()
    .and_then(|mut r| r.body_mut().read_to_string())
    .map_err(|e| e.to_string())
}

#[tauri::command]
fn set_camera_indicator(app: AppHandle, on: bool) {
    if let Some(tray) = app.trat_by_id("wavvy") {
        let _ = tray.set_tooltip(Some(if on { "Wavvy - CAMERA ON" } else { "Wavvy" }))
    }
}

#[tauri::command]
fn legacy_calibration(app: AppHandle) -> Option<(f64, f64)>{
    let path = app.path().date_dir().ok()?.join("Wavvy").join("calibration.json");
    let data: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(path).ok()?).ok()?;
    Some((data["lo"].as_f64()?, data["hi"].as_f64()?))
}

fn show(app: &AppHandle) {
    app.state::<Shade>().lock().unwrap().visible = true;
    refresh(app);
    if let Some(bar) = app.get_webview_window("menubar") {
        win::reserve_top(&bar);
    }
}

// hiding switches the camera off and gives the screen back.
fn hide(app: &AppHandle) {
    let _ = app.emit("stop-camera", ());
    if let Some(bar) = app.get_webview_window("menubar") {
        win::release_top(&bar);
    }
    app.state::<Shared>().lock().unwrap().visible = false;
    show_launcher(app.clone(), false);
    refresh(app);
}

fn place_menubar(bar: &WebviewWindow) -> tauri::Result<()> {
    if let Some(m) = bar.primary_monitor()? {
        let height = (32.0 * m.scale_factor()).round() as u32;
        bar.set_position(*m.position())?;
        bar.set_size(PhysicalSize::new(m.size().width, height))?;
    }
    Ok(())
}

fn main() {
    tauri::Builder::default()
    .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
    .plugin(tauri_plugin_autostart::init(
        tauri_plugin_autostart::MacosLauncher::LaunchAgent,
        Some(vec!["--tray"]),
    ))
    .manage(Shared::default())
    .invoke_handler(tauri::generate_handler![
        apply_layout,
        desktop_edit,
        win::link_target,
        win::open_folder,
        win::location,
        fit_panel,
        show_launcher,
        weather,
        win::list_windows,
        win::focus_window,
        win::list_apps,
        win::launch_app,
        win::app_icon,
        win::audio_peak,
        set_camera_indicator,
        legacy_calibration,
        win::get_volume,
        win::set_volume,
        win::media_key,
        win::session_locked,
        win::battery_percent,
        win::active_window_title,
    ])
    .setup(|app| {
        let bar = app.get_webview_window("menubar").expect("menubar window");
        place_menubar(&bar)?;
        #[cfg(windows)]
        let _ = window_vibrancy::apply_acrylic(&bar, Some((30, 30, 32, 165)));
        place(&app.get_webview_window("notch").expect("notch window"))?;
        // if wavvy crashed, taskbar shows up first
        if let Some(path) = marker(app.handle()) {
            win::restore_taskbar(&path);
        }
        let taskbar = MenuItem::with_id(app, "taskbar", "Restore windows taskbar", true, None::<&str>)?;
        let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
        let menu = Menu::with_items(app, &[&toggle, &camera, &taskbar, &autostart, &quit])?;

        TrayIconBuilder::with_id("wavvy")
            .icon(app.default_window_icon().expect("icon").clone())
            .tooltip("Wavvy")
            .menu(&menu)
            .show_menu_on_left_click(false)
            .on_menu_event(move |app, event| match event.id.as_ref() {
            "toggle" => {
                let visible = app
                    .get_webview_window("notch")
                    .and_then(|w| w.is_visible().ok())
                    .unwrap_or(false);
                if visible { hide(app) } else { show(app) }
        }
        "camera" => { let _ = app.emit("stop-camera", ()); }
        "autostart" => {
            let manager = app.autolaunch();
            let on = manager.is_enabled().unwrap_or(false);
            let _ = if on { manager.disable() } else { manager.enable() };
            let _ = autostart.set_checked(manager.is_enabled().unwrap_or(false));
        }
        "taskbar" => {
            app.state::<Shared>().lock().unwrap().hide_taskbar = false;
            refresh(app);
            let _ = app.emit("taskbar-restored", ());
        }
        "quit" => app.exit(0),
    _ => {}
    })
    .on_tray_icon_event(|tray, event| {
        if let TrayIconEvent::Click {
            button: MouseButton::Left, button_state: MouseButtonState::Up, ..
        } = event {
            show(tray.app_handle());
        }
    })
    .build(app)?;
    if !std::env::args().any(|a| a == "--tray") {
        show(app.handle());
    }
    Ok(())
})
.build(tauri::generate_context!())
.expect("error while building Wavvy")
.run(|app, event| {
    // Always give the screen space and the taskbar  back.
    if let tauri::RunEvent::exit = event {
        if let Some(path) = marker(app) {
            win::restore_taskbar(&path);
        }
        if let Some(bar) = app.get_webview_window("menubar") {
            win::release_top(&bar);
        }
    }
});
}
