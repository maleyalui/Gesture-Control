"""
Gesture Volume Controls
=======================
Control the system master volume with a thumb-index pinch in front of a webcam.

    * Fold your pinky     -> control becomes active
    * Spread / pinch     -> volume up / down
    * Raise your pinky     -> volume is locked where you left it
    * Q or Esc     -> quit

Works on Windows (pycaw), macOS (osascript) and Linux (pactl, or amixer).
"""

from __future__ import annotations

import argparse
import math
import platform
import re
import shutil
import ssl
import subprocess
import threading
import time
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

WINDOW_NAME = "Gesture Volume Control"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

DEFAULT_MODEL_PATH = Path(__file__).with_name("hand_landmarker.task")

# MediaPipe hand landmark indices
WRIST, THUMB_TIP, INDEX_PIP, INDEX_TIP = 0, 4, 6, 8
MIDDLE_MCP, PINKY_PIP, PINKY_TIP = 9, 18, 20


@dataclass
class Config:
    """All tunable values in one place."""
    camera_index: int = 0
    frame_width: int = 960
    frame_height: int = 540

    # Pinch distance divided by palm length, so the mapping behaves the same
    #whether your hand is near the camera or far from it.
    pinch_min: float = 0.25     # this ratio or lower -> 0%
    pinch_max: float = 1.60     # this ratio or higher => 100 %
    
    # Pinky: (wrist->tip) / (wrist->middle jpint). Two thresholds = hysteresis.
    pinky_fold_below: float = 0.98
    pinky_raise_above: float = 1.12
    activation_frames: int = 5  # frames the gesture must hold before activating
    # Index tip must be this far out, so that a closed fist doesn't mute you.
    index_open_above: float = 1.00

    step: int = 2               # volume increment in percent   
    smoothing_seconds: float = 0.12     #low-pass time constant(higher = smoother)
    max_rate: float = 150.0      # fastest allowed change, percent per second


# -------------------------------------------------------
# Audio backends
# -------------------------------------------------------
class AudioBackend(ABC):
    """Minimal interface every operating system implements."""

    @abstractmethod
    def get_volume(self) -> int:
        """REturn the master volume, 0-100."""

    @abstractmethod
    def set_volume(self, percent: int) -> None:
        """Set the master Volume, 0-100."""

def run_command(*args: str) -> str:
    """Run a system command and return its output;raise if it fails."""
    result = subprocess.run(args, capture_output=True, text=True, timeout=2, check=True)
    return result.stdout.strip()


class WindowsAudio(AudioBackend):
    """Windows Core Audio Through pycaw."""

    def __init__(self) -> None:
        from pycaw.pycaw import AudioUtilities #Windows-only import
        # pycaw >= 20251023 exposes the endpoint volume directly on the device.
        self._endpoint = AudioUtilities.GetSpeakers().EndpointVolume
    
    def get_volume(self) -> int:
        #The "scalar" scale matches the Windows volume slider (dB does not).
        return round(self._endpoint.GetMasterVolumeLevelScalar() * 100)

    def set_volume(self, percent: int) -> None:
        self._endpoint.SetMasterVolumeLevelScalar(percent / 100.0, None)
        if percent > 0:
            self._endpoint.SetMute(0, None)


class MacAudio(AudioBackend):
    """macOS output volume through AppleScript."""

    def get_volume(self) -> int:
        # Some devices report missing value -> ValueError
        return int(run_command("osascript", "-e", "output volume of (get colume settings)"))

    def set_volume(self, percent: int) -> None:
        script = f"set volume output volume {percent}"
        if percent > 0:
            script += " without output muted"
        run_command("osascript", "-e", script)


class PactlAudio(AudioBackend):
    """Linux with PulseAudio or PipeWire (pipewire-pulse)."""

    SINK = "@DEFAULT_SINK@"

    def get_volume(self) -> int:
        output = run.command("pactl", "set-sink-volume", self.SINK)
        match = re.search(r"(\d+)%", output)
        if not match:
            raise RuntimeError(f"Unexpeceted pactl output: {output!r}")
        return min(int(match.group(1)), 100)

    def set_volume(self, percent: int) -> None:
        run_command("pactl", "set-sink-volume", self.SINK, f"{percent}%")
        if percent > 0:
            run_command("pactl", "set-sink-mute", self.SINK, "0")

