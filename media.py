"""Music gestures

    fist held ~0.8s .... play/pause
    two-finger up + swipe ... next track swipe right / previous track -swipe left"""

import ctypes
import math
import os

from config import Config

VK_NEXT, VK_PREV, VK_PLAYPAUSE = 0xB0, 0xB1, 0xB3


#Sending media keys
class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                ("dwExtraInfo", ctypes.c_size_t)]

class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_uint16), ("dy", ctypes.c_int32),
                ("mouseData", ctypes.c_uint32), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]

class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]

class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUTUNION)]

def send_media_key(vk) -> bool:
    if os.name != "nt":
        return False

    try:
        user32 = ctypes.windll.user32
        scan = user32.MapVirtualKeyW(vk, 0)
        arr = (_INPUT * 2)()
        for i, flags in enumerate((0x0001, 0x0001 | 0x0002)):
            arr[i].type = 1
            arr[i].u.ki = _KEYBDINPUT(vk, scan, flags, 0, 0)
        if user32.SendInput(2, ctypes.byref(arr), ctypes.sizeof(_INPUT)) == 2:
            return True
        user32.keybd_event(vk, scan, 1, 0)
        user32.keybd_event(vk, scan, 3, 0)
        return True
    except Exception:
        return False

# Hand shapes
    
def _d(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)

def finger_ratios(lm):
    """tip-to-wrist / knuckle-to-wrist for index"""
    w = lm[0]
    return [_d(lm[t], w) / max(_d(lm[m], w), 1e-6)
            for t, m in ((8, 5), (12, 9), (16, 13), (20, 17))]

def classify(lm, cfg: Config):
    """'fist', 'two' (index+middle up, ring+pinky down) or None."""
    ext, fold = cfg.finger_extended_above, cfg.finger_folded_below
    i, m, r, p = finger_ratios(lm)
    if max(i, m, r, p) < fold:
        return "fist"
    if i > ext and m > ext and r < fold and p < fold:
        return "two"
    return None

class MusicMode:
    def __init__(self, cfg: Config = None, send=send_media_key):
        self.cfg = cfg or Config()
        self.send = send
        self.active = False
        self.holding = False
        self.reset()

    def reset(self):
        self.active = False
        self.holding = False
        self._pose = None
        self._pose_since = 0.0
        self._fired = False
        self._xs = []
        self._cool_until = 0.0
        self._toggle_until = 0.0
        self._lock = (None, 0.0)
        self._last_activity = 0.0
        self._last_seen = 0.0

    def _leave(self, now, text):
        self.active = False
        self._xs.clear()
        self._toggle_until = now + 1.0
        return ("exit", text)

    def update(self, lm, now, allowed= True):
        """Call once per frame. REturns None or (action, status text)."""
        cfg = self.cfg
        if not allowed:
            if self.active or self.holding:
                self.reset()
            return None

        if lm is None:
            self._pose = None
            self.holding = False
            self._xs.clear()
            if self.active and now - self._last_seen > cfg.music_lost_seconds:
                return self._leave(now, "Music mode off")
            return None
        self._last_seen = now

        pose = classify(lm, cfg)
        if pose != self._pose:
            self._pose, self._pose_since, self._fired = pose, now, False
        held = now - self._pose_since
        self.holding =(pose == "two" and not self._fired
                       and now >= self._toggle_until)

        # two fingers held: switch music mode on off
        if pose == "two" and not self._fired and now >= self._toggle_until \
                and held >= cfg.music_toggle_hold:
            self._fired = True
            self.holding = False
            self._xs.clear()
            self._toggle_until = now + 1.0
            self._cool_until = now + 0.4
            self._last_activity = now
            self.active = not self.active
            if self.active:
                return("enter", "Music mode · swipre or fist")
            return("exit", "Music mode off")

        if not self.active:
            return None
        if now - self._last_activity > cfg.music_idle_seconds:
            return self._leave(now, "Music mode off")

        # first held: play/ pause
        if pose == "fist":
            self._xs.clear()
            if (not self._fired and now >= self._cool_until
                and held >= cfg.media_hold_seconds):
                self._fired = True
                self._cool_until = now + cfg.media_cooldown
                self._last_activity = now
                if self.send(VK_PLAYPAUSE):
                    return("playpause", "Play / Pause")
            return None

        # sideways swipe of the palm ( any shape except a fist)
        x = lm[9].x
        self._xs.append((now, x))
        while self._xs and now - self._xs[0][0] > cfg.media_swipe_window:
            self._xs.pop(0)
        if now < self._cool_until:
            return None
        xs = [v for _, v in self._xs]
        right, left = x - min(xs), max(xs) - x
        direction = None
        if right >= cfg.media_swipe_distance and right >= left:
            direction = "right"
        elif left >= cfg.media_swipe_distance:
            direction = "left"
        if direction is None:
            return None
        lock_dir, lock_until = self._lock
        if lock_dir and direction != lock_dir and now < lock_until:
            return None
        self._xs.clear()
        self._lock = (direction, now + cfg.media_swipe_lockout)
        self._cool_until = now + cfg.media_cooldown
        self._last_activity = now
        if direction == "right":
            return ("next", "Next track") if self.send(VK_NEXT) else None
        return ("prev", "Previous track") if self.send(VK_PREV) else None