"""Music reactive orb; reads how LOUD the sound leaving the speakers is
and turns it into
    
    music 0..1 smooth "something is playing" level
    pulse 0..1 short bump on each beat"""

import math
import os
import threading
import time

SILENCE = 0.003

class BeatDetector:
    """no audio. feed(peak, now)-> (music, pulse)."""

    def __init__(self):
        self.last = None
        self.ref = 0.05
        self.avg = 0.0
        self.pulse = 0.0
        self.music = 0.0
        self.loud_since = None
        self.last_beat = -9.0

    def feed(self, peak, now):
        dt = 0.033 if self.last is None else min(max(now - self.last, 0.001), 0.2)
        self.last = now
        peak = max(0.0, min(1.0, float(peak)))

        self.ref = max(peak, self.ref * math.exp(-dt / 6.0), 0.02)
        norm = min(1.0, peak/ self.ref) if peak > SILENCE else 0.0
        self.avg += (norm - self.avg) * (1 - math.exp(-dt / 0.6))

        self.pulse *= math.exp(-dt / 0.16)
        if (norm > 0.25 and norm > self.avg * 1.3 + 0.05
                and now - self.last_beat > 0.2):
            self.last_beat = now
            self.pulse = max(self.pulse, min(1.0, (norm - self.avg) * 2.5 + 0.35))

        if peak > SILENCE:
            if self.loud_since is None:
                self.loud_since = now
        else:
            self.loud_since = None
        playing = self.loud_since is not None and now - self.loud_since > 0.4

        target = (0.4 + 0.6 * self.avg) if playing else 0.0
        self.music += (target - self.music) * (1 - math.exp(-dt / 0.5))
        return self.music, self.pulse

def _windows_peak_source():
    """Returns a function giving the current output peak (0..1) or None."""
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
    dev = AudioUtilities.GetSpeakers()
    raw = getattr(dev, "_dev", dev)
    iface = raw.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
    meter = cast(iface, POINTER(IAudioMeterInformation))
    return meter.GetPeakValue

class BeatMeter(threading.Thread):
    """Polls the loudness ~30x a second and call on_update(music, pulse)."""
    def __init__(self, on_update, peak_source=None, interval= 1/ 30):
        super().__init__(daemon=True)
        self.on_update = on_update
        self._source = peak_source
        self.interval = interval
        self.detector = BeatDetector()
        self.paused = False
        self._halt = threading.Event()

    def stop(self):
        self._halt.set()

    def run(self):
        com = None
        if self._source is None:
            if os.name != "nt":
                return
            try:
                import comtypes
                comtypes.CoInitialize()
                com = comtypes
            except Exception:
                return
        get_peak, acquired = self._source, time.monotonic()
        backoff = 1.0
        try:
            while not self._halt.wait(self.interval):
                if self.paused:
                    continue
                now = time.monotonic()
                try:
                    if get_peak is None or (self._source is None and now - acquired > 15):
                        #(re)connect; also follows a changed default speaker
                        get_peak, acquired = _windows_peak_source(), now
                    peak = get_peak()
                    backoff = 1.0
                except Exception:
                    get_peak = None
                    self.on_update(0.0, 0.0)
                    if self._halt.wait(backoff):
                        break
                    backoff = min(backoff * 2, 10.0)
                    continue
                self.on_update(*self.detector.feed(peak, now))
        finally:
            if com is not None:
                try:
                    com.CoInitialize()
                except Exception:
                    pass