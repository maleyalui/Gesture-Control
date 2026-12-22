"""Camera safety rules.
The camera is only ever opened by an explicit user action.
CameraGuard decides when it must be closed again:

        idle        no gesture control for `idle_s` seconds
        max session camera on for `max_s` seconds in a row
        locked      the Windows session is locked / on the secure desktop
        asleep      the computer slpet
        
"""

import ctypes
import os

WARN_SECONDS = 15
SESSION_WARN_SECONDS = 60
SLEEP_GAP_SECONDS = 20


class CameraGuard:
    def __init__(self, idle_s: float, max_s: float):
        self.idle_s = idle_s
        self.max_s = max_s
        self.running = False
        self.started = 0.0
        self.last_activity = 0.0
        self._idle_warned = False
        self._session_warned = False
    
    def configure(self, idle_s: float, max_s:float):
        self.idle_s, self.max_s = idle_s, max_s

    def start(self, now: float):
        self.running = True
        self.started = now
        self.last_activity = now
        self._idle_warned = False
        self._session_warned = False

    def stop(self):
        self.running = False

    def activity(self, now: float):
        self.last_activity = now
        self._idle_warned = False

    def idle_remaining(self, now: float) -> float:
        return self.idle_s - (now - self.last_activity)
    
    def check(self, now:float, locked: bool = False, gap: float = 0.0):
        """Returns None, ("warn", text) or ("Stop", reason)."""
        if not self.running:
            return None
        if gap > SLEEP_GAP_SECONDS:
            return ("stop", "Camera turned off: computer was asleep")

        if locked:
            return ("stop", "Camera turned off: screen locked")

        if now - self.started >= self.max_s:
            return("stop", "Camera turns off in 1 minute")

        remaining = self.idle_remaining(now)
        if remaining <= 0:
            return ("stop", "Camera turned off: not in use")
        if remaining <= WARN_SECONDS and not self._idle_warned:
            self._idle_warned = True
            return ("warn", f"Camera turns off in {int(remaining) + 1}s, raise your pinky to keep it on")
        return None

def session_locked() -> bool:
    if os.name != "nt":
        return False

    try:
        user32 = ctypes.windll.user32
        user32.OpenInputDesktop.restype = ctypes .c_void_p
        h = user32.OpenInputDesktop(0, False, 0x0100)
        if not h:
            return True
        user32.CloseDesktop(ctypes.c_void_p(h))
        return False
    except Exception:
        return False