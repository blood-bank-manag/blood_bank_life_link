"""
Writer: LifeLink Team

Shared constants, enums and small parsing helpers.

Nothing in this module imports the UI, database or models, which keeps it a
safe foundation for every other layer.
"""

from datetime import date, datetime
from enum import IntEnum, StrEnum

from .exceptions import ValidationError
from .messages import ErrorMessage, error_message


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
    """Medical and operational limits from the project plan."""

    MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS = 90
    LESS_AGE_IN_YEARS = 18
    MAX_AGE_IN_YEARS = 65
    BLOOD_SHELF_LIFE_IN_DAYS = 35
    LESS_DONOR_WEIGHT_IN_KG = 50
    LOW_STOCK_THRESHOLD = 5
    EXPIRATION_WARNING_PERIOD_IN_DAYS = 3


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
    """The three user roles described in the project plan."""

    LAB_TECHNICIAN = "lab technician"
    DONOR_COORDINATOR = "donor coordinator"
    HOSPITAL_NURSE = "hospital nurse"


HOSPITALS: tuple[str, ...] = (
    "General Hospital",
    "City Hospital",
    "Nile Hospital",
    "University Hospital",
    "Children's Hospital",
)

BLOOD_TYPE_VALUES: tuple[str, ...] = tuple(blood_type.value for blood_type in BloodType)

# Convenient aliases used by the UI and seed data.
BLOOD_TYPES = BLOOD_TYPE_VALUES


def parse_date(value: str | date | datetime) -> date:
    """Parse a ``YYYY-MM-DD`` value (or a date/datetime) into a date.

    Raises:
        ValidationError: When the value is not a valid date string.
    """
    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValidationError(ErrorMessage.DATE_FORMAT, field="date") from None


def validate_blood_type(value: str | BloodType) -> BloodType:
    """Return the matching :class:`BloodType` or raise ``ValidationError``."""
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
    """Return a person's age on ``on_date`` using calendar years."""
    years = on_date.year - birth_date.year
    if (on_date.month, on_date.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years
