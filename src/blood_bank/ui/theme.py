"""
Shared colours, fonts, ttk styles and reusable widget helpers for the UI.

The theme is the single source of truth for the application's visual style.
Centralising the modern slate/red palette, typography and widget helpers here
means every page keeps consistent spacing, colours and behaviour, and changing
the look happens in one file.

The design follows current desktop conventions within tkinter's limits: flat
surfaces, subtle borders and soft shadows (simulated with layered frames),
clear typographic hierarchy, hover feedback on interactive elements, and
auto-stretching table columns with scrollbars.
"""

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk

from ..core import BLOOD_TYPE_VALUES

# --------------------------------------------------------------------------
# Palette (modern slate + brand red)
# --------------------------------------------------------------------------

BG = "#F1F5F9"  # app background (slate-100)
SURFACE = "#FFFFFF"  # cards and panels
WHITE = SURFACE  # backwards-compatible alias used across pages
RED = "#DC2626"  # brand primary (red-600)
DARK_RED = "#991B1B"  # primary hover / pressed (red-800)
TEXT = "#0F172A"  # primary text (slate-900)
MUTED = "#64748B"  # secondary text (slate-500)
GREEN = "#059669"  # success (emerald-600)
AMBER = "#D97706"  # warning (amber-600)
BLUE = "#2563EB"  # informational accent (blue-600)
BORDER = "#E2E8F0"  # hairline borders (slate-200)
SOFT_RED = "#FFE4E6"  # soft brand tint for pills / selection (rose-100)
SHADOW = "#DCE4EF"  # simulated card shadow

SIDEBAR = "#0F172A"  # sidebar background (slate-900)
SIDEBAR_HOVER = "#1E293B"  # sidebar inactive hover (slate-800)
SIDEBAR_TEXT = "#CBD5E1"  # sidebar inactive text (slate-300)
SIDEBAR_MUTED = "#94A3B8"  # sidebar muted text (slate-400)

# --------------------------------------------------------------------------
# Typography and constants
# --------------------------------------------------------------------------

# Primary font family. tkinter falls back to a system font if Segoe UI is not
# available (for example on Linux without Microsoft fonts installed).
FONT = "Segoe UI"

# Ordered list of the eight valid blood types, used for comboboxes and stock
# cards. Mirrored from ``core.constants.BLOOD_TYPE_VALUES`` so the UI and the
# domain layer share one canonical ordering.
BLOOD_TYPES: list[str] = list(BLOOD_TYPE_VALUES)


def configure_theme() -> None:
    """Configure the shared ttk styles used across pages.

    Applies the ``clam`` theme when available and restyles comboboxes,
    Treeviews and scrollbars with the modern palette: slate headings, a soft
    brand-red row selection, and flat borders.
    """
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        # ``clam`` is bundled with Python on most platforms, but fall back to
        # the default theme rather than crashing on an unusual installation.
        pass

    style.configure(
        "TCombobox",
        padding=7,
        font=(FONT, 11),
        foreground=TEXT,
        fieldbackground=WHITE,
        bordercolor=BORDER,
    )
    style.configure(
        "Treeview",
        font=(FONT, 10),
        rowheight=34,
        background=WHITE,
        fieldbackground=WHITE,
        foreground=TEXT,
        bordercolor=BORDER,
        relief="flat",
    )
    style.map(
        "Treeview",
        background=[("selected", SOFT_RED)],
        foreground=[("selected", TEXT)],
    )
    style.configure(
        "Treeview.Heading",
        font=(FONT, 9, "bold"),
        background="#F8FAFC",
        foreground="#A63757",
        bordercolor=BORDER,
        relief="flat",
        padding=(6, 8),
    )
    style.configure(
        "TScrollbar",
        background="#CBD5E1",
        troughcolor="#F8FAFC",
        bordercolor="#F8FAFC",
        arrowcolor=TEXT,
    )


# --------------------------------------------------------------------------
# Layout helpers
# --------------------------------------------------------------------------


def page_title(parent: tk.Misc, title: str, subtitle: str = "") -> None:
    """Render a page heading and optional subtitle.

    Args:
        parent: Widget to attach the labels to.
        title: Main page heading in a large bold font.
        subtitle: Optional smaller muted subtitle shown below the heading.
    """
    tk.Label(
        parent,
        text=title,
        font=(FONT, 26, "bold"),
        bg=BG,
        fg=TEXT,
    ).pack(anchor="w", padx=32, pady=(18, 2))

    if subtitle:
        tk.Label(
            parent,
            text=subtitle,
            font=(FONT, 11),
            bg=BG,
            fg=MUTED,
        ).pack(anchor="w", padx=32, pady=(0, 12))


def card(parent: tk.Misc, **pack) -> tk.Frame:
    """Create a white card with a hairline border and a soft simulated shadow.

    The shadow is a slightly larger frame behind the card, offset by two
    pixels at the bottom/right — tkinter has no native shadow support.

    Args:
        parent: Widget to attach the card to.
        **pack: Keyword arguments forwarded to the outer frame's ``pack``.

    Returns:
        The inner white card frame. Callers add their own content inside it.
    """
    outer = tk.Frame(parent, bg=SHADOW)
    outer.pack(**pack)
    frame = tk.Frame(
        outer,
        bg=WHITE,
        highlightbackground=BORDER,
        highlightthickness=1,
    )
    frame.pack(fill="both", expand=True, padx=(0, 2), pady=(0, 2))
    return frame


