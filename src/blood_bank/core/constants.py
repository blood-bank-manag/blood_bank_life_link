"""
Writer: LifeLink Team

Shared domain primitives: enums, constants and small parsing helpers.

This module is the foundation of the layered architecture. It must not import
the UI, database or models; every other layer may import it. Keeping the
business vocabulary (blood types, rule limits, statuses) here gives the whole
project one source of truth.
"""

from datetime import date, datetime
from enum import IntEnum, StrEnum

from .exceptions import ValidationError
from .messages import ErrorMessage, error_message

__all__ = (
    "BLOOD_TYPES",
    "BLOOD_TYPE_VALUES",
    "HOSPITALS",
    "BloodType",
    "BloodUnitStatus",
    "RequestStatus",
    "Rules",
    "UserRole",
    "age_on",
    "parse_date",
    "validate_blood_type",
)


class BloodType(StrEnum):
    """The eight ABO/RhD blood types used by the blood bank."""

    A_POSITIVE = "A+"
    A_NEGATIVE = "A-"
    B_POSITIVE = "B+"
    B_NEGATIVE = "B-"
    AB_POSITIVE = "AB+"
    AB_NEGATIVE = "AB-"
    O_POSITIVE = "O+"
    O_NEGATIVE = "O-"


class Rules(IntEnum):
    """Medical and operational limits from the project plan.

    The comments map each value to the requirement it implements, so a number
    is never changed without checking the corresponding rule.
    """

    MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS = 90  # R1
    LESS_AGE_IN_YEARS = 18  # R4
    MAX_AGE_IN_YEARS = 65  # R4
    BLOOD_SHELF_LIFE_IN_DAYS = 35  # R2
    LESS_DONOR_WEIGHT_IN_KG = 50  # R4
    LOW_STOCK_THRESHOLD = 5  # R8
    EXPIRATION_WARNING_PERIOD_IN_DAYS = 3  # expiry warning window


class RequestStatus(StrEnum):
    """Lifecycle states of a hospital request."""

    PENDING = "pending"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class BloodUnitStatus(StrEnum):
    """Lifecycle states of a stored blood unit."""

    AVAILABLE = "available"
    EXPIRED = "expired"
    ISSUED = "issued"


class UserRole(StrEnum):
    """The three roles described in the project plan.

    Reserved for future role-based access control; the current desktop UI does
    not enforce roles yet.
    """

    LAB_TECHNICIAN = "lab technician"
    DONOR_COORDINATOR = "donor coordinator"
    HOSPITAL_NURSE = "hospital nurse"


# Hospital names referenced by the project plan; the demo seed uses a subset.
HOSPITALS: tuple[str, ...] = (
    "General Hospital",
    "City Hospital",
    "Nile Hospital",
    "University Hospital",
    "Children's Hospital",
)

# Canonical ordered list of the eight blood-type strings. UI widgets use this
# for combobox values; repositories use it to build zero-filled stock maps.
BLOOD_TYPE_VALUES: tuple[str, ...] = tuple(blood_type.value for blood_type in BloodType)

# Backwards-compatible alias kept for the existing UI and tests. New code
# should prefer BLOOD_TYPE_VALUES.
BLOOD_TYPES: tuple[str, ...] = BLOOD_TYPE_VALUES


def parse_date(value: str | date | datetime) -> date:
    """Parse a ``YYYY-MM-DD`` string, or normalise a date/datetime.

    Args:
        value: ISO date text (surrounding whitespace is ignored), a
            :class:`datetime.date`, or a :class:`datetime.datetime`.

    Returns:
        The corresponding :class:`datetime.date`.

    Raises:
        ValidationError: If ``value`` is not a valid ``YYYY-MM-DD`` date. The
            exception's ``field`` is ``"date"``.

    Examples:
        >>> parse_date("2026-01-15")
        datetime.date(2026, 1, 15)
        >>> parse_date(datetime(2026, 1, 15, 9, 30))
        datetime.date(2026, 1, 15)
    """
    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValidationError(ErrorMessage.DATE_FORMAT.value, field="date") from None


def validate_blood_type(value: str | BloodType) -> BloodType:
    """Return the matching :class:`BloodType`.

    The lookup is case-insensitive and ignores surrounding whitespace, so UI
    text such as ``" a+ "`` is accepted.

    Raises:
        ValidationError: If ``value`` is not one of the eight blood types. The
            exception's ``field`` is ``"blood_type"``.
    """
    if isinstance(value, BloodType):
        return value

    try:
        return BloodType(str(value).strip().upper())
    except ValueError:
        raise ValidationError(
            error_message(
                ErrorMessage.BAD_VALUE,
                field=f"blood type ({value})",
            ),
            field="blood_type",
        ) from None


def age_on(birth_date: date, on_date: date) -> int:
    """Return a person's age in whole calendar years on ``on_date``.

    Comparing the (month, day) pair instead of dividing elapsed days by 365
    avoids rounding errors around birthdays.
    """
    years = on_date.year - birth_date.year
    if (on_date.month, on_date.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years
