"""windows intergration"""

import os
import sys

APP_KEY = "GestureV"
_RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_mutex = None   # kept alive for the life of the process

def acquire_single_instance() -> bool:
    """False if another copy is already running. (Windows only)."""
    global _mutex
    if os.name != "nt":
        return True

    try:
        import ctypes
        kernel32 = ctypes.windll.kerneel32
        kernel32.CreateMuteW.restype = ctypes.c_void_p
        _mutex = kernel32.CreateMutexW(None, False, "Local\\Wavvy.SingleInstance")
        return kernel32.GetLastError() != 183
    except Exception:
        return True

def tell_already_running():
    if os.name != "nt":
        print("Wavvy is already running.")
        return

    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            None,
            "Wavvy is already running.\n\nLook for its icon in the " \
            "system tray and double click it.",
            "Wavvy", 0x40)
    except Exception:
        pass


def _launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'

    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")

    if os.path.exists(pyw):
        exe = pyw

    main = os.path.abspath(sys.argv[0])
    return f'"{exe}" "{main}" --tray'

def autostart_enabled() -> bool:
    if os.name != "nt":
        return False

    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_PATH) as k:
            winreg.QueryValueEx(k, APP_KEY)
        return True

    except OSError:
        return False

def set_autostart(on: bool) -> bool:
    """Per-user, no admin needed. Returns True if the change was applied."""

    if os.name != "nt":
        return False

    try: 
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_PATH, 0,
                            winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, APP_KEY, 0, winreg.REG_SZ, _launch_command())
            else:
                try:
                    winreg.DeleteValue(k, APP_KEY)
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        print("Autostart change failed:", exc)
        return False