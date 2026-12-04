"""
Writer: LifeLink Team

BloodUnit domain model.
"""

import re
from datetime import date, timedelta
from typing import Any

from ..core import (
    BloodType,
    BloodUnitStatus,
    ErrorMessage,
    Rules,
    ValidationError,
    error_message,
    parse_date,
    validate_blood_type,
)


class BloodUnit:
    """A single collected unit of blood and its 35-day shelf life (R2)."""

    BARCODE_PATTERN = re.compile(r"^U-\d{3,}$")

    # --------------------------------------------------
    # Constructor
    # --------------------------------------------------

    def __init__(
        self,
        id: int,
        barcode: str,
        donor_id: int,
        blood_type: BloodType | str,
        collected: date | str,
        expires: date | str,
        status: BloodUnitStatus | str = BloodUnitStatus.AVAILABLE,
        request_id: int | None = None,
        donor_name: str | None = None,
    ) -> None:
        self.id = id
        self.barcode = barcode
        self.donor_id = donor_id
        self.blood_type = blood_type
        self.collected = collected
        self.expires = expires
        self.status = status
        self.request_id = request_id
        self.donor_name = donor_name

    # --------------------------------------------------
    # Identity
    # --------------------------------------------------

    @property
    def id(self) -> int:
        """Unique positive integer ID for this unit."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="id"),
                field="BloodUnit",
            )
        self._id = value

    @property
    def barcode(self) -> str:
        """Barcode in ``U-XXX`` format."""
        return self._barcode

    @barcode.setter
    def barcode(self, value: str) -> None:
        if not isinstance(value, str) or not self.BARCODE_PATTERN.fullmatch(value):
            raise ValidationError(
                "Barcode must be in the format 'U-XXX'.",
                field="BloodUnit",
            )
        self._barcode = value

    @property
    def donor_id(self) -> int:
        """ID of the donor who provided this unit."""
        return self._donor_id

    @donor_id.setter
    def donor_id(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="donor_id"),
                field="BloodUnit",
            )
        self._donor_id = value

    # --------------------------------------------------
    # Medical details
    # --------------------------------------------------

    @property
    def blood_type(self) -> BloodType:
        """ABO/RhD blood type of the unit."""
        return self._blood_type

    @blood_type.setter
    def blood_type(self, value: BloodType | str) -> None:
        self._blood_type = validate_blood_type(value)

    @property
    def collected(self) -> date:
        """Date the unit was collected."""
        return self._collected

    @collected.setter
    def collected(self, value: date | str) -> None:
        parsed = parse_date(value)
        if parsed > date.today():
            raise ValidationError(
                error_message(ErrorMessage.DATE_IN_FUTURE),
                field="BloodUnit",
            )
        self._collected = parsed

    @property
    def expires(self) -> date:
        """Date the unit expires."""
        return self._expires

    @expires.setter
    def expires(self, value: date | str) -> None:
        parsed = parse_date(value)
        if hasattr(self, "_collected") and parsed <= self._collected:
            raise ValidationError(
                error_message(ErrorMessage.INVALID_EXPIRY),
                field="BloodUnit",
            )
        self._expires = parsed

    @property
    def status(self) -> BloodUnitStatus:
        """Current unit status."""
        return self._status

    @status.setter
    def status(self, value: BloodUnitStatus | str) -> None:
        if isinstance(value, BloodUnitStatus):
            self._status = value
            return
        try:
            self._status = BloodUnitStatus(str(value))
        except ValueError:
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="status"),
                field="BloodUnit",
            ) from None

    @property
    def request_id(self) -> int | None:
        """Request this unit was issued for, or ``None``."""
        return self._request_id

    @request_id.setter
    def request_id(self, value: int | None) -> None:
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value <= 0
        ):
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="request_id"),
                field="BloodUnit",
            )
        self._request_id = value

    # --------------------------------------------------
    # Expiry rules
    # --------------------------------------------------

    def days_left(self, today: date | None = None) -> int:
        """Return the number of days until expiry (negative when expired)."""
        return (self.expires - (today or date.today())).days

    def is_expired(self, today: date | None = None) -> bool:
        """Return ``True`` when the unit is past its expiry date."""
        return (today or date.today()) > self.expires

    def is_expiring_soon(
        self,
        today: date | None = None,
        days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
    ) -> bool:
        """Return ``True`` when the unit expires within ``days`` days."""
        days_left = self.days_left(today)
        return 0 <= days_left <= days

    def update_status(self, today: date | None = None) -> None:
        """Mark an available unit as expired when its date has passed."""
        if self.status == BloodUnitStatus.AVAILABLE and self.is_expired(today):
            self.status = BloodUnitStatus.EXPIRED

    # --------------------------------------------------
    # Factories
    # --------------------------------------------------

    @classmethod
    def make_barcode(cls, number: int) -> str:
        """Build a barcode such as ``U-042``."""
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise ValidationError(
                "Invalid unit number. Expected a positive integer.",
                field="BloodUnit",
            )
        return f"U-{number:03d}"

    @classmethod
    def new(
        cls,
        id: int,
        barcode: str,
        donor_id: int,
        blood_type: BloodType | str,
        collected: date | str,
    ) -> "BloodUnit":
        """Create a new available unit with the 35-day expiry calculated."""
        collected_date = parse_date(collected)
        return cls(
            id=id,
            barcode=barcode,
            donor_id=donor_id,
            blood_type=blood_type,
            collected=collected_date,
            expires=collected_date + timedelta(days=Rules.BLOOD_SHELF_LIFE_IN_DAYS),
            status=BloodUnitStatus.AVAILABLE,
        )

    # --------------------------------------------------
    # Serialization
    # --------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BloodUnit":
        """Create a unit from a database row or JSON-style dictionary."""
        required = {
            "id",
            "barcode",
            "donor_id",
            "blood_type",
            "collected",
            "expires",
            "status",
        }
        missing = required - data.keys()
        if missing:
            raise ValidationError(
                f"Missing required fields: {', '.join(sorted(missing))}",
                field="BloodUnit",
            )

        unit = cls(
            id=data["id"],
            barcode=data["barcode"],
            donor_id=data["donor_id"],
            blood_type=data["blood_type"],
            collected=data["collected"],
            expires=data["expires"],
            status=data.get("status", BloodUnitStatus.AVAILABLE),
            request_id=data.get("request_id"),
            donor_name=data.get("donor_name"),
        )
        unit.update_status()
        return unit

    def to_dict(self) -> dict[str, Any]:
        """Serialize this unit for the data layer or JSON output."""
        return {
            "id": self.id,
            "barcode": self.barcode,
            "donor_id": self.donor_id,
            "blood_type": self.blood_type.value,
            "collected": self.collected.isoformat(),
            "expires": self.expires.isoformat(),
            "status": self.status.value,
            "request_id": self.request_id,
            "donor_name": self.donor_name,
        }
