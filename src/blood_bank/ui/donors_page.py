"""
Donor list, search and donor actions.

Displays a searchable table of donors and provides eligibility checks, donation
recording, phone updates and safe deletion. Every action delegates to the
donation service and refreshes the page on success.
"""

import tkinter as tk
from tkinter import messagebox, simpledialog

from ..core import ValidationError
from .feedback import show_error, show_info, show_warning
from .theme import (
    BG,
    FONT,
    TEXT,
    card,
    create_scrollable_treeview,
    form_entry,
    page_title,
    primary_button,
    secondary_button,
)

COLUMNS = (
    "id",
    "name",
    "type",
    "birth",
    "weight",
    "last_don",
    "phone",
)

COLUMN_TITLES = (
    ("id", "ID", 50),
    ("name", "Name", 170),
    ("type", "Blood Type", 100),
    ("birth", "Birth Date", 110),
    ("weight", "Weight", 80),
    ("last_don", "Last Donation", 120),
    ("phone", "Phone", 130),
)


class DonorsPage(tk.Frame):
    """Searchable donor table with eligibility and donation actions."""

    def __init__(self, parent: tk.Misc, app) -> None:
        """Build the donor list page.

        Args:
            parent: The content frame this page is packed into.
            app: The main application instance, used to access services and
                trigger a full refresh after data-changing actions.
        """
        super().__init__(parent, bg=BG)
        self.app = app
        self.search_var = tk.StringVar()
        self._build()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self) -> None:
        page_title(
            self,
            "Donor List",
            "Search donors, check eligibility and record donations.",
        )

        toolbar = tk.Frame(self, bg=BG)
        toolbar.pack(fill="x", padx=32, pady=(0, 10))

        tk.Label(
            toolbar,
            text="Search:",
            font=(FONT, 10, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(side="left")

        entry = form_entry(toolbar, self.search_var, width=30)
        entry.pack(side="left", padx=8, ipady=4)
        entry.bind("<Return>", lambda _event: self.search())

        primary_button(toolbar, "Search", self.search, side="left", padx=(0, 6))
        secondary_button(toolbar, "List All", self.refresh, side="left", padx=(0, 6))
        secondary_button(
            toolbar,
            "+ Register New Donor",
            lambda: self.app.show_page("register"),
            side="right",
        )

        table_frame = card(self, fill="both", expand=True, padx=32, pady=(0, 10))
        self.tree = create_scrollable_treeview(table_frame, COLUMNS, COLUMN_TITLES)

        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", padx=32, pady=(0, 14))

        primary_button(
            actions,
            "Check Eligibility",
            self.check_eligibility,
            side="left",
            padx=(0, 6),
        )
        secondary_button(
            actions,
            "Record Donation",
            self.record_donation,
            side="left",
            padx=(0, 6),
        )
        secondary_button(
            actions,
            "Update Phone",
            self.update_phone,
            side="left",
            padx=(0, 6),
        )
        secondary_button(actions, "Delete Donor", self.delete_donor, side="left")

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Show every donor."""
        try:
            self._populate(self.app.donation_svc.list_donors())
        except Exception as exc:  # pragma: no cover - defensive UI guard
            show_error(str(exc))

    def search(self) -> None:
        """Search by the text in the search box."""
        text = self.search_var.get().strip()
        if not text:
            self.refresh()
            return
        try:
            self._populate(self.app.donation_svc.search_donors(text))
        except Exception as exc:
            show_error(str(exc))

    def _populate(self, donors) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        for donor in donors:
            self.tree.insert(
                "",
                tk.END,
                values=(
                    donor.id,
                    donor.name,
                    str(donor.blood_type),
                    donor.birth_date.isoformat(),
                    donor.weight_kg,
                    donor.last_donation.isoformat() if donor.last_donation else "—",
                    donor.phone,
                ),
            )

    def _selected(self) -> tuple[str, ...] | None:
        """Return the values of the selected donor row, or ``None`` if nothing
        is selected. Shows an info dialog when nothing is selected."""
        selection = self.tree.selection()
        if not selection:
            show_info("Select a donor from the list first.")
            return None
        return self.tree.item(selection[0])["values"]

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def check_eligibility(self) -> None:
        values = self._selected()
        if values is None:
            return

        try:
            result = self.app.donation_svc.check_eligibility(values[0])
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(str(exc))
            return

        donor = result["donor"]
        detail = (
            f"Donor: {donor.name}\n"
            f"Blood type: {donor.blood_type}\n"
            f"Last donation: {donor.last_donation or 'Never'}\n"
            f"Days since last donation: {result['days_since_last_donation']}\n\n"
            f"{result['message']}"
        )

        if result["eligible"]:
            show_info(detail, "Eligible")
        else:
            show_warning(detail, "Not Eligible")

    def record_donation(self) -> None:
        values = self._selected()
        if values is None:
            return

        try:
            result = self.app.donation_svc.donate(values[0], values[2])
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(f"Failed to record donation: {exc}")
            return

        if not result.get("eligible"):
            show_warning("Donor not eligible\nReasons: " + ", ".join(result.get("reasons", [])))
            return

        show_info(
            f"{result['message']}\n"
            f"Donor: {result['donor'].name}\n"
            f"Unit barcode: {result['unit_barcode']}\n"
            f"Expires: {result['expires']}",
            "Donation Recorded",
        )
        for warning in result.get("warnings", []):
            show_warning(warning)
        self.app.refresh_all()

    def update_phone(self) -> None:
        values = self._selected()
        if values is None:
            return

        new_phone = simpledialog.askstring(
            "Update Phone",
            "Enter new phone number:",
            initialvalue=values[6],
            parent=self,
        )
        if not new_phone:
            return

        try:
            self.app.donation_svc.update_donor(values[0], phone=new_phone)
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(str(exc))
            return

        show_info("Phone number updated.")
        self.app.refresh_all()

    def delete_donor(self) -> None:
        values = self._selected()
        if values is None:
            return

        if not messagebox.askyesno(
            "Confirm Delete",
            f"Delete donor '{values[1]}'?",
            parent=self,
        ):
            return

        try:
            self.app.donation_svc.delete_donor(values[0])
        except ValidationError as exc:
            show_error(str(exc), "Cannot Delete")
            return
        except Exception as exc:
            show_error(str(exc))
            return

        show_info("Donor deleted.")
        self.app.refresh_all()