def _add_hover(
    button: tk.Button,
    *,
    base_bg: str,
    base_fg: str,
    hover_bg: str,
    hover_fg: str,
) -> None:
    """Swap a flat button's colours while the pointer is over it."""
    button.bind(
        "<Enter>",
        lambda _event, b=button: b.configure(bg=hover_bg, fg=hover_fg),
    )
    button.bind(
        "<Leave>",
        lambda _event, b=button: b.configure(bg=base_bg, fg=base_fg),
    )


def primary_button(parent: tk.Misc, text: str, command: Callable, **pack) -> tk.Button:
    """Create and pack a flat brand-red primary action button.

    Args:
        parent: Widget to attach the button to.
        text: Button label.
        command: Callable invoked when the button is clicked.
        **pack: Keyword arguments forwarded to ``tk.Button.pack``.

    Returns:
        The created button.
    """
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
        relief="flat",
        highlightthickness=0,
        padx=18,
        pady=9,
        cursor="hand2",
    )
    _add_hover(
        button,
        base_bg=RED,
        base_fg=WHITE,
        hover_bg=DARK_RED,
        hover_fg=WHITE,
    )
    button.pack(**pack)
    return button


def secondary_button(parent: tk.Misc, text: str, command: Callable, **pack) -> tk.Button:
    """Create and pack a flat white secondary action button with a border.

    Args:
        parent: Widget to attach the button to.
        text: Button label.
        command: Callable invoked when the button is clicked.
        **pack: Keyword arguments forwarded to ``tk.Button.pack``.

    Returns:
        The created button.
    """
    button = tk.Button(
        parent,
        text=text,
        command=command,
        bg=WHITE,
        fg=TEXT,
        activebackground="#F1F5F9",
        activeforeground=TEXT,
        font=(FONT, 10),
        bd=0,
        relief="flat",
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=BORDER,
        padx=16,
        pady=8,
        cursor="hand2",
    )
    _add_hover(
        button,
        base_bg=WHITE,
        base_fg=TEXT,
        hover_bg="#F8FAFC",
        hover_fg=TEXT,
    )
    button.pack(**pack)
    return button


def form_label(parent: tk.Misc, text: str) -> tk.Label:
    """Create a bold form label with the standard field styling.

    Args:
        parent: Widget to attach the label to.
        text: Label text.

    Returns:
        The created label widget.
    """
    return tk.Label(
        parent,
        text=text,
        font=(FONT, 10, "bold"),
        bg=WHITE,
        fg="#334155",
    )


def form_entry(parent: tk.Misc, variable: tk.StringVar, width: int = 32) -> tk.Entry:
    """Create a flat text entry with a hairline border and a red focus ring.

    Args:
        parent: Widget to attach the entry to.
        variable: Tkinter variable holding the entry's text.
        width: Character width of the entry.

    Returns:
        The created entry widget.
    """
    return tk.Entry(
        parent,
        textvariable=variable,
        font=(FONT, 11),
        bg=WHITE,
        fg=TEXT,
        insertbackground=TEXT,
        bd=0,
        relief="flat",
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=RED,
        width=width,
    )


def blood_combobox(
    parent: tk.Misc,
    variable: tk.StringVar,
    width: int = 12,
) -> ttk.Combobox:
    """Create a read-only blood-type combobox populated from ``BLOOD_TYPES``.

    Args:
        parent: Widget to attach the combobox to.
        variable: Tkinter variable holding the selected blood type.
        width: Character width of the combobox.

    Returns:
        The created read-only combobox.
    """
    return ttk.Combobox(
        parent,
        textvariable=variable,
        values=BLOOD_TYPES,
        state="readonly",
        width=width,
        font=(FONT, 11),
    )


def configure_treeview_columns(
    tree: ttk.Treeview,
    column_specs: Sequence[tuple[str, str, int]],
) -> None:
    """Configure Treeview columns to auto-stretch and block manual resizing.

    Each column keeps its configured base width but stretches to share any
    extra space when the window grows. Users cannot drag a column divider to
    resize a column manually; the divider click is blocked.

    Args:
        tree: The :class:`tkinter.ttk.Treeview` to configure.
        column_specs: A sequence of ``(column_id, heading_text, base_width)``
            tuples describing each column.
    """
    for column, title, width in column_specs:
        tree.heading(column, text=title)
        tree.column(column, width=width, anchor="center", stretch=True)

    def _block_manual_resize(event) -> str | None:
        """Prevent the user from dragging a column divider to resize."""
        if tree.identify_region(event.x, event.y) == "separator":
            return "break"

    tree.bind("<Button-1>", _block_manual_resize, add="+")


def create_scrollable_treeview(
    parent: tk.Misc,
    columns: tuple[str, ...],
    column_specs: tuple[tuple[str, str, int], ...],
    *,
    height: int | None = None,
) -> ttk.Treeview:
    """Create a Treeview with a vertical scrollbar that fills its parent.

    The table and scrollbar live in a packed frame using ``grid`` internally
    (``sticky="nsew"``) so the table auto-resizes with the window while its
    columns keep auto-stretching and stay non-resizable by hand.

    Args:
        parent: Widget to attach the table frame to.
        columns: Column identifiers for the Treeview.
        column_specs: ``(column_id, heading_text, base_width)`` per column.
        height: Optional visible row count. Defaults to the ttk default.

    Returns:
        The created Treeview, ready to be populated with rows.
    """
    frame = tk.Frame(parent, bg=WHITE)
    frame.pack(fill="both", expand=True, padx=10, pady=10)

    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height or 10)
    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)

    tree.grid(row=0, column=0, sticky="nsew")
    scrollbar.grid(row=0, column=1, sticky="ns")
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)

    configure_treeview_columns(tree, column_specs)
    return tree
