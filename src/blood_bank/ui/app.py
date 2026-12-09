"""
Main window, sidebar navigation and service wiring.

``LifeLinkApp`` is the composition root of the desktop application. It owns the
``tk.Tk`` root window, creates the mock or real service layer, builds the
sidebar and page container, and handles navigation and mode switching.

Window controls use the native main-window properties: the operating system's
title bar provides the classic minimize / maximize / close buttons, the window
is resizable so maximize works (pages auto-fill via ``fill="both",
expand=True``), and true full screen is toggled through the ``-fullscreen``
window attribute with F11 / Escape.
"""

import tkinter as tk
from pathlib import Path

from ..db import PROJECT_ROOT
from .dashboard_page import DashboardPage
from .donors_page import DonorsPage
from .feedback import show_error, show_info
from .mock_services import (
    MockDonationService,
    MockMatchingService,
    MockStockService,
)
from .register_page import RegisterPage
from .requests_page import RequestsPage
from .stock_page import StockPage
from .theme import (
    BG,
    FONT,
    GREEN,
    RED,
    SIDEBAR,
    SIDEBAR_HOVER,
    SIDEBAR_MUTED,
    SIDEBAR_TEXT,
    SOFT_RED,
    TEXT,
    WHITE,
    configure_theme,
    primary_button,
    secondary_button,
)

PAGE_NAMES = ("dashboard", "register", "donors", "stock", "requests")


