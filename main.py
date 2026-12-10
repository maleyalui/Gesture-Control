import tkinter as tk
import ctypes
from gui import GestureVolumeGUI

def main():
        
    root = tk.Tk()

    app = GestureVolumeGUI(root)

    root.mainloop()

if __name__ == "__main__":
    main()