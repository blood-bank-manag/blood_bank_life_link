"""
Writer: LifeLink Team

Dashboard page: hero, stat cards, blood-group overview and alerts.
"""

import tkinter as tk

from ..core import BLOOD_TYPES
from .feedback import show_error
from .theme import (
    AMBER,
    BG,
    BORDER,
    DARK_RED,
    FONT,
    GREEN,
    MUTED,
    RED,
    SOFT_RED,
    TEXT,
    WHITE,
    card,
    page_title,
    wrap_to_width,
)


class DashboardPage(tk.Frame):
    """Read-only overview of donors, stock and requests."""

    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, bg=BG)
        self.app = app
        self.stat_labels: dict[str, tk.Label] = {}
        self.blood_labels: dict[str, tuple[tk.Label, tk.Label]] = {}
        self._build()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self) -> None:
        page_title(
            self,
            "Dashboard",
            "Welcome to the Blood Donation Management System",
        )

        hero = tk.Frame(self, bg=SOFT_RED)
        hero.pack(fill="x", padx=30, pady=(0, 8))

        tk.Label(
            hero,
            text="Donate Blood,\nSave Lives!",
            font=(FONT, 17, "bold"),
            bg=SOFT_RED,
            fg=DARK_RED,
            justify="left",
        ).pack(side="left", padx=25, pady=7)

        tk.Label(
            hero,
            text="Every donation can make a difference.\n"
            "Be the reason someone gets another chance.",
            font=(FONT, 11),
            bg=SOFT_RED,
            fg=TEXT,
            justify="left",
        ).pack(side="left", padx=10)

        stats = tk.Frame(self, bg=BG)
        stats.pack(fill="x", padx=30)

        self._stat_card(stats, "Total Donors", "donors", RED)
        self._stat_card(stats, "Available Units", "units", "#2563EB")
        self._stat_card(stats, "Pending Requests", "pending", AMBER)
        self._stat_card(stats, "Expiring Soon", "expiring", GREEN)

        tk.Label(
            self,
            text="Blood Group Overview",
            font=(FONT, 13, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(anchor="w", padx=30, pady=(8, 2))

        blood_frame = tk.Frame(self, bg=BG)
        blood_frame.pack(fill="x", padx=30)

        for index, blood_type in enumerate(BLOOD_TYPES):
            card_frame = tk.Frame(
                blood_frame,
                bg=WHITE,
                highlightbackground=BORDER,
                highlightthickness=1,
            )
            card_frame.grid(
                row=index // 4,
                column=index % 4,
                padx=5,
                pady=3,
                sticky="nsew",
            )
            blood_frame.columnconfigure(index % 4, weight=1)

            tk.Label(
                card_frame,
                text=f"♥  {blood_type}",
                font=(FONT, 13, "bold"),
                fg=RED,
                bg=WHITE,
            ).pack(pady=(4, 0))

            donor_label = tk.Label(
                card_frame,
                text="0 Donors",
                font=(FONT, 9),
                fg=MUTED,
                bg=WHITE,
            )
            donor_label.pack()

            unit_label = tk.Label(
                card_frame,
                text="0 Units",
                font=(FONT, 9, "bold"),
                fg=MUTED,
                bg=WHITE,
            )
            unit_label.pack(pady=(0, 4))

            self.blood_labels[blood_type] = (donor_label, unit_label)

        alerts = tk.Frame(self, bg=BG)
        alerts.pack(fill="x", padx=30, pady=(6, 8))

        low_card = card(alerts, side="left", fill="both", expand=True, padx=(0, 6))
        tk.Label(
            low_card,
            text="Low Stock Alerts (≤ 5 units)",
            font=(FONT, 9, "bold"),
            bg=WHITE,
            fg=TEXT,
        ).pack(anchor="w", padx=14, pady=(8, 1))
        self.low_label = tk.Label(
            low_card,
            text="No low stock alerts",
            font=(FONT, 9),
            bg=WHITE,
            fg=MUTED,
            anchor="w",
            justify="left",
        )
        self.low_label.pack(anchor="w", padx=14, pady=(0, 8))
        wrap_to_width(self.low_label)

        expiry_card = card(alerts, side="left", fill="both", expand=True, padx=(6, 0))
        tk.Label(
            expiry_card,
            text="Expiry Warnings (≤ 3 days)",
            font=(FONT, 9, "bold"),
            bg=WHITE,
            fg=TEXT,
        ).pack(anchor="w", padx=14, pady=(8, 1))
        self.expiry_label = tk.Label(
            expiry_card,
            text="No expiry warnings",
            font=(FONT, 9),
            bg=WHITE,
            fg=MUTED,
            anchor="w",
            justify="left",
        )
        self.expiry_label.pack(anchor="w", padx=14, pady=(0, 8))
        wrap_to_width(self.expiry_label)

    def _stat_card(self, parent: tk.Misc, title: str, key: str, color: str) -> None:
        frame = card(parent, side="left", expand=True, fill="x", padx=6)
        tk.Label(
            frame,
            text=title,
            font=(FONT, 9),
            bg=WHITE,
            fg=MUTED,
        ).pack(pady=(4, 0))

        value = tk.Label(
            frame,
            text="0",
            font=(FONT, 17, "bold"),
            bg=WHITE,
            fg=color,
        )
        value.pack(pady=(0, 4))
        self.stat_labels[key] = value

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Reload every dashboard counter from the service layer."""
        try:
            donors = self.app.donation_svc.list_donors()
            requests = self.app.matching_svc.list_requests()
            stock = self.app.stock_svc.stock_by_type()
            low_stock = self.app.stock_svc.low_stock_alerts()
            expiring = self.app.stock_svc.expiry_warnings()
        except Exception as exc:  # pragma: no cover - defensive UI guard
            show_error(f"Failed to load dashboard: {exc}")
            return

        pending = [request for request in requests if str(request.status) == "pending"]

        self.stat_labels["donors"].config(text=str(len(donors)))
        self.stat_labels["units"].config(text=str(sum(stock.values())))
        self.stat_labels["pending"].config(text=str(len(pending)))
        self.stat_labels["expiring"].config(text=str(len(expiring)))

        donor_counts = {blood_type: 0 for blood_type in BLOOD_TYPES}
        for donor in donors:
            key = str(donor.blood_type)
            if key in donor_counts:
                donor_counts[key] += 1

        for blood_type in BLOOD_TYPES:
            donor_label, unit_label = self.blood_labels[blood_type]
            donor_label.config(text=f"{donor_counts[blood_type]} Donors")

            count = stock.get(blood_type, 0)
            if count <= 5:
                color = RED
            elif count <= 10:
                color = AMBER
            else:
                color = GREEN
            unit_label.config(text=f"{count} Units", fg=color)

        if low_stock:
            text = "  •  ".join(
                f"{blood_type}: {count}" for blood_type, count in sorted(low_stock.items())
            )
            self.low_label.config(text=text, fg=RED)
        else:
            self.low_label.config(text="No low stock alerts", fg=GREEN)

        if expiring:
            codes = ", ".join(unit.barcode for unit in expiring[:6])
            if len(expiring) > 6:
                codes += f" … (+{len(expiring) - 6} more)"
            self.expiry_label.config(
                text=f"{len(expiring)} unit(s): {codes}",
                fg=AMBER,
            )
        else:
            self.expiry_label.config(text="No expiry warnings", fg=GREEN)
