"""
Writer: LifeLink Team

Hospital requests, compatible-unit suggestions and partial issuing.
"""

from datetime import date
from typing import Any

from ..core import (
    ErrorMessage,
    InfoMessage,
    RequestStatus,
    Rules,
    ValidationError,
    WarningMessage,
    info_message,
    parse_date,
    warning_message,
)
from ..db import requests_repo, units_repo
from ..db.connection import get_connection
from ..models import BloodUnit, Request
from .compatibility import can_receive, compatible_donor_types


class MatchingService:
    """Application service for hospital nurses."""

    def __init__(self, conn=None) -> None:
        self.conn = conn or get_connection()

    # ------------------------------------------------------------------
    # Compatibility
    # ------------------------------------------------------------------

    @staticmethod
    def compatible_donor_types(recipient_type: str) -> list[str]:
        """Return compatible donor types in preference order."""
        return compatible_donor_types(recipient_type)

    @staticmethod
    def can_receive(recipient: str, donor: str) -> bool:
        """Return whether a recipient can receive from a donor type."""
        return can_receive(recipient, donor)

    # ------------------------------------------------------------------
    # Request queue
    # ------------------------------------------------------------------

    def create_request(
        self,
        hospital: str,
        blood_type: str,
        units: int,
        urgent: bool = False,
    ) -> tuple[int, str, list[str]]:
        """Create a request and return ``(id, message, warnings)``."""
        request_id = requests_repo.create_request(
            hospital,
            blood_type,
            units,
            urgent,
            self.conn,
        )
        self.conn.commit()

        message = info_message(InfoMessage.REQUEST_CREATED, request_id=request_id)
        warnings: list[str] = []
        if urgent:
            warnings.append(info_message(InfoMessage.MARKED_URGENT))
        return request_id, message, warnings

    def list_requests(self, status: str | None = None) -> list[Request]:
        """Return requests, urgent first then oldest first (R6)."""
        return [Request.from_dict(row) for row in requests_repo.list_requests(status, self.conn)]

    def get_request(self, request_id: int) -> Request:
        """Return one request or raise ``Request not found``."""
        row = requests_repo.get_request(request_id, self.conn)
        if row is None:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_FOUND.value,
                field="request_id",
            )
        return Request.from_dict(row)

    def cancel(self, request_id: int) -> str:
        """Cancel a pending request. Already-issued units stay issued."""
        request = self.get_request(request_id)
        if not request.is_pending:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )

        requests_repo.cancel_request(request_id, self.conn)
        self.conn.commit()
        return f"Request #{request_id} cancelled"

    # ------------------------------------------------------------------
    # Matching
    # ------------------------------------------------------------------

    def find_matches(
        self,
        blood_type: str,
        today: date | str | None = None,
    ) -> list[BloodUnit]:
        """Return valid compatible units in R5/FEFO order.

        The compatibility list is walked in preference order, so units of the
        exact type appear before alternatives and O- is always last.
        """
        due_date = parse_date(today) if today else date.today()
        matches: list[BloodUnit] = []

        for compatible_type in compatible_donor_types(blood_type):
            rows = units_repo.valid_units(due_date, compatible_type, self.conn)
            for row in rows:
                unit = BloodUnit.from_dict(row)
                if unit.is_expired(due_date):
                    continue
                matches.append(unit)

        return matches

    def suggest(
        self,
        request_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        """Suggest the best compatible units for one request."""
        due_date = parse_date(today) if today else date.today()
        request = self.get_request(request_id)
        remaining = request.remaining
        matches = self.find_matches(request.blood_type.value, due_date)
        proposed = matches[:remaining]

        notes: list[str] = []
        warnings: list[str] = []
        if len(proposed) < remaining:
            notes.append(
                info_message(
                    InfoMessage.ONLY_AVAILABLE,
                    available=len(proposed),
                    needed=remaining,
                )
            )
            warnings.append(
                warning_message(
                    WarningMessage.PARTIAL_ISSUE,
                    issued=len(proposed),
                    needed=remaining,
                )
            )

        seen_types: set[str] = set()
        for unit in proposed:
            if unit.blood_type.value == request.blood_type.value:
                continue
            if unit.blood_type.value in seen_types:
                continue
            seen_types.add(unit.blood_type.value)
            notes.append(
                info_message(
                    InfoMessage.COMPATIBLE_NOTE,
                    blood_type=unit.blood_type.value,
                )
            )

        return {
            "request": request,
            "proposed_units": proposed,
            "has_sufficient": len(proposed) >= remaining,
            "notes": notes,
            "warnings": warnings,
        }

    def issue(
        self,
        request_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        """Issue available compatible units, supporting partial fulfilment."""
        due_date = parse_date(today) if today else date.today()
        request = self.get_request(request_id)
        if not request.is_pending:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )

        suggestion = self.suggest(request_id, due_date)
        proposed: list[BloodUnit] = suggestion["proposed_units"]
        if not proposed:
            return {
                "success": False,
                "message": ErrorMessage.NO_COMPATIBLE_UNITS.value,
                "status": request.status.value,
                "issued_count": request.issued_count,
                "warnings": [],
            }

        try:
            outcome = requests_repo.issue_units(
                request_id,
                [unit.id for unit in proposed],
                self.conn,
            )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        fresh = self.get_request(request_id)
        warnings: list[str] = []

        if fresh.is_complete:
            message = f"Request fulfilled. {info_message(InfoMessage.OLDEST_UNIT_ISSUED)}"
            status = RequestStatus.FULFILLED.value
        else:
            message = info_message(InfoMessage.OLDEST_UNIT_ISSUED)
            status = RequestStatus.PENDING.value
            warnings.append(
                warning_message(
                    WarningMessage.PARTIAL_ISSUE,
                    issued=outcome["issued_now"],
                    needed=fresh.units,
                )
            )

        stock = units_repo.stock_by_type(due_date, self.conn)
        count = stock.get(fresh.blood_type.value, 0)
        if count <= Rules.LOW_STOCK_THRESHOLD:
            warnings.append(
                warning_message(
                    WarningMessage.CRITICAL_STOCK,
                    blood_type=fresh.blood_type.value,
                    count=count,
                )
            )

        return {
            "success": True,
            "message": message,
            "issued_now": outcome["issued_now"],
            "issued_count": fresh.issued_count,
            "remaining": fresh.remaining,
            "status": status,
            "warnings": warnings,
        }
