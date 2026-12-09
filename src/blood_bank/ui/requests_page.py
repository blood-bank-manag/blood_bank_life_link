"""
Hospital request queue, compatible-unit suggestions and issuing.

Displays a form to create hospital requests, a table of all requests, a table
of compatible unit suggestions, and actions to create, suggest, issue and
cancel requests. All data flows through the matching service.
"""

import tkinter as tk
from tkinter import messagebox

from ..core import BLOOD_TYPES, ValidationError
from .feedback import show_error, show_info, show_warning
from .theme import (
    BG,
    DARK_RED,
    FONT,
    MUTED,
    RED,
    TEXT,
    WHITE,
    blood_combobox,
    card,
    create_scrollable_treeview,
    form_entry,
    form_label,
    page_title,
    primary_button,
    secondary_button,
)

COLUMNS = ("id", "hospital", "type", "needed", "issued", "status", "urgent")

COLUMN_TITLES = (
    ("id", "ID", 50),
    ("hospital", "Hospital", 260),
    ("type", "Type", 80),
    ("needed", "Needed", 80),
    ("issued", "Issued", 80),
    ("status", "Status", 100),
    ("urgent", "Urgent", 80),
)

SUGGESTION_COLUMNS = ("unit", "type", "collected", "expires", "days_left")

SUGGESTION_TITLES = (
    ("unit", "Barcode", 100),
    ("type", "Type", 80),
    ("collected", "Collected", 110),
    ("expires", "Expires", 110),
    ("days_left", "Days Left", 90),
)


