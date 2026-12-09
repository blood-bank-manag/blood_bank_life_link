"""
Database operations for the ``requests`` table and unit issuing.

``issued_count`` is derived from the blood units linked to a request rather than
stored twice, so the request row cannot drift out of sync. The units table is
the source of truth for what has actually been issued.

State changes are guarded here as well as in the service layer. A cancelled or
fulfilled request cannot be issued again, and only a pending request can be
cancelled. These checks make the repository safe even when it is used directly.

Every function accepts an optional ``conn``. When it is omitted the repository
owns the transaction; when it is supplied the caller owns commit/rollback.
"""

import sqlite3
from typing import Any

from ..core import (
    BloodUnitStatus,
    ErrorMessage,
    RequestStatus,
    ValidationError,
    error_message,
    validate_blood_type,
)
from ..models.request import Request
from .connection import connection_scope, row_to_dict, rows_to_dicts

__all__ = (
    "cancel_request",
    "create_request",
    "get_request",
    "issue_units",
    "issued_count",
    "list_requests",
    "pending_count",
    "update_status",
)

_PENDING = RequestStatus.PENDING.value
_FULFILLED = RequestStatus.FULFILLED.value
_AVAILABLE = BloodUnitStatus.AVAILABLE.value
_ISSUED = BloodUnitStatus.ISSUED.value

# Shared projection. The correlated subquery derives ``issued_count`` from the
# units linked to each request; no duplicate counter is stored on the row.
# ``_ISSUED`` is a trusted enum value, not user input, so it is safe to embed.
_REQUEST_SELECT = f"""
    SELECT r.*,
           (
               SELECT COUNT(*)
               FROM blood_units u
               WHERE u.request_id = r.id AND u.status = '{_ISSUED}'
           ) AS issued_count
    FROM requests r
"""

# --------------------------------------------------------------------------
# INTERNAL HELPERS
# --------------------------------------------------------------------------


def _status_value(status: RequestStatus | str) -> str:
    """Validate and normalize a request-status value."""
    try:
        return RequestStatus(status).value
    except ValueError:
        raise ValidationError(
            error_message(ErrorMessage.BAD_VALUE, field="status"),
            field="status",
        ) from None


def _count_issued(connection: sqlite3.Connection, request_id: int) -> int:
    """Return how many issued units are linked to a request."""
    row = connection.execute(
        "SELECT COUNT(*) FROM blood_units WHERE request_id = ? AND status = ?",
        (request_id, _ISSUED),
    ).fetchone()
    return int(row[0])


# --------------------------------------------------------------------------
# CREATE
# --------------------------------------------------------------------------


def create_request(
    hospital: str,
    blood_type: str,
    units: int,
    urgent: bool = False,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Insert a pending request and return its ID.

    Args:
        hospital: Requesting hospital.
        blood_type: ABO/RhD type; normalized to canonical uppercase text.
        units: Number of units requested (validated by the model).
        urgent: Emergency priority flag (R6).
        conn: Optional caller-owned connection.

    Raises:
        ValidationError: For invalid hospital, blood type or unit count.
    """
    errors = Request.validate_fields(hospital, blood_type, units)
    if errors:
        raise ValidationError("; ".join(errors), field="Request")

    blood_type_value = validate_blood_type(blood_type).value

    with connection_scope(conn) as connection:
        cursor = connection.execute(
            """
            INSERT INTO requests (hospital, blood_type, units, urgent, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                str(hospital).strip(),
                blood_type_value,
                int(units),
                int(bool(urgent)),
                _PENDING,
            ),
        )
        return cursor.lastrowid


# --------------------------------------------------------------------------
# READ
# --------------------------------------------------------------------------


