import sys
import tkinter as tk

import winsys
from gui import GestureVolumeGUI
from shell import Shell

def main():
    if not winsys.acquire_single_instance():
        winsys.tell_already_running()
        return
    root = tk.Tk()
    gui = GestureVolumeGUI(root)
    Shell(gui, start_hidden="--tray" in sys.argv)
    root.mainloop()

if __name__ == "__main__":
    main()