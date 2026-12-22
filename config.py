import os
import sys
from dataclasses import dataclass
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
else:
    BASE_DIR = Path(__file__).resolve().parent

ASSETS_DIR = BASE_DIR / "assets"
MODEL_PATH = ASSETS_DIR / "hand_landmarker.task"

def _user_data_dir() -> Path:
    """Writable per-user folder (survives packaging and updates)."""

    base = (
        os.environ.get("APPDATA")
        or os.environ.get("XDG_CONFIG_HOME")
        or (Path.home() / ".config")
    )
    return Path(base) / "Wavvy"

APP_NAME = "Wavvy"
APP_VERSION = "0.0.2"
UPDATE_URL = ""

USER_DIR = _user_data_dir()
CALIBRATION_PATH = USER_DIR / "calibration.json"
SETTINGS_PATH = USER_DIR / "settings.json"

@dataclass
class Config:
    """Application Settings."""

    # webcam
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480

    # Pinch sensitivity ( thumb-to-index distance / palm size).
    # Used until you calibrate; calibration overrides these.
    
    pinch_min: float = 0.35
    pinch_max: float = 1.90
    pinch_min_span: float = 0.40    # smallest accepte clibrated range
    end_margin: float = 0.04        # fraction of the range that is "dead" at 
                                    # each end , so 0% and 100% are easy to hit
    
    # Pinky activation
    pinky_fold_below: float = 0.98
    pinky_raise_above: float = 1.12
    activation_hold_seconds: float = 1.0

    # Index finger safety check
    index_open_above: float = 1.00

    #Music gestures
    finger_extended_above: float = 1.35
    finger_folded_below: float = 1.11
    media_hold_seconds: float = 0.8
    media_swipe_distance: float = 0.20
    media_swipe_window: float = 0.6
    media_cooldown: float = 1.5
    # Volume behaviour
    step: int = 2   # deadzone: smallest volume change applied(%)
    takeover_tolerance: float = 6.0
    smoothing_seconds: float = 0.70
    max_rate: float = 25.0              # fastest volume INCREASE (%/s)
    max_rate_down: float = 60.0         # fastest volume DECREASE (%/s)
    settle_seconds: float = 0.30        # hold volume steady right after activating
    lost_grace_seconds: float = 0.35    # tracking dropouts shorter thatn this are ignored

    
    # Camera processing
    detection_confidence: float = 0.55
    tracking_confidence: float = 0.55

    # GUI
    app_title: str = "Wavvy"
    window_width: int = 1100
    window_height: int = 850 