"""
Writer: LifeLink Team

A vertically scrollable container so no page content is ever cut off.
"""

import tkinter as tk
from tkinter import ttk

from .theme import BG


class ScrollArea(tk.Frame):
    """Holds the pages; shows a scrollbar only when a page does not fit.

    Pages are packed inside :attr:`body`. A page that fits is stretched to the
    full height, otherwise it keeps its natural height and can be scrolled.
    """

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set, yscrollincrement=20)
        self.canvas.pack(side="left", fill="both", expand=True)

        self.body = tk.Frame(self.canvas, bg=BG)
        self._window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self._page: tk.Widget | None = None
        self._scrollable = False

        self.canvas.bind("<Configure>", lambda _event: self.fit())
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(sequence, self._on_wheel, add="+")

    def show(self, page: tk.Widget) -> None:
        """Remember the visible page, size it and scroll to the top."""
        self._page = page
        self.fit()
        self.canvas.yview_moveto(0)

    def fit(self) -> None:
        """Match the body to the visible area or to the page, if taller."""
        if self._page is None:
            return
        self.update_idletasks()
        visible = self.canvas.winfo_height()
        needed = self._page.winfo_reqheight()
        self._scrollable = needed > visible > 1

        if self._scrollable:
            self.scrollbar.pack(side="right", fill="y", before=self.canvas)
        else:
            self.scrollbar.pack_forget()
            self.canvas.yview_moveto(0)
        self.update_idletasks()

        width = self.canvas.winfo_width()
        height = max(visible, needed)
        self.canvas.itemconfigure(self._window, width=width, height=height)
        self.canvas.configure(scrollregion=(0, 0, width, height))

    def _on_wheel(self, event: tk.Event) -> None:
        # Tables and drop-down lists handle the wheel themselves. Combobox
        # popdowns arrive as plain strings, so they are ignored as well.
        widget = event.widget
        if not self._scrollable or not isinstance(widget, tk.Misc):
            return
        if widget.winfo_class() in ("Treeview", "TCombobox"):
            return
        if widget.winfo_toplevel() is not self.winfo_toplevel():
            return
        up = event.num == 4 or event.delta > 0
        self.canvas.yview_scroll(-3 if up else 3, "units")
