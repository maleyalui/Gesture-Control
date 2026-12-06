import tkinter as tk
import cv2

from config import Config
from hand_tracker import HandTracker, ensure_model
from gesture import GestureController
from audio import VolumeWorker

class GestureVolumeGUI:

    def __init__(self, root):

        self.root = root
        self.config = Config()

        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#171923")

        # Position the pill near the top-middle of screen
        width = 480
        height =90
        x = (self.root.winfo_screenwidth() - width) // 2
        self.root.geometry(f"{width}x{height}+{x}+25")

        self.cap = None
        self.tracker = None
        self.running = False

        self.audio = VolumeWorker()
        self.audio.start()

        self.gesture = GestureController(
            self.config,
            initial_volume = self.audio.volume
        )

        self.last_requested_volume = -1

        self.create_widgets()

        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def create_widgets(self):

        self.container = tk.Frame(
            self.root,
            bg="#202536",
            padx=16,
            pady=12,
            highlightbackground="#343b50",
            highlightthickness=1
        )
        self.container.pack(fill=tk.BOTH, expand=True)

        # Status indicator
        self.status_dot = tk.Label(
            self.container,
            text="●",
            font=("Arial", 17),
            fg="#718096",
            bg="#202536"
        )
        self.status_dot.pack(side=tk.LEFT, padx=(0, 9))

        # Status text
        self.status_label = tk.Label(
            self.container,
            text="Gesture Off",
            font=("Arial", 10, "bold"),
            fg="#e2e8f0",
            bg="#202536",
            width=20,
            anchor="w"
        )
        self.status_label.pack(side=tk.LEFT)

        # Volume display
        self.volume_label = tk.Label(
            self.container,
            text=f"{self.audio.volume}%",
            font=("Arial", 12, "bold"),
            fg="white",
            bg="#202536"
        )
        self.volume_label.pack(side=tk.LEFT, padx=10)


        # Start button
        self.start_button = tk.Button(
            self.container,
            text="Start",
            command=self.start_camera,
            font=("Arial", 9, "bold"),
            bg="#276749",
            fg="white",
            activebackground="#2f855a",
            activeforeground="white",
            relief="flat",
            padx=12,
            cursor="hand2"
        )
        self.start_button.pack(side=tk.LEFT, padx=4)

        # Stop button
        self.stop_button = tk.Button(
            self.container,
            text="Stop",
            command=self.stop_camera,
            font=("Arial", 9, "bold"),
            bg="#742a2a",
            fg="white",
            activebackground="#9b2c2c",
            activeforeground="white",
            relief="flat",
            padx=12,
            cursor="hand2",
            state=tk.DISABLED
        )
        self.stop_button.pack(side=tk.LEFT, padx=4)


        # Close button
        self.close_button = tk.Button(
            self.container,
            text="×",
            command=self.close,
            font=("Arial", 17),
            bg="#202536",
            fg="#a0aec0",
            activebackground="#343b50",
            activeforeground="white",
            relief="flat",
            padx=5,
            cursor="hand2"
        )
        self.close_button.pack(side=tk.RIGHT, padx=(5, 0))

        ## Allow dragging the floating pill
        for widget in (
            self.container,
            self.status_dot,
            self.status_label,
            self.volume_label
        ):
            widget.bind("<ButtonPress-1>", self.start_drag)
            widget.bind("<B1-Motion>", self.drag_window)

    
    def start_drag(self, event):
        self.drag_x = event.x_root - self.root.winfo_x()
        self.drag_y = event.y_root - self.root.winfo_y()

    def drag_window(self, event):
        x = event.x_root - self.drag_x
        y = event.y_root - self.drag_y
        self.root.geometry(f"+{x}+{y}")

    def update_status(self, message, color):
        self.status_label.config(text=message)
        self.status_dot.config(fg=color)

    def start_camera(self):

        if self.running:
            return

        try:
            self.cap = cv2.VideoCapture(self.config.camera_index)

            if not self.cap.isOpened():
                raise RuntimeError("Could not open webcam.")

            self.cap.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                self.config.frame_width
            )
            self.cap.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                self.config.frame_height
            )

            model_path = ensure_model()
            self.tracker = HandTracker(model_path)

            self.gesture = GestureController(
                self.config,
                initial_volume = self.audio.volume
            )

            self.last_requested_volume = -1
            self.running = True

            self.start_button.config(state=tk.DISABLED)
            self.stop_button.config(state=tk.NORMAL)

            self.update_status("When ready, show your hand", "#ecc94b")

            self.update_camera()


        except Exception as exc:

            self.update_status("Camera Error", "#fc8181")
            print(f"[error] {exc}")

            self.release_camera()

            self.start_button.config(state=tk.NORMAL)
            self.stop_button.config(state=tk.DISABLED)


    def update_camera(self):

        if not self.running:
            return

        success, frame = self.cap.read()

        if not success:
            self.update_status("Camera Frame Error", "#fc8181")
            self.root.after(100, self.update_camera)
            return

        frame = cv2.flip(frame, 1)

        results = self.tracker.detect(frame)

        if results.hand_landmarks:

            landmarks = results.hand_landmarks[0]
            gesture_data = self.gesture.process(landmarks)

            volume = gesture_data["volume"]

            if gesture_data["active"]:

                if (
                    self.last_requested_volume < 0
                    or abs(volume - self.last_requested_volume)
                    >= self.config.step
                ) :
                    self.audio.request(volume)
                    self.last_requested_volume = volume

                
                self.update_status("Active", "#48bb78")

            else:
                message = gesture_data["message"]

                self.update_status(message[:20], "#ecc94b")

        else:
            gesture_data = self.gesture.process(None)
            self.update_status("Show your hand", "#ecc94b")

        self.volume_label.config(
            text=f"{self.audio.volume}%"
        )

        self.root.after(33, self.update_camera)

    
    def release_camera(self):

        if self.cap is not None:
            self.cap.release()
            self.cap = None

        if self.tracker is not None:
            self.tracker.close()
            self.tracker = None

    def stop_camera(self):

        self.running = False
        self.release_camera()

        self.last_requested_volume = -1

        self.start_button.config(state=tk.NORMAL)
        self.stop_button.config(state=tk.DISABLED)

        self.update_status("Gesture Volume Off", "#718096")

    def close(self):

        self.running = False
        self.release_camera()

        self.audio.stop()

        self.root.destroy()