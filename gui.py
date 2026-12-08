import tkinter as tk
import cv2
import math
import io
import wave
import os
import tempfile
import winsound

import numpy as np
from PIL import Image, ImageTk

from config import Config
from hand_tracker import HandTracker, ensure_model
from gesture import GestureController
from audio import VolumeWorker

#-----------------------------------------
#Orb
#-----------------------------------------

N = 240
ORB_R = 84

_yy, _xx = np.mgrid[0:N, 0:N].astype(np.float32)
X = (_xx - (N -1) / 2) / ORB_R
Y= (_yy - (N -1) / 2) / ORB_R

R = np.sqrt(X ** 2 + Y ** 2)
Z = np.sqrt(np.clip(1 - R ** 2, 0, 1))

edge = np.clip((1.01 - R) * (ORB_R / 2), 0,1)
edge = edge * edge * (3 - 2 * edge)

ALPHA = edge[..., None].astype(np.float32)

# Outer glow
_d = R * ORB_R

GLOW = (np.exp(-(np.clip(_d - ORB_R, 0, None) / 6) ** 2)
        * np.clip(1 - (_d - ORB_R) / 12, 0, 1)).astype(np.float32)[..., None]
GLOW_COLOR = np.array([40, 120, 255], np.float32)

# Static glass look
_rim = (1 - Z) ** 3 * 0.05
_spec = np.exp(-(((Y + 0.28) / 0.42) ** 2 + ((Y + 0.52) / 0.15) ** 2)) * 0.60
_bounce = np.exp(-(((X - 0.10) / 0.55) ** 2 + ((Y - 0.78) / 0.20) ** 2)) * 0.25
STATIC_ADD = (
    _rim[..., None] * np.array([150, 205, 255], np.float32)
    + _spec[..., None] * 255
    + _bounce[..., None] * np.array([120, 160, 255], np.float32)
).astype(np.float32)

SHADE = (0.55 + 0.45 * Z)[..., None].astype(np.float32)


BASE = np.array([6, 14, 55], np.float32)
BLOBS = [
    (1.00, 0.80, 0.0, 1.0, 0.30, np.array([10, 132, 225], np.float32)),
    (0.70, 1.10, 2.0, 0.5, 0.26, np.array([191, 90, 242], np.float32)),
    (0.90, 0.60, 4.0, 2.5, 0.22, np.array([255, 55, 120], np.float32)),
    (1.20, 0.95, 1.0, 3.5, 0.24, np.array([70, 220, 225], np.float32)),
]

