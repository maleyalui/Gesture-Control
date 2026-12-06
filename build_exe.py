import platform
import subprocess
import sys

from pathlib import Path

from hand_tracker import ensure_model

HERE = Path(__file__).resolve().parent

model = HERE / "assets" / "hand_landmarker.task"

# Download model before building it
ensure_model(model)

separator = ";" if platform.system() == "Windows" else ":"

cmd = [
    sys.executable,
    "-m",
    "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--name",
    "GestureVolume",
    "--add-data",
    f"{model}{separator}assets",
    "--collect-all",
    "mediapipe",
    "--hidden-import",
    "pycaw.pycaw",
    "--hidden-import",
    "comtypes.streams",
    "--hidden-import",
    "comtypes",
    str(HERE / "main.py")
]

sys.exit(
    subprocess.call(
        cmd,
        cwd=HERE
    )
)