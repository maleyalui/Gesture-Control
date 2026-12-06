import threading
import time

import comtypes
import numpy as np
from pycaw.pycaw import AudioUtilities

class WindowsAudio:
    """Windows master volume controller."""


    def __init__(self):
        self.device = AudioUtilities.GetSpeakers()
        self.endpoint = self.device.EndpointVolume

    def get_volume(self) -> int:
        volume = self.endpoint.GetMasterVolumeLevelScalar()
        return round(volume * 100)

    def set_volume(self, percent: int) -> None:
        percent = int(np.clip(percent, 0, 100))

        self.endpoint.SetMasterVolumeLevelScalar(
            percent / 100.0, None
        )

        if percent > 0:
            self.endpoint.SetMute(0, None)


class VolumeWorker:
    """
    Runs Windows audio operations on a dedicated background thread.

    This prevents audio calls from blocking the GUI.

    """             
    def __init__(self, poll_seconds: float = 0.5):

        self.poll_seconds = poll_seconds

        self._condition = threading.Condition()
        self._pending = None
        self._volume = 0
        self._stopping = False

        self._ready = threading.Event()
        self._startup_error = None

        self.error = None

        self._thread = threading.Thread(
            target=self._run,
            daemon=True
        )


    def start(self):
        self._thread.start()

        if not self._ready.wait(timeout=10):
            raise RuntimeError("Windows audio initialization timed out.")

        if self._startup_error:
            raise RuntimeError(
                f"Audio initialization failed: {self._startup_error}"

        ) from self._startup_error

    
    @property
    def volume(self):
        with self._condition:
            return self._volume

    def request(self, percent: int):
        percent = int(np.clip(percent, 0, 100))

        with self._condition:
             self._pending = percent
             self._volume = percent
             self._condition.notify()

    def stop(self):
        with self._condition:
             self._stopping = True
             self._condition.notify()

        if self._thread.is_alive():
            self._thread.join(timeout=3)

    def _run(self):
        com_initialized = False
        backend = None    

        try:
            comtypes.CoInitialize()
            com_initialized = True

            backend = WindowsAudio()

            with self._condition:
                self._volume = backend.get_volume()

            self._ready.set()

            while True:
                with self._condition:
                    if self._pending is None and not self._stopping:
                        self._condition.wait(self.poll_seconds)
                    
                    if self._stopping:
                        break

                    target = self._pending 
                    self._pending = None

                try:
                    if target is not None:
                        backend.set_volume(target)
                    else:
                        actual = backend.get_volume()

                        with self._condition:
                            if self._pending is None:
                                self._volume = actual

                    self.error = None

                except Exception as exc:
                    self.error = str(exc)

                    # try reconnecting to the audio endpoint.
                    try:
                        backend = WindowsAudio()
                    except Exception:
                        time.sleep(self.poll_seconds)
               
        except Exception as exc:
                self._startup_error = exc
                self._ready.set()

        finally:
                backend = None 
                if com_initialized:
                    comtypes.CoUninitialize()
