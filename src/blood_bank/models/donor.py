"""
Writer: LifeLink Team

Donor domain model.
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


class Donor:
    """Represents a blood donor and all donor-level eligibility rules.

    The model owns field validation and the R1/R4 business rules, so both the
    database layer and the services can rely on one consistent definition.
    """

    # Egyptian and general local numbers: at least nine digits.
    PHONE_PATTERN = re.compile(r"^\d{9,}$")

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

        Args:
            id: Positive integer primary key.
            name: Donor's full name.
            blood_type: One of the eight ABO/RhD values.
            birth_date: Date of birth in the past.
            weight_kg: Positive weight in kilograms.
            phone: At least nine digits.
            last_donation: Optional previous donation date.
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
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="id"),
                field="Donor",
            )
        self._id = value

    @property
    def name(self) -> str:
        """Donor's full name, stripped of surrounding whitespace."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                error_message(ErrorMessage.FIELD_REQUIRED, field="name"),
                field="Donor",
            )

        allowed = all(char.isalpha() or char.isspace() or char in {"-", "'", "."} for char in value)
        if not allowed:
            raise ValidationError(
                "Name must contain only letters, spaces, hyphens or apostrophes",
                field="Donor",
            )

        self._name = value.strip()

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
                "Birth date must be in the past",
                field="Donor",
            )
        self._birth_date = parsed

    @property
    def weight_kg(self) -> float:
        """Donor's weight in kilograms."""
        return self._weight_kg

    @weight_kg.setter
    def weight_kg(self, value: float) -> None:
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
        """Validate the registration form before inserting a donor.

        Unlike the raw model, registration also enforces the minimum age and
        weight (R4), because a new donor must be eligible when registered.

        Raises:
            ValidationError: On the first invalid field.
        """
        # Build a temporary model to reuse the field-level validation.
        temp = cls(
            id=1,
            name=name,
            blood_type=blood_type,
            birth_date=birth_date,
            weight_kg=weight_kg,
            phone=phone,
        )

        age = temp.age()
        if age < Rules.LESS_AGE_IN_YEARS or age > Rules.MAX_AGE_IN_YEARS:
            raise ValidationError(
                error_message(ErrorMessage.DONOR_NOT_ELIGIBLE),
                field="Donor",
            )

        if temp.weight_kg < Rules.LESS_DONOR_WEIGHT_IN_KG:
            raise ValidationError(
                error_message(ErrorMessage.DONOR_NOT_ELIGIBLE),
                field="Donor",
            )

    # --------------------------------------------------
    # Business rules
    # --------------------------------------------------

    def age(self, on_date: date | None = None) -> int:
        """Return the donor's age on ``on_date`` (defaults to today)."""
        return age_on(self.birth_date, on_date or date.today())

    def days_since_last_donation(self, on_date: date | None = None) -> int | None:
        """Return days since the last donation, or ``None`` if never donated."""
        if self.last_donation is None:
            return None
        return ((on_date or date.today()) - self.last_donation).days

    def ineligibility_reasons(self, on_date: date | None = None) -> list[str]:
        """Return every rule the donor currently violates.

        R1 is reported first, then one combined R4 message for age/weight.
        """
        on_date = on_date or date.today()
        reasons: list[str] = []

        days = self.days_since_last_donation(on_date)
        if days is not None and days < Rules.MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS:
            reasons.append(ErrorMessage.DONATED_LESS_THAN_90_DAYS_AGO.value)

        age = self.age(on_date)
        underweight = self.weight_kg < Rules.LESS_DONOR_WEIGHT_IN_KG
        if age < Rules.LESS_AGE_IN_YEARS or age > Rules.MAX_AGE_IN_YEARS or underweight:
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
        """Raise ``ValidationError`` when the donor may not donate."""
        reasons = self.ineligibility_reasons(on_date)
        if reasons:
            raise ValidationError(", ".join(reasons), field="Donor")

    # --------------------------------------------------
    # Serialization
    # --------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Donor":
        """Create a Donor from a database row or JSON-style dictionary."""
        required = {"id", "name", "blood_type", "birth_date", "weight_kg", "phone"}
        missing = required - data.keys()
        if missing:
            raise ValidationError(
                f"Missing required fields: {', '.join(sorted(missing))}",
                field="Donor",
            )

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
