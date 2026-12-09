"""
Donor domain model.

A :class:`Donor` is the person-level record. The model owns:

* field validation (name, blood type, birth date, weight and phone),
* R1 eligibility (the 90-day interval between donations),
* R4 eligibility (age 18–65 and weight at least 50 kg),
* conversion to and from database-row dictionaries.

The model deliberately has no SQLite, service or tkinter imports. Repositories
pass plain dictionaries to :meth:`Donor.from_dict`; services ask the model for
eligibility decisions. That keeps the rules testable without a database or UI.
"""

import math
import re
from datetime import date
from typing import Any

from ..core import (
    BloodType,
    ErrorMessage,
    Rules,
    ValidationError,
    age_on,
    error_message,
    parse_date,
    validate_blood_type,
)
from ._validation import (
    raise_for_missing_fields,
    require_non_empty_text,
    require_positive_int,
)

__all__ = ("Donor",)

_REQUIRED_FIELDS = frozenset(
    {
        "id",
        "name",
        "blood_type",
        "birth_date",
        "weight_kg",
        "phone",
    }
)


class Donor:
    """A blood donor and the donor-level eligibility rules.

    A donor is valid when every field passes its setter. Eligibility is a
    separate question: a stored donor may be temporarily ineligible because of
    R1 (recent donation) or R4 (age/weight). This distinction is intentional:
    the demo data includes an underweight donor so the UI can demonstrate an
    R4 rejection at donation time.

    Attributes:
        id: Positive database ID.
        name: Full name, stored without surrounding whitespace.
        blood_type: One of the eight ABO/RhD values.
        birth_date: Date of birth; must be in the past.
        weight_kg: Positive weight in kilograms.
        phone: At least nine digits.
        last_donation: Date of the previous donation, or ``None``.
    """

    # Local/Egyptian numbers: at least nine digits, no spaces or "+".
    PHONE_PATTERN = re.compile(r"^\d{9,}$")

    # Letters are handled by str.isalpha(); these are the allowed non-letters.
    NAME_ALLOWED_PUNCTUATION = frozenset("-.'")

    # --------------------------------------------------
    # Constructor
    # --------------------------------------------------

    def __init__(
        self,
        id: int,
        name: str,
        blood_type: BloodType | str,
        birth_date: date | str,
        weight_kg: float,
        phone: str,
        last_donation: date | str | None = None,
    ) -> None:
        """Create a validated donor.

        Every assignment goes through a property setter, so the same checks
        apply whether the donor comes from a form, a database row or a test.

        Args:
            id: Positive integer primary key.
            name: Donor's full name.
            blood_type: One of the eight ABO/RhD values.
            birth_date: Date of birth in the past.
            weight_kg: Positive weight in kilograms.
            phone: At least nine digits.
            last_donation: Optional previous donation date.

        Raises:
            ValidationError: On the first invalid field.
        """
        self.id = id
        self.name = name
        self.blood_type = blood_type
        self.birth_date = birth_date
        self.weight_kg = weight_kg
        self.phone = phone
        self.last_donation = last_donation

    # --------------------------------------------------
    # Identity
    # --------------------------------------------------

    @property
    def id(self) -> int:
        """Unique positive integer ID for this donor."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        self._id = require_positive_int(value, field="id", owner="Donor")

    @property
    def name(self) -> str:
        """Donor's full name, stripped of surrounding whitespace."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        text = require_non_empty_text(value, field="name", owner="Donor")

        allowed = all(
            char.isalpha() or char.isspace() or char in self.NAME_ALLOWED_PUNCTUATION
            for char in text
        )
        if not allowed:
            raise ValidationError(
                "Name must contain only letters, spaces, hyphens, apostrophes or dots",
                field="Donor",
            )

        self._name = text

    # --------------------------------------------------
    # Medical details
    # --------------------------------------------------

    @property
    def blood_type(self) -> BloodType:
        """The donor's ABO/RhD blood type."""
        return self._blood_type

    @blood_type.setter
    def blood_type(self, value: BloodType | str) -> None:
        self._blood_type = validate_blood_type(value)

    @property
    def birth_date(self) -> date:
        """The donor's date of birth."""
        return self._birth_date

    @birth_date.setter
    def birth_date(self, value: date | str) -> None:
        parsed = parse_date(value)
        if parsed >= date.today():
            raise ValidationError(
                error_message(ErrorMessage.BIRTH_DATE_IN_PAST),
                field="Donor",
            )
        self._birth_date = parsed

    @property
    def weight_kg(self) -> float:
        """Donor's weight in kilograms."""
        return self._weight_kg

    @weight_kg.setter
    def weight_kg(self, value: float) -> None:
        # The model accepts any positive weight so existing records can be
        # represented. The 50 kg minimum is an eligibility rule (R4), checked
        # by validate_registration() and by the donation workflow.
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValidationError(
                error_message(ErrorMessage.POSITIVE_NUMBER_REQUIRED, field="weight"),
                field="Donor",
            )
        self._weight_kg = float(value)

    @property
    def phone(self) -> str:
        """Donor's phone number."""
        return self._phone

    @phone.setter
    def phone(self, value: str) -> None:
        # ``str`` keeps the setter tolerant of numeric input from older callers;
        # the pattern then rejects anything that is not at least nine digits.
        text = "" if value is None else str(value).strip()
        if not self.PHONE_PATTERN.fullmatch(text):
            raise ValidationError(
                error_message(ErrorMessage.INVALID_PHONE),
                field="Donor",
            )
        self._phone = text

    @property
    def last_donation(self) -> date | None:
        """Date of the donor's last donation, or ``None``."""
        return self._last_donation

    @last_donation.setter
    def last_donation(self, value: date | str | None) -> None:
        # Empty strings come from optional form fields and mean "never donated".
        if value is None or value == "":
            self._last_donation = None
            return

        parsed = parse_date(value)
        if parsed > date.today():
            raise ValidationError(
                error_message(ErrorMessage.DATE_IN_FUTURE),
                field="Donor",
            )
        self._last_donation = parsed

    # --------------------------------------------------
    # Registration validation
    # --------------------------------------------------

    @classmethod
    def validate_registration(
        cls,
        name: str,
        blood_type: BloodType | str,
        birth_date: date | str,
        weight_kg: float,
        phone: str,
    ) -> None:
        """Validate the registration form before inserting a new donor.

        Registration enforces R4 (age and weight) because a new donor must be
        eligible when registered. It does not check R1: a donor being
        registered has no previous donation in the system.

        Args:
            name: Donor's full name.
            blood_type: One of the eight ABO/RhD values.
            birth_date: Date of birth in the past.
            weight_kg: Weight in kilograms.
            phone: At least nine digits.

        Raises:
            ValidationError: On the first invalid field or an R4 failure.
        """
        # Build a temporary model to reuse all field-level validation.
        temp = cls(
            id=1,
            name=name,
            blood_type=blood_type,
            birth_date=birth_date,
            weight_kg=weight_kg,
            phone=phone,
        )

        if not temp._passes_r4(date.today()):
            raise ValidationError(
                error_message(ErrorMessage.DONOR_NOT_ELIGIBLE),
                field="Donor",
            )

    # --------------------------------------------------
    # Business rules
    # --------------------------------------------------

    def age(self, on_date: date | None = None) -> int:
        """Return the donor's age in whole calendar years on ``on_date``.

        Args:
            on_date: Reference date; defaults to today.
        """
        return age_on(self.birth_date, on_date or date.today())

    def days_since_last_donation(self, on_date: date | None = None) -> int | None:
        """Return days since the last donation, or ``None`` if never donated.

        Args:
            on_date: Reference date; defaults to today.
        """
        if self.last_donation is None:
            return None
        return ((on_date or date.today()) - self.last_donation).days

    def _passes_r4(self, on_date: date) -> bool:
        """Return whether the donor meets the R4 age and weight limits."""
        age = self.age(on_date)
        return (
            Rules.LESS_AGE_IN_YEARS <= age <= Rules.MAX_AGE_IN_YEARS
            and self.weight_kg >= Rules.LESS_DONOR_WEIGHT_IN_KG
        )

    def ineligibility_reasons(self, on_date: date | None = None) -> list[str]:
        """Return every rule the donor violates on ``on_date``.

        R1 is reported first, then one combined R4 message for age/weight.
        An empty list means the donor may donate.

        Args:
            on_date: Reference date; defaults to today.
        """
        on_date = on_date or date.today()
        reasons: list[str] = []

        days = self.days_since_last_donation(on_date)
        if days is not None and days < Rules.MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS:
            reasons.append(ErrorMessage.DONATED_LESS_THAN_90_DAYS_AGO.value)

        if not self._passes_r4(on_date):
            reasons.append(ErrorMessage.DONOR_NOT_ELIGIBLE.value)

        return reasons

    def is_eligible(self, on_date: date | None = None) -> bool:
        """Return ``True`` when the donor has no ineligibility reasons."""
        return not self.ineligibility_reasons(on_date)

    def check_can_donate(self, on_date: date | None = None) -> tuple[bool, list[str]]:
        """Return ``(eligible, reasons)`` without raising."""
        reasons = self.ineligibility_reasons(on_date)
        return not reasons, reasons

    def validate_can_donate(self, on_date: date | None = None) -> None:
        """Raise ``ValidationError`` when the donor may not donate.

        Raises:
            ValidationError: With all reasons joined into one message.
        """
        reasons = self.ineligibility_reasons(on_date)
        if reasons:
            raise ValidationError(", ".join(reasons), field="Donor")

    # --------------------------------------------------
    # Serialization
    # --------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Donor":
        """Create a donor from a database row or JSON-style dictionary.

        Raises:
            ValidationError: When required keys are missing or a field is
                invalid.
        """
        raise_for_missing_fields(data, _REQUIRED_FIELDS, owner="Donor")

        return cls(
            id=data["id"],
            name=data["name"],
            blood_type=data["blood_type"],
            birth_date=data["birth_date"],
            weight_kg=data["weight_kg"],
            phone=data["phone"],
            last_donation=data.get("last_donation"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this donor, converting dates and enums to primitives."""
        return {
            "id": self.id,
            "name": self.name,
            "blood_type": self.blood_type.value,
            "birth_date": self.birth_date.isoformat(),
            "weight_kg": self.weight_kg,
            "phone": self.phone,
            "last_donation": (
                self.last_donation.isoformat() if self.last_donation is not None else None
            ),
        }
