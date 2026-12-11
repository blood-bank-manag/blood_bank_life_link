"""
Writer: LifeLink Team

Shared colours, fonts and small widget helpers for the UI.
"""

import sys
import tkinter as tk
from tkinter import ttk

from ..core import BLOOD_TYPE_VALUES

# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------

BG = "#F5F7FB"
RED = "#B91C2C"
DARK_RED = "#8F1420"
WHITE = "#FFFFFF"
TEXT = "#25283B"
MUTED = "#777E91"
GREEN = "#16A34A"
AMBER = "#B45309"
BORDER = "#E5E7EB"
SOFT_RED = "#FCE4E8"

# Segoe UI ships with Windows only; DejaVu Sans is the common Linux choice.
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
BLOOD_TYPES = list(BLOOD_TYPE_VALUES)


def configure_theme() -> None:
    """Configure the shared ttk styles."""
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure("TCombobox", padding=8, font=(FONT, 11))
    style.configure(
        "Treeview",
        font=(FONT, 10),
        rowheight=32,
        background=WHITE,
        fieldbackground=WHITE,
    )
    style.configure("Treeview.Heading", font=(FONT, 10, "bold"), padding=9)


# --------------------------------------------------------------------------
# Layout helpers
# --------------------------------------------------------------------------


def page_title(parent: tk.Misc, title: str, subtitle: str = "") -> None:
    """Render a page heading and optional subtitle."""
    tk.Label(
        parent,
        text=title,
        font=(FONT, 20, "bold"),
        bg=BG,
        fg=TEXT,
    ).pack(anchor="w", padx=30, pady=(8, 0))

    if subtitle:
        tk.Label(
            parent,
            text=subtitle,
            font=(FONT, 11),
            bg=BG,
            fg=MUTED,
        ).pack(anchor="w", padx=30, pady=(0, 6))


def card(parent: tk.Misc, **pack) -> tk.Frame:
    """Create a white bordered card and pack it."""
    frame = tk.Frame(
        parent,
        bg=WHITE,
        highlightbackground=BORDER,
        highlightthickness=1,
    )
    frame.pack(**pack)
    return frame


def primary_button(parent: tk.Misc, text: str, command, **pack) -> tk.Button:
    """Create and pack a red primary button."""
    button = tk.Button(
        parent,
        text=text,
        command=command,
        bg=RED,
        fg=WHITE,
        activebackground=DARK_RED,
        activeforeground=WHITE,
        font=(FONT, 10, "bold"),
        bd=0,
        padx=16,
        pady=8,
        cursor="hand2",
    )
    button.pack(**pack)
    return button


def secondary_button(parent: tk.Misc, text: str, command, **pack) -> tk.Button:
    """Create and pack a white secondary button."""
    button = tk.Button(
        parent,
        text=text,
        command=command,
        bg=WHITE,
        fg=TEXT,
        activebackground=SOFT_RED,
        activeforeground=DARK_RED,
        font=(FONT, 10),
        bd=1,
        relief="solid",
        padx=14,
        pady=7,
        cursor="hand2",
    )
    button.pack(**pack)
    return button


def form_label(parent: tk.Misc, text: str) -> tk.Label:
    """Create a bold form label."""
    return tk.Label(
        parent,
        text=text,
        font=(FONT, 10, "bold"),
        bg=WHITE,
        fg=TEXT,
    )


def form_entry(parent: tk.Misc, variable: tk.StringVar, width: int = 32) -> tk.Entry:
    """Create a bordered text entry."""
    return tk.Entry(
        parent,
        textvariable=variable,
        font=(FONT, 11),
        bd=1,
        relief="solid",
        width=width,
    )


def blood_combobox(parent: tk.Misc, variable: tk.StringVar, width: int = 12) -> ttk.Combobox:
    """Create a read-only blood-type combobox."""
    return ttk.Combobox(
        parent,
        textvariable=variable,
        values=BLOOD_TYPES,
        state="readonly",
        width=width,
        font=(FONT, 11),
    )


def data_table(parent: tk.Misc, columns, height: int) -> ttk.Treeview:
    """Create a scrollable table whose columns cannot be resized with the mouse.

    ``columns`` is a sequence of ``(key, title, width)``. ``height`` is the
    minimum number of visible rows; the table grows when there is room.
    """
    holder = tk.Frame(parent, bg=WHITE)
    holder.pack(fill="both", expand=True, padx=10, pady=8)

    tree = ttk.Treeview(
        holder,
        columns=[key for key, _title, _width in columns],
        show="headings",
        height=height,
    )
    for key, title, width in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, minwidth=min(width, 60), anchor="center")

    scrollbar = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    lock_columns(tree)
    return tree


def lock_columns(tree: ttk.Treeview) -> None:
    """Stop the user from resizing columns with the mouse (Windows and Linux)."""

    def block_separator(event: tk.Event) -> str | None:
        if tree.identify_region(event.x, event.y) == "separator":
            return "break"
        return None

    # ttk only changes a column width while the left button is dragged, so
    # swallowing every drag locks the widths wherever the drag started.
    tree.bind("<B1-Motion>", lambda _event: "break")
    # These two hide the resize cursor and ignore clicks on the separators.
    tree.bind("<Motion>", block_separator)
    tree.bind("<Button-1>", block_separator)


def wrap_to_width(label: tk.Label, margin: int = 28) -> None:
    """Wrap a label's text to its card so long alerts are never cut off."""

    def rewrap(event: tk.Event) -> None:
        label.configure(wraplength=max(event.width - margin, 100))

    label.master.bind("<Configure>", rewrap, add="+")
