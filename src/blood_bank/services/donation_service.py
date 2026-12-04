"""
Writer: LifeLink Team

Donor registration, eligibility and the donation workflow.
"""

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


class DonationService:
    """Application service for everything a donor coordinator does."""

    def __init__(self, conn=None) -> None:
        self.conn = conn or get_connection()

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def list_donors(self) -> list[Donor]:
        """Return every donor."""
        return [Donor.from_dict(row) for row in donors_repo.list_donors(self.conn)]

    def search_donors(self, text: str, blood_type: str | None = None) -> list[Donor]:
        """Search donors by name or phone."""
        return [
            Donor.from_dict(row) for row in donors_repo.search_donors(text, blood_type, self.conn)
        ]

    def get_donor(self, donor_id: int) -> Donor:
        """Return one donor or raise ``Donor not found``."""
        row = donors_repo.get_donor(donor_id, self.conn)
        if row is None:
            raise ValidationError(ErrorMessage.DONOR_NOT_FOUND.value, field="donor_id")
        return Donor.from_dict(row)

    def eligible_donors(self, today: date | str | None = None) -> list[Donor]:
        """Return donors who passed the 90-day interval (R1)."""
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
        """Register a donor and return ``(id, message)``."""
        donor_id = donors_repo.add_donor(
            name,
            blood_type,
            birth_date,
            weight_kg,
            phone,
            conn=self.conn,
        )
        self.conn.commit()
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
        """Update editable donor fields after checking the donor exists."""
        self.get_donor(donor_id)
        donors_repo.update_donor(
            donor_id,
            phone=phone,
            weight_kg=weight_kg,
            birth_date=birth_date,
            conn=self.conn,
        )
        self.conn.commit()

    def delete_donor(self, donor_id: int) -> None:
        """Delete a donor, unless blood units still reference them."""
        self.get_donor(donor_id)
        donors_repo.delete_donor(donor_id, self.conn)
        self.conn.commit()

    # ------------------------------------------------------------------
    # Eligibility
    # ------------------------------------------------------------------

    def check_eligibility(
        self,
        donor_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        """Return the full donor-check result used by the UI."""
        check_date = parse_date(today) if today else date.today()
        donor = self.get_donor(donor_id)
        eligible, reasons = donor.check_can_donate(check_date)
        days_since = donor.days_since_last_donation(check_date)

        if eligible:
            if days_since is None:
                message = "Eligible: no previous donation"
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
        """Record a donation atomically: insert the unit and update the donor.

        Returns a result dictionary. R1/R4 ineligibility is reported as
        ``eligible=False`` rather than raised, so the UI can show the reasons.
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

        eligibility = self.check_eligibility(donor_id, donation_date)
        if not eligibility["eligible"]:
            return {
                "eligible": False,
                "donor": donor,
                "days_since_last_donation": eligibility["days_since_last_donation"],
                "reasons": eligibility["reasons"],
                "message": ErrorMessage.DONOR_NOT_ELIGIBLE.value,
            }

        try:
            unit_id = units_repo.insert_unit(
                donor_id=donor.id,
                blood_type=donor.blood_type.value,
                collected=donation_date,
                barcode=barcode,
                conn=self.conn,
            )
            donors_repo.update_last_donation(donor.id, donation_date, self.conn)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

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
