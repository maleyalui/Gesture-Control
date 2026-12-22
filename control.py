"""
Volume limiter
Calibrator
SoundFX
"""
import atexit
import json
import math
import os
import shutil
import statistics
import struct
import tempfile
import time
import wave

from config import CALIBRATION_PATH

try:
    import winsound
except ImportError: # Error for Mac(non windows)
    winsound = None

# Calibration storage

def load_calibration():
    
    """Returns (low, high) or none."""
    
    try:
        data = json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
        return float(data["lo"]), float(data["hi"])
    except Exception:
        return None

def save_calibration(low, high):
    try:
        CALIBRATION_PATH.parent.mkdir(parents=True, exist_ok=True)
        CALIBRATION_PATH.write_text(
            json.dumps({"version": 2, "lo": low, "hi": high}),
            encoding="utf-8",
        )

    except Exception as exc:
        print("Could not save calibration:", exc)

def reset_calibration():
    try:
        CALIBRATION_PATH.unlink(missing_ok=True)
    except Exception as exc:
        print("Could not reset calibration:", exc)


# Calibration flow

class PinchCalibrator:
    """STEP 1: pinch thumb and index together (0%).
    Step 2: spread them as wide as is comfortable (100%).

    it samples  live pinch value, so th epinky gesture is not needed.
    """

    READY = 2.5
    SAMPLE = 2.0
    MIN_SAMPLES = 8

    def __init__(self, config):
        self.config = config
        self.stage = None
        self.t0 = None
        self.samples = []
        self._closed = None

    @property
    def running(self):
        return self.stage is not None

    def start(self):
        self.stage = "closed"
        self.t0 = None
        self.samples = []
        self._closed = None
    
    def cancel(self):
        self.stage = None
        self.t0 = None

    def _ready_msg(self, remaining):
        if self.stage == "closed":
            return f"1/2: Pinch thumb and index together {max(1, math.ceil(remaining))}"
        return f"2/2: Spread thumb and index apart {max(1, math.ceil(remaining))}"

    def feed(self, pinch, now):
        """Returns (message, done)"""
        if self.stage is None:
            return None, None, None

        if self.t0 is None:
            self.t0 = now
            self.samples = []
            return self._ready_msg(self.READY), "step", None

        elapsed = now - self.t0
        n = "1/2" if self.stage == "closed" else "2/2"

        if elapsed < self.READY:
            return self._ready_msg(self.READY - elapsed), None, None
        
        if elapsed < self.READY + self.SAMPLE:
            if pinch is not None:
                self.samples.append(float(pinch))
            return f"{n} · Hold still…", None, None

        if len(self.samples) < self.MIN_SAMPLES:
            self.cancel()
            return "Couldn't see your hand", "fail", None

        value = statistics.median(self.samples)

        if self.stage == "closed":
            self._closed = value
            self.stage = "open"
            self.t0 = None
            return "1/2 done", None, None

        low, high = self._closed, value

        if high - low < self.config.pinch_min_span:
            self.cancel()
            return "Range too small, try again", "fail", None

        self.cancel()
        save_calibration(low, high)
        return "Calibrated", "success", (low, high)


    # Sound feedback

class SoundFX:
    "Soft, deep, bassy notification."

    RATE = 22050
    NOTES = {
        "activate": [(130.81, 0.12), (164.81, 0.16)],
        "deactivate": [(164.81, 0.12), (110.00, 0.18)],

        "limit": [(220, 0.10)],
        "lost": [(110, 0.12), (82.41, 0.16)],
        "restored": [(130.81, 0.12), (174.61, 0.16)],
        "step": [(165, 0.10)],
        "success": [(130.81, 0.10), (164.81, 0.10), (196, 0.16)],
        "fail": [(110, 0.12), (82.41, 0.16)],
    }

    def __init__(self, enabled=True, volume=0.16):
        self.enabled = enabled
        self._last = {}
        self._files = {}
        
        if winsound is None:
            return

        try:
            self._dir = tempfile.mkdtemp(prefix="gv_sfx")
            atexit.register(shutil.rmtree, self._dir, True)

            for name, notes in self.NOTES.items():
                path = os.path.join(self._dir, f"{name}.wav")
                self._write(path, notes, volume)
                self._files[name] = path

        except Exception as exc:
            print("Sound setup failed:", exc)
            self._files = {}

    def _write(self, path, notes, vol):
        rate = self.RATE
        frames = bytearray()

        for freq, dur in notes:
            n = int(rate * dur)

            for i in range(n):
                t = i / rate

                attack = min(1.0, t / 0.025)
                release = max(0.0, 1.0 - t /dur) ** 2

                envelope = attack * release

                fundamental = math.sin(2 * math.pi * freq * t)
                harmonic = math.sin(2 * math.pi * freq * 2 * t)

                sample = (
                    fundamental * 0.85 +
                    harmonic * 0.15
                ) * envelope * vol

                sample = max(-1.0, min(1.0, sample))

                frames += struct.pack("<h", int(sample * 32767))

            frames += b"\x00\x00" * int(rate * 0.008)
                     
        with wave.open(path, "wb") as  w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(bytes(frames))

    def play(self, name, cooldown=0.5):
        if not self.enabled or winsound is None or name not in self._files:
            return

        now = time.perf_counter()
        if now - self._last.get(name, -99) < cooldown:
            return
        self._last[name] = now

        try:
            winsound.PlaySound(
                self._files[name],
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        except Exception:
            pass