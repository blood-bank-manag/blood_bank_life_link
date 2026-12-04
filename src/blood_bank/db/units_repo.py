"""
Writer: LifeLink Team

Every database operation on the ``blood_units`` table, including stock and
expiry queries.
"""

import sqlite3
from datetime import date, timedelta
from typing import Any

from ..core import (
    BLOOD_TYPE_VALUES,
    BloodUnitStatus,
    ErrorMessage,
    Rules,
    ValidationError,
    error_message,
    parse_date,
    validate_blood_type,
)
from ..models.blood_unit import BloodUnit
from .connection import connection_scope, row_to_dict, rows_to_dicts

# --------------------------------------------------------------------------
# INTERNAL HELPERS
# --------------------------------------------------------------------------


def _iso(value: date | str) -> str:
    return parse_date(value).isoformat()


def _barcode_error() -> str:
    return error_message(ErrorMessage.BARCODE_EXISTS)


# --------------------------------------------------------------------------
# CREATE
# --------------------------------------------------------------------------


def insert_unit(
    donor_id: int,
    blood_type: str,
    collected: date | str | None = None,
    expires: date | str | None = None,
    barcode: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Insert a blood unit and return its new ID.

    The expiry defaults to ``collected + 35 days`` (R2) and the barcode to the
    next available ``U-XXX`` number.

    Raises:
        ValidationError: For an unknown donor, invalid fields or a duplicate
            barcode.
    """
    collected_date = parse_date(collected) if collected else date.today()
    expiry_date = (
        parse_date(expires)
        if expires
        else collected_date + timedelta(days=Rules.BLOOD_SHELF_LIFE_IN_DAYS)
    )
    validate_blood_type(blood_type)

    with connection_scope(conn) as c:
        donor = c.execute("SELECT id FROM donors WHERE id = ?", (donor_id,)).fetchone()
        if donor is None:
            raise ValidationError(ErrorMessage.DONOR_NOT_FOUND.value, field="donor_id")

        if barcode is None:
            barcode = BloodUnit.make_barcode(next_unit_number(conn=c))

        # Reuse the model to validate the date rules and barcode format.
        BloodUnit(
            id=1,
            barcode=barcode,
            donor_id=donor_id,
            blood_type=blood_type,
            collected=collected_date,
            expires=expiry_date,
            status=BloodUnitStatus.AVAILABLE,
        )

        sql = """
            INSERT INTO blood_units (
                barcode, donor_id, blood_type, collected, expires, status
            ) VALUES (?, ?, ?, ?, ?, 'available')
        """
        try:
            cursor = c.execute(
                sql,
                (
                    barcode,
                    donor_id,
                    str(blood_type),
                    collected_date.isoformat(),
                    expiry_date.isoformat(),
                ),
            )
            return cursor.lastrowid
        except sqlite3.IntegrityError as exc:
            if "barcode" in str(exc).lower():
                raise ValidationError(_barcode_error(), field="barcode") from exc
            raise


# --------------------------------------------------------------------------
# READ
# --------------------------------------------------------------------------


def get_unit(
    unit_id: int,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Return one unit with its donor name, or ``None``."""
    sql = """
        SELECT u.*, d.name AS donor_name
        FROM blood_units u
        LEFT JOIN donors d ON d.id = u.donor_id
        WHERE u.id = ?
    """
    with connection_scope(conn) as c:
        return row_to_dict(c.execute(sql, (unit_id,)).fetchone())


def get_unit_by_barcode(
    barcode: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Return one unit by barcode, or ``None``."""
    with connection_scope(conn) as c:
        return row_to_dict(
            c.execute("SELECT * FROM blood_units WHERE barcode = ?", (barcode,)).fetchone()
        )


def next_unit_number(conn: sqlite3.Connection | None = None) -> int:
    """Return the next numeric barcode suffix."""
    with connection_scope(conn) as c:
        rows = c.execute("SELECT barcode FROM blood_units").fetchall()

    highest = 0
    for row in rows:
        try:
            highest = max(highest, int(str(row["barcode"]).rsplit("-", 1)[-1]))
        except (ValueError, IndexError):
            continue
    return highest + 1


def list_units(
    status: str | None = None,
    blood_type: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """List units with donor names, optionally filtered."""
    sql = """
        SELECT u.*, d.name AS donor_name
        FROM blood_units u
        LEFT JOIN donors d ON d.id = u.donor_id
    """
    conditions: list[str] = []
    params: list[Any] = []

    if status:
        conditions.append("u.status = ?")
        params.append(str(status))
    if blood_type:
        conditions.append("u.blood_type = ?")
        params.append(str(blood_type))

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)

    sql += " ORDER BY u.collected ASC, u.id ASC"

    with connection_scope(conn) as c:
        rows = c.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def valid_units(
    today: date | str | None = None,
    blood_type: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return usable units, oldest collection first (R5)."""
    today_date = parse_date(today) if today else date.today()

    sql = """
        SELECT u.*, d.name AS donor_name
        FROM blood_units u
        LEFT JOIN donors d ON d.id = u.donor_id
        WHERE u.status = 'available' AND u.expires >= ?
    """
    params: list[Any] = [today_date.isoformat()]

    if blood_type:
        sql += " AND u.blood_type = ?"
        params.append(str(blood_type))

    sql += " ORDER BY u.collected ASC, u.id ASC"

    with connection_scope(conn) as c:
        rows = c.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def stock_by_type(
    today: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, int]:
    """Return valid stock counts for all eight blood types."""
    today_date = parse_date(today) if today else date.today()

    with connection_scope(conn) as c:
        rows = c.execute(
            """
            SELECT blood_type, COUNT(*) AS count
            FROM blood_units
            WHERE status = 'available' AND expires >= ?
            GROUP BY blood_type
            """,
            (today_date.isoformat(),),
        ).fetchall()

    counts = {blood_type: 0 for blood_type in BLOOD_TYPE_VALUES}
    for row in rows:
        counts[str(row["blood_type"])] = int(row["count"])
    return counts


def expiring_soon(
    days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
    today: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return valid units expiring within ``days`` days."""
    today_date = parse_date(today) if today else date.today()
    limit = (today_date + timedelta(days=days)).isoformat()

    sql = """
        SELECT u.*, d.name AS donor_name
        FROM blood_units u
        LEFT JOIN donors d ON d.id = u.donor_id
        WHERE u.status = 'available'
          AND u.expires >= ?
          AND u.expires <= ?
        ORDER BY u.expires ASC, u.id ASC
    """

    with connection_scope(conn) as c:
        rows = c.execute(sql, (today_date.isoformat(), limit)).fetchall()
        return rows_to_dicts(rows)


def count_units(
    donor_id: int | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Count units, optionally for one donor."""
    with connection_scope(conn) as c:
        if donor_id is None:
            row = c.execute("SELECT COUNT(*) FROM blood_units").fetchone()
        else:
            row = c.execute(
                "SELECT COUNT(*) FROM blood_units WHERE donor_id = ?",
                (donor_id,),
            ).fetchone()
        return int(row[0])


# --------------------------------------------------------------------------
# UPDATE
# --------------------------------------------------------------------------


def mark_expired(
    today: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Mark available units past their expiry date as expired."""
    today_date = parse_date(today) if today else date.today()

    with connection_scope(conn) as c:
        cursor = c.execute(
            """
            UPDATE blood_units
            SET status = 'expired'
            WHERE status = 'available' AND expires < ?
            """,
            (today_date.isoformat(),),
        )
        return cursor.rowcount


def mark_issued(
    unit_id: int,
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Mark one available unit as issued. Returns ``False`` when unavailable."""
    with connection_scope(conn) as c:
        cursor = c.execute(
            """
            UPDATE blood_units
            SET status = 'issued', request_id = ?, issued_at = date('now')
            WHERE id = ? AND status = 'available'
            """,
            (request_id, unit_id),
        )
        return cursor.rowcount > 0


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    print("blood unit repository module loaded")
