import sys
import tkinter as tk
from tkinter import ttk

import cv2
from PIL import Image, ImageTk

from config import Config
from hand_tracker import HandTracker, ensure_model
from gesture import GestureController
from audio import VolumeWorker

class GestureVolumeGUI:

    def __init__(self, root):

        self.root = root
        self.config = Config()

        self.root.title(self.config.app_title)
        self.root.geometry(
            f"{self.config.window_width}x{self.config.window_height}"
        )

        self.root.configure(bg="#171923")

        self.cap = None
        self.tracker = None

        self.audio = VolumeWorker()
        self.audio.start()

        self.gesture = GestureController(
            self.config,
            initial_volume = self.audio.volume
        )

        self.running = False
        self.photo = None

        self.last_requested_volume = -1
        self.display_volume = self.audio.volume

        self.create_widgets()

        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.close
        )

    def create_widgets(self):
        
        # Main container
        main_frame = tk.Frame(
            self.root,
            bg="#171923"
        )

        main_frame.pack(
            fill=tk.BOTH,
            expand=True,
            padx=20,
            pady=15
        )

        # Application title
        
        title = tk.Label(
            main_frame,
            text="GESTURE CONTROL",
            font=("Arial", 23, "bold"),
            bg="#171923",
            fg="white"
        )
        title.pack(pady=15)

        # Camera status

        self.status_label = tk.Label(
            main_frame,
            text="Camera stopped",
            font=("Arial", 13),
            bg="#171923",
            fg="#f6ad55"
        )
        self.status_label.pack(pady=5)

        # Camera preview
        camera_frame = tk.Frame(
            main_frame,
            bg="#252a3a",
            height=350
        )

        camera_frame.pack(
            fill=tk.X,
            expand=False,
            pady=10
        )

        camera_frame.pack_propagate(False)

        self.camera_label = tk.Label(
            camera_frame,
            text="Camera preview will appear here.",
            bg="#252a3a",
            fg="white",
            font=("Arial", 14)
        )

        self.camera_label.pack(
            fill=tk.BOTH,
            expand=True
        )

        # Volume display

        self.volume_label = tk.Label(
            main_frame,
            text=f"Volume: {self.display_volume}%",
            font=("Arial", 20,"bold"),
            bg="#171923",
            fg="white"
        )
        self.volume_label.pack(pady=10)

        #Volume progress bar
        self.volume_bar = ttk.Progressbar(
            main_frame,
            orient="horizontal",
            length=450,
            mode="determinate",
            maximum=100
        )
        self.volume_bar.pack(pady=5)

        self.volume_bar["value"] = self.display_volume

        # Buttons container
        buttons = tk.Frame(
            main_frame,
            bg="#171923"
        )
        buttons.pack(pady=15)


        # Start buttin
        self.start_button = tk.Button(
            buttons,
            text="START CAMERA",
            command=self.start_camera,
            font=("Arial", 12, "bold"),
            bg="#38a169",
            fg="white",
            width=18,
            relief="flat"
        )
        self.start_button.pack(
            side=tk.LEFT,
            padx=10
        )

        #Stop button
        self.stop_button = tk.Button(
            buttons,
            text="STOP CAMERA",
            command=self.stop_camera,
            font=("Arial", 12, "bold"),
            bg="#e53e3e",
            fg="white",
            width=18,
            relief="flat",
            state=tk.DISABLED
        )
        self.stop_button.pack(
            side=tk.LEFT,
            padx=10
        )

        # Instructions
        self.info_label = tk.Label(
            main_frame,
            text="Raise your pinky to activate gesture control.",
            font=("Arial", 11),
            bg="#171923",
            fg="#a0aec0"
        )
        self.info_label.pack(pady=5)


    def start_camera(self):

        if self.running:
            return

        try:

            self.cap = cv2.VideoCapture(
                self.config.camera_index
            )

            if not self.cap.isOpened():
                raise RuntimeError(
                    "Could not open webcam."
                )

            self.cap.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                self.config.frame_width
            )

            self.cap.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                self.config.frame_height
            )
            # Download or locate the model before initializing MediaPipe

            model_path = ensure_model()
            
            # Initialize hand tracking using the downloaded model
            self.tracker = HandTracker(model_path)
            
            self.gesture = GestureController(self.config)

            self.running = True

            self.start_button.config(state=tk.DISABLED)
            self.stop_button.config(state=tk.NORMAL)

            self.status_label.config(
                text="Camera Running",
                fg="#48bb78"
            )

            self.update_camera()

        except Exception as exc:

            self.status_label.config(
                text=f"Error {exc}",
                fg="#fc8181"
            )

            if self.cap is not None:
                self.cap.release()
                self.cap = None

            if self.tracker is not None:
                self.tracker.close()
                self.tracker = None

    def update_camera(self):

        if not self.running:
            return
        
        success, frame = self.cap.read()

        if not success:
            self.status_label.config(
                text="Unable to read webcam frame",
                fg="#fc8181"
            )
            self.root.after(100, self.update_camera)
            return
        
        #Mirror webcam image
        frame = cv2.flip(frame, 1)

        # Detect hand
        results = self.tracker.detect(frame)

        if results.hand_landmarks:

            landmarks = results.hand_landmarks[0]

            gesture_data = self.gesture.process(landmarks)

            # Draw hand landmarks
            self.tracker.draw(frame, results)

            # Get calculated volume
            
            volume = gesture_data["volume"]

            if gesture_data["active"]:

                if(
                    self.last_requested_volume < 0
                    or abs(
                        volume - self.last_requested_volume
                    ) >= self.config.step
                ):
                    self.audio.request(volume)
                    self.last_requested_volume = volume

                self.status_label.config(
                    text="GESTURE CONTROL ACTIVE",
                    fg="#48bb78"
                )

            else:

                self.status_label.config(
                    text="GESTURE CONTROL INACTIVE",
                    fg="#f6ad55"
                )

            self.info_label.config(
                text=gesture_data["message"]
            )

            cv2.putText(
                frame,
                gesture_data["message"],
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2
            )

        else:

            self.gesture.process(None)

            self.status_label.config(
                text="NO HAND DETECTED",
                fg="#f6ad55"
            )

            self.info_label.config(
                text="Place your hand in front of the camera."
            )

        # Get actual system volume
        self.display_volume = self.audio.volume

        self.volume_label.config(
            text=f"Volume: {self.display_volume}%"
        )

        self.volume_bar["value"] = self.display_volume

        # Conver BGR to RGB
        frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        # Resize camera image
        image = Image.fromarray(frame)
        image = image.resize((900, 340))

        self.photo = ImageTk.PhotoImage(image)

        self.camera_label.config(
            image=self.photo,
            text=""
        )

        # Schedule next frame
        self.root.after(33, self.update_camera)

    def stop_camera(self):

        self.running = False

        if self.cap is not None:
            self.cap.release()
            self.cap = None

        if self.tracker is not None:
            self.tracker.close()
            self.tracker = None

        self.last_requested_volume = -1

        self.camera_label.config(
            image="",
            text="Camera preview will appear here",
            fg="white"
            )
        
        self.photo = None

        self.status_label.config(
            text="Camera stopped",
            fg="#f6ad55"
        )

        self.info_label.config(
            text="Raise your pinky to activate gesture control."
        )

        self.start_button.config(state=tk.NORMAL)
        self.stop_button.config(state=tk.DISABLED)


    def close(self):

        self.stop_camera()

        self.audio.stop()

        self.root.destroy()