"""
Writer: LifeLink Team

Application entry point.
"""

import tkinter as tk

from .ui.app import LifeLinkApp


def main() -> None:
    """Open the LifeLink desktop window."""
    root = tk.Tk()
    LifeLinkApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
