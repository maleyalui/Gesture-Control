import ssl 
import time 
import urllib.request
from pathlib import Path


import certifi
import cv2
import mediapipe as mp
import numpy as np 

from config import MODEL_PATH

MODEL_URL =(
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/"
    "hand_landmarker.task"
)

def ensure_model(path:Path = MODEL_PATH) -> Path:
    """Download the landmaker model if it is missing."""
    path = Path(path)

    if path.exists() and path.stat().st_size > 0:
        print(f"Hand model already exists: {path.resolve()}")
        return path
    
    path.parent.mkdir(parents=True, exist_ok=True)

    print("Downloading MediaPipe hand Model...")

    partial = path.with_name(path.name + ".part")
    context = ssl.create_default_context(cafile=certifi.where())

    try:
        with urllib.request.urlopen(
            MODEL_URL,
            context=context,
            timeout=60
        ) as response:
            with open(partial, "wb") as file:
                while True:
                    chunk = response.read(1024 * 1024)

                    if not chunk:
                        break

                    file.write(chunk)

        if not partial.exists() or partial.stat().st_size == 0:
            raise RuntimeError("Downloaded model file is empty.")

        partial.replace(path)

        print(f"Model downloaded successfully: {path.resolve()}")
        print(f"Model size: {path.stat().st_size:,} bytes")
    
    except Exception:
        partial.unlink(missing_ok=True)
        raise

    return path

class HandTracker:
    """Detects and draws one hand using MediaPipe Tasks."""

    def __init__(self, model_path: Path = MODEL_PATH):
       if not model_path.exists():
         raise FileNotFoundError(
             f"Hand model not found: {model_path}"
         )

       vision = mp.tasks.vision

       options = vision.HandLandmarkerOptions(
           base_options = mp.tasks.BaseOptions(
                model_asset_path=str(model_path.resolve())
           ),
           running_mode=vision.RunningMode.VIDEO,
           num_hands=1,
           min_hand_detection_confidence=0.55,
           min_hand_presence_confidence=0.55,
           min_tracking_confidence=0.55
       )

       self.landmarker = (
           vision.HandLandmarker.create_from_options(options)
       )

       self.connections = (
           vision.HandLandmarksConnections.HAND_CONNECTIONS
       )

       self.last_timestamp = -1

    def detect(self, frame: np.ndarray):
        """Return MediaPipe hand detection results."""

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb = np.ascontiguousarray(rgb)

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb
        )

        timestamp = time.monotonic_ns() // 1_000_000

        #Video timestamps must increase.
        timestamp = max(timestamp, self.last_timestamp + 1)
        self.last_timestamp = timestamp

        return self.landmarker.detect_for_video(
            mp_image,
            timestamp
        )

    def draw(self, frame: np.ndarray, results):
        """Draw detected hand landmarks and connections."""

        if not results.hand_landmarks:
            return frame

        height, width, _ = frame.shape

        for hand_landmarks in results.hand_landmarks:

            points = []

            for landmark in hand_landmarks:
                x = int(landmark.x * width)
                y = int(landmark.y * height)

                points.append((x, y))

                cv2.circle(
                    frame,
                    (x, y),
                    5,
                    (0, 255, 0),
                    -1
                )

            for connection in self.connections:
                start = connection.start
                end = connection.end

                cv2.line(
                    frame,
                    points[start],
                    points[end],
                    (255, 0, 255),
                    2
                )

        return frame


    def close(self):
        """Release MediaPipe resources."""
        self.landmarker.close()
