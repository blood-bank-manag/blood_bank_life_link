"""
Writer: LifeLink Team

A friendly day/month/year date input used by the donor registration form.
"""

import calendar
import tkinter as tk
from datetime import date
from tkinter import ttk

from ..core import age_on
from .theme import FONT, GREEN, MUTED, RED, WHITE

MONTH_NAMES: tuple[str, ...] = tuple(calendar.month_name[1:])


class DateInput(tk.Frame):
    """Three dropdowns (day, month, year) with a live age indicator.

    The widget removes the need to remember the ``YYYY-MM-DD`` format and
    prevents impossible dates such as 31 February by adjusting the day list
    whenever the month or year changes.
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(
        self,
        parent: tk.Misc,
        *,
        first_year: int | None = None,
        last_year: int | None = None,
    ) -> None:
        """Create an empty date input.

        Args:
            parent: Parent widget.
            first_year: Newest year in the dropdown (defaults to this year).
            last_year: Oldest year in the dropdown (defaults to 100 years ago).
        """
        super().__init__(parent, bg=WHITE)

        today = date.today()
        newest = first_year or today.year
        oldest = last_year or today.year - 100

        self.day_var = tk.StringVar()
        self.month_var = tk.StringVar()
        self.year_var = tk.StringVar()

        self.day_box = ttk.Combobox(
            self,
            textvariable=self.day_var,
            values=[f"{day:02d}" for day in range(1, 32)],
            state="readonly",
            width=4,
            font=(FONT, 11),
        )
        self.month_box = ttk.Combobox(
            self,
            textvariable=self.month_var,
            values=MONTH_NAMES,
            state="readonly",
            width=10,
            font=(FONT, 11),
        )
        self.year_box = ttk.Combobox(
            self,
            textvariable=self.year_var,
            values=[str(year) for year in range(newest, oldest - 1, -1)],
            state="normal",
            width=6,
            font=(FONT, 11),
        )

        for column, (title, box) in enumerate(
            (
                ("Day", self.day_box),
                ("Month", self.month_box),
                ("Year", self.year_box),
            )
        ):
            tk.Label(
                self,
                text=title,
                font=(FONT, 8),
                bg=WHITE,
                fg=MUTED,
            ).grid(row=0, column=column, sticky="w", padx=(0, 6))

            box.grid(row=1, column=column, sticky="w", padx=(0, 6))
            box.bind("<<ComboboxSelected>>", self._on_change)

        self.year_box.bind("<KeyRelease>", self._on_change)

        self.hint = tk.Label(
            self,
            text="Select a day, month and year",
            font=(FONT, 9),
            bg=WHITE,
            fg=MUTED,
            anchor="w",
        )
        self.hint.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))

    # ------------------------------------------------------------------
    # Reading the value
    # ------------------------------------------------------------------

    def get_date(self) -> date | None:
        """Return the selected date, ``None`` when empty.

        Raises:
            ValueError: When only some fields are filled in, the year is out
                of range, or the combined value is not a real calendar date.
        """
        day_text = self.day_var.get().strip()
        month_text = self.month_var.get().strip()
        year_text = self.year_var.get().strip()

        if not (day_text or month_text or year_text):
            return None

        if not (day_text and month_text and year_text):
            raise ValueError("Select a day, month and year.")

        if month_text not in MONTH_NAMES:
            raise ValueError("Select a month from the list.")

        month = MONTH_NAMES.index(month_text) + 1

        try:
            day = int(day_text)
            year = int(year_text)
        except ValueError:
            raise ValueError("Day and year must be numbers.") from None

        if not 1900 <= year <= date.today().year:
            raise ValueError(f"Year must be between 1900 and {date.today().year}.")

        try:
            return date(year, month, day)
        except ValueError:
            raise ValueError("That date does not exist.") from None

    def get_iso(self) -> str:
        """Return the selected date as ``YYYY-MM-DD``, or an empty string."""
        selected = self.get_date()
        return selected.isoformat() if selected is not None else ""

    # ------------------------------------------------------------------
    # Changing the value
    # ------------------------------------------------------------------

    def clear(self) -> None:
        """Reset all three dropdowns."""
        self.day_var.set("")
        self.month_var.set("")
        self.year_var.set("")
        self.day_box.configure(values=[f"{day:02d}" for day in range(1, 32)])
        self._update_hint()

    # ------------------------------------------------------------------
    # Live feedback
    # ------------------------------------------------------------------

    def _on_change(self, _event=None) -> None:
        """Keep the day list valid and refresh the age hint."""
        self._refresh_days()
        self._update_hint()

    def _refresh_days(self) -> None:
        """Limit the day list to the number of days in the chosen month."""
        try:
            year = int(self.year_var.get().strip() or 2000)
            month_text = self.month_var.get().strip()
            month = MONTH_NAMES.index(month_text) + 1 if month_text else 1
            last_day = calendar.monthrange(year, month)[1]
        except (ValueError, calendar.IllegalMonthError):
            return

        self.day_box.configure(values=[f"{day:02d}" for day in range(1, last_day + 1)])

        selected_day = self.day_var.get().strip()
        if selected_day.isdigit() and int(selected_day) > last_day:
            self.day_var.set(f"{last_day:02d}")

    def _update_hint(self) -> None:
        """Show the computed age and whether it fits the donor rules."""
        day = self.day_var.get().strip()
        month = self.month_var.get().strip()
        year = self.year_var.get().strip()

        if not (day or month or year):
            self.hint.config(text="Select a day, month and year", fg=MUTED)
            return

        if not (day and month and year):
            self.hint.config(text="Complete the date", fg=MUTED)
            return

        try:
            birth = self.get_date()
        except ValueError as exc:
            self.hint.config(text=str(exc), fg=RED)
            return

        age = age_on(birth, date.today())
        if age < 18 or age > 65:
            self.hint.config(text=f"Age: {age} — donors must be 18–65", fg=RED)
        else:
            self.hint.config(text=f"Age: {age} — eligible", fg=GREEN)
