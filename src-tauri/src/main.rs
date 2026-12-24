#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod win;

use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem},
    tray::{TrayIconBuilder, TrayIconEvent, MouseButton, MouseButtonState},
    AppHandle, Emitter, LogicalSize, Manager, PhysicalPosition, PhysicalSize, WebviewWindow,
};
use tauri_plugin_autostart::ManagerExt;

fn centre_top(window: &WebviewWindow) -> tauri::Result<()> {
    if let Some(m) = window.primary_monitor()? {
        let x = m.position().x + (m.size().width as i32 - window.outer_size()?.width as i32) / 2;
        window.set_position(PhysicalPosition::new(x, m.position().y))?;
    }
    Ok(())
}

#[tauri::command]
fn fit_notch(window: WebviewWindow, width: f64, height: f64) {
    let _ = window.set_size(LogicalSize::new(width, height));
    let _ = centre_top(&window);
}

#[tauri::command]
fn set_camera_indicator(app: AppHandle, on: bool) {
    if let Some(tray) = app.tray_by_id("wavvy") {
        let _ = tray.set_tooltip(Some(if on { " Wavvy . CAMERA ON" } else { "Wavvy" }));
    }
}

#[tauri::command]
fn legacy_calibrration(app: AppHandle) -> Option<(f64, f64)> {
    let path = app.path().data_dir().ok()?.join("Wavvy").join("calibration.json");
    let data: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(path).ok()?).ok()?;
    Some((data["lo"].as_f64()?, data["hi"].as_f64()?))
}

fn show(app: &AppHandle) {
    for label in ["menubar", "notch"] {
        if let Some(w) = app.get_webview_window(label) {
            let _ = w.show();
        }
    }
    if let Some(bar) = app.get_webview_window("menubar") {
        win::reserve_top(&bar);
    }
}

// Hiding always switches the camera off
fn hide(app: &AppHandle) {
    let _ = app.emit("stop-camera", ());
    if let Some(bar) = app.get_webview_window("menubar") {
        win::release_top(&bar);
    }
    for label in ["menubar", "notch"] {
        if let Some(w) = app.get_webview_window(label) {
            let _ = w.hide();
        }
    }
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
    .invoke_handler(tauri::generate_handler![
        fit_notch,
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
        let _ = window_vibrancy::apply_acrylic(&bar, Some((240, 246, 253, 160)));
        centre_top(&app.get_webview_window("notch").expect("notch window"))?;

        let toggle = MenuItem::with_id(app, "toggle", "Show / Hide Wavvy", true, None::<&str>)?;
        let camera = MenuItem::with_id(app, "camera", "Stop camera", true, None::<&str>)?;
        let autostart = CheckMenuItem::with_id(
            app, "autostart", "Start with Windows", true,
            app.autolauch().is_enabled().unwrap_or(false), None::<&str>,
        )?;
        let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
        let menu = Menu::with_items(app, &[&toggle, &camera, &autostart, &quit])?;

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
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left, button_state:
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
        //Always give the screen space back.
        if let tauri::RunEvent::Exit = event {
            if let Some(bar) = app.get_webview_window("menubar") {
                win::release_top(&bar);
            }
        }
    });
}