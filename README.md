# Wavvy 0.3

A Mac-style menu bar and notch for Windows, controlled with your hands.

## Get an installer without installing Rust
Push this folder to a GitHub repo. Open **Actions → Build Windows installer**, wait for it
to finish, and download **Wavvy-installer**.

## Run it on your PC
Install Node 22, Rust (https://rustup.rs) and the "Desktop development with C++" Build Tools, then:

    npm install
    npm run tauri dev      # try it
    npm run tauri build    # installer in src-tauri/target/release/bundle/nsis

## Gestures
- Raise your pinky for 1 s, then pinch or spread thumb and index: volume
- Two fingers for 1 s: music mode on or off
- In music mode, fist: play or pause; swipe: next or previous

Camera: click **Camera** in the control center. It runs on your PC only.

## Also included
Dock, app launcher (right-click an app to pin it), window list, clock and weather widgets,
reminders, water tracker, music-reactive bars, optional taskbar hiding (off by default;
restore it any time from the tray).

## Dock and depth clock
Hover to magnify, right-click to unpin, drag pinned icons to reorder, and drag any `.exe` or shortcut from Explorer onto the dock to pin it. Turn on **Depth clock**
in the control center, then **Move or change the desktop clock**: drag it behind the scenery.
For your own photo, also choose a transparent PNG of its foreground, the same size.
The dock is see-through but does not blur what is behind it.

## Not included
Lock screen.
Live window thumbnails (the window list shows icons and titles), update check, tray icons
and notification badges from the Windows taskbar.

## Credits
Weather data by Open-Meteo.com (CC BY 4.0). Its free service is for **non-commercial use only**:
before selling Wavvy, buy an Open-Meteo plan or switch provider. Location comes from Windows
(Settings > Privacy > Location); without it, the place you type is used.