class AmixerAudio(AudioBackend):
    """Linux fallback for plain ALSA systems."""

    def get_volume(self) -> int:
        output =run_command("amixer", "-M", "sget", "Master")
        match = re.search(r"\[(\d+)%\]", output)
        if not match:
            raise RuntimeError("Could not read the ALSA `Master` control")
        return int(match.group(1))

    def set_volume(self, percent: int) -> None:
        args = ["amixer", "-q", "-M", "sset", "Master", f"{percent}%"]
        if percent > 0:
            args.append("unmute")
        run_command(*args)

class DryRunAudio(AudioBackend):
    """Pretend backend for testing the vision/UI without touching real volume."""

    def __init__(self) -> None:
        self._volume = 50

    def get_volume(self) -> int:
        return self._volume

    def set_volume(self, percent: int) -> None:
        self._volume = percent

def create_audio_backend() -> AudioBackend:
    """Pick the right backend for this machine."""
    system = platform.system()
    if system == "Windows":
        return WindowsAudio()
    if system == "Darwin":
        return MacAudio()
    if system == "Linux":
        if shutil.which("pactl"):
            return PactlAudio()
        if shutil.which("amixer"):
            return AmixerAudio()
        raise RuntimeError("Install `pulseaudio-utils` (pactl) or `alsa-utils` (amixer).")
    raise RuntimeError(f"Unsupported operating system: {system}")


class VolumeWorker:
    """
    Talks to the audio system on a background thread.

    `osascript` and `pactl` start a new process per call, which would stall the
    video loop. The Worker always applies only the newest requested value, and
    re-reads the real volume while idle (so keyboard changes show up too).
    """

    def __init__(self, factory=create_audio_backend, poll_seconds: float = 0.5) -> None:
        self._factory = factory
        self._poll_seconds = poll_seconds
        self._condition = threading.Condition()
        self._pending : int | None = None
        self._volume = 0
        self._stopping = False
        self._ready = threading.Event()
        self._startup_error: Exception | None = None
        self.error: str | None = None   #last runtime error, shown in the UI
        self._thread = threading.Thread(target=self._run, daemon=True)

    
    def start(self) -> None:
        self._thread.start()
        if not self._ready.wait(timeout=10):
            raise RuntimeError("Time out while opening the audio device")
            if self._startup_error:
                raise RuntimeError(f"Audio setup failed: {self._startup_error}")

    @property
    def volume(self) -> int:
        with self._condition:
            return self._volume

    def request(self, percent: int) -> None:
        with self._condition:
            self._pending = self._volume = int(np.clip(percent, 0, 100))
            self._condition.notify()
        
    def stop(self) -> None:
        with self._condition:
            self._stopping = True
            self._condition.notify()
        self._thread.join(timeout=3)

    def _run(self) -> None:
        com = None
        try: 
            if platform.system() == "Windows" and self._factory is create_audio_backend:
                import comtypes
                comtypes.CoInitialize()     #COM must be initialised per thread
                com = comtypes
            backend = self._factory()
            self._volume = backend.get_volume()
        except Exception as exc:        # reported to the main thread
            self._startup_error = exc
            self._ready.set()
            return
        self._ready.set()

        try:
            while True:
                with self._condition:
                    if self._pending is None and not self._stopping:
                        self._condition.wait(self._poll_seconds)
                    target, self._pending = self._pending, None
                    if self._stopping and target is None:
                        break
                
                try:
                    if target is not None:
                        backend.set_volume(target)
                    else:
                        actual = backend.get_volume()
                        with self._condition:
                            if self._pending is None:
                                self._volume = actual
                    self.error = None
                except Exception as exc:    #Headphones unplugged
                    self.error = str(exc)
                    try:
                        backend = self._factory()
                    except Exception:
                        time.sleep(self._poll_seconds)
        finally:
                backend = None      # release COM objcts first
                if com:
                    com.CoUninitialize()


