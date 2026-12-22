"""Desktop shell around the pill: system tray, camera safety, reminders,
start-with-Windows. It only uses the GUI's public attributes, so gui.py stays
almost untouched:

    shell = shell(gui, start_hidden="--tray" in sys.argv)

Tray callbacks run on another thread, so they onky put a command on a queue;
everything that touches Tk happens in tick() on the UI thread.
"""
import os
import queue
import time
import webbrowser

from appicon import orb_icon
from config import APP_NAME
from reminders import ReminderScheduler
from safety import CameraGuard, session_locked
from settings import IDLE_CHOICES, load_settings, save_settings
import updater
from beat import BeatMeter
from media import MusicMode, classify, finger_ratios
import winsys
from config import UPDATE_URL

try:
    import pystray
except Exception:          # not installed / no tray on this platform
    pystray = None

REACTION_GAIN = {"subtle": 1.0, "normal": 1.8, "dramatic": 3.5}


class Shell:
    def __init__(self, gui, start_hidden=False, settings=None, use_tray=True):
        self.gui = gui
        self.root = gui.root
        self.settings = settings or load_settings()
        self.cmds = queue.SimpleQueue()
        self.visible = True
        self.tray = None
        self._icon_on = None
        self._last_wall = time.time()
        self._hint_shown = False
        self.update_info = None

        s = self.settings
        self.guard = CameraGuard(s.idle_off_minutes * 60, s.max_session_minutes * 60)
        self.reminders = ReminderScheduler(
            s.reminders, enabled=s.reminders_enabled, now=time.time())

        # music gestures ride on the gesture pipeline: wrap process() so the GUI
        # code does not need to change
        self.media = MusicMode(getattr(gui, "config", None))
        self._vol_active = False
        self._debug = bool(os.environ.get("WAVVY_DEBUG"))
        self._debug_at = 0.0
        gui.music_mode = False
        self._orig_process = gui.gesture.process
        gui.gesture.process = self._process_with_media

        # music-reactive orb(loudness only, paused while the pill is hidden)
        self.beat = None
        gui.pulse_gain = REACTION_GAIN[s.orb_reaction]
        if s.music_orb:
            self._start_beat()

        # keep that Windows has as the truth for the startup toggle
        s.start_with_windows = winsys.autostart_enabled()

        if use_tray and pystray is None:
            print("No tray icon: pystray is not installed (pip install pystray)")
        if use_tray and pystray is not None:
            self._start_tray()
            print("Tray icon started" if self.tray else "Tray icon failed")

        # close button / Esc / window X now hide to tray (when a tray exists);
        # the real exit is tray -> Quit.
        self._quit_app = gui.close
        gui.close = self.on_close
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Escape>", lambda e: self.on_close())

        if start_hidden and self.tray is not None:
            self.hide()
        if s.check_updates and UPDATE_URL:
            updater.check_in_background(lambda info: self.cmds.put(("update", info)))

        self.root.after(1000, self.tick)

    # --------------------------------------------------------------
    # Music-reactive orb
    # --------------------------------------------------------------
    def _on_beat(self, music, pulse):
        self.beat = BeatMeter(self._on_beat)
        self.beat.paused = not self.visible
        self.beat.start()

    def _start_beat(self):
        self.beat = BeatMeter(self._on_beat)
        self.beat.paused = not self.visible
        self.beat.start()

    def _stop_beat(self):
        if self.beat is not None:
            self.beat.stop()
            self.beat = None
        self.gui.music = self.gui.pulse = 0.0

    # --------------------------------------------------------------
    # Music gestures (runs on the camera thread)
    # --------------------------------------------------------------
    def _process_with_media(self, landmarks, system_volume=None):
        gui, now = self.gui, time.monotonic()
        try:
            allowed = (self.settings.media_gestures and not self.vol_active
                        and not getattr(gui.calibrator, "running", False))
            hit = self.media.update(landmarks, now, allowed)
        except Exception as exc:
            print("Music mode error:", exc)
            hit, allowed = None, False

        
        # While music mode is on the volume controller does not work
        feed = None if self.media.active else landmarks
        result = self._orig_process(feed, system_volume=system_volume)
        self._col_active = bool(result["active"])

        try:
            gui.music_mode = self.media.active
            if hit:
                event, text = hit
                gui.status = text
                gui.hold_until = time.perf_counter() + 1.5
                self.guard.activity(now)
                try:
                    gui.sound.play({"enter": "activate", "exit": "deactivate"}
                                    .get(event, "limit"), cooldown=0)
                except Exception:
                    pass

            if self.media.active:
                self.guard.activity(now)
                result = dict(result, message="Music Mode · Swipe")
            elif self.media.holding and not self._vol_active:
                result = dict(result, message="Hold for music mode…")
            if self._debug and landmarks is not None and now - self._debug_at > 0.5:
                    self._debug_at = now
                    r = " ".join(f"{v:.2f}" for v in finger_ratios(landmarks))
                    print(f"[wavvy] pse ={classify(landmarks, gui.config)} "
                          f"ratios(index middle ring pinky)={r} music={self.media.active}")
        
        except Exception as exc:
            print("Music mode erroe:", exc)
        return result


    # ----------------------------------------------------------------
    # Tray
    # ----------------------------------------------------------------
    def _start_tray(self):
        def put(name, *args):
            return lambda icon=None: self.cmds.put((name, *args))

        Item, Menu = pystray.MenuItem, pystray.Menu

        idle_items = [
            Item(f"{m} min", put("idle", m), radio=True,
                 checked=lambda item: self.reminders.enabled)
            for m in IDLE_CHOICES
        ]
        reminder_items = [
            Item("Reminders on", put("rem_master"))
        ]
        for it in self.settings.reminders:
            reminder_items.append(Item(
                f'{it["label"]} (every {it["minutes"]} min)',
                put("rem", it["id"]),
                checked=lambda item, rid=it["id"]: any(
                    r["id"] == rid and r["enabled"] for r in self.settings.reminders)))

        menu = Menu(
            Item("Show / hide pill", put("toggle"), default=True),
            Item(lambda item: "Stop camera" if self.gui.camera_state != "stopped"
                 else "Start camera", put("camera")),
            Menu.SEPARATOR,
            Item("Orb reacts to music", put("music_orb"),
                checked=lambda item: self.settings.music_orb),
            Item("Orb reaction", Menu(*[
                 Item(name.title(), put("reaction", name), radio=True,
                      checked=lambda item, name=name: self.settings.orb_reaction == name)
                for name in REACTION_GAIN])),
            Item("Music Mode (hold two fingers)", put("media"),
                 checked=lambda item: self.settings.media_gestures),
            Item("Turn camera off when unused", Menu(*idle_items)),
            Item("Reminders", Menu(*reminder_items)),
             Item(lambda item: f"Update available: v{self.update_info['version']} (download)"
                 if self.update_info else "", put("open_update"),
                 visible=lambda item: self.update_info is not None),
            Item("Check for updates on startup", put("updates_toggle"),
                 checked=lambda item: self.settings.start_with_windows),
            Item("Start with Windows", put("autostart"),
                 checked=lambda item: self.settings.start_with_windows),
            Menu.SEPARATOR,
            Item("Quit", put("quit")),
        )
        try:
            self.tray = pystray.Icon("Wavvy", orb_icon(64), APP_NAME, menu)
            self.tray.run_detached()
        except Exception as exc:
            print("Tray unaivalable:", exc)
            self.tray = None

    def notify(self, text, title=APP_NAME):
        if self.tray is not None:
            try:
                self.tray.notify(text, title)
                return
            except Exception:
                pass
            self.gui.status = text
            self.gui.hold_until = time.perf_counter() + 6.0

    def _refresh_tray(self, camera_on):
        if self.tray is None:
            return
        try:
            if camera_on != self._icon_on:
                self._icon_on = camera_on
                self.tray.icon = orb_icon(64, camera_on)
                self.tray.title = f"{APP_NAME} . CAMERA ON" if camera_on else APP_NAME
            self.tray.update_menu()
        except Exception:
            pass

    # --------------------------------------------------------------------------------
    # Show / hide / quit
    # --------------------------------------------------------------------------------
    def show(self):
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.visible = True
        if self.beat is not None:
            self.beat.paused = False

    def hide(self):
        """Hiding always turns the camera off: no camera in the background."""
        if self.gui.camera_state != "stopped":
            self.gui.stop_camera()
        self.root.withdraw()
        self.visible = False
        if self.beat is not None:
            self.beat.paused = True
        self.gui.music = self.gui.pulse = 0.0
        if not self._hint_shown:
            self._hint_shown = True
            self.notify("Still running in the tray. The camera is off.")

    def on_close(self):
        if self.tray is not None:
            self.hide()
        else:
            self.quit()

    def quit(self):
        self._stop_beat()
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
            self.tray = None
        self._quit_app()

    # ----------------------------------------------------------------------
    # Commands from the tray (UI thread)
    # ----------------------------------------------------------------------
    def _handle(self, cmd, *args):
        s, now = self.settings, time.time()
        if cmd == "toggle":
            self.hide() if self.visible else self.show()
        elif cmd == "camera":
            if self.gui.camera_state != "stopped":
                self.gui.stop_camera()
            else:
                self.show()                     # camera on => pill must be visible
                self.gui.start_camera()
        elif cmd == "idle":
            s.idle_off_minutes = args[0]
            self.guard.configure(s.idle_off_minutes * 60, s.max_session_minutes * 60)
            save_settings(s)
        elif cmd == "rem_master":
            self.reminders.set_master(not self.reminders.enabled, now)
            s.reminders_enabled = self.reminders.enabled
            save_settings(s)
        elif cmd == "rem":
            rid = args[0]
            on = not any(r["id"] == rid and r["enabled"] for r in s.reminders)
            self.reminders.set_item(rid, on, now)
            save_settings(s)
        elif cmd == "autostart":
            want = not s.start_with_windows
            if winsys.set_autostart(want):
                s.start_with_windows = want
                save_settings(s)
            else:
                self.notify("Could not change the startup setting.")
        elif cmd == "music_orb":
            s.music_orb = not s.music_orb
            self._start_beat() if s.music_orb else self._stop_beat()
            save_settings(s)
        elif cmd == "reaction":
            s.orb_reaction = args[0]
            self.gui.pulse_gain = REACTION_GAIN[args[0]]
            save_settings(s)
        elif cmd == "media":
            s.media_gestures = not s.media_gestures
            self.media.reset()
            save_settings(s)
        elif cmd == "update":
            self.update_info = args[0]
            self.notify("Please update Wavvy for newer features "
                        f"(v{self.update_info['version']}). Open the tray menu to download.",
                        "Upadte available")
            self.gui.status = "Update available · please update"
            self.gui.hold_until = time.perf_counter() + 8.0
        elif cmd == "open_update":
            if self.update_info:
                webbrowser.open(self.update_info["url"])
        elif cmd == "update_toggle":
            s.check_updates = not s.check_updates
            save_settings(s)
        elif cmd == "quit":
            self.quit()

    # Once a second
    def tick(self):
        if self.gui.closed:
            return
        try:
            while True:
                try:
                    cmd = self.cmds.get_nowait()
                except queue.Empty:
                    break
                self._handle(*cmd)
            if self.gui.closed:
                return
            self.check_safety()
        except Exception as exc:
            print ("Shell error:", exc)
        self.root.after(1000, self.tick)

    def check_safety(self):
        gui, now, wall = self.gui, time.monotonic(), time.time()
        gap = wall - self._last_wall
        self._last_wall = wall
        locked = session_locked()

        cam_on = gui.camera_state != "stopped"
        if cam_on and not self.guard.running:
            self.guard.start(now)
        elif not cam_on and self.guard.running:
            self.guard.stop()

        if self.guard.running:
            if gui.current_active or getattr(gui.calibrator, "running", False):
                self.guard.activity(now)
            verdict = self.guard.check(now, locked=locked, gap=gap)
            if verdict:
                kind, text = verdict
                if kind == "stop":
                    gui.stop_camera()
                    gui.status = text
                    gui.hold_until = time.perf_counter() + 5.0
                    try:
                        gui.sound.play("deactivate", cooldown=0)
                    except Exception:
                        pass
                    self.notify(text)
                    cam_on = False
                else:
                    gui.status = text
                    gui.hold_until = time.perf_counter() + 4.0
                    if not self.visible:
                        self.notify(text)
        
        self._refresh_tray(cam_on)

        for label in self.reminders.due(wall, quiet=locked or gap > 20):
            self.notify(label, "Reminder")