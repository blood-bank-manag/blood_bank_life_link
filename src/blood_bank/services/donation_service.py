"""
Donor registration, eligibility checks and the donation workflow.

This module is the donor-coordinator part of the service layer. It orchestrates
the donor and unit repositories, applies the R1/R4 eligibility rules through the
:class:`~blood_bank.models.donor.Donor` model, and owns the transaction
boundary. Repositories receive ``self.conn`` and therefore never commit on
their own.

Conventions:

* read methods return model objects;
* commands return tuples or dictionaries containing user-facing messages;
* expected ineligibility is returned as data (``eligible=False``), while
  invalid input such as a wrong blood type or a future date raises
  :class:`~blood_bank.core.ValidationError`.
"""

import sqlite3
from datetime import date
from typing import Any

from ..core import (
    ErrorMessage,
    InfoMessage,
    Rules,
    ValidationError,
    WarningMessage,
    info_message,
    parse_date,
    warning_message,
)
from ..db import donors_repo, units_repo
from ..db.connection import get_connection
from ..models import Donor
from ._transaction import transaction

__all__ = ("DonationService",)


class DonationService:
    """Donor registration, eligibility and donation recording.

    All methods share one SQLite connection. Write methods wrap their
    repository calls in :func:`transaction`; reads do not open an explicit
    transaction.
    """

    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        """Use ``conn`` or open a connection to the configured database."""
        self.conn = conn if conn is not None else get_connection()

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def list_donors(self) -> list[Donor]:
        """Return every donor ordered by ID."""
        return [Donor.from_dict(row) for row in donors_repo.list_donors(self.conn)]

    def search_donors(self, text: str, blood_type: str | None = None) -> list[Donor]:
        """Search donors by name or phone, optionally filtered by blood type.

        Args:
            text: Substring matched against the name and phone columns.
            blood_type: Optional exact ABO/RhD filter.
        """
        return [
            Donor.from_dict(row) for row in donors_repo.search_donors(text, blood_type, self.conn)
        ]

    def get_donor(self, donor_id: int) -> Donor:
        """Return one donor.

        Raises:
            ValidationError: When no donor has ``donor_id``.
        """
        row = donors_repo.get_donor(donor_id, self.conn)
        if row is None:
            raise ValidationError(ErrorMessage.DONOR_NOT_FOUND.value, field="donor_id")
        return Donor.from_dict(row)

    def eligible_donors(self, today: date | str | None = None) -> list[Donor]:
        """Return donors who passed the 90-day interval (R1).

        This is a database-level filter only. R4 (age and weight) is checked
        when a donation is actually recorded, because a donor can be stored but
        temporarily ineligible.
        """
        return [Donor.from_dict(row) for row in donors_repo.eligible_donors(today, self.conn)]

    # ------------------------------------------------------------------
    # Registration and maintenance
    # ------------------------------------------------------------------

    def register_donor(
        self,
        name: str,
        blood_type: str,
        birth_date: date | str,
        weight_kg: float,
        phone: str,
    ) -> tuple[int, str]:
        """Register a donor and return ``(id, message)``.

        The repository validates all fields and enforces R4 through
        :meth:`Donor.validate_registration`. The insert is committed as one
        unit of work.

        Raises:
            ValidationError: For invalid fields or a duplicate phone number.
        """
        with transaction(self.conn):
            donor_id = donors_repo.add_donor(
                name,
                blood_type,
                birth_date,
                weight_kg,
                phone,
                conn=self.conn,
            )
        return donor_id, info_message(
            InfoMessage.DONOR_REGISTERED,
            donor_id=donor_id,
        )

    def update_donor(
        self,
        donor_id: int,
        phone: str | None = None,
        weight_kg: float | None = None,
        birth_date: date | str | None = None,
    ) -> None:
        """Update editable donor fields after checking the donor exists.

        Only the supplied fields are changed. The repository validates each
        value and the update is committed atomically.

        Raises:
            ValidationError: When the donor is missing or a new value is
                invalid (including a duplicate phone number).
        """
        self.get_donor(donor_id)
        with transaction(self.conn):
            donors_repo.update_donor(
                donor_id,
                phone=phone,
                weight_kg=weight_kg,
                birth_date=birth_date,
                conn=self.conn,
            )

    def delete_donor(self, donor_id: int) -> None:
        """Delete a donor, unless blood units still reference them.

        Raises:
            ValidationError: When the donor is missing or still has units.
        """
        self.get_donor(donor_id)
        with transaction(self.conn):
            donors_repo.delete_donor(donor_id, self.conn)

    # ------------------------------------------------------------------
    # Eligibility
    # ------------------------------------------------------------------

    def _eligibility_for(self, donor: Donor, check_date: date) -> dict[str, Any]:
        """Build the eligibility payload for an already-loaded donor.

        Keeping this separate lets :meth:`check_eligibility` and
        :meth:`donate` share one implementation without loading the donor
        twice.
        """
        eligible, reasons = donor.check_can_donate(check_date)
        days_since = donor.days_since_last_donation(check_date)

        if eligible:
            if days_since is None:
                message = info_message(InfoMessage.ELIGIBLE_NO_PREVIOUS_DONATION)
            else:
                message = info_message(InfoMessage.DONOR_ELIGIBILITY, days=days_since)
        else:
            message = ", ".join(reasons)

        return {
            "eligible": eligible,
            "donor": donor,
            "days_since_last_donation": days_since,
            "last_donation": donor.last_donation,
            "reasons": reasons,
            "message": message,
        }

    def check_eligibility(
        self,
        donor_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        """Return the full donor-check result used by the UI.

        Returns:
            A dictionary with ``eligible``, ``donor``,
            ``days_since_last_donation``, ``last_donation``, ``reasons`` and a
            user-facing ``message``.

        Raises:
            ValidationError: When the donor is missing.
        """
        check_date = parse_date(today) if today else date.today()
        return self._eligibility_for(self.get_donor(donor_id), check_date)

    # ------------------------------------------------------------------
    # Donation workflow
    # ------------------------------------------------------------------

    def donate(
        self,
        donor_id: int,
        blood_type: str,
        today: date | str | None = None,
        barcode: str | None = None,
    ) -> dict[str, Any]:
        """Record a donation atomically: insert a unit and update the donor.

        The unit barcode is generated by the repository unless ``barcode`` is
        supplied. The donor's ``last_donation`` is updated in the same
        transaction, so a failure cannot leave one side written without the
        other.

        Returns:
            A dictionary with ``eligible`` plus either:

            * failure: ``donor``, ``days_since_last_donation``, ``reasons``,
              ``message``;
            * success: ``donor``, ``unit_barcode``, ``expires``, ``message``,
              ``warnings``.

        Raises:
            ValidationError: When the date is in the future, the donor is
                missing, the blood type does not match, or the unit cannot be
                saved.
        """
        donation_date = parse_date(today) if today else date.today()
        if donation_date > date.today():
            raise ValidationError(ErrorMessage.DATE_IN_FUTURE.value, field="today")

        donor = self.get_donor(donor_id)
        if donor.blood_type.value != str(blood_type):
            raise ValidationError(
                ErrorMessage.BLOOD_TYPE_MISMATCH.value,
                field="blood_type",
            )

        eligibility = self._eligibility_for(donor, donation_date)
        if not eligibility["eligible"]:
            return {
                "eligible": False,
                "donor": donor,
                "days_since_last_donation": eligibility["days_since_last_donation"],
                "reasons": eligibility["reasons"],
                "message": ErrorMessage.DONOR_NOT_ELIGIBLE.value,
            }

        with transaction(self.conn):
            unit_id = units_repo.insert_unit(
                donor_id=donor.id,
                blood_type=donor.blood_type.value,
                collected=donation_date,
                barcode=barcode,
                conn=self.conn,
            )
            donors_repo.update_last_donation(donor.id, donation_date, self.conn)

            # Read the inserted row inside the transaction: if the database
            # cannot return it, the whole donation is rolled back.
            row = units_repo.get_unit(unit_id, self.conn)
            if row is None:
                raise ValidationError("Unit was not saved", field="unit")

        donor.last_donation = donation_date
        unit_expires = row["expires"]
        message = info_message(
            InfoMessage.DONATION_RECORDED,
            barcode=row["barcode"],
            expires=unit_expires,
        )

        warnings: list[str] = []
        stock = units_repo.stock_by_type(donation_date, self.conn)
        count = stock.get(donor.blood_type.value, 0)
        if count <= Rules.LOW_STOCK_THRESHOLD:
            warnings.append(
                warning_message(
                    WarningMessage.CRITICAL_STOCK,
                    blood_type=donor.blood_type.value,
                    count=count,
                )
            )

        return {
            "eligible": True,
            "donor": donor,
            "unit_barcode": row["barcode"],
            "expires": unit_expires,
            "message": message,
            "warnings": warnings,
        }
