"""Standalone Windows entry point for PDF Toolkit."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox

BASE = Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
from apps.pdf_toolkit.app import APP
from hos.shell import Context, configure
from hos.theme import BG


def create_window(root, data_folder=None):
    """Mount PDF Toolkit directly, retaining the app's normal close guards."""
    root.title(APP.title)
    root.configure(bg=BG)
    root.geometry('1150x760')
    root.minsize(780, 540)
    configure(root)

    def set_status(text, error=False):
        # The Toolkit displays its own accessible, wrapping feedback line.
        root.pdf_status = (text, error)

    def close():
        if view.can_close():
            view.on_close()
            root.destroy()

    data = Path(data_folder) if data_folder is not None else BASE / 'storage' / APP.id
    view = APP.factory(root, Context(data, set_status, close))
    view.pack(fill='both', expand=True)
    root.protocol('WM_DELETE_WINDOW', close)
    view.show_status()
    return view, close


def main():
    root = tk.Tk()
    try:
        create_window(root)
    except Exception as exc:
        root.withdraw()
        messagebox.showerror('PDF Toolkit startup', str(exc), parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == '__main__':
    main()
