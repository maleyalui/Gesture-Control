import tkinter as tk
import ctypes
from gui import GestureVolumeGUI

def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SEtProcessDPIAware()
        except Exception:
            pass
        
    root = tk.Tk()

    app = GestureVolumeGUI(root)

    root.mainloop()

if __name__ == "__main__":
    main()