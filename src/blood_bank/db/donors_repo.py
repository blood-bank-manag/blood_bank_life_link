"""
Database operations for the ``donors`` table.

This repository speaks plain dictionaries. Services convert rows into
:class:`~blood_bank.models.donor.Donor` objects and apply eligibility rules.
Keeping SQL here means the domain model stays independent of SQLite.

Every function accepts an optional ``conn``. When it is omitted the repository
owns the transaction; when it is supplied the caller (normally a service) owns
commit/rollback. See :mod:`blood_bank.db.connection` for the exact contract.
"""

import math
import sqlite3
from datetime import date, timedelta
from typing import Any

from ..core import (
    ErrorMessage,
    Rules,
    ValidationError,
    error_message,
    parse_date,
    validate_blood_type,
)
from ..models.donor import Donor
from .connection import connection_scope, row_to_dict, rows_to_dicts

__all__ = (
    "add_donor",
    "count_donors",
    "delete_donor",
    "eligible_donors",
    "get_donor",
    "list_donors",
    "search_donors",
    "update_donor",
    "update_last_donation",
)

# --------------------------------------------------------------------------
# INTERNAL HELPERS
# --------------------------------------------------------------------------


def _iso(value: str | date | None) -> str | None:
    """Convert an optional date into ISO text for SQLite.

    ``None`` and the empty string both mean "no date" for optional columns such
    as ``last_donation``.
    """
    if value is None or value == "":
        return None
    return parse_date(value).isoformat()


def _phone_error() -> str:
    """Return the shared duplicate-phone message."""
    return error_message(ErrorMessage.PHONE_ALREADY_REGISTERED)


def _units_error() -> str:
    """Return the shared "donor still has units" message."""
    return error_message(ErrorMessage.DONOR_HAS_BLOOD_UNITS)


def _coerce_weight(weight_kg: float) -> float:
    """Validate an edited weight and return it as a float.

    The model accepts any positive weight so historical rows remain readable;
    editing a donor is different because the new value must still satisfy R4.
    """
    if isinstance(weight_kg, bool):
        raise ValidationError(
            error_message(ErrorMessage.POSITIVE_NUMBER_REQUIRED, field="weight"),
            field="weight_kg",
        )

    try:
        weight = float(weight_kg)
    except (TypeError, ValueError):
        raise ValidationError(
            error_message(ErrorMessage.POSITIVE_NUMBER_REQUIRED, field="weight"),
            field="weight_kg",
        ) from None

    if not math.isfinite(weight) or weight <= 0:
        raise ValidationError(
            error_message(ErrorMessage.POSITIVE_NUMBER_REQUIRED, field="weight"),
            field="weight_kg",
        )
    if weight < Rules.LESS_DONOR_WEIGHT_IN_KG:
        raise ValidationError(
            error_message(ErrorMessage.DONOR_NOT_ELIGIBLE),
            field="weight_kg",
        )
    return weight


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

    Args:
        name: Donor's full name.
        blood_type: ABO/RhD type; normalized to its canonical uppercase form.
        birth_date: Date of birth.
        weight_kg: Weight in kilograms.
        phone: Phone number.
        last_donation: Optional previous donation date.
        conn: Optional caller-owned connection.

    Raises:
        ValidationError: For invalid fields or a duplicate phone number.
    """
    Donor.validate_registration(name, blood_type, birth_date, weight_kg, phone)
    blood_type_value = validate_blood_type(blood_type).value

    sql = """
        INSERT INTO donors (
            name, blood_type, birth_date, weight_kg, phone, last_donation
        ) VALUES (?, ?, ?, ?, ?, ?)
    """
    params = (
        str(name).strip(),
        blood_type_value,
        _iso(birth_date),
        float(weight_kg),
        str(phone).strip(),
        _iso(last_donation),
    )

    try:
        with connection_scope(conn) as connection:
            cursor = connection.execute(sql, params)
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
    """Return one donor as a dictionary, or ``None`` when it does not exist."""
    with connection_scope(conn) as connection:
        row = connection.execute(
            "SELECT * FROM donors WHERE id = ?",
            (donor_id,),
        ).fetchone()
        return row_to_dict(row)


def list_donors(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Return every donor ordered by ID."""
    with connection_scope(conn) as connection:
        rows = connection.execute("SELECT * FROM donors ORDER BY id").fetchall()
        return rows_to_dicts(rows)


