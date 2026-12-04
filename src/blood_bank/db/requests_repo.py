"""
Writer: LifeLink Team

Every database operation on the ``requests`` table and unit issuing.

``issued_count`` is derived from the blood units linked to a request rather
than stored twice, so the request row cannot drift out of sync.
"""

import sqlite3
from datetime import date
from typing import Any

from ..core import RequestStatus, ValidationError
from ..models.request import Request
from .connection import connection_scope, row_to_dict, rows_to_dicts


def _select_request_sql() -> str:
    return """
        SELECT r.*,
               (
                   SELECT COUNT(*)
                   FROM blood_units u
                   WHERE u.request_id = r.id AND u.status = 'issued'
               ) AS issued_count
        FROM requests r
    """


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
    """Insert a pending request and return its ID."""
    errors = Request.validate_fields(hospital, blood_type, units)
    if errors:
        raise ValidationError("; ".join(errors), field="Request")

    with connection_scope(conn) as c:
        cursor = c.execute(
            """
            INSERT INTO requests (hospital, blood_type, units, urgent, status)
            VALUES (?, ?, ?, ?, 'pending')
            """,
            (str(hospital).strip(), str(blood_type), int(units), int(bool(urgent))),
        )
        return cursor.lastrowid


# --------------------------------------------------------------------------
# READ
# --------------------------------------------------------------------------


def get_request(
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Return one request with its issued count, or ``None``."""
    with connection_scope(conn) as c:
        row = c.execute(
            _select_request_sql() + " WHERE r.id = ?",
            (request_id,),
        ).fetchone()
        return row_to_dict(row)


def list_requests(
    status: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return requests, urgent first and then oldest first (R6)."""
    sql = _select_request_sql()
    params: list[Any] = []

    if status:
        sql += " WHERE r.status = ?"
        params.append(str(status))

    sql += " ORDER BY r.urgent DESC, r.created_at ASC, r.id ASC"

    with connection_scope(conn) as c:
        rows = c.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def issued_count(
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Return how many units are linked to a request."""
    with connection_scope(conn) as c:
        row = c.execute(
            "SELECT COUNT(*) FROM blood_units WHERE request_id = ? AND status = 'issued'",
            (request_id,),
        ).fetchone()
        return int(row[0])


def pending_count(conn: sqlite3.Connection | None = None) -> int:
    """Return the number of pending requests."""
    with connection_scope(conn) as c:
        row = c.execute("SELECT COUNT(*) FROM requests WHERE status = 'pending'").fetchone()
        return int(row[0])


# --------------------------------------------------------------------------
# UPDATE
# --------------------------------------------------------------------------


def update_status(
    request_id: int,
    status: RequestStatus | str,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Change a request's status."""
    with connection_scope(conn) as c:
        cursor = c.execute(
            "UPDATE requests SET status = ? WHERE id = ?",
            (str(status), request_id),
        )
        return cursor.rowcount > 0


def cancel_request(
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Cancel a request. Units already issued remain issued (R5)."""
    with connection_scope(conn) as c:
        cursor = c.execute(
            "UPDATE requests SET status = 'cancelled' WHERE id = ?",
            (request_id,),
        )
        return cursor.rowcount > 0


def issue_units(
    request_id: int,
    unit_ids: list[int],
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Issue the given units to a request inside one transaction.

    Units that are no longer available are skipped. The request becomes
    fulfilled only when the total issued count reaches its target.
    """
    with connection_scope(conn) as c:
        request = c.execute(
            "SELECT units FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if request is None:
            raise ValidationError("Request not found", field="request_id")

        issued_now = 0
        for unit_id in unit_ids:
            cursor = c.execute(
                """
                UPDATE blood_units
                SET status = 'issued', request_id = ?, issued_at = date('now')
                WHERE id = ? AND status = 'available'
                """,
                (request_id, unit_id),
            )
            issued_now += cursor.rowcount

        count_row = c.execute(
            """
            SELECT COUNT(*) FROM blood_units
            WHERE request_id = ? AND status = 'issued'
            """,
            (request_id,),
        ).fetchone()
        total_issued = int(count_row[0])

        new_status = (
            RequestStatus.FULFILLED
            if total_issued >= int(request["units"])
            else RequestStatus.PENDING
        )
        c.execute(
            "UPDATE requests SET status = ? WHERE id = ?",
            (new_status.value, request_id),
        )

        return {
            "issued_now": issued_now,
            "issued_count": total_issued,
            "status": new_status.value,
        }


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    print("request repository module loaded", date.today())