class LifeLinkApp:
    """LifeLink — Blood Bank Manager desktop application."""

    def __init__(self, root: tk.Tk) -> None:
        """Build the application window and initialise services.

        Args:
            root: The ``tk.Tk`` root window created by the entry point.
        """
        self.root = root
        self.root.title("LifeLink — Blood Bank Manager")
        self.root.geometry("1200x750")
        # Use the native main-window properties, like any standard app: the
        # OS title bar supplies minimize / maximize / close. The window stays
        # resizable (with a minimum size) so the maximize button works, and
        # every page auto-fills the available space. True full screen is
        # toggled with the ``-fullscreen`` window attribute (F11 / Escape).
        self.root.minsize(1080, 700)
        self.root.resizable(True, True)
        self.root.configure(bg=BG)

        self.fullscreen = False
        self.root.bind("<F11>", self._toggle_fullscreen)
        self.root.bind("<Escape>", self._exit_fullscreen)

        self.db_path = Path(PROJECT_ROOT) / "blood_bank.db"
        self.use_mocks = True
        self._init_services()

        configure_theme()
        self._build_layout()
        self._create_menu()
        self.show_page("dashboard")
        self.refresh_all()
        self._update_status()

    # ------------------------------------------------------------------
    # Services
    # ------------------------------------------------------------------

    def _init_services(self) -> None:
        """Create the mock or real service layer.

        In mock mode the three services share in-memory repositories so a
        donation is immediately visible on stock and request pages. In real
        mode the demo database is seeded if missing, then all three real
        services share one long-lived SQLite connection.
        """
        if self.use_mocks:
            donation = MockDonationService()
            self.donation_svc = donation
            self.stock_svc = MockStockService(donation.units_repo)
            self.matching_svc = MockMatchingService(
                donation.units_repo,
                donation.requests_repo,
            )
            return

        from ..db import get_connection, init_db, set_db_path
        from ..db.seed import seed_demo_data
        from ..services import DonationService, MatchingService, StockService

        set_db_path(self.db_path)

        needs_seed = not self.db_path.exists() or self.db_path.stat().st_size == 0
        if needs_seed:
            seed_demo_data(self.db_path)
        else:
            init_db()

        conn = get_connection()
        self.donation_svc = DonationService(conn)
        self.stock_svc = StockService(conn)
        self.matching_svc = MatchingService(conn)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_layout(self) -> None:
        self._build_sidebar()
        self._build_main()

        self.pages: dict[str, tk.Frame] = {}
        self._add_page("dashboard", DashboardPage(self.content, self))
        self._add_page("register", RegisterPage(self.content, self))
        self._add_page("donors", DonorsPage(self.content, self))
        self._add_page("stock", StockPage(self.content, self))
        self._add_page("requests", RequestsPage(self.content, self))

    def _build_sidebar(self) -> None:
        self.sidebar = tk.Frame(self.root, bg=SIDEBAR, width=240)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        logo = tk.Frame(self.sidebar, bg=RED, width=48, height=48)
        logo.pack(pady=(28, 12))
        logo.pack_propagate(False)
        tk.Label(
            logo,
            text="♥",
            font=(FONT, 26, "bold"),
            bg=RED,
            fg=WHITE,
        ).pack(expand=True, fill="both")

        tk.Label(
            self.sidebar,
            text="LifeLink",
            font=(FONT, 20, "bold"),
            bg=SIDEBAR,
            fg=WHITE,
            justify="center",
        ).pack(pady=(0, 1))

        tk.Label(
            self.sidebar,
            text="B L O O D   B A N K",
            font=(FONT, 9, "bold"),
            bg=SIDEBAR,
            fg=SIDEBAR_MUTED,
            justify="center",
        ).pack(pady=(0, 4))

        tk.Label(
            self.sidebar,
            text="Give Blood, Save Lives",
            font=(FONT, 9, "italic"),
            bg=SIDEBAR,
            fg=SIDEBAR_TEXT,
        ).pack(pady=(0, 10))

        tk.Frame(self.sidebar, bg=SIDEBAR_HOVER, height=1).pack(fill="x", padx=24, pady=(6, 18))

        self.nav_buttons: dict[str, tk.Button] = {}
        self.nav_indicators: dict[str, tk.Frame] = {}
        self.active_page = "dashboard"
        for label, page in (
            ("⌂   Dashboard", "dashboard"),
            ("✚   Register Donor", "register"),
            ("☷   Donor List", "donors"),
            ("▤   Stock", "stock"),
            ("✉   Requests", "requests"),
        ):
            row = tk.Frame(self.sidebar, bg=SIDEBAR)
            row.pack(fill="x", padx=14, pady=2)

            indicator = tk.Frame(row, bg=SIDEBAR, width=4)
            indicator.pack(side="left", fill="y")
            self.nav_indicators[page] = indicator

            button = tk.Button(
                row,
                text=label,
                command=lambda page=page: self.show_page(page),
                bg=SIDEBAR,
                fg=SIDEBAR_TEXT,
                activebackground=SIDEBAR_HOVER,
                activeforeground=WHITE,
                font=(FONT, 11),
                bd=0,
                relief="flat",
                padx=16,
                pady=11,
                anchor="w",
                cursor="hand2",
            )
            button.pack(side="left", fill="x", expand=True)
            button.bind(
                "<Enter>",
                lambda _event, p=page: self._nav_hover(p),
            )
            button.bind("<Leave>", lambda _event: self._highlight_nav(self.active_page))
            self.nav_buttons[page] = button

        tk.Label(
            self.sidebar,
            text="Together we can\nsave more lives ♥",
            font=(FONT, 10),
            bg=SIDEBAR,
            fg=SIDEBAR_MUTED,
            justify="center",
        ).pack(side="bottom", pady=(0, 24))

    def _highlight_nav(self, active_page: str) -> None:
        """Highlight the active nav entry with a brand-red pill and bar."""
        self.active_page = active_page
        for name, button in self.nav_buttons.items():
            is_active = name == active_page
            button.configure(
                bg=RED if is_active else SIDEBAR,
                fg=WHITE if is_active else SIDEBAR_TEXT,
            )
            self.nav_indicators[name].configure(bg=RED if is_active else SIDEBAR)

    def _nav_hover(self, page_name: str) -> None:
        """Lighten an inactive nav entry while the pointer is over it."""
        if page_name != self.active_page:
            self.nav_buttons[page_name].configure(bg=SIDEBAR_HOVER, fg=WHITE)

    def _build_main(self) -> None:
        self.main = tk.Frame(self.root, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)

        topbar = tk.Frame(
            self.main,
            bg=WHITE,
            highlightbackground="#E2E8F0",
            highlightthickness=1,
        )
        topbar.pack(fill="x")
        inner = tk.Frame(topbar, bg=WHITE)
        inner.pack(fill="x", padx=32, pady=(12, 12))

        self.mock_var = tk.BooleanVar(value=self.use_mocks)
        tk.Checkbutton(
            inner,
            text="Mock Services",
            variable=self.mock_var,
            command=self.toggle_mocks,
            bg=WHITE,
            fg=TEXT,
            activebackground=WHITE,
            selectcolor=WHITE,
            font=(FONT, 10),
            cursor="hand2",
        ).pack(side="left")

        self.status_label = tk.Label(
            inner,
            text="●  Mode: Mock",
            bg=SOFT_RED,
            fg=RED,
            font=(FONT, 10, "bold"),
            padx=12,
            pady=3,
        )
        self.status_label.pack(side="left", padx=12)

        primary_button(
            inner,
            "+ Register Donor",
            lambda: self.show_page("register"),
            side="right",
            padx=(0, 8),
        )
        secondary_button(
            inner,
            "Seed Demo Data",
            self.seed_demo,
            side="right",
            padx=(0, 8),
        )

        self.content = tk.Frame(self.main, bg=BG)
        self.content.pack(fill="both", expand=True)

    def _add_page(self, name: str, page: tk.Frame) -> None:
        self.pages[name] = page

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def show_page(self, page_name: str) -> None:
        """Show one page and refresh its data.

        Hides every page, packs the requested page to fill the available area,
        highlights the corresponding nav button, updates the window title and
        calls the page's ``refresh()``.
        """
        for page in self.pages.values():
            page.pack_forget()

        page = self.pages[page_name]
        page.pack(fill="both", expand=True)

        self._highlight_nav(page_name)

        self.root.title(
            "LifeLink — Blood Bank Manager"
            if page_name == "dashboard"
            else f"LifeLink — {page_name.replace('_', ' ').title()}"
        )

        page.refresh()

    def refresh_all(self) -> None:
        """Refresh every page after a data-changing action."""
        for page in self.pages.values():
            page.refresh()

    # ------------------------------------------------------------------
    # Mode and demo data
    # ------------------------------------------------------------------

    def toggle_mocks(self) -> None:
        """Switch between mock and real services.

        The top-bar checkbox and **View → Mock Services** both call this. If
        switching to real mode fails (for example a corrupt database), the app
        falls back to mock mode and shows an error.
        """
        wants_mocks = self.mock_var.get()
        try:
            self.use_mocks = wants_mocks
            self._init_services()
        except Exception as exc:
            self.use_mocks = True
            self.mock_var.set(True)
            self._init_services()
            show_error(
                f"Could not switch to the real database:\n{exc}\n\nFalling back to mock services.",
                "Real Services Error",
            )

        self.refresh_all()
        self._update_status()

    def seed_demo(self) -> None:
        """Recreate the demo database and refresh all pages."""
        from ..db.seed import seed_demo_data

        try:
            seed_demo_data(self.db_path)
            if not self.use_mocks:
                self._init_services()
            self.refresh_all()
            show_info("Demo data seeded successfully.", "Seed")
        except Exception as exc:
            show_error(f"Failed to seed demo data: {exc}", "Seed")

    def _update_status(self) -> None:
        mode = "Mock" if self.use_mocks else "Real"
        self.status_label.config(
            text=f"●  Mode: {mode}",
            bg=SOFT_RED if self.use_mocks else "#DCFCE7",
            fg=RED if self.use_mocks else GREEN,
        )

    # ------------------------------------------------------------------
    # Full screen (native main-window property)
    # ------------------------------------------------------------------

    def _set_fullscreen(self, enabled: bool) -> None:
        """Set full-screen mode through the ``-fullscreen`` window property."""
        self.fullscreen = enabled
        self.root.attributes("-fullscreen", enabled)

    def _toggle_fullscreen(self, _event=None) -> str:
        """Toggle full-screen mode on or off (F11 key)."""
        self._set_fullscreen(not self.fullscreen)
        return "break"

    def _exit_fullscreen(self, _event=None) -> str:
        """Exit full-screen mode (Escape key)."""
        if self.fullscreen:
            self._set_fullscreen(False)
        return "break"

    # ------------------------------------------------------------------
    # Menu and about
    # ------------------------------------------------------------------

    def _create_menu(self) -> None:
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Seed Demo Data", command=self.seed_demo)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)

        view_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="View", menu=view_menu)
        view_menu.add_checkbutton(
            label="Mock Services",
            variable=self.mock_var,
            command=self.toggle_mocks,
        )
        view_menu.add_command(
            label="Full Screen",
            accelerator="F11",
            command=lambda: self._toggle_fullscreen(),
        )
        view_menu.add_separator()

        for label, page in (
            ("Dashboard", "dashboard"),
            ("Register Donor", "register"),
            ("Donor List", "donors"),
            ("Stock", "stock"),
            ("Requests", "requests"),
        ):
            view_menu.add_command(
                label=label,
                command=lambda page=page: self.show_page(page),
            )

        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="About", command=self._show_about)

    def _show_about(self) -> None:
        show_info(
            "LifeLink — Blood Bank Manager\nVersion 1.0\n\n"
            "A desktop system for registering donors, tracking stock and "
            "matching hospital requests.",
            "About LifeLink",
        )