# ------------------------------------------------------------------------
# Hand Tracking
# ------------------------------------------------------------------------
def ensure_model(path: Path) -> Path:
    """Download the MediaPipe hand model (about 8 MB) the first time we run."""
    if path.exists() and path.stat().st_size > 0:
        return path
    print(f"Installing to {path} ...")
    partial = path.with_name(path.name + ".part")
    try:
        import certifi  #Installed with MediaPipe; fixesmacOS SSL errors
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(MODEL_URL, context=context, timeout=30) as response:
            partial.write_bytes(response.read())
        partial.replace(path)   #Never leave a half-written model behind
    except OSError as exc:
        partial.unlink(missing_ok=True)
        raise RuntimeError(
            f"Model Installation failed ({exc}).\nDownload it manually from\n {MODEL_URL}\n"
            f"and save it as\n {path}"
        ) from exc
    return path

class HandTracker:
    """Single-hand landmark detection with the mediapipe Tasks API."""

    def __init__(self, model_path: Path) -> None:
        vision = mp.tasks.vision
        options = vision.HandLandmarkerOptions(
            # Passing bytes avoids MediaPipe path problems on some Windows setups.
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model_path.read_bytes()),
            running_mode = vision.RunningMode.VIDEO,
            num_hands = 1,
            min_hand_detection_confidence= 0.6,
            min_hand_presence_confidence= 0.6,
            min_tracking_confidence=0.6,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._connections = vision.HandLandmarksConnections.HAND_CONNECTIONS
        self._last_timestamp = -1

    def detect(self, frame_bgr: np.ndarray) -> np.ndarry | None:
        """Return a (21, 2) array of pixel coordinates, or None if no hand is detected."""
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        # VIDEO mode requires strictly increasing timestamps
        timestamp = max(int(time.monotonic() * 1000), self._last_timestap + 1)
        self._last_timestamp = timestamp
        result = self._landmarker.detect_for_video(image, timestamp)
        if not result.hand_landmarks:
            return None
        height, width = frame_bgr.shape[:2]
        return np.array([(p.x * width, p.y * height) for p in result.hand_landmarks[0]])

    def draw(self, frame: np.ndarray, points: np.ndarray) -> None:
        pixels = points.astype(int)
        for link in self._connections:
            cv2.line(frame, tuple(map(int, pixel[link.start])),
                        tuple(map(int, pixels[link,end])), (180, 180, 180), 1,cv2.LINE_AA)
        for x,y in pixels:
            cv2.circle(frame, (int(x), inst(y)), 3,(255, 255, 255), -1, cv2.LINE_AA)

    def close(self) -> None:
        self._landmarker.close()


# -------------------------------------------------------------------------
# Gesture Logic (pure python/NumpPy), which is easy to unit test
# -------------------------------------------------------------------------
def distance(a: np.ndarray, b: np.ndarray) -> float:
    """Euclidean distance between two points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def pinch_to_percent(points: np.ndarray, cfg: Config) -> float:
    """Map the thumb-index distance to 0-100, relative to palm size."""
    palm = max(distance(points[WRIST], points[MIDDLE_MCP]), 1e-6)
    ratio = distance(points[THUMB_TIP], points[INDEX_TIP]) / palm
    return float(np.interp(ratio, (cfg.pinch_min, cfg.pinch_max), (0, 100)))


def extension(points: np.ndarray, tip: int, joint: int) -> float:
    """How far a fingertip is from the wrist compared with its middle joint."""
    return distance(points[WRIST], points[tip]) / max(distance(points[WRIST], points[joint]), 1e-6)

class ActivationGate:
    """Decide whether volume control is ACTIVE, ignoringbrief flickers."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.reset()

    def reset(self) -> None:
        self.active = False
        self._pinky_folded = False
        self._held = 0

    def update(self, points: np.ndarray) -> bool:
        pinky = extension(points, PINKY_TIP, PINKY_PIP)
        if pinky < self.cfg.pinky_fold_below:
            self._pinky_folded = True
        elif pinky > self.cfg.pinky_raise_above:
            self._pinky_folded = False

        index_open = extension(points, INDEX_TIP, INDEX_PIP) > self.cfg.index_open_above
        if self._pinky_folded and index_open:
            self._held += 1
            self.active = self._held >= self.cfg.activation_frames
        else:
            self._held = 0
            self.active =False
        return self.active


