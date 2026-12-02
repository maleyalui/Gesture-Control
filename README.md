# Gesture Volume Control

## Setups
Use fresh python in a new enviroment.

    python -m venv .venv
    # Windows: .venv\Scripts\activate
    # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    python gesture_volume.py --dry-run # safe-test: real volume untouched
    python gesture_volume.py

The first run downloads `hand+landmarker.task` next to the script(internet needed once).
Linux also needs `pact1` (`sudo apt install pulseaudio-utils`) or `amixer`(`alsa-utils`).

## Controls
| Gesture / key | Result |
|---|---|
| Fold pinky, index finger out | ACTIVE after 5 frames |
| Pinch / spread thumb and index | Volume down / up |
| Raise pinky, or remove hand | LOCKED |
| Q, Esc or close window | Quit |

Options: `---step 5`, `---camera 1`, `--dry-run`, `--model PATH`.
A closed fist is ignored on purpose so it cannot mute you.

## Tuning (`Config` in the script)
- Can't reach 0% or 100%: raise `pinch-min` or lower `pinch_max`.
- Pinky not detected: raise: `pinky_fold_below` slightly(keep it under `pinky_raise_above`).
- Jittery: raise `smoothing_seconds`. Sluggish: lower it.

## Troubleshooting
| Problem | Fix |
|---|---|
| Camera won't open (Windows) | Settings > Privacy & security > Camera: allow desktop apps. |
| Camera won't open (MacOS) | System Settings > Privacy & Security > Camera: enable Terminal or your IDE, then restart it. |
| Camera won't open (Linux) | `ls /dev/video*`;`sudo usermod -aG video $USER`, then log out and in. |
| Black screen / camera busy | Close zoom, Teams or browser tabs using the camera; try `--camera 1`. |
| `module `mediapipe` has no attribute `solutions`` | Old tutorial code. This script uses the newer Tasks API. |
| `No matching distribution found for mediapipe` |
Unsupported Python version or 32-bit Python. Use 64-bit 3.12. |
| `cv2.imshow` "not implemented | A headless OpenCV is installed. Uninstall every `opencv-*` package, then reinstall the requirements.  |
| `libGL.so.1` missing (linux) | `sudo apt install libgl1 libglib2.0-0` |
| Model download fails | Download from the URL printed in the error and save it beside the script. |
macOS volume error | HDMI and some external audio devices have no software volume. Switch output device. |
| Windows `EndpointVolume` error | `pip install pycaw==20251023` (older versions use a different API). |
| Low FPS | Improve lighting, or lower `frame_width` / `frame_height`. |