def search_donors(
    text: str = "",
    blood_type: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Search donors by name or phone, optionally filtered by blood type.

    Args:
        text: Substring matched against ``name`` and ``phone``. Empty text
            matches every donor.
        blood_type: Optional exact ABO/RhD filter.
        conn: Optional caller-owned connection.

    Notes:
        The search is intentionally simple (``LIKE '%text%'``). It is not a
        full-text index; the demo dataset is small.
    """
    sql = "SELECT * FROM donors WHERE (name LIKE ? OR phone LIKE ?)"
    pattern = f"%{(text or '').strip()}%"
    params: list[Any] = [pattern, pattern]

    if blood_type:
        sql += " AND blood_type = ?"
        params.append(validate_blood_type(blood_type).value)

    sql += " ORDER BY name, id"

    with connection_scope(conn) as connection:
        rows = connection.execute(sql, params).fetchall()
        return rows_to_dicts(rows)


def eligible_donors(
    today: date | str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Return donors whose 90-day interval (R1) has passed.

    Age and weight (R4) are intentionally checked later, when a donation is
    actually recorded. A donor can be stored but temporarily ineligible.

    Args:
        today: Reference date; defaults to today.
        conn: Optional caller-owned connection.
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

    with connection_scope(conn) as connection:
        rows = connection.execute(sql, (cutoff,)).fetchall()
        return rows_to_dicts(rows)


def count_donors(conn: sqlite3.Connection | None = None) -> int:
    """Return the number of donors."""
    with connection_scope(conn) as connection:
        row = connection.execute("SELECT COUNT(*) FROM donors").fetchone()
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
    """Update only the supplied donor fields.

    Args:
        donor_id: Donor to update.
        phone: Optional new phone number.
        weight_kg: Optional new weight; must still satisfy R4.
        birth_date: Optional new birth date, which must be in the past.
        conn: Optional caller-owned connection.

    Returns:
        ``True`` when a row was updated, ``False`` when no fields were supplied.

    Raises:
        ValidationError: For an invalid field or a duplicate phone number.

    Notes:
        The unique constraint on ``donors.phone`` is the final authority for
        duplicates. Relying on it avoids a separate check-then-write race.
    """
    fields: list[str] = []
    params: list[Any] = []

    if phone is not None:
        phone_text = str(phone).strip()
        if not Donor.PHONE_PATTERN.fullmatch(phone_text):
            raise ValidationError(
                error_message(ErrorMessage.INVALID_PHONE),
                field="phone",
            )
        fields.append("phone = ?")
        params.append(phone_text)

    if weight_kg is not None:
        fields.append("weight_kg = ?")
        params.append(_coerce_weight(weight_kg))

    if birth_date is not None:
        parsed = parse_date(birth_date)
        if parsed >= date.today():
            raise ValidationError(
                error_message(ErrorMessage.BIRTH_DATE_IN_PAST),
                field="birth_date",
            )
        fields.append("birth_date = ?")
        params.append(parsed.isoformat())

    if not fields:
        return False

    params.append(donor_id)
    sql = f"UPDATE donors SET {', '.join(fields)} WHERE id = ?"

    try:
        with connection_scope(conn) as connection:
            cursor = connection.execute(sql, params)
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
    """Persist the donor's latest donation date.

    Used by the donation workflow. The caller is responsible for wrapping this
    and the unit insert in one transaction when ``conn`` is supplied.
    """
    with connection_scope(conn) as connection:
        cursor = connection.execute(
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
    """Delete a donor, refusing when blood units still reference them.

    The explicit count gives a friendly error before the foreign-key
    ``RESTRICT`` would fire; the ``IntegrityError`` handler covers races and
    direct schema-level enforcement.
    """
    try:
        with connection_scope(conn) as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM blood_units WHERE donor_id = ?",
                (donor_id,),
            ).fetchone()

            if row and row[0] > 0:
                raise ValidationError(_units_error())

            cursor = connection.execute("DELETE FROM donors WHERE id = ?", (donor_id,))
            return cursor.rowcount > 0
    except sqlite3.IntegrityError as exc:
        raise ValidationError(_units_error()) from exc
