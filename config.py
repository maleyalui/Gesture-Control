import sys
from dataclasses import dataclass
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
else:
    BASE_DIR = Path(__file__).resolve().parent

ASSETS_DIR = BASE_DIR / "assets"
MODEL_PATH = ASSETS_DIR / "hand_landmarker.task"

@dataclass
class Config:
    """Application Settings."""

    # webcam
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480

    # Pinch sensitivity
    pinch_min: float = 0.35
    pinch_max: float = 1.90

    #Pinky activation
    pinky_fold_below: float = 0.98
    pinky_raise_above: float = 1.12
    activation_hold_seconds: float = 1.0


    # Index finger safety check
    index_open_above: float = 1.00

    #Volume behaviour
    step: int = 2
    smoothing_seconds: float = 0.70
    max_rate: float = 25.0


    # Camera processing
    detection_confidence: float = 0.55
    tracking_confidence: float = 0.55

    # GUI
    app_title: str = "Gesture Control"
    window_width: int = 1100
    window_height: int = 850