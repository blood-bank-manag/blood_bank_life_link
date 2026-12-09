"""
Hospital request queue, compatibility matching and unit issuing.

This module is the hospital-nurse part of the service layer. It orchestrates
the request and unit repositories, walks the compatibility table in preference
order, and owns the transaction boundary for request writes. Repositories
receive ``self.conn`` and therefore never commit on their own.

Partial fulfilment is a normal outcome: the request stays ``pending`` and the
result dictionary carries a warning instead of raising. Invalid state changes
(for example, issuing against a cancelled request) raise ``ValidationError``.
"""

import sqlite3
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
from ._transaction import transaction
from .compatibility import can_receive, compatible_donor_types

__all__ = ("MatchingService",)


class MatchingService:
    """Request creation, compatibility suggestions and unit issuing.

    Read methods return model objects. Commands return dictionaries (or tuples
    for creation/cancellation) containing user-facing messages and warnings.
    """

    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        """Use ``conn`` or open a connection to the configured database."""
        self.conn = conn if conn is not None else get_connection()

    # ------------------------------------------------------------------
    # Compatibility
    # ------------------------------------------------------------------

    @staticmethod
    def compatible_donor_types(recipient_type: str) -> list[str]:
        """Return compatible donor types in preference order (R3)."""
        return compatible_donor_types(recipient_type)

    @staticmethod
    def can_receive(recipient: str, donor: str) -> bool:
        """Return whether a recipient can receive blood from a donor type."""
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
        """Create a pending request and return ``(id, message, warnings)``.

        The repository validates the hospital, blood type and unit count. The
        insert is committed as one unit of work. Urgent requests add a
        ``"Marked urgent"`` note to the returned warnings.

        Raises:
            ValidationError: For invalid request fields.
        """
        with transaction(self.conn):
            request_id = requests_repo.create_request(
                hospital,
                blood_type,
                units,
                urgent,
                self.conn,
            )

        message = info_message(InfoMessage.REQUEST_CREATED, request_id=request_id)
        warnings: list[str] = []
        if urgent:
            warnings.append(info_message(InfoMessage.MARKED_URGENT))
        return request_id, message, warnings

    def list_requests(self, status: str | None = None) -> list[Request]:
        """Return requests, urgent first then oldest first (R6).

        Args:
            status: Optional lifecycle filter (``pending``, ``fulfilled`` or
                ``cancelled``).
        """
        return [Request.from_dict(row) for row in requests_repo.list_requests(status, self.conn)]

    def get_request(self, request_id: int) -> Request:
        """Return one request.

        Raises:
            ValidationError: When no request has ``request_id``.
        """
        row = requests_repo.get_request(request_id, self.conn)
        if row is None:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_FOUND.value,
                field="request_id",
            )
        return Request.from_dict(row)

    def cancel(self, request_id: int) -> str:
        """Cancel a pending request. Already-issued units stay issued.

        Raises:
            ValidationError: When the request is missing or no longer pending.
        """
        request = self.get_request(request_id)
        if not request.is_pending:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )

        with transaction(self.conn):
            requests_repo.cancel_request(request_id, self.conn)
        return info_message(InfoMessage.REQUEST_CANCELLED, request_id=request_id)

    # ------------------------------------------------------------------
    # Matching
    # ------------------------------------------------------------------

    def find_matches(
        self,
        blood_type: str,
        today: date | str | None = None,
    ) -> list[BloodUnit]:
        """Return valid compatible units in preference/FEFO order.

        The compatibility list is walked in preference order, so units of the
        exact type appear before alternatives and O- is always last. Within
        each compatible type the repository returns oldest units first.

        Args:
            blood_type: Recipient's ABO/RhD type.
            today: Reference date; defaults to today.
        """
        due_date = parse_date(today) if today else date.today()
        matches: list[BloodUnit] = []

        for compatible_type in compatible_donor_types(blood_type):
            rows = units_repo.valid_units(due_date, compatible_type, self.conn)
            for row in rows:
                unit = BloodUnit.from_dict(row)
                # The repository already filters by expiry date; this is a
                # defensive check in case a custom expiry rule is introduced.
                if unit.is_expired(due_date):
                    continue
                matches.append(unit)

        return matches

    def _suggest_for(self, request: Request, due_date: date) -> dict[str, Any]:
        """Build the suggestion payload for an already-loaded request.

        Keeping this separate lets :meth:`suggest` and :meth:`issue` share one
        implementation without loading the same request twice.
        """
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

    def suggest(
        self,
        request_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        """Suggest the best compatible units for one request.

        Returns:
            A dictionary with ``request``, ``proposed_units``,
            ``has_sufficient``, ``notes`` and ``warnings``. ``notes`` explains
            compatible-but-not-exact types; ``warnings`` reports a partial
            availability.

        Raises:
            ValidationError: When the request is missing.
        """
        due_date = parse_date(today) if today else date.today()
        return self._suggest_for(self.get_request(request_id), due_date)

    def issue(
        self,
        request_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        """Issue available compatible units, supporting partial fulfilment.

        The selected units and the request status are updated in one
        transaction. If fewer units than needed are available, the request
        stays ``pending`` and the result includes a warning. If no units are
        available, the result has ``success=False`` instead of raising.

        Returns:
            A dictionary with ``success``, ``message``, ``issued_now``,
            ``issued_count``, ``remaining``, ``status`` and ``warnings``.

        Raises:
            ValidationError: When the request is missing or not pending.
        """
        due_date = parse_date(today) if today else date.today()
        request = self.get_request(request_id)
        if not request.is_pending:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )

        suggestion = self._suggest_for(request, due_date)
        proposed: list[BloodUnit] = suggestion["proposed_units"]
        if not proposed:
            return {
                "success": False,
                "message": ErrorMessage.NO_COMPATIBLE_UNITS.value,
                "status": request.status.value,
                "issued_count": request.issued_count,
                "warnings": [],
            }

        with transaction(self.conn):
            outcome = requests_repo.issue_units(
                request_id,
                [unit.id for unit in proposed],
                self.conn,
            )
            fresh = self.get_request(request_id)

        # Units can become unavailable between suggestion and issuing. Treat
        # that as a normal failure rather than reporting a successful issue.
        if outcome["issued_now"] == 0:
            return {
                "success": False,
                "message": ErrorMessage.NO_COMPATIBLE_UNITS.value,
                "status": fresh.status.value,
                "issued_count": fresh.issued_count,
                "warnings": [],
            }

        warnings: list[str] = []
        if fresh.is_complete:
            message = (
                f"{info_message(InfoMessage.REQUEST_FULFILLED, request_id=request_id)}. "
                f"{info_message(InfoMessage.OLDEST_UNIT_ISSUED)}"
            )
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
