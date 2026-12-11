"""
Writer: LifeLink Team

Main window, sidebar navigation and service wiring.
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
from .scroll_area import ScrollArea
from .stock_page import StockPage
from .theme import (
    BG,
    DARK_RED,
    FONT,
    GREEN,
    RED,
    SOFT_RED,
    TEXT,
    WHITE,
    configure_theme,
)


class LifeLinkApp:
    """LifeLink — Blood Bank Manager desktop application."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("LifeLink — Blood Bank Manager")
        self._size_window()
        self.root.configure(bg=BG)

        self.db_path = Path(PROJECT_ROOT) / "blood_bank.db"
        self.use_mocks = True
        self._init_services()

        configure_theme()
        self._build_layout()
        self._create_menu()
        self.show_page("dashboard")
        self.refresh_all()
        self._update_status()

    def _size_window(self) -> None:
        """Open at 1200x750, or smaller so the window fits on the screen."""
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        width = min(1200, screen_width - 20)
        # Leave room for the title bar, menu bar and taskbar.
        height = min(750, screen_height - 110)
        left = max((screen_width - width) // 2, 0)
        self.root.geometry(f"{width}x{height}+{left}+0")
        self.root.minsize(min(1080, width), min(560, height))

    # ------------------------------------------------------------------
    # Services
    # ------------------------------------------------------------------

    def _init_services(self) -> None:
        """Create the mock or real service layer."""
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

        self.pages = {}
        self._add_page("dashboard", DashboardPage(self.content.body, self))
        self._add_page("register", RegisterPage(self.content.body, self))
        self._add_page("donors", DonorsPage(self.content.body, self))
        self._add_page("stock", StockPage(self.content.body, self))
        self._add_page("requests", RequestsPage(self.content.body, self))

    def _build_sidebar(self) -> None:
        self.sidebar = tk.Frame(self.root, bg=DARK_RED, width=230)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        tk.Label(
            self.sidebar,
            text="♥",
            font=(FONT, 44),
            bg=DARK_RED,
            fg=WHITE,
        ).pack(pady=(10, 0))

        tk.Label(
            self.sidebar,
            text="LifeLink\nBlood Bank",
            font=(FONT, 17, "bold"),
            bg=DARK_RED,
            fg=WHITE,
            justify="center",
        ).pack(pady=4)

        tk.Label(
            self.sidebar,
            text="Give Blood, Save Lives",
            font=(FONT, 9, "italic"),
            bg=DARK_RED,
            fg="#FFDDE1",
        ).pack(pady=(0, 12))

        self.nav_buttons: dict[str, tk.Button] = {}
        for label, page in (
            ("⌂   Dashboard", "dashboard"),
            ("✚   Register Donor", "register"),
            ("☷   Donor List", "donors"),
            ("▤   Stock", "stock"),
            ("✉   Requests", "requests"),
        ):
            button = tk.Button(
                self.sidebar,
                text=label,
                command=lambda page=page: self.show_page(page),
                bg=DARK_RED,
                fg=WHITE,
                activebackground=SOFT_RED,
                activeforeground=DARK_RED,
                font=(FONT, 11),
                bd=0,
                padx=20,
                pady=10,
                anchor="w",
                cursor="hand2",
            )
            button.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[page] = button

        tk.Label(
            self.sidebar,
            text="Together we can\nsave more lives ♥",
            font=(FONT, 11),
            bg=DARK_RED,
            fg=WHITE,
            justify="center",
        ).pack(side="bottom", pady=14)

    def _build_main(self) -> None:
        self.main = tk.Frame(self.root, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)

        topbar = tk.Frame(self.main, bg=BG)
        topbar.pack(fill="x", padx=30, pady=(10, 0))

        self.mock_var = tk.BooleanVar(value=self.use_mocks)
        tk.Checkbutton(
            topbar,
            text="Mock Services",
            variable=self.mock_var,
            command=self.toggle_mocks,
            bg=BG,
            fg=TEXT,
            activebackground=BG,
            selectcolor=WHITE,
            font=(FONT, 10),
            cursor="hand2",
        ).pack(side="left")

        self.status_label = tk.Label(
            topbar,
            text="Mode: Mock",
            bg=BG,
            fg=RED,
            font=(FONT, 10, "bold"),
        )
        self.status_label.pack(side="left", padx=12)

        tk.Button(
            topbar,
            text="+ Register Donor",
            command=lambda: self.show_page("register"),
            bg=RED,
            fg=WHITE,
            activebackground=DARK_RED,
            activeforeground=WHITE,
            font=(FONT, 10, "bold"),
            bd=0,
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="right", padx=(0, 8))

        tk.Button(
            topbar,
            text="Seed Demo Data",
            command=self.seed_demo,
            bg=WHITE,
            fg=TEXT,
            activebackground=SOFT_RED,
            activeforeground=DARK_RED,
            font=(FONT, 10),
            bd=1,
            relief="solid",
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="right", padx=(0, 8))

        self.content = ScrollArea(self.main)
        self.content.pack(fill="both", expand=True)

    def _add_page(self, name: str, page: tk.Frame) -> None:
        self.pages[name] = page

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def show_page(self, page_name: str) -> None:
        """Show one page and refresh its data."""
        for page in self.pages.values():
            page.pack_forget()

        page = self.pages[page_name]
        page.pack(fill="both", expand=True)

        for name, button in self.nav_buttons.items():
            button.configure(bg=RED if name == page_name else DARK_RED)

        self.root.title(
            "LifeLink — Blood Bank Manager"
            if page_name == "dashboard"
            else f"LifeLink — {page_name.replace('_', ' ').title()}"
        )

        page.refresh()
        self.content.show(page)

    def refresh_all(self) -> None:
        """Refresh every page after a data-changing action."""
        for page in self.pages.values():
            page.refresh()
        # Alert text may have changed height.
        self.content.after_idle(self.content.fit)

    # ------------------------------------------------------------------
    # Mode and demo data
    # ------------------------------------------------------------------

    def toggle_mocks(self) -> None:
        """Switch between mock and real services."""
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
            text=f"Mode: {mode}",
            fg=RED if self.use_mocks else GREEN,
        )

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
