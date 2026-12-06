import tkinter as tk

from gui import GestureVolumeGUI

def main():

    root = tk.Tk()

    app = GestureVolumeGUI(root)

    root.mainloop()

if __name__ == "__main__":
    main()