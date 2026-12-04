"""
Writer: LifeLink Team

Every database operation on the ``donors`` table.

The repository speaks dictionaries. Services turn those dictionaries into
model objects and apply the business rules.
"""

import sqlite3
from datetime import date, timedelta
from typing import Any

from ..core import (
    ErrorMessage,
    Rules,
    ValidationError,
    error_message,
    parse_date,
)
from ..models.donor import Donor
from .connection import connection_scope, row_to_dict, rows_to_dicts

# --------------------------------------------------------------------------
# INTERNAL HELPERS
# --------------------------------------------------------------------------


def _iso(value: str | date | None) -> str | None:
    """Convert a date or date string into ISO text."""
    if value is None or value == "":
        return None
    return parse_date(value).isoformat()


def _phone_error() -> str:
    return error_message(ErrorMessage.PHONE_ALREADY_REGISTERED)


def _units_error() -> str:
    return error_message(ErrorMessage.DONOR_HAS_BLOOD_UNITS)


# --------------------------------------------------------------------------
# CREATE
# --------------------------------------------------------------------------


def add_donor(
    name: str,
    blood_type: str,
    birth_date: date | str,
    weight_kg: float,
    phone: str,
    last_donation: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Insert a validated donor and return the new ID.

    Raises:
        ValidationError: For invalid fields or a duplicate phone number.
    """
    Donor.validate_registration(name, blood_type, birth_date, weight_kg, phone)

    sql = """
        INSERT INTO donors (
            name, blood_type, birth_date, weight_kg, phone, last_donation
        ) VALUES (?, ?, ?, ?, ?, ?)
    """
    params = (
        str(name).strip(),
        str(blood_type),
        _iso(birth_date),
        float(weight_kg),
        str(phone).strip(),
        _iso(last_donation),
    )

    try:
        with connection_scope(conn) as c:
            cursor = c.execute(sql, params)
            return cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        if "phone" in str(exc).lower():
            raise ValidationError(_phone_error(), field="phone") from exc
        raise


# --------------------------------------------------------------------------
# READ
# --------------------------------------------------------------------------


def get_donor(
    donor_id: int,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Return one donor or ``None``."""
    with connection_scope(conn) as c:
        row = c.execute("SELECT * FROM donors WHERE id = ?", (donor_id,)).fetchone()
        return row_to_dict(row)


def list_donors(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Return every donor ordered by ID."""
    with connection_scope(conn) as c:
        rows = c.execute("SELECT * FROM donors ORDER BY id").fetchall()
        return rows_to_dicts(rows)


def search_donors(
    text: str = "",
    blood_type: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Search donors by name or phone, optionally filtered by blood type."""
    sql = "SELECT * FROM donors WHERE (name LIKE ? OR phone LIKE ?)"
    pattern = f"%{(text or '').strip()}%"
    params: list[Any] = [pattern, pattern]

    if blood_type:
        sql += " AND blood_type = ?"
        params.append(str(blood_type))

    sql += " ORDER BY name, id"

    with connection_scope(conn) as c:
        rows = c.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def eligible_donors(
    today: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return donors whose 90-day interval (R1) has passed.

    Age and weight (R4) are intentionally checked by the logic tier when a
    donation is actually recorded.
    """
    today_date = parse_date(today) if today else date.today()
    cutoff = (
        today_date - timedelta(days=Rules.MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS)
    ).isoformat()

    sql = """
        SELECT * FROM donors
        WHERE last_donation IS NULL OR last_donation <= ?
        ORDER BY id
    """

    with connection_scope(conn) as c:
        rows = c.execute(sql, (cutoff,)).fetchall()
        return rows_to_dicts(rows)


def count_donors(conn: sqlite3.Connection | None = None) -> int:
    """Return the number of donors."""
    with connection_scope(conn) as c:
        row = c.execute("SELECT COUNT(*) FROM donors").fetchone()
        return int(row[0])


# --------------------------------------------------------------------------
# UPDATE
# --------------------------------------------------------------------------


def update_donor(
    donor_id: int,
    phone: str | None = None,
    weight_kg: float | None = None,
    birth_date: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Update only the supplied donor fields. Returns ``True`` when changed."""
    fields: list[str] = []
    params: list[Any] = []

    if phone is not None:
        phone_text = str(phone).strip()
        if not Donor.PHONE_PATTERN.fullmatch(phone_text):
            raise ValidationError(
                error_message(ErrorMessage.INVALID_PHONE),
                field="phone",
            )

        with connection_scope(conn) as c:
            existing = c.execute(
                "SELECT id FROM donors WHERE phone = ? AND id != ?",
                (phone_text, donor_id),
            ).fetchone()
        if existing:
            raise ValidationError(_phone_error(), field="phone")

        fields.append("phone = ?")
        params.append(phone_text)

    if weight_kg is not None:
        try:
            weight = float(weight_kg)
        except (TypeError, ValueError):
            raise ValidationError(
                error_message(ErrorMessage.POSITIVE_NUMBER_REQUIRED, field="weight"),
                field="weight_kg",
            ) from None
        if weight <= 0:
            raise ValidationError(
                error_message(ErrorMessage.POSITIVE_NUMBER_REQUIRED, field="weight"),
                field="weight_kg",
            )
        if weight < Rules.LESS_DONOR_WEIGHT_IN_KG:
            raise ValidationError(
                error_message(ErrorMessage.DONOR_NOT_ELIGIBLE),
                field="weight_kg",
            )
        fields.append("weight_kg = ?")
        params.append(weight)

    if birth_date is not None:
        parsed = parse_date(birth_date)
        if parsed >= date.today():
            raise ValidationError(
                "Birth date must be in the past",
                field="birth_date",
            )
        fields.append("birth_date = ?")
        params.append(parsed.isoformat())

    if not fields:
        return False

    params.append(donor_id)
    sql = f"UPDATE donors SET {', '.join(fields)} WHERE id = ?"

    try:
        with connection_scope(conn) as c:
            cursor = c.execute(sql, params)
            return cursor.rowcount > 0
    except sqlite3.IntegrityError as exc:
        if "phone" in str(exc).lower():
            raise ValidationError(_phone_error(), field="phone") from exc
        raise


def update_last_donation(
    donor_id: int,
    donation_date: date | str,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Persist the donor's latest donation date."""
    with connection_scope(conn) as c:
        cursor = c.execute(
            "UPDATE donors SET last_donation = ? WHERE id = ?",
            (_iso(donation_date), donor_id),
        )
        return cursor.rowcount > 0


# --------------------------------------------------------------------------
# DELETE
# --------------------------------------------------------------------------


def delete_donor(
    donor_id: int,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Delete a donor, refusing when blood units still reference them."""
    try:
        with connection_scope(conn) as c:
            row = c.execute(
                "SELECT COUNT(*) FROM blood_units WHERE donor_id = ?",
                (donor_id,),
            ).fetchone()

            if row and row[0] > 0:
                raise ValidationError(_units_error())

            cursor = c.execute("DELETE FROM donors WHERE id = ?", (donor_id,))
            return cursor.rowcount > 0
    except sqlite3.IntegrityError as exc:
        raise ValidationError(_units_error()) from exc


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    from .connection import init_db, set_db_path

    set_db_path(":memory:")
    init_db()
    new_id = add_donor("Karim M", "O-", "1995-03-15", 78, "01000000001")
    print("created donor", new_id, get_donor(new_id))
    print("eligible", eligible_donors())
