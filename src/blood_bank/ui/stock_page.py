"""
Writer: LifeLink Team

Stock overview, unit table, expiry handling and CSV export.
"""

import os
import subprocess
import tkinter as tk
from datetime import date
from tkinter import filedialog, simpledialog, ttk

from ..core import BLOOD_TYPES, ValidationError
from .feedback import show_error, show_info, show_warning
from .theme import (
    AMBER,
    BG,
    BORDER,
    FONT,
    GREEN,
    MUTED,
    RED,
    TEXT,
    WHITE,
    page_title,
    primary_button,
    secondary_button,
)


class StockPage(tk.Frame):
    """Blood stock board for the laboratory technician."""

    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, bg=BG)
        self.app = app
        self.stock_labels: dict[str, tk.Label] = {}
        self._build()

    def _build(self) -> None:
        page_title(
            self,
            "Blood Stock",
            "Available units, low-stock alerts and expiry warnings.",
        )

        overview = tk.Frame(self, bg=BG)
        overview.pack(fill="x", padx=30)

        for index, blood_type in enumerate(BLOOD_TYPES):
            card = tk.Frame(
                overview,
                bg=WHITE,
                highlightbackground=BORDER,
                highlightthickness=1,
            )
            card.grid(row=0, column=index, padx=4, pady=4, sticky="nsew")
            overview.columnconfigure(index, weight=1)

            tk.Label(
                card,
                text=f"♥ {blood_type}",
                font=(FONT, 11, "bold"),
                fg=RED,
                bg=WHITE,
            ).pack(pady=(8, 2))

            label = tk.Label(
                card,
                text="0",
                font=(FONT, 17, "bold"),
                fg=TEXT,
                bg=WHITE,
            )
            label.pack(pady=(0, 8))
            self.stock_labels[blood_type] = label

        alerts = tk.Frame(self, bg=BG)
        alerts.pack(fill="x", padx=30, pady=(10, 8))

        low_card = tk.Frame(
            alerts,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        low_card.pack(side="left", fill="both", expand=True, padx=(0, 6))

        tk.Label(
            low_card,
            text="Low Stock Alerts (≤ 5 units)",
            font=(FONT, 9, "bold"),
            bg=WHITE,
            fg=TEXT,
        ).pack(anchor="w", padx=12, pady=(8, 2))

        self.low_label = tk.Label(
            low_card,
            text="No low stock alerts",
            font=(FONT, 9),
            bg=WHITE,
            fg=MUTED,
            anchor="w",
        )
        self.low_label.pack(anchor="w", padx=12, pady=(0, 8))

        expiry_card = tk.Frame(
            alerts,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        expiry_card.pack(side="left", fill="both", expand=True, padx=(6, 0))

        tk.Label(
            expiry_card,
            text="Expiry Warnings (≤ 3 days)",
            font=(FONT, 9, "bold"),
            bg=WHITE,
            fg=TEXT,
        ).pack(anchor="w", padx=12, pady=(8, 2))

        self.expiry_label = tk.Label(
            expiry_card,
            text="No expiry warnings",
            font=(FONT, 9),
            bg=WHITE,
            fg=MUTED,
            anchor="w",
        )
        self.expiry_label.pack(anchor="w", padx=12, pady=(0, 8))

        table_frame = tk.Frame(
            self,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        table_frame.pack(fill="both", expand=True, padx=30, pady=(0, 10))

        columns = (
            "barcode",
            "type",
            "donor",
            "collected",
            "expires",
            "days_left",
            "status",
        )
        self.tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            height=8,
        )
        for column, title, width in (
            ("barcode", "Barcode", 90),
            ("type", "Type", 70),
            ("donor", "Donor", 150),
            ("collected", "Collected", 110),
            ("expires", "Expires", 110),
            ("days_left", "Days Left", 90),
            ("status", "Status", 90),
        ):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, anchor="center")
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", padx=30, pady=(0, 14))

        primary_button(
            actions,
            "Add Unit (Donation)",
            self.add_unit,
            side="left",
            padx=(0, 6),
        )
        secondary_button(actions, "Refresh", self.refresh, side="left", padx=(0, 6))
        secondary_button(
            actions,
            "Remove Expired",
            self.remove_expired,
            side="left",
            padx=(0, 6),
        )
        secondary_button(actions, "Export CSV", self.export_csv, side="left")

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Reload the stock board and unit table."""
        try:
            board = self.app.stock_svc.get_board()
        except Exception as exc:  # pragma: no cover - defensive UI guard
            show_error(f"Failed to load stock: {exc}")
            return

        for blood_type, label in self.stock_labels.items():
            count = board["stock"].get(blood_type, 0)
            if count <= 5:
                color = RED
            elif count <= 10:
                color = AMBER
            else:
                color = GREEN
            label.config(text=str(count), fg=color)

        if board["low_stock"]:
            self.low_label.config(
                text="  •  ".join(
                    f"{blood_type}: {count}"
                    for blood_type, count in sorted(board["low_stock"].items())
                ),
                fg=RED,
            )
        else:
            self.low_label.config(text="No low stock alerts", fg=GREEN)

        if board["expiring"]:
            self.expiry_label.config(
                text=f"{len(board['expiring'])} unit(s) expiring soon: "
                + ", ".join(unit.barcode for unit in board["expiring"]),
                fg=AMBER,
            )
        else:
            self.expiry_label.config(text="No expiry warnings", fg=GREEN)

        for item in self.tree.get_children():
            self.tree.delete(item)

        for unit in board["units"]:
            self.tree.insert(
                "",
                tk.END,
                values=(
                    unit.barcode,
                    str(unit.blood_type),
                    unit.donor_name or "",
                    unit.collected.isoformat(),
                    unit.expires.isoformat(),
                    unit.days_left(),
                    str(unit.status),
                ),
            )

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def add_unit(self) -> None:
        """Add a unit by recording a donation for a donor ID."""
        donor_id = simpledialog.askinteger(
            "Add Unit",
            "Donor ID:",
            parent=self,
            minvalue=1,
        )
        if donor_id is None:
            return

        date_text = simpledialog.askstring(
            "Add Unit",
            "Collection date (YYYY-MM-DD):",
            initialvalue=date.today().isoformat(),
            parent=self,
        )
        if date_text is None:
            return

        try:
            collected = date.fromisoformat(date_text.strip())
        except ValueError:
            show_error("Date must be YYYY-MM-DD.")
            return

        barcode = simpledialog.askstring(
            "Add Unit",
            "Optional barcode (leave blank to generate):",
            initialvalue="",
            parent=self,
        )
        if barcode is None:
            return

        try:
            donor = self.app.donation_svc.get_donor(donor_id)
            result = self.app.donation_svc.donate(
                donor.id,
                donor.blood_type.value,
                today=collected,
                barcode=barcode.strip() or None,
            )
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(f"Failed to add unit: {exc}")
            return

        if not result.get("eligible"):
            show_warning("Donor not eligible\nReasons: " + ", ".join(result.get("reasons", [])))
            return

        show_info(
            f"{result['message']}\nBarcode: {result['unit_barcode']}\nExpires: {result['expires']}",
            "Add Unit",
        )
        for warning in result.get("warnings", []):
            show_warning(warning)
        self.app.refresh_all()

    def remove_expired(self) -> None:
        """Mark and count expired units."""
        try:
            count, message = self.app.stock_svc.remove_expired()
        except Exception as exc:
            show_error(str(exc))
            return

        show_info(message)
        self.app.refresh_all()

    def export_csv(self) -> None:
        """Ask for a path and export the valid stock."""
        path = filedialog.asksaveasfilename(
            title="Export stock",
            defaultextension=".csv",
            initialfile=f"stock_{date.today().isoformat()}.csv",
            filetypes=[("CSV files", "*.csv")],
            parent=self,
        )
        if not path:
            return

        try:
            exported, message = self.app.stock_svc.export_csv(path)
        except Exception as exc:
            show_error(f"Failed to export CSV: {exc}")
            return

        show_info(message)
        try:
            if hasattr(os, "startfile"):
                os.startfile(exported)
            else:
                subprocess.Popen(
                    ["xdg-open", exported],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except Exception:
            # Opening the file is a convenience; exporting already worked.
            pass
