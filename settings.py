"""User settings, stored in %APPDATA%\\Wavvy\\settings.json.

A damaged or hand-edited file never crashes the app: anything invalid falls
back to the default."""

import copy
import json
import os
from dataclasses import dataclass, field

from config import SETTINGS_PATH

IDLE_CHOICES = (1, 2, 5, 10, 30)
IDLE_RANGE = (1, 30)
SESSION_RANGE = (10, 240)

DEFAULT_REMINDERS = [
    {"id": "eyes", "label": "Eye break: look 20 feet away for 20 seconds",
     "minutes": 20, "enabled": False},
     {"id": "stretch", "label": "Stand up and stretch",
      "minutes": 45, "enabled": False},
      {"id": "water", "label": "Refresh for a minute",
       "minutes": 60, "enabled": False}
]

@dataclass
class Settings:
    start_with_windows: bool = False
    idle_off_minutes: int = 2
    max_session_minutes: int = 60
    reminders_enabled: bool = True
    music_orb: bool = True
    orb_reaction: str = "subtle"
    media_gestures: bool = True 
    check_updates: bool = True
    reminders: list = field(default_factory=lambda: copy.deepcopy(DEFAULT_REMINDERS))

def _clamp_int(value, lo, hi, default):
    try:
        if isinstance(value, bool):
            raise ValueError
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default

def _clean_reminders(raw):
    out = []
    seen = set()

    if not isinstance(raw, list):
        return copy.deepcopy(DEFAULT_REMINDERS)
    for item in raw[:20]:
        if not isinstance(item, dict):
            continue
        rid = str(item.get("id", "")). strip()[:40]
        label = str(item.get("label", "")).strip()[:120]

        if not rid or not label or rid in seen:
            continue

        seen.add(rid)
        out.append({
            "id": rid,
            "label": label,
            "minutes": _clamp_int(item.get("minutes"), 1, 720, 30),
            "enabled": bool(item.get("enabled", False)),
        })
    return out

def load_settings(path=None) -> Settings:
    path = path or SETTINGS_PATH
    s = Settings()

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return s
    except (OSError, ValueError):
        return s

    s.start_with_windows = bool(data.get("start_with_windows", s.start_with_windows))
    s.reminders_enabled = bool(data.get("reminders_enabled", s.reminders_enabled))
    s.media_gestures = bool(data.get("media_gesture", s.media_gestures))
    s.check_updates = bool(data.get("check_updates", s.check_updates))
    s.idle_off_minutes = _clamp_int(
        data.get("idle_off_minutes"), *IDLE_RANGE, s.idle_off_minutes)
    s.max_session_minutes = _clamp_int(
        data.get("max_session_minutes"), * SESSION_RANGE, s.max_session_minutes)
    if "reminders" in data:
        s.reminders = _clean_reminders(data["reminders"]
    )
    return s
    
def save_settings(s: Settings, path=None) -> None:
    path = path or SETTINGS_PATH

    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(s.__dict__, f, indent=2)
        os.replace(tmp, path)
    except OSError as exc:
        print("Could not save settings:", exc)