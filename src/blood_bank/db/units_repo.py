"""
Database operations for the ``blood_units`` table.

This repository owns the stock, expiry and issuing queries. It returns plain
dictionaries; services convert rows into
:class:`~blood_bank.models.blood_unit.BloodUnit` objects.

Two invariants are enforced here as well as in the services:

* a unit's blood type must match the donor record;
* valid stock is ``available`` **and** not past its expiry date (a unit is valid
  on its expiry date).

Every function accepts an optional ``conn``. When it is omitted the repository
owns the transaction; when it is supplied the caller owns commit/rollback.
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

__all__ = (
    "count_units",
    "expiring_soon",
    "get_unit",
    "get_unit_by_barcode",
    "insert_unit",
    "list_units",
    "mark_expired",
    "mark_issued",
    "next_unit_number",
    "stock_by_type",
    "valid_units",
)

# Status values are read from the enum once so a typo cannot silently create a
# query that never matches. SQL still compares the text stored in SQLite.
_AVAILABLE = BloodUnitStatus.AVAILABLE.value
_EXPIRED = BloodUnitStatus.EXPIRED.value
_ISSUED = BloodUnitStatus.ISSUED.value

# Shared projection: every unit read includes the donor name when the donor
# still exists. ``LEFT JOIN`` keeps historical units readable even if a donor
# row were removed by a future migration.
_UNIT_SELECT = """
    SELECT u.*, d.name AS donor_name
    FROM blood_units u
    LEFT JOIN donors d ON d.id = u.donor_id
