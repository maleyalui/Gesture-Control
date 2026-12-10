import ctypes
import math
import os
import threading
import time
import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

from config import Config
from hand_tracker import HandTracker, ensure_model
from gesture import GestureController
from audio import VolumeWorker
from control import (
    PinchCalibrator, SoundFX, load_calibration, reset_calibration,
)



def _enable_dpi_awareness():
    """Stops Windows from bitmap-scaling (blurring) the window on HiDPI screens."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass



_enable_dpi_awareness()

# -----------------------------------------------------
# Layout (logical pixels) and palette
# -----------------------------------------------------

KEY = (1, 1, 1)
KEY_HEX = "#010101"           # window transparency key

W, H = 290, 128              # fixed window size
TOP = 8
COLLAPSED = (128, 44)        # pill size at rest
EXPANDED = (270, 84)         # pill size on hover
R_COLLAPSED = 22
R_EXPANDED = 28
ORB_D = 30
BTN_R = 13

PILL_BG = (18, 24, 42)
BORDER_IDLE = (44, 54, 86)
BORDER_LIVE = (72, 196, 240)
TXT = (226, 234, 252)
TXT_DIM = (138, 152, 186)
BTN_BG = (32, 41, 70)
BTN_HOVER = (48, 60, 102)
BTN_ACTIVE = (30, 88, 124)
GREEN = (94, 226, 170)
RED = (255, 122, 144)
AMBER = (255, 200, 110)
CYAN = (127, 227, 255)
ICON = (190, 200, 224)
DISABLED = (84, 95, 128)
TRACK = (38, 47, 78)
FILL = (84, 210, 255)
LABEL_BG = (16, 21, 38)
LABEL_BORDER = (36, 45, 74)


# colour, speed x, speed y, phase, radius (fraction of orb diameter)
BLOBS = [
    ((70, 205, 255), 0.9, 1.1, 0.0, 0.34),
    ((80, 100, 255), 1.3, 0.8, 2.1, 0.38),
    ((175, 95, 255), 0.7, 1.4, 4.0, 0.30),
    ((255, 95, 200), 1.1, 0.6, 5.2, 0.24),
]

FONT_FILES = {
    "regular": ["segoeui.ttf", "SegoeUI.ttf", "arial.ttf", "DejaVuSans.ttf"],
    "bold": ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}

LOST_AFTER_FAILS = 20       # consecutive failed reads (-1 s) before reconnecting


def lerp(a, b, t):
    return a + (b - a) * t


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))

class GestureVolumeGUI:
    def __init__(self, root):
        self.root = root
        self.config = Config()
        self.closed = False

        # -----window ---------------------------------------
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=KEY_HEX)
        try:
            root.attributes("-transparentcolor", KEY_HEX)
        except tk.TclError:
            pass  # non-Windows: no colour-key transparency

        try:
            scale = root.winfo_fpixels("1i") / 96.0
        except tk.TclError:
            scale = 1.0
        self.ppu = max(1.0, scale)                     # physical px per logical px
        self.ss = 3 if self.ppu > 1.4 else 4           # supersampling factor
        self.K = self.ppu * self.ss                    # logical -> render px
        self.wp = int(math.ceil(W * self.ppu))
        self.hp = int(math.ceil(H * self.ppu))

        x = root.winfo_screenwidth() // 2 - self.wp // 2
        y = int(24 * self.ppu)
        root.geometry(f"{self.wp}x{self.hp}+{x}+{y}")

        self.canvas = tk.Canvas(
            root, width=self.wp, height=self.hp,
            bg=KEY_HEX, highlightthickness=0, bd=0,
        )

        self.canvas.pack(fill="both", expand=True)


        self.photo = ImageTk.PhotoImage(Image.new("RGB", (self.wp, self.hp), KEY))
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)

        # ---- orb assets --------------------------------------
        self._fonts = {}
        self._build_orb_assets()

        # ---- animation state -------------------------
        self.expand = 0.0
        self.expand_target = 0.0
        self.leave_at = None
        self.act = 0.0
        self.orb_time = 0.0
        self.vol_disp = 0.0
        self.hover_btn = None
        self.press_btn = None
        self.dragging = False
        self.drag_dx = 0
        self.drag_dy = 0
        self.pointer = (-999.0, -999.0)


        # ---- camera / gesture state (written by worker, read by UI) -----
        self.camera_state = "stopped"      # stopped / starting / running / reconnecting
        self.stop_event = None
        self.current_active = False
        self.status = "Hover to start"
        self.hold_until = 0.0              # keeps a status visible briefly
        self.calib_toggle = False          # UI -> worker request
        
        # Audio & Gesture helpers
        self.audio = VolumeWorker()
        self.audio.start()
        self.gesture = GestureController(
            self.config, initial_volume=self.audio.volume
        )
        self.vol_disp = float(self._read_volume())

        saved = load_calibration()

        if saved:
            try:
                self.gesture.set_pinch_range(*saved)
            except ValueError:
                pass

        self.calibrator = PinchCalibrator(self.config)
        self.sound = SoundFX()

        # input
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<ButtonRelease-3>", self._on_right_click)
        root.bind("<Escape>", lambda e: self.close())
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.last_tick = time.perf_counter()
        self.animate()


    # Helpers

    def _font(self, kind, size):
        px = max(8, int(round(size * self.K)))
        key = (kind, px)
        if key not in self._fonts:
            font = None
            for name in FONT_FILES[kind]:
                try:
                    font = ImageFont.truetype(name, px)
                    break
                except OSError:
                    continue
            if font is None:
                try:
                    font = ImageFont.load_default(px)
                except TypeError:
                    font = ImageFont.load_default()
            self._fonts[key] = font
        return self._fonts[key]

    def _read_volume(self):
        try:
            return max(0, min(100, int(round(float(self.audio.volume)))))
        except Exception:
            return 0

    def S(self, v):
        return int(round(v * self.K))
    
    # Orb

    def _build_orb_assets(self):
        d = max(16, self.S(ORB_D))
        self.d = d

        yy, xx = np.mgrid[0:d, 0:d].astype(np.float32)
        nx = (xx + 0.5 - d / 2) / (d / 2)
        ny = (yy + 0.5 - d / 2) / (d / 2)
        r2 = nx * nx + ny * ny
        z = np.sqrt(np.clip(1.0 - r2, 0.0, 1.0))

        light = np.array([-0.45, -0.55, 0.70], dtype=np.float32)
        light /= np.linalg.norm(light)
        diffuse = np.clip(nx * light[0] + ny * light[1] + z * light[2], 0.0, 1.0)

        self.shade = (0.38 + 0.85 * diffuse).astype(np.float32)

        rim = (1.0 - z) ** 3
        bounce = np.exp(-(((nx - 0.35) ** 2 + (ny - 0.55) ** 2) / 0.07))

        self.glow = (
            rim[..., None] * np.array([40, 110, 170], np.float32) * 0.55
            +bounce[..., None] * np.array([60, 180, 255], np.float32) * 0.45
        ).astype(np.float32)

        spec = np.exp(-(((nx + 0.36) ** 2) / 0.03 + ((ny + 0.48) ** 2) / 0.015))

        self.spec = (spec * 255.0 * 0.85).astype(np.float32)[..., None]

        big = Image.new("L", (d * 4, d* 4), 0)
        ImageDraw.Draw(big).ellipse([0, 0, d * 4 - 1, d * 4 - 1], fill=255)
        self.orb_mask = big.resize((d, d), Image.BOX)

    def _orb_image(self, vol):
        d = self.d
        t = self.orb_time
        act = self.act
        energy = act * (0.35 + 0.65 * vol / 100.0)

        layer = Image.new("RGB", (d, d), (10, 14, 40))
        dr = ImageDraw.Draw(layer)
        for col, fx, fy, ph, rad in BLOBS:
            dim = tuple(int(c * 0.5) for c in col)
            c = mix(dim, col, act)
            amp = d * (0.17 + 0.10 * energy)
            cx = d / 2 + math.sin(t * fx + ph) * amp
            cy = d / 2 + math.cos(t * fy + ph * 1.7) * amp
            r = d * rad * (1.0 + 0.3 * energy) 
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
        layer = layer.filter(ImageFilter.GaussianBlur(d * 0.10))

        arr = np.asarray(layer, dtype=np.float32) * self.shade[..., None]
        arr += self.glow * (0.5 + 0.5 * act)
        arr += self.spec
        np.clip(arr, 0, 255, out=arr)
        return Image.fromarray(arr.astype(np.uint8), "RGB")


    # Geometry
    
    def _geo(self):

        x = self.expand
        e = x * x * (3 - 2 * x)
        w = lerp(COLLAPSED[0], EXPANDED[0], e)
        h = lerp(COLLAPSED[1], EXPANDED[1], e)
        r = lerp(R_COLLAPSED, R_EXPANDED, e)
        left = (W - w) / 2
        top =TOP
        buttons = {}

        if x > 0.85:
            cy = top +22
            right = left + w
            buttons = {
                "calibrate": (right - 134, cy),
                "play": (right - 98, cy),
                "stop": (right - 62, cy),
                "close": (right - 26, cy),
            }
        return left, top, w, h, r, e, buttons

    def _button_at(self, lx, ly):
        buttons = self._geo()[6]
        for name, (cx, cy) in buttons.items():
            if math.hypot(lx - cx, ly - cy) <= BTN_R + 2:
                return name
        return None

    def _button_enabled(self, name):
        if name == "play":
            return self.camera_state == "stopped"
        if name == "stop":
            return self.camera_state != "stopped"
        if name == "calibrate":
            return self.camera_state == "running"
        return True

    def _update_hover(self, now):
        px, py = self.root.winfo_pointerxy()
        lx = (px - self.root.winfo_rootx()) / self.ppu
        ly = (py - self.root.winfo_rooty()) / self.ppu
        self.pointer = (lx, ly)

        left, top, w, h, _, _, _ = self._geo()
        m = 6
        inside = (left - m <= lx <= left + w + m) and (top - m <= ly <= top + h + m)

        if inside or self.dragging:
            self.expand_target = 1.0
            self.leave_at = None
        
        elif self.expand_target == 1.0:
            
            if self.leave_at is None:
                self.leave_at = now
            
            elif now - self.leave_at > 0.35:
                self.expand_target = 0.0
                self.leave_at = None

        self.hover_btn = self._button_at(lx, ly)


    # Mouse
    
    def _on_press(self, e):
        self.press_btn = self._button_at(e.x / self.ppu, e.y / self.ppu)
        self.drag_dx = e.x_root - self.root.winfo_x()
        self.drag_dy = e.y_root - self.root.winfo_y()
        self.dragging = self.press_btn is None

    def _on_motion(self, e):
        if not self.dragging:
            return
        self.root.geometry(f"+{e.x_root - self.drag_dx}+{e.y_root - self.drag_dy}")

    def _on_release(self, e):
        btn = self.press_btn
        self.press_btn = None
        self.dragging = False
        
        if not btn or btn != self._button_at(e.x / self.ppu, e.y / self.ppu):
            return

        if btn == "calibrate":
            self.toggle_calibration()

        elif self._button_enabled(btn):
            if btn == "play":
                self.start_camera()
            elif btn == "stop":
                self.stop_camera()
            elif btn == "close":
                self.close()

    def _on_right_click(self, e):
        """Right click the calibrate button to go back to the default range"""
        if self._button_at(e.x / self.ppu, e.y / self.ppu) == "calibrate":
            self.reset_calibration_range()


    # Rendering

    def _render(self, vol):
        S = self.S
        img = Image.new("RGB", (self.wp * self.ss, self.hp * self.ss), KEY)
        d = ImageDraw.Draw(img)

        left, top, w, h, r, e, buttons = self._geo()
        border = mix(BORDER_IDLE, BORDER_LIVE, self.act)

        # pill
        d.rounded_rectangle(
            [S(left), S(top), S(left + w) - 1, S(top + h) - 1],
            radius=S(r), fill=PILL_BG, outline=border, width=max(1, S(1.2)),
        )


        # orb
        ocx, ocy = left + 28, top + 22
        ox = S(ocx) - self.d // 2
        oy = S(ocy) - self.d // 2
        ring = ORB_D / 2 + 1.6
        
        d.ellipse(
            [S(ocx - ring), S(ocy - ring), S(ocx + ring), S(ocy + ring)],
            outline=mix(PILL_BG, border, 0.8), width=max(1, S(0.8)),
        )
        img.paste(self._orb_image(vol), (ox, oy), self.orb_mask)

        #volume number
        d.text(
            (S(left + 54), S(ocy)), f"{vol}%",
            font=self._font("bold", 15),
            fill=mix(TXT_DIM, TXT, self.act), anchor="lm",
        )

        # expanded controls (fade in)
        a = max(0.0, min(1.0, (e - 0.55) / 0.45))
        if a > 0.0:
            for name, (cx, cy) in buttons.items():
                self._draw_button(d, name, cx, cy, a)
            self._draw_bar(d, left, top, w, a)

        self._draw_label(d, top + h)

        return img.resize((self.wp, self.hp), Image.BOX)

    def _draw_button(self, d, name, cx, cy, a):
        S = self.S
        enabled = self._button_enabled(name)
        calibrating = name == "calibrate" and self.calibrator.running
        hot = enabled and self.hover_btn == name

        if calibrating:
            bg_col = BTN_ACTIVE
        else:
            bg_col = BTN_HOVER if hot else BTN_BG

        bg = mix(PILL_BG, bg_col, a)
        d.ellipse([S(cx - BTN_R), S(cy - BTN_R), S(cx + BTN_R), S(cy + BTN_R)],
                  fill=bg)

        if name == "play":
            col = mix(PILL_BG, GREEN if enabled else DISABLED, a)
            s = 5.0
            d.polygon(
                [(S(cx - s * 0.5 + 0.5), S(cy - s)),
                (S(cx - s * 0.5 + 0.5), S(cy + s)),
                (S(cx + s * 0.95 + 0.5), S(cy)),],
                fill=col
            )
        elif name == "stop":
            col = mix(PILL_BG, RED if enabled else DISABLED, a)
            q = 4.2
            d.rounded_rectangle(
                [S(cx - q), S(cy - q), S(cx + q), S(cy + q)],
                radius=S(1.4), fill=col,
            )
        elif name == "calibrate":
            if calibrating:
                base = CYAN
            else:
                base = ICON if enabled else DISABLED
            col = mix (PILL_BG, base, a)
            ro = 5.4
            d.ellipse(
                [S(cx - ro), S(cy - ro), S(cx + ro), S(cy + ro)],
                outline=col, width=max(2, S(1.5)),
            )
            ri = 1.6
            d.ellipse([S(cx - ri), S(cy - ri), S(cx + ri), S(cy + ri)], fill=col)

        else:
            col = mix(PILL_BG, ICON, a)
            q = 3.8
            lw = max(2, S(1.7))
            d.line([S(cx - q), S(cy - q), S(cx + q), S(cy + q)], fill=col, width=lw)
            d.line([S(cx - q), S(cy + q), S(cx + q), S(cy - q)], fill=col, width=lw)
            cap = 0.85

            for px, py in ((cx - q, cy - q), (cx + q, cy + q), (cx - q, cy + q), (cx + q, cy - q)):
                d.ellipse([S(px - cap), S(py - cap), S(px + cap), S(py + cap)], fill=col)


    def _draw_bar(self, d, left, top, w, a):
        S = self.S
        x0, x1 = left + 22, left + w - 22
        y = top + 62
        bh = 6.0

        d.rounded_rectangle(
            [S(x0), S(y - bh / 2), S(x1), S(y + bh / 2)],
            radius=S(bh / 2), fill = mix(PILL_BG, TRACK, a),
        )

        fw = (x1 - x0) * max(0.0, min(100.0, self.vol_disp)) / 100.0
        fill_col = mix(PILL_BG, FILL, a)
        if fw >= bh:
            d.rounded_rectangle(
                [S(x0), S(y - bh / 2), S(x0 + fw), S(y + bh / 2)],
                radius=S(bh / 2), fill=fill_col,
            )
        elif fw > 0.5:
            d.ellipse([S(x0), S(y - bh / 2), S(x0 + bh), S(y + bh / 2)], fill=fill_col)

        kx = max(x0 + 3, min(x1 - 3, x0 + fw))
        kr = 5.5
        d.ellipse(
            [S(kx - kr), S(y - kr), S(kx + kr), S(y + kr)],
            fill=mix(PILL_BG, (240, 246, 255), a),
            outline=fill_col, width=max(1, S(1.0)),
        )

    def _draw_label(self, d, pill_bottom):
        S = self.S
        font = self._font("regular", 11)
        text =self.status or ""
        max_w = ( W - 30) * self.K

        while len(text) > 4 and d.textlength(text, font=font) > max_w:
            text = text[:-2].rstrip() + "…"

        tw = d.textlength(text, font=font) / self.K
        lw = max(64.0, tw + 26)
        lh = 22.0
        cx = W / 2
        cy = pill_bottom + 8 + lh / 2

        d.rounded_rectangle(
            [S(cx - lw / 2), S(cy - lh / 2), S(cx + lw / 2), S(cy + lh / 2)],
            radius=S(lh / 2), fill=LABEL_BG,
            outline=LABEL_BORDER, width=max(1, S(1.0)),
            )

        low = text.lower()
        if "error" in low or "couldn't" in low or "too small" in low:
            col = RED
        
        elif self.camera_state == "reconnecting":
            col = AMBER
        elif self.calibrator.running or self.current_active:
            col = CYAN
        else:
            col = (201, 214, 242)
        d.text((S(cx), S(cy)), text, font=font, fill=col, anchor="mm")


    # ANimation loop

    def animate(self):
        if self.closed:
            return
        
        now = time.perf_counter()
        dt = min(now - self.last_tick, 0.1)
        self.last_tick = now

        try:
            self._update_hover(now)

            self.expand += (self.expand_target - self.expand) * (1 - math.exp(-dt * 14))

            if abs(self.expand_target - self.expand) < 0.002:
                self.expand = self.expand_target

            target_act = 1.0 if self.current_active else 0.0
            self.act += (target_act - self.act) * (1 - math.exp(-dt * 8))
            self.orb_time += dt * (0.7 + 2.4 * self.act)

            vol = self._read_volume()
            self.vol_disp += (vol - self.vol_disp) * ( 1 - math.exp(-dt * 12))

            self.photo.paste(self._render(vol))
        
        except tk.TclError:
            return
        except Exception as exc:
            # One bad must not freeze the pill
            print("Render error:", exc)

        elapsed_ms = (time.perf_counter() - now)* 1000
        self.root.after(max(1, int(33 - elapsed_ms)), self.animate)


    # Calibration

    def toggle_calibration(self):

        if self.camera_state != "running":
            self.status = "Start the camera first"
            return
        self.calib_toggle = True # this is picked up by the camera worker

    def reset_calibration_range(self):
        self.calibrator.cancel()
        reset_calibration()
        self.gesture.clear_pinch_range()
        self.status = "Calibration reset"
        self.hold_until = time.perf_counter() + 1.5


    # Camera
    
    def start_camera(self):

        if self.camera_state != "stopped":
            return
        
        self.camera_state = "starting"
        self.status = "Starting camera…"

        stop_event = threading.Event()
        self.stop_event = stop_event
        threading.Thread(
            target=self._camera_worker, args=(stop_event,), daemon=True
        ).start()


    def _open_camera(self):
        index = self.config.camera_index
        backends = [ cv2.CAP_DSHOW, cv2.CAP_ANY] if os.name == "nt" else [cv2.CAP_ANY]

        for backend in backends:
            cap = cv2.VideoCapture(index, backend)

            if cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.frame_width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.frame_height)
                return cap
            cap.release()
        raise RuntimeError("Could not open webcam")

    def _reset_gesture(self):
        try:
            self.gesture.reset_activation()
        except Exception:
            pass

    def _reconnect(self, cap, stop_event):
        """CAmera stopped delivering frames, automatically keeops retrying"""

        try:
            cap.release()
        except Exception:
            pass

        self.camera_state = "reconnecting"
        self.current_active = False
        self.status = "Reconnecting camera…"
        self.calibrator.cancel()
        self._reset_gesture()
        self.sound.play("lost", cooldown=0)

        wait=1.0
        while not stop_event.is_set():
            if stop_event.wait(wait):
                break
            new = None

            try:
                new =self._open_camera()
                ok, _ = new.read()
                if ok:
                    if stop_event.is_set():
                        new.release()
                        return None
                    self.camera_state = "running"
                    self.status = "Camera restored"
                    self.hold_until = time.perf_counter() + 1.5
                    self.sound.play("restored", cooldown=0)
                    return new
                new.release()
            
            except Exception:
                if new is not None:
                    try:
                        new.release()
                    except Exception:
                        pass

            wait  = min(wait * 1.5, 5.0)
        return None

    def _camera_worker(self, stop_event):
        "Tracking never blocks drawing(pill wont freeze when camera is starting)"

        cap = None
        tracker = None
        try:
            ensure_model()
            tracker = HandTracker()
            cap = self._open_camera()

            if stop_event.is_set():
                return

            self.camera_state = "running"
            self.status="Raise your pinky"

            fails = 0
            prev_active = False
            last_sent = None
            last_edge = None
            was_calibrating = False

            while not stop_event.is_set():
                # Grab a frame, detect a lost camera

                try:
                    ok, frame = cap.read()
                except Exception:
                    ok ,frame = False, None

                if not ok:
                    fails += 1

                    if fails >= LOST_AFTER_FAILS:
                        cap = self._reconnect(cap, stop_event)

                        if cap is None:
                            return
                        
                        fails = 0
                        prev_active = False
                        was_calibrating = False
                    else:
                        time.sleep(0.05)
                    continue
                fails = 0

                # Track + control

                try:
                    frame = cv2.flip(frame, 1)
                    self.gesture.aspect = frame.shape[1] / frame.shape[0]

                    # HandTracker,detect() does the BGR->RGB vconversio n itself.
                    results =tracker.detect(frame)

                    landmarks = None
                    if results.hand_landmarks:
                        landmarks = results.hand_landmarks[0]

                    result = self.gesture.process(
                        landmarks, system_volume=self._read_volume()
                    )
                    if stop_event.is_set():
                        break

                    now = time.perf_counter()
                    active = bool(result["active"])
                    pinch_live = result.get("pinch_live")

                    if self.calib_toggle:
                        self.calib_toggle = False
                        if self.calibrator.running:
                            self.calibrator.cancel()
                            self._reset_gesture()
                            self.status = "calibration cancelled"
                            self.hold_until = now + 1.5
                        else:
                            self.calibrator.start()
                            self._reset_gesture()

                    if self.calibrator.running:
                        # Voume is left alone while calibrating.
                        msg, event, finished = self.calibrator.feed(pinch_live, now)
                        if msg:
                            self.status = msg
                        if event:
                            self.sound.play(event, cooldown=0)
                        if finished:
                            try:
                                self.gesture.set_pinch_range(*finished)
                            except ValueError:
                                pass
                        if event in ("success", "fail"):
                            self.hold_until = now + 2.0
                            self._reset_gesture()
                        self.current_active = pinch_live is not None
                        was_calibrating = True
                        continue


                    if was_calibrating:
                        was_calibrating = False
                        prev_active = False

                    if active and not prev_active:
                        #Nothing ever jumps

                        last_sent = None
                        last_edge = None
                        self.sound.play("activate", cooldown=0.6)
                    elif prev_active and not active:
                        self.sound.play("deactivate", cooldown=0.6)

                    if active:
                        target = int(result["volume"])
                        if target != last_sent:
                            self.audio.request(target)
                            last_sent = target

                        if target in (0, 100):
                            if last_edge != target:
                                self.sound.play("limit", cooldown=0.8)
                                last_edge = target
                        elif 5 < target < 95:
                            last_edge = None

                    prev_active = active
                    self.current_active = active
                    if now >= self.hold_until:
                        self.status = str(result["message"])

                except Exception as exc:
                    print("Tracking error:", exc)
                    time.sleep(0.05)

        except Exception as exc:
            print("Camera error:", exc)
            if not stop_event.is_set():
                self.status = "Camera error"
                self.camera_state = "stopped"
                self.current_active = False

        finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
                
                if tracker is not None:
                    try:
                        tracker.close()
                    except Exception:
                        pass

    def stop_camera(self):
        if self.stop_event is not None:
            self.stop_event.set()
        
        self.calibrator.cancel()
        self.camera_state = "stopped"
        self.current_active = False
        self.status = "Camera stopped"
        self.hold_until = 0.0
        self._reset_gesture()

    # shutdown
    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.stop_camera()
        except Exception:
            pass
        try:
            self.audio.stop()
        except Exception:
            pass
        self.root.destroy()