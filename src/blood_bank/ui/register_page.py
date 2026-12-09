"""
Donor registration form.

Collects a donor's name, phone, birth date, weight and blood type, validates
the input, and delegates persistence to the donation service. On success the
form is cleared and the dashboard/donor list are refreshed.
"""

import tkinter as tk

from ..core import BLOOD_TYPES, ValidationError
from .date_input import DateInput
from .feedback import show_error, show_info
from .theme import (
    BG,
    DARK_RED,
    FONT,
    MUTED,
    RED,
    WHITE,
    blood_combobox,
    card,
    form_entry,
    form_label,
    page_title,
)


class RegisterPage(tk.Frame):
    """Form for registering a new donor."""

    def __init__(self, parent: tk.Misc, app) -> None:
        """Build the registration form.

        Args:
            parent: The content frame this page is packed into.
            app: The main application instance, used to access services and
                trigger a full refresh after registration.
        """
        super().__init__(parent, bg=BG)
        self.app = app
        self.name_var = tk.StringVar()
        self.phone_var = tk.StringVar()
        self.weight_var = tk.StringVar(value="50")
        self.blood_var = tk.StringVar(value=BLOOD_TYPES[0])
        self._build()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self) -> None:
        page_title(
            self,
            "Register a New Donor",
            "Donors must be 18–65 years old and weigh at least 50 kg.",
        )

        form = card(self, fill="x", padx=32, pady=8)

        form_label(form, "Full Name").grid(
            row=0,
            column=0,
            padx=25,
            pady=13,
            sticky="w",
        )
        form_entry(form, self.name_var, width=38).grid(
            row=0,
            column=1,
            padx=20,
            pady=13,
            sticky="w",
        )

        form_label(form, "Phone Number").grid(
            row=1,
            column=0,
            padx=25,
            pady=13,
            sticky="w",
        )
        form_entry(form, self.phone_var, width=38).grid(
            row=1,
            column=1,
            padx=20,
            pady=13,
            sticky="w",
        )

        form_label(form, "Birth Date").grid(
            row=2,
            column=0,
            padx=25,
            pady=12,
            sticky="nw",
        )
        self.birth_input = DateInput(form)
        self.birth_input.grid(
            row=2,
            column=1,
            padx=20,
            pady=10,
            sticky="w",
        )

        form_label(form, "Weight (kg)").grid(
            row=3,
            column=0,
            padx=25,
            pady=13,
            sticky="w",
        )
        form_entry(form, self.weight_var, width=38).grid(
            row=3,
            column=1,
            padx=20,
            pady=13,
            sticky="w",
        )

        form_label(form, "Blood Type").grid(
            row=4,
            column=0,
            padx=25,
            pady=13,
            sticky="w",
        )
        blood_combobox(form, self.blood_var, width=36).grid(
            row=4,
            column=1,
            padx=20,
            pady=13,
            sticky="w",
        )

        tk.Button(
            form,
            text="Register Donor",
            command=self.register,
            bg=RED,
            fg=WHITE,
            activebackground=DARK_RED,
            activeforeground=WHITE,
            font=(FONT, 10, "bold"),
            bd=0,
            relief="flat",
            padx=18,
            pady=9,
            cursor="hand2",
        ).grid(row=5, column=1, padx=20, pady=20, sticky="w")

        tk.Label(
            self,
            text=(
                "Pick the day, month and year from the menus — no date format "
                "to remember. The donor list updates immediately."
            ),
            font=(FONT, 9),
            bg=BG,
            fg=MUTED,
        ).pack(anchor="w", padx=38, pady=(4, 0))

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Registration has no list to refresh. Kept for the page interface."""
        return None

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def register(self) -> None:
        """Validate the form and ask the service to register the donor."""
        name = self.name_var.get().strip()
        phone = self.phone_var.get().strip()
        weight_text = self.weight_var.get().strip()
        blood_type = self.blood_var.get().strip()

        if not name:
            show_error("Full name is required.", "Missing Data")
            return

        try:
            weight = float(weight_text)
        except ValueError:
            show_error("Weight must be a number.", "Invalid Weight")
            return

        try:
            birth = self.birth_input.get_iso()
        except ValueError as exc:
            show_error(str(exc), "Invalid Birth Date")
            return

        if not birth:
            show_error("Select the donor's birth date.", "Missing Data")
            return

        try:
            donor_id, message = self.app.donation_svc.register_donor(
                name,
                blood_type,
                birth,
                weight,
                phone,
            )
        except ValidationError as exc:
            show_error(str(exc))
            return
        except Exception as exc:  # pragma: no cover - defensive UI guard
            show_error(f"Failed to register donor: {exc}")
            return

        show_info(f"{message}\nName: {name}\nBlood type: {blood_type}")
        self._clear_form()
        self.app.refresh_all()
        self.app.show_page("donors")

    def _clear_form(self) -> None:
        """Reset every registration field to its default state."""
        self.name_var.set("")
        self.phone_var.set("")
        self.birth_input.clear()
        self.weight_var.set("50")
        self.blood_var.set(BLOOD_TYPES[0])