"""

# --------------------------------------------------------------------------
# INTERNAL HELPERS
# --------------------------------------------------------------------------


def _iso(value: date | str) -> str:
    """Return ISO date text for SQLite."""
    return parse_date(value).isoformat()


def _barcode_error() -> str:
    """Return the shared duplicate-barcode message."""
    return error_message(ErrorMessage.BARCODE_EXISTS)


def _status_value(status: str | BloodUnitStatus) -> str:
    """Validate and normalize a unit-status filter."""
    try:
        return BloodUnitStatus(status).value
    except ValueError:
        raise ValidationError(
            error_message(ErrorMessage.BAD_VALUE, field="status"),
            field="status",
        ) from None


def _next_unit_number(connection: sqlite3.Connection) -> int:
    """Return the next numeric suffix using one already-open connection.

    Barcodes are ``U-XXX``. Malformed values are ignored rather than crashing
    the whole sequence; the dataset is small enough that scanning is cheap.
    """
    rows = connection.execute("SELECT barcode FROM blood_units").fetchall()
    highest = 0
    for row in rows:
        try:
            # ``row[0]`` works with both sqlite3.Row and plain tuple factories.
            highest = max(highest, int(str(row[0]).rsplit("-", 1)[-1]))
        except (ValueError, IndexError):
            continue
    return highest + 1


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

    Args:
        donor_id: Donor who provided the unit.
        blood_type: ABO/RhD type; normalized to canonical uppercase text and
            checked against the donor record.
        collected: Collection date; defaults to today.
        expires: Expiry date; defaults to ``collected + 35 days`` (R2).
        barcode: Optional barcode. When omitted, the next ``U-XXX`` number is
            generated.
        conn: Optional caller-owned connection.

    Raises:
        ValidationError: For an unknown donor, a blood-type mismatch, invalid
            fields or a duplicate barcode.
    """
    collected_date = parse_date(collected) if collected else date.today()
    expiry_date = (
        parse_date(expires)
        if expires
        else collected_date + timedelta(days=Rules.BLOOD_SHELF_LIFE_IN_DAYS)
    )
    blood_type_value = validate_blood_type(blood_type).value

    with connection_scope(conn) as connection:
        donor = connection.execute(
            "SELECT blood_type FROM donors WHERE id = ?",
            (donor_id,),
        ).fetchone()
        if donor is None:
            raise ValidationError(ErrorMessage.DONOR_NOT_FOUND.value, field="donor_id")
        if donor["blood_type"] != blood_type_value:
            raise ValidationError(
                ErrorMessage.BLOOD_TYPE_MISMATCH.value,
                field="blood_type",
            )

        if barcode is None:
            barcode = BloodUnit.make_barcode(_next_unit_number(connection))

        # Reuse the model for date, barcode and status validation. The ID is
        # irrelevant because this object is only a validator, not a row.
        BloodUnit(
            id=1,
            barcode=barcode,
            donor_id=donor_id,
            blood_type=blood_type_value,
            collected=collected_date,
            expires=expiry_date,
            status=BloodUnitStatus.AVAILABLE,
        )

        sql = """
            INSERT INTO blood_units (
                barcode, donor_id, blood_type, collected, expires, status
            ) VALUES (?, ?, ?, ?, ?, ?)
        """
        try:
            cursor = connection.execute(
                sql,
                (
                    barcode,
                    donor_id,
                    blood_type_value,
                    collected_date.isoformat(),
                    expiry_date.isoformat(),
                    _AVAILABLE,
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
    with connection_scope(conn) as connection:
        row = connection.execute(
            _UNIT_SELECT + " WHERE u.id = ?",
            (unit_id,),
        ).fetchone()
        return row_to_dict(row)


def get_unit_by_barcode(
    barcode: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Return one unit by barcode, or ``None``.

    This deliberately selects only the unit row; callers that need the donor
    name should use :func:`get_unit` or :func:`list_units`.
    """
    with connection_scope(conn) as connection:
        row = connection.execute(
            "SELECT * FROM blood_units WHERE barcode = ?",
            (barcode,),
        ).fetchone()
        return row_to_dict(row)


def next_unit_number(conn: sqlite3.Connection | None = None) -> int:
    """Return the next numeric barcode suffix.

    The value is ``max(existing suffix) + 1``; gaps left by deleted units are
    not reused. This keeps barcodes monotonic for the demo.
    """
    with connection_scope(conn) as connection:
        return _next_unit_number(connection)


def list_units(
    status: str | None = None,
    blood_type: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """List units with donor names, optionally filtered.

    Args:
        status: Optional lifecycle status (``available``, ``issued`` or
            ``expired``).
        blood_type: Optional exact ABO/RhD filter.
        conn: Optional caller-owned connection.

    Returns:
        Units ordered oldest collection first, then by ID (R5/FEFO).
    """
    sql = _UNIT_SELECT
    conditions: list[str] = []
    params: list[Any] = []

    if status:
        conditions.append("u.status = ?")
        params.append(_status_value(status))
    if blood_type:
        conditions.append("u.blood_type = ?")
        params.append(validate_blood_type(blood_type).value)

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)

    sql += " ORDER BY u.collected ASC, u.id ASC"

    with connection_scope(conn) as connection:
        rows = connection.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def valid_units(
    today: date | str | None = None,
    blood_type: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return usable units, oldest collection first (R5).

    A unit is usable when its status is ``available`` and ``expires >= today``.
    The expiry comparison is inclusive: a unit is still valid on its expiry
    date and becomes expired the following day.
    """
    today_date = parse_date(today) if today else date.today()

    sql = _UNIT_SELECT + " WHERE u.status = ? AND u.expires >= ?"
    params: list[Any] = [_AVAILABLE, today_date.isoformat()]

    if blood_type:
        sql += " AND u.blood_type = ?"
        params.append(validate_blood_type(blood_type).value)

    sql += " ORDER BY u.collected ASC, u.id ASC"

    with connection_scope(conn) as connection:
        rows = connection.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def stock_by_type(
    today: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, int]:
    """Return valid stock counts for all eight blood types.

    The result is zero-filled so the UI can render every blood group without
    special-casing missing rows.
    """
    today_date = parse_date(today) if today else date.today()

    with connection_scope(conn) as connection:
        rows = connection.execute(
            """
            SELECT blood_type, COUNT(*) AS count
            FROM blood_units
            WHERE status = ? AND expires >= ?
            GROUP BY blood_type
            """,
            (_AVAILABLE, today_date.isoformat()),
        ).fetchall()

    counts = {blood_type: 0 for blood_type in BLOOD_TYPE_VALUES}
    for row in rows:
        counts[str(row[0])] = int(row[1])
    return counts


def expiring_soon(
    days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
    today: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return valid units expiring within ``days`` days.

    The window is inclusive at both ends: units expiring today and units
    expiring exactly ``days`` from now are included. Expired units are excluded
    because the lower bound is today.
    """
    today_date = parse_date(today) if today else date.today()
    limit = (today_date + timedelta(days=days)).isoformat()

    sql = (
        _UNIT_SELECT
        + """
        WHERE u.status = ?
          AND u.expires >= ?
          AND u.expires <= ?
        ORDER BY u.expires ASC, u.id ASC
        """
    )

    with connection_scope(conn) as connection:
        rows = connection.execute(
            sql,
            (_AVAILABLE, today_date.isoformat(), limit),
        ).fetchall()
        return rows_to_dicts(rows)


def count_units(
    donor_id: int | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Count units, optionally for one donor."""
    with connection_scope(conn) as connection:
        if donor_id is None:
            row = connection.execute("SELECT COUNT(*) FROM blood_units").fetchone()
        else:
            row = connection.execute(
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
    """Mark available units past their expiry date as expired.

    Rows are updated, not deleted, so history and request links remain intact.
    Returns the number of units changed.
    """
    today_date = parse_date(today) if today else date.today()

    with connection_scope(conn) as connection:
        cursor = connection.execute(
            """
            UPDATE blood_units
            SET status = ?
            WHERE status = ? AND expires < ?
            """,
            (_EXPIRED, _AVAILABLE, today_date.isoformat()),
        )
        return cursor.rowcount


def mark_issued(
    unit_id: int,
    request_id: int,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Mark one available unit as issued.

    Returns ``False`` when the unit is missing or no longer available. Request
    issuing normally uses :func:`blood_bank.db.requests_repo.issue_units`, which
    updates several units and the request status in one transaction; this
    helper is for single-unit callers.
    """
    with connection_scope(conn) as connection:
        cursor = connection.execute(
            """
            UPDATE blood_units
            SET status = ?, request_id = ?, issued_at = date('now')
            WHERE id = ? AND status = ?
            """,
            (_ISSUED, request_id, unit_id, _AVAILABLE),
        )
        return cursor.rowcount > 0