class GestureVolumeGUI:
    def __init__(self, root):

        self.root = root
        self.config = Config()
        
        self.was_gesture_active = False
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.transparent_color = "#010101"
        self.root.configure(bg=self.transparent_color)
        self.root.wm_attributes("-transparentcolor", self.transparent_color)

        self.collapsed_width = 160
        self.collapsed_height = 150
        self.expanded_width = 560
        self.expanded_height = 150

        self.orb_cx = 80
        self.orb_cy = 45

        self.expanded = False
        self.suppress_hover = False
        self.transitioning = False
        
        self.orb_cy = 50

        self.cap = None
        self.tracker = None
        self.running = False

        self.audio = VolumeWorker()
        self.audio.start()

        self.gesture = GestureController(
            self.config,
            initial_volume=self.audio.volume
        )

        self.last_requested_volume = -1

        self.status_message = "When ready, show your hand"
        self.status_color = "#c7d2fe"
        self.phase = 0.0
        self.energy = 0.0

        self.orb_photo = ImageTk.PhotoImage(self.make_orb())
        self.orb_item = None
        self.status_item = None
        self.volume_text = None
        self.volume_bar = None

        self._tone_buf = None # Keeps the wave alive

        self.win_x = (self.root.winfo_screenwidth() - self.collapsed_width) // 2

        self.create_widgets()
        self.set_window_size(False)

        self.canvas.bind("<Enter>", self.on_enter)
        self.canvas.bind("<Leave>", self.on_leave)

        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.animate_orb()


    
    # Sound
    

    def play_tone(self, start_freq, end_freq, duration):

        sample_rate = 22050
        total = int(sample_rate * duration)

        progress = np.arange(total) / total
        
        freq = start_freq + (end_freq - start_freq) * progress

        envelope = (
            np.minimum(progress * 12, 1)
            * np.maximum(0, 1 - progress) ** 1.5
        )

        phase = 2 * np.pi * np.cumsum(freq) / sample_rate

        samples = (
             np.sin(phase) * envelope * 0.35 * 32767
             ).astype(np.int16)

        buffer = io.BytesIO()

        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(samples.tobytes())

        self._tone_buf = buffer.getvalue()
        winsound.PlaySound(
         None, winsound.SND_PURGE
        )

        old_path = getattr(self, "_tone_path", None)
        if old_path and os.path.exists(old_path):
            try:
                  os.remove(old_path)
            except OSError:
                pass

        with tempfile.NamedTemporaryFile(
            suffix =".wav", delete=False
        ) as temp:
             temp.write(buffer.getbuffer())
             self._tone_path = temp.name

        winsound.PlaySound(
            self._tone_path,
            winsound.SND_FILENAME | winsound.SND_ASYNC
        )

    
    #--------------------------------------------------
    # Window
    #--------------------------------------------------

    def create_widgets(self):

        self.canvas = tk.Canvas(
            self.root,
            width=self.collapsed_width,
            height=self.collapsed_height,
            bg=self.transparent_color,
            highlightthickness=0
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # bind once, tags are matched whenever items with them exist
        self.canvas.tag_bind("start", "<Button-1>", lambda e: self.start_camera())
        self.canvas.tag_bind("stop", "<Button-1>", lambda e: self.stop_camera())
        self.canvas.tag_bind("minimize", "<Button-1>", lambda e: self.minimize())
        self.canvas.tag_bind("close", "<Button-1>", lambda e: self.close())

        self.draw_interface()

    def set_window_size(self, expanded):
        width = self.expanded_width if expanded else self.collapsed_width
        height = self.expanded_height if expanded else self.collapsed_height

        x = (self.root.winfo_screenwidth() - width) // 2

        self.root.geometry(f"{width}x{height}+{x}+20")
        self.canvas.config(width=width, height=height)

        self.root.update_idletasks()


    #--------------------------------------------------
    # Orb rendering
    #-------------------

    def make_orb(self):

        p= self.phase
        acc = np.zeros((N, N, 3), np.float32)
        wsum = np.zeros((N, N), np.float32)

        for fx, fy, ox, oy, size, col in BLOBS:
             cx = 0.55 * math.sin(p * fx + ox)
             cy = 0.55 * math.cos(p * fy + oy)

             w = np. exp(-((X - cx) ** 2 + (Y - cy) ** 2) / size)

             acc += w[..., None] * col
             wsum += w

        coverage = np.clip(wsum, 0, 1)[..., None]
        blobs = acc / np.maximum(wsum, 1e-6)[..., None]

        color = BASE * (1 - coverage) + blobs * coverage

        color = color * SHADE + STATIC_ADD * (1 + 0.35 * self.energy)
        color = np.clip(color * (1.0 + 0.2 * self.energy), 0, 255)

        edge_light = np.exp(-((R - 0.94) / 0.045) ** 2) * 0.25

        rim_color = np.array([85, 155, 255], dtype = np.float32)

        color = (
            color * (1 - edge_light[..., None])
            + rim_color * edge_light[..., None]
        )

        # Sphere edge transparency
        sphere_alpha = ALPHA[..., 0]

        # Glow 
        distance = R * ORB_R
        
        glow_strength = np.exp(-((distance - ORB_R) / 7 ) ** 2)
        glow_strength *= np.clip((ORB_R + 12 - distance) / 12, 0, 1)
        glow_strength *= 0.35 + 0.35 * self.energy

        glow_color = np.array([35, 110, 255], dtype = np.float32)

        rgb = color.copy()

        glow_alpha = np.clip(glow_strength * 0.75, 0, 0.65)
        alpha = np.maximum(sphere_alpha, glow_alpha)

        rgba = np.dstack((
            np.clip(rgb, 0, 255),
            np.clip(alpha * 255, 0, 255)
        )).astype(np.uint8)

        # Supersample down to the original 80px display size for high resolution rendering

        image = Image.fromarray(rgba, "RGBA")

        return image.resize(
             (100, 100),
             Image.Resampling.LANCZOS
        )
    
    def animate_orb(self):

        target = 1.0 if self.was_gesture_active else 0.0
        self.energy += (target - self.energy) * 0.12
        self.phase += 0.05 + 0.07 * self.energy

        self.orb_photo.paste(self.make_orb())

        self.root.after(40, self.animate_orb)

    
    ## Interface

    def _pill(self, x1, y1, x2, y2, **kw):
        r = (y2 - y1) / 2

        self.canvas.create_oval(x1, y1, x1 + 2 * r, y2, **kw)
        self.canvas.create_oval(x2 - 2 * r, y1, x2, y2, **kw)
        self.canvas.create_rectangle(x1 + r, y1, x2 - r,y2, **kw)

    def draw_interface(self):
        self.canvas.delete("all")

        self.status_item = None
        self.volume_text = None
        self.volume_bar = None

        cx, cy = self.orb_cx, self.orb_cy

        if self.expanded:

             # Main glass pill
             self._pill(
                 44, 15, 545, 75,
                 fill="#141a2b",
                 outline="#2a3552",
                 width=1
             )

             self.canvas.create_rectangle(
                  74, 16, 515, 74,
                  fill="#141a2b",
                  outline=""
             )

             # orb
             self.orb_item = self.canvas.create_image(
                  cx, cy,
                  image=self.orb_photo,
                  tags="orb"
             )

             # Status underneath the orb
             self.status_item = self.canvas.create_text(
                80, 112,
                text=self.status_message,
                fill=self.status_color,
                font=("Segoe UI", 9, "bold"),
                anchor="center",
                width=150
             )

             #Volume information
             self.canvas.create_text(
                125, 33,
                text="System volume",
                anchor="w",
                fill="#8fa3c4",
                font=("Segoe UI", 10)
             )

             self.volume_text = self.canvas.create_text(
                  345,33,
                  text=f"{self.audio.volume}%",
                  anchor="w",
                  fill="white",
                  font=("Segoe UI", 10, "bold")
             )

             self.canvas.create_rectangle(
                125, 50, 335, 55,
                fill="#2c3650",
                outline=""
             )

             self.volume_bar = self.canvas.create_rectangle(
                  125, 50,
                  125 + (210 * self.audio.volume / 100), 55,
                  fill="#6bb6ff",
                  outline=""
             )

             # Start / Stop
             tag = "stop" if self.running else "start"

             self.canvas.create_text(
                  415, 45,
                  text="Stop" if self.running else "Start",
                  fill="#ffffff",
                  font=("Segoe UI", 10, "bold"),
                  tags=tag
             )

             # Minimize
             self.canvas.create_text(
                  475, 44,
                  text= "-",
                  fill="#a0aec0",
                  font=("Segoe UI", 14),
                  tags="minimize"
             )

             # Close

             self.canvas.create_text(
                515, 44,
                text="x",
                fill="#fc8181",
                font=("Segoe UI", 13),
                tags="close"
             )

        else:

            self.orb_item = self.canvas.create_image(
                self.orb_cx, self.orb_cy,
                image=self.orb_photo,
                tags="orb"
            )

            self.status_item = self.canvas.create_text(
                 80, 120,
                 text= self.status_message,
                 fill = self.status_color,
                 font=("Segoe UI", 10, "bold"),
                 anchor="center",
                 width=155
            )
            

    def update_volume_display(self):

        if not self.expanded:
                return

        volume = self.audio.volume

        if self.volume_text is not None:
                self.canvas.itemconfig(self.volume_text, text=f"{volume}%")

        if self.volume_bar is not None:
            self.canvas.coords(
                self.volume_bar, 125, 50, 125 + (210 * volume / 100), 55
                )

            # Hover behaviour

    def on_enter(self, event):

        if self.suppress_hover or self.transitioning:
                return

        if not self.expanded:
            self.expand()

    def on_leave(self, event):
                
        if self.suppress_hover or self.transitioning:
            self.suppress_hover = False
            return

        self.root.after(150, self.check_hover)

    def expand(self, event=None):

        if self.expanded or self.transitioning:
            return
                
        self.expanded = True
        self.animate_transition(True)

    def check_hover(self):
         
         if not self.expanded:
              return

         mouse_x = self.root.winfo_pointerx()
         mouse_y = self.root.winfo_pointery()

         left = self.root.winfo_rootx()
         top = self.root.winfo_rooty()
         right = left + self.root.winfo_width()
         bottom = top + self.root.winfo_height()

         if not (left <= mouse_x <= right and top <= mouse_y <= bottom):
            self.collapse()

    def collapse(self):
         
         if not self.expanded or self.transitioning:
              return

         self.expanded = False
         self.animate_transition(False)
         
    def animate_transition(self, expanding):

        self.transitioning = True

        start_width = self.root.winfo_width()
        start_y = self.orb_cy

        target_width = self.expanded_width if expanding else self.collapsed_width
        target_y = 40 if expanding else 50

        frames = 18
        duration = 16

        def animate(frame):
            t = frame / frames

            # Smooth ease in/ ease out
            eased = t * t * (3 -2 * t)

            width = int(
                start_width + (target_width - start_width) * eased
            )

            self.orb_cy = int(
                start_y + (target_y - start_y) * eased
            )

            self.root.geometry(
                f"{width}x150+{self.win_x}+20"
            )

            self.canvas.config(
                width=width,
                height=150
            )

            self.draw_interface()

            if frame < frames:
                self.root.after(
                    duration,
                    lambda: animate(frame + 1)
                )
            else:

                self.transitioning = False

                self.root.geometry(
                    f"{target_width}x150+{self.win_x}+20"
                )

                if expanding:
                    self.root.after(150, self.check_hover)
        animate(0)

    def minimize(self):

        self.suppress_hover = True
        self.collapse()

    def update_status(self, message, color):

        message = message

        if (self.status_message == message and
            self.status_color == color):
             return

        self.status_message = message
        self.status_color = color

        if self.status_item is not None:
            self.canvas.itemconfig(
                self.status_item,
                text=message,
                fill=color
            )


    # Camera & gestures

    def start_camera(self):

        if self.running:
             return

        try:
            self.cap = cv2.VideoCapture(self.config.camera_index)

            if not self.cap.isOpened():
                 raise RuntimeError("Could not open webcam.")

            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.frame_height)

            model_path = ensure_model()
            self.tracker = HandTracker(model_path)

            self.gesture = GestureController(
                 self.config,
                 initial_volume = self.audio.volume
            )

            self.last_requested_volume = -1
            self.running = True

            self.update_status("When ready, show your hand", "#c7d2fe")

            self.draw_interface()
            self.update_camera()

        except Exception as exc:

             print(f"[error] {exc}")

             self.release_camera()
             self.running = False

             self.update_status("Camera error", "#fc8181")
             self.draw_interface()

    
    def update_camera(self):
         
        if not self.running:
            return
         
        success, frame = self.cap.read()

        if not success:
              self.update_status("Camera frame error", "#fc8181")
              self.root.after(100, self.update_camera)
              return

        frame = cv2.flip(frame, 1)
        
        results = self.tracker.detect(frame)

        if results.hand_landmarks:

            landmarks = results.hand_landmarks[0]
            gesture_data = self.gesture.process(landmarks)
            is_active = gesture_data["active"]

            if is_active and not self.was_gesture_active:
                 self.play_tone(190, 135, 0.28)
            elif not is_active and self.was_gesture_active:
                 self.play_tone(150, 85, 0.38)

            self.was_gesture_active = is_active

            volume = gesture_data["volume"]

            if is_active:

                if (
                        self.last_requested_volume < 0
                        or abs(volume - self.last_requested_volume) >= self.config.step
                    ):
                        self.audio.request(volume)
                        self.last_requested_volume = volume

                self.update_status("Active", "#55d6ff")

            else:
                 self.update_status(gesture_data["message"], "#f6d77a")

        else:

            self.gesture.process(None)
            self.was_gesture_active = False
            self.update_status("Show your hand", "#c7d2fe")

        self.update_volume_display()

        self.root.after(33, self.update_camera)

    # Clean up

    def release_camera(self):
         
        if self.cap is not None:
            self.cap.release()
            self.cap = None

        if self.tracker is not None:
             self.tracker.close()
             self.tracker = None

    def stop_camera(self):
         
        if self.was_gesture_active:
              self.play_tone(150, 85, 0.38)

        self.was_gesture_active = False
        self.running = False

        self.release_camera()

        self.last_requested_volume = -1

        self.update_status("Gesture Volume 1.2", "#a5b4fc")
        self.draw_interface()

    def close(self):
         
        self.running = False
        self.release_camera()

        winsound.PlaySound(None, winsound.SND_PURGE)

        tone_path = getattr(self, "_tone_path", None)
        if tone_path and os.path.exists(tone_path):
            try:
                  os.remove(tone_path)
            except OSError:
                pass
    
        self.audio.stop()
        self.root.destroy()
    