class RequestsPage(tk.Frame):
    """Request form, request table and suggestion table."""

    def __init__(self, parent: tk.Misc, app) -> None:
        """Build the requests page.

        Args:
            parent: The content frame this page is packed into.
            app: The main application instance, used to access services and
                trigger a full refresh after data-changing actions.
        """
        super().__init__(parent, bg=BG)
        self.app = app
        self.hospital_var = tk.StringVar()
        self.blood_var = tk.StringVar(value=BLOOD_TYPES[0])
        self.units_var = tk.StringVar(value="1")
        self.urgent_var = tk.BooleanVar(value=False)
        self._build()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self) -> None:
        page_title(
            self,
            "Blood Requests",
            "Create hospital requests, suggest compatible units and issue stock.",
        )

        form = card(self, fill="x", padx=32, pady=(0, 10))

        form_label(form, "Hospital").grid(row=0, column=0, padx=(20, 8), pady=10, sticky="w")
        form_entry(form, self.hospital_var, width=24).grid(
            row=0, column=1, padx=(0, 16), pady=10, sticky="w"
        )

        form_label(form, "Blood Type").grid(row=0, column=2, padx=(0, 8), pady=10, sticky="w")
        blood_combobox(form, self.blood_var, width=8).grid(
            row=0, column=3, padx=(0, 16), pady=10, sticky="w"
        )

        form_label(form, "Units").grid(row=0, column=4, padx=(0, 8), pady=10, sticky="w")
        form_entry(form, self.units_var, width=7).grid(
            row=0, column=5, padx=(0, 16), pady=10, sticky="w"
        )

        tk.Checkbutton(
            form,
            text="Urgent",
            variable=self.urgent_var,
            bg=WHITE,
            fg=TEXT,
            activebackground=WHITE,
            selectcolor=WHITE,
            font=(FONT, 10),
        ).grid(row=0, column=6, padx=(0, 16), pady=10, sticky="w")

        tk.Button(
            form,
            text="Create Request",
            command=self.create_request,
            bg=RED,
            fg=WHITE,
            activebackground=DARK_RED,
            activeforeground=WHITE,
            font=(FONT, 10, "bold"),
            bd=0,
            relief="flat",
            padx=18,
            pady=8,
            cursor="hand2",
        ).grid(row=1, column=0, columnspan=7, padx=20, pady=(0, 12), sticky="w")

        requests_frame = card(self, fill="both", expand=True, padx=32, pady=(0, 8))
        self.tree = create_scrollable_treeview(requests_frame, COLUMNS, COLUMN_TITLES, height=4)

        suggestion_frame = card(self, fill="both", expand=True, padx=32, pady=(0, 8))
        tk.Label(
            suggestion_frame,
            text="Compatible Units Suggestion",
            font=(FONT, 10, "bold"),
            bg=WHITE,
            fg=MUTED,
        ).pack(anchor="w", padx=12, pady=(10, 0))
        self.suggestions = create_scrollable_treeview(
            suggestion_frame, SUGGESTION_COLUMNS, SUGGESTION_TITLES, height=3
        )

        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", padx=32, pady=(0, 14))

        primary_button(
            actions,
            "Suggest Units",
            self.suggest_units,
            side="left",
            padx=(0, 6),
        )
        secondary_button(
            actions,
            "Issue Units",
            self.issue_units,
            side="left",
            padx=(0, 6),
        )
        secondary_button(
            actions,
            "Cancel Request",
            self.cancel_request,
            side="left",
            padx=(0, 6),
        )
        secondary_button(actions, "Refresh", self.refresh, side="left")

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Reload the request table."""
        try:
            requests = self.app.matching_svc.list_requests()
        except Exception as exc:  # pragma: no cover - defensive UI guard
            show_error(str(exc))
            return

        for item in self.tree.get_children():
            self.tree.delete(item)

        for request in requests:
            self.tree.insert(
                "",
                tk.END,
                values=(
                    request.id,
                    request.hospital,
                    str(request.blood_type),
                    request.units,
                    request.issued_count,
                    str(request.status),
                    "Yes" if request.urgent else "No",
                ),
            )

    def _selected_request(self) -> tuple[str, ...] | None:
        """Return the values of the selected request row, or ``None`` if nothing
        is selected. Shows an info dialog when nothing is selected."""
        selection = self.tree.selection()
        if not selection:
            show_info("Select a request from the list first.")
            return None
        return self.tree.item(selection[0])["values"]

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def create_request(self) -> None:
        hospital = self.hospital_var.get().strip()
        units_text = self.units_var.get().strip()

        if not units_text.isdigit() or int(units_text) < 1:
            show_error("Units must be at least 1.", "Invalid Units")
            return

        try:
            request_id, message, warnings = self.app.matching_svc.create_request(
                hospital,
                self.blood_var.get().strip(),
                int(units_text),
                self.urgent_var.get(),
            )
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(f"Failed to create request: {exc}")
            return

        show_info(message)
        for warning in warnings:
            show_info(warning)

        self.hospital_var.set("")
        self.units_var.set("1")
        self.urgent_var.set(False)
        self.app.refresh_all()

    def suggest_units(self) -> None:
        values = self._selected_request()
        if values is None:
            return

        try:
            result = self.app.matching_svc.suggest(values[0])
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(str(exc))
            return

        for item in self.suggestions.get_children():
            self.suggestions.delete(item)

        for unit in result["proposed_units"]:
            self.suggestions.insert(
                "",
                tk.END,
                values=(
                    unit.barcode,
                    str(unit.blood_type),
                    unit.collected.isoformat(),
                    unit.expires.isoformat(),
                    unit.days_left(),
                ),
            )

        request = result["request"]
        notes = "\n".join(result["notes"]) if result["notes"] else "No notes"
        show_info(
            f"Request {request.id} ({request.blood_type}, "
            f"{request.remaining} units still needed)\n\n{notes}",
            "Suggestions",
        )
        for warning in result.get("warnings", []):
            show_warning(warning)

    def issue_units(self) -> None:
        values = self._selected_request()
        if values is None:
            return

        try:
            result = self.app.matching_svc.issue(values[0])
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(f"Failed to issue units: {exc}")
            return

        if not result.get("success"):
            show_warning(result.get("message", "No compatible units available."))
            return

        show_info(
            f"{result['message']}\n"
            f"Issued now: {result['issued_now']} unit(s)\n"
            f"Total issued: {result['issued_count']}\n"
            f"Status: {result['status']}",
            "Issue Units",
        )
        for warning in result.get("warnings", []):
            show_warning(warning)
        self.app.refresh_all()

    def cancel_request(self) -> None:
        values = self._selected_request()
        if values is None:
            return

        if not messagebox.askyesno(
            "Confirm Cancel",
            f"Cancel request #{values[0]} for {values[1]}?",
            parent=self,
        ):
            return

        try:
            message = self.app.matching_svc.cancel(values[0])
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:
            show_error(str(exc))
            return

        show_info(message)
        self.app.refresh_all()
