"""
Writer: LifeLink Team

Hospital request domain model.
"""

from datetime import date
from typing import Any

from ..core import (
    BloodType,
    ErrorMessage,
    RequestStatus,
    ValidationError,
    error_message,
    parse_date,
    validate_blood_type,
)


class Request:
    """A hospital request for one or more units of a blood type."""

    MAX_UNITS = 20

    # --------------------------------------------------
    # Constructor
    # --------------------------------------------------

    def __init__(
        self,
        id: int,
        hospital: str,
        blood_type: BloodType | str,
        units: int,
        urgent: bool = False,
        status: RequestStatus | str = RequestStatus.PENDING,
        created_at: date | str | None = None,
        issued_count: int = 0,
    ) -> None:
        self.id = id
        self.hospital = hospital
        self.blood_type = blood_type
        self.units = units
        self.urgent = urgent
        self.status = status
        self.created_at = created_at or date.today()
        self.issued_count = issued_count

    # --------------------------------------------------
    # Identity and description
    # --------------------------------------------------

    @property
    def id(self) -> int:
        """Unique positive integer ID for this request."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="id"),
                field="Request",
            )
        self._id = value

    @property
    def hospital(self) -> str:
        """Hospital name."""
        return self._hospital

    @hospital.setter
    def hospital(self, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                error_message(ErrorMessage.FIELD_REQUIRED, field="hospital"),
                field="Request",
            )
        self._hospital = value.strip()

    @property
    def blood_type(self) -> BloodType:
        """Blood type needed by the hospital."""
        return self._blood_type

    @blood_type.setter
    def blood_type(self, value: BloodType | str) -> None:
        self._blood_type = validate_blood_type(value)

    @property
    def units(self) -> int:
        """Number of units requested."""
        return self._units

    @units.setter
    def units(self, value: int) -> None:
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 1
            or value > self.MAX_UNITS
        ):
            raise ValidationError(
                f"Units must be between 1 and {self.MAX_UNITS}.",
                field="Request",
            )
        self._units = value

    @property
    def urgent(self) -> bool:
        """Whether the request has emergency priority (R6)."""
        return self._urgent

    @urgent.setter
    def urgent(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise ValidationError("urgent must be a boolean.", field="Request")
        self._urgent = value

    @property
    def status(self) -> RequestStatus:
        """Current lifecycle status."""
        return self._status

    @status.setter
    def status(self, value: RequestStatus | str) -> None:
        if isinstance(value, RequestStatus):
            self._status = value
            return
        try:
            self._status = RequestStatus(str(value))
        except ValueError:
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="status"),
                field="Request",
            ) from None

    @property
    def created_at(self) -> date:
        """Date the request was created."""
        return self._created_at

    @created_at.setter
    def created_at(self, value: date | str) -> None:
        if isinstance(value, str) and len(value) > 10:
            value = value[:10]
        self._created_at = parse_date(value)

    @property
    def issued_count(self) -> int:
        """Number of units already issued to this request."""
        return self._issued_count

    @issued_count.setter
    def issued_count(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > self.units:
            raise ValidationError(
                error_message(ErrorMessage.BAD_VALUE, field="issued_count"),
                field="Request",
            )
        self._issued_count = value

    # --------------------------------------------------
    # Derived state
    # --------------------------------------------------

    @property
    def remaining(self) -> int:
        """Number of units still needed."""
        return self.units - self.issued_count

    @property
    def is_complete(self) -> bool:
        """Whether every requested unit has been issued."""
        return self.remaining <= 0

    @property
    def is_pending(self) -> bool:
        """Whether the request is still waiting for units."""
        return self.status == RequestStatus.PENDING

    # --------------------------------------------------
    # Form validation
    # --------------------------------------------------

    @classmethod
    def validate_fields(
        cls,
        hospital: str,
        blood_type: BloodType | str,
        units: int,
    ) -> list[str]:
        """Return human-readable validation errors for the request form."""
        errors: list[str] = []

        if not hospital or not str(hospital).strip():
            errors.append(error_message(ErrorMessage.FIELD_REQUIRED, field="hospital"))

        try:
            validate_blood_type(blood_type)
        except ValidationError:
            errors.append(ErrorMessage.INVALID_BLOOD_TYPE.value)

        try:
            units_value = int(units)
        except (TypeError, ValueError):
            units_value = 0

        if units_value < 1:
            errors.append("Units must be at least 1")
        elif units_value > cls.MAX_UNITS:
            errors.append(f"Units cannot exceed {cls.MAX_UNITS}")

        return errors

    # --------------------------------------------------
    # Serialization
    # --------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Request":
        """Create a request from a database row or JSON-style dictionary."""
        required = {
            "id",
            "hospital",
            "blood_type",
            "units",
            "urgent",
            "status",
            "created_at",
        }
        missing = required - data.keys()
        if missing:
            raise ValidationError(
                f"Missing required fields: {', '.join(sorted(missing))}",
                field="Request",
            )

        return cls(
            id=data["id"],
            hospital=data["hospital"],
            blood_type=data["blood_type"],
            units=data["units"],
            urgent=bool(data.get("urgent", False)),
            status=data.get("status", RequestStatus.PENDING),
            created_at=data.get("created_at") or date.today(),
            issued_count=int(data.get("issued_count") or 0),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this request for the data layer or JSON output."""
        return {
            "id": self.id,
            "hospital": self.hospital,
            "blood_type": self.blood_type.value,
            "units": self.units,
            "urgent": self.urgent,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "issued_count": self.issued_count,
            "remaining": self.remaining,
        }