def get_request(
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Return one request with its derived issued count, or ``None``."""
    with connection_scope(conn) as connection:
        row = connection.execute(
            _REQUEST_SELECT + " WHERE r.id = ?",
            (request_id,),
        ).fetchone()
        return row_to_dict(row)


def list_requests(
    status: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return requests, urgent first and then oldest first (R6).

    Args:
        status: Optional lifecycle filter (``pending``, ``fulfilled`` or
            ``cancelled``).
        conn: Optional caller-owned connection.
    """
    sql = _REQUEST_SELECT
    params: list[Any] = []

    if status:
        sql += " WHERE r.status = ?"
        params.append(_status_value(status))

    sql += " ORDER BY r.urgent DESC, r.created_at ASC, r.id ASC"

    with connection_scope(conn) as connection:
        rows = connection.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def issued_count(
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Return how many issued units are linked to a request."""
    with connection_scope(conn) as connection:
        return _count_issued(connection, request_id)


def pending_count(conn: sqlite3.Connection | None = None) -> int:
    """Return the number of pending requests."""
    with connection_scope(conn) as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM requests WHERE status = ?",
            (_PENDING,),
        ).fetchone()
        return int(row[0])


# --------------------------------------------------------------------------
# UPDATE
# --------------------------------------------------------------------------


def update_status(
    request_id: int,
    status: RequestStatus | str,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Change a request's status.

    This is a generic helper; normal workflows should prefer
    :func:`cancel_request` or :func:`issue_units`, which enforce the allowed
    transitions.
    """
    status_value = _status_value(status)

    with connection_scope(conn) as connection:
        cursor = connection.execute(
            "UPDATE requests SET status = ? WHERE id = ?",
            (status_value, request_id),
        )
        return cursor.rowcount > 0


def cancel_request(
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Cancel a pending request.

    Units already issued remain issued; cancellation does not return them to
    stock. The status guard prevents a fulfilled or already-cancelled request
    from being changed again.

    Raises:
        ValidationError: When the request is missing or no longer pending.
    """
    with connection_scope(conn) as connection:
        request = connection.execute(
            "SELECT status FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if request is None:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_FOUND.value,
                field="request_id",
            )
        if request["status"] != _PENDING:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )

        cursor = connection.execute(
            "UPDATE requests SET status = ? WHERE id = ? AND status = ?",
            (RequestStatus.CANCELLED.value, request_id, _PENDING),
        )
        if cursor.rowcount == 0:  # pragma: no cover - race with another writer
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )
        return True


def issue_units(
    request_id: int,
    unit_ids: list[int],
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Issue the given units to a request inside one transaction.

    Units that are no longer available are skipped. The request becomes
    fulfilled only when the total issued count reaches its target.

    Args:
        request_id: Request receiving the units.
        unit_ids: Candidate unit IDs. Unavailable IDs are ignored.
        conn: Optional caller-owned connection.

    Returns:
        A dictionary with ``issued_now``, ``issued_count`` and ``status``.

    Raises:
        ValidationError: When the request is missing or not pending.
    """
    with connection_scope(conn) as connection:
        request = connection.execute(
            "SELECT units, status FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if request is None:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_FOUND.value,
                field="request_id",
            )
        if request["status"] != _PENDING:
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )

        issued_now = 0
        for unit_id in unit_ids:
            cursor = connection.execute(
                """
                UPDATE blood_units
                SET status = ?, request_id = ?, issued_at = date('now')
                WHERE id = ? AND status = ?
                """,
                (_ISSUED, request_id, unit_id, _AVAILABLE),
            )
            issued_now += cursor.rowcount

        total_issued = _count_issued(connection, request_id)
        new_status = _FULFILLED if total_issued >= int(request["units"]) else _PENDING

        cursor = connection.execute(
            "UPDATE requests SET status = ? WHERE id = ? AND status = ?",
            (new_status, request_id, _PENDING),
        )
        if cursor.rowcount == 0:  # pragma: no cover - race with another writer
            raise ValidationError(
                ErrorMessage.REQUEST_NOT_PENDING.value,
                field="request_id",
            )

        return {
            "issued_now": issued_now,
            "issued_count": total_issued,
            "status": new_status,
        }