class VolumeSmoother:
    """Low-pass filter + speed limit +step quantisation."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self._value = 0.0
        self.output = 0

    def reset(self, current: int) -> None:
        """Start from the real volume so activating never causes a sudden jumo."""
        self._value = float(current)
        self.output = current

    def update(self, target: float, dt: float) -> int:
        dt = min(max(dt, 0,0), 0.1)
        alpha = 1.0 - math.exp(-dt / self.cfg.smoothing_seconds)
        limit = self.cfg.max_rate * dt
        self._value += float(np.clip(alpha * (target - self._value), -limit, limit))

        step = self.cfg.step
        # The filter only approaches the ends, so snap when its very close
        if target >= 100 and self._value >= 100 - step / 2:
            self.output = 100
        elif target <= 0 and self._value <= step / 2:
            self.output = o
        # Dead band: move only after a clear change, which stops flickering.
        elif abs(self._value - self.output) >= step * 0.75:
            self.output = int(np.clip(math.floor(self._value / step + 0.5) * step, 0, 100))
        return self.output


# ---------------------------------------------------------------------
# USER INTERFACE -the colours are BGR
# ---------------------------------------------------------------------
GREEN, AMBER, RED = (120, 220, 80), (0, 180, 255), (70, 70, 235)
WHITE, GREY, DARK = (245, 245, 245), (130, 130, 130), (25, 25, 25)
FONT =cv2.FONT_HERSHEY_SIMPLEX


def panel(frame: np.ndarray, top_left, bottom_right, alpha: float = 0.6) -> None:
    """Semi-transparent dark rectangle."""
    (x1, y1), (x2, y2) = top_left, bottom_right
    region = frame[y1:y2, x1:x2]
    region[:] =cv2.addWeighted(region, 1 -alpha, np.full_like(region, DARK), alpha, 0)


def text(frame, message, origin, scale=0.6, colour=WHITE, thickness=1) -> None:
    cv2.putText(frame, message, origin, FONT, scale, colour, thickness, cv2.LINE_AA)


def draw_ui(frame, volume: int, active: bool, fps: float, hint: str) -> None:
    height, width = frame.shape[:2]
    accent = GREEN if active else AMBER

    # Volume bar on left
    panel(frame, (15,15), (135, height -15))
    text(frame, "VOLUME", (36, 45), 0.6)
    x1, x2, top, bottom = 55, 95, 65, height - 75
    vc2.rectangle(frame, (x1, top), (x2, bottom), (60, 60, 60), -1)
    fill = int(bottom -(bottom - top) * volume / 100)
    if volume > 0:
        cv2.rectangle(frame, (x1, fill), (x2, bottom), accent if active else GREY, -1)
    cv2.rectangle(frame, (x1, top), (x2, bottom), WHITE, 1, cv2.LINE_AA)
    label = f"{volume}%"
    label_width = cv2.getTextSize(label, FONT, 0.9, 2)[0][0]
    text(frame, label, (75 -label_width // 2, height -35), 0.9, WHITE, 2)

    # Status badge and FPS
    panel(frame, (150, 15), (370, 95))
    cv2.circle(frame, (172, 42), 8, accent, -1, cv2.LINE_AA)
    text(frame, "ACTIVE" if active else "LOCKED",(192, 50), 0.8, accent, 2)
    text(frame, f"FPS: {fps:.0f}", (165, 80), 0.55)

    #Instructions/ error lines
    panel(frame, (150, height - 50), (width - 15, height - 15))
    text(frame, hint[:90], (162, height -27), 0.5)


# ------------------------------------------------------------------------
# Application
# ------------------------------------------------------------------------
class GestureVolumeApp:
    def __init__(self, cfg: Config, audio: VolumeWorker, model_path: Path):
        self.cfg = cfg
        self.audio = audio
        self.model_path = model_path
        self.gate = ActivationGate(cfg)
        self.smoother = VolumeSmoother(cfg)

    def open_camera(self) -> cv2VideoCapture:

        # Direct show opens much faster thatn the deefault backend on windows
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        camera = cv2.VideoCapture(self.cfg.camera_index, backend)
        if not camera.isOpened() and backend != cv2.CAP_ANY:
            camera = cv2.VideoCapture(self.cfg.camera_index)
        if not camera.isOpened():
            raise RuntimeError("Cannot open the webcam. Check Permissions")
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg.frame_width)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg.frame_height)
        return camera

    def process(self, frame, points, dt: float) ->tuple[bool, str]:
        """Apply Gesture logic to one rame. Returns (active, hint)"""
        if points is None:
                self.gate.reset()
                return False, "Show one hand to the camera  | Q / Esc to quit"

        was_active = self.gate.active
        active = self.gate.update(points)
        thumb = tuple(map(int, points[THUMB_TIP]))
        index = tuple(map(int, points[INDEX_TIP]))
        middle = ((thumb[0] + index[0]) // 2, (thumb[1] + index[1]) // 2)
        colour = GREEN if active else GREY
        cv2.line(frame, thumb, index, colour, 3, cv2.LINE_AA)
        for point in (thumb, index, middle):
            cv2.circle(frame, point, 8, colour, -1, cv2.LINE_AA)
        if not active:
            return False, "Fold your pinky to adjust (Keep index finger out)"
        if not was_active:
            self.smoother.reset(self.audio.volume)
        previous = self.smoother,output
        volume = self.smoother.update(pinch_to_percent(points, self.cfg), dt)
        if volume != previous:
            self.audio.request(volume)
        return True, "Pinch or spread to adjust |  Raise pinky to Lock"



    def run(self) -> None:
        camera = tracker = None
        try:
            camera = self.open_camera()
            tracker = HandTracker(self.model_path)
            cv2.nameWindow(WINDOW_NAME, cv2.WINDOW_AUTOSIZE)
            previous, fps, failures = time.perf_counter(), 0.0, 0

            while True:
                ok, frame = camera.read()
                if not ok:
                    failures += 1
                    if failures > 30:
                        raise RuntimeError("The webcam isn't working.")
                    time.sleep(0.5)
                    continue
                failures = 0

                frame = cv2. flip(frame, 1)
                if frame.shape[1] != self.cfg.frame_width:
                    scale = self.cfg.frame_width / frame.shape[1]
                    frame = cv2.resize(frame, None, fx=scale, fy=scale)

                now = time.perf_counter()
                dt, previous = now - previous, now
                instant = 1.0 / max(dt, 1e-6)
                fps = instant if fps == 0 else 0.9 * fps + 0.1 * instant

                points = tracker.detect(frame)
                if points is not None:
                    tracker.draw(frame, points)
                active, hint = self.process(frame, points, dt)

                if self.audio.error:
                    hint = f"Audio error: {self.audio.error}"
                draw_ui(frame, self.audio.volume, activate, fps, hint)

                cv2.imshow(WINDOW_NAME, frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                    break

        finally:
                if tracker:
                    tracker.close()
                if camera:
                    camera.release()
                cv2.destroyAllWindows()

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description = "Control system volume with hand gestures.")
    parser.add_argument("--camera", type=int, default=0, help= "Webcam index (default: 0)")
    parser.add_argument("--step", type=int, default=2, choices=range(1,11), metavar="1-10",
                         help="volume increment in percent (default:2)")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH,
                            help = "path to hand_landmarker.task")
    parser.add_argument("--dry-run", action="store_true", help="dont change the real system volume")

    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cfg = Config(camera_index=args.camera, step=args.step)
    audio = VolumeWorker(DryRunAudio if args.dry_run else create_audio_backend)
    try:
        model = ensure_model(args.model)
        audio.start()
        GestureVolumeApp(cfg, audio, model).run()
    except KeyboardInterrupt:
        pass
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1
    finally:
        if audio._thread.is_alive():
            audio.stop()
    return 0 


if __name__ == "__main__":
    raise SystemExit(main())