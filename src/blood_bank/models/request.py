"""
Hospital-request domain model.

A :class:`Request` captures what a hospital needs and how many units have been
issued. The model owns:

* field validation, including the 1–``MAX_UNITS`` request cap,
* lifecycle status parsing,
* derived state (``remaining``, ``is_complete``, ``is_pending``),
* form-level validation and database-row serialization.

The model does not decide blood compatibility or choose units; those are
service concerns. ``issued_count`` is supplied by the repository because the
database derives it from the units linked to the request.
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
from ._validation import (
    parse_enum,
    raise_for_missing_fields,
    require_bool,
    require_non_empty_text,
    require_positive_int,
)

__all__ = ("Request",)

_REQUIRED_FIELDS = frozenset(
    {
        "id",
        "hospital",
        "blood_type",
        "units",
        "urgent",
        "status",
        "created_at",
    }
)


class Request:
    """A hospital request for one or more units of a blood type.

    Lifecycle: ``pending`` -> ``fulfilled`` or ``pending`` -> ``cancelled``.
    A partially issued request stays ``pending``; the service layer updates the
    status after each issuing transaction.

    Attributes:
        id: Positive database ID.
        hospital: Requesting hospital; stored without surrounding whitespace.
        blood_type: ABO/RhD type needed by the hospital.
        units: Number of units requested, between 1 and ``MAX_UNITS``.
        urgent: Whether the request has emergency priority (R6).
        status: Current lifecycle state.
        created_at: Date the request was created.
        issued_count: Number of units already issued; never exceeds ``units``.
    """

    # Application-level guard rail, not a medical rule. It keeps a single
    # request from exhausting the demo dataset or the UI.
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
        """Create a validated request.

        Args:
            id: Positive integer primary key.
            hospital: Requesting hospital.
            blood_type: One of the eight ABO/RhD values.
            units: Number of units requested (1–``MAX_UNITS``).
            urgent: Emergency priority flag (R6).
            status: Initial lifecycle state.
            created_at: Creation date; defaults to today.
            issued_count: Units already issued; defaults to zero.

        Raises:
            ValidationError: On the first invalid field.
        """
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
        self._id = require_positive_int(value, field="id", owner="Request")

    @property
    def hospital(self) -> str:
        """Hospital name."""
        return self._hospital

    @hospital.setter
    def hospital(self, value: str) -> None:
        self._hospital = require_non_empty_text(value, field="hospital", owner="Request")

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
        self._urgent = require_bool(value, field="urgent", owner="Request")

    @property
    def status(self) -> RequestStatus:
        """Current lifecycle status."""
        return self._status

    @status.setter
    def status(self, value: RequestStatus | str) -> None:
        self._status = parse_enum(
            value,
            RequestStatus,
            field="status",
            owner="Request",
        )

    @property
    def created_at(self) -> date:
        """Date the request was created."""
        return self._created_at

    @created_at.setter
    def created_at(self, value: date | str) -> None:
        # SQLite may return a full timestamp even though the application only
        # needs the date. Keep the date part; parse_date handles date objects
        # and YYYY-MM-DD strings.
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
        """Return human-readable validation errors for the request form.

        This is the non-raising counterpart to the property setters, used by
        the UI and by the repository before inserting a row. An empty list
        means the values are acceptable.

        Args:
            hospital: Requesting hospital.
            blood_type: Requested ABO/RhD type.
            units: Requested unit count.

        Returns:
            A list of user-facing error strings; empty when valid.
        """
        errors: list[str] = []

        if not hospital or not str(hospital).strip():
            errors.append(error_message(ErrorMessage.FIELD_REQUIRED, field="hospital"))

        try:
            validate_blood_type(blood_type)
        except ValidationError:
            errors.append(ErrorMessage.INVALID_BLOOD_TYPE.value)

        # bool is an int subclass, but True/False are not meaningful counts.
        if isinstance(units, bool):
            units_value = 0
        else:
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
        """Create a request from a database row or JSON-style dictionary.

        ``issued_count`` is optional because the mock layer and some callers
        construct requests before any units are issued.

        Raises:
            ValidationError: When required keys are missing or a field is
                invalid.
        """
        raise_for_missing_fields(data, _REQUIRED_FIELDS, owner="Request")

        return cls(
            id=data["id"],
            hospital=data["hospital"],
            blood_type=data["blood_type"],
            units=data["units"],
            urgent=bool(data["urgent"]),  # SQLite stores 0/1.
            status=data["status"],
            created_at=data["created_at"] or date.today(),
            issued_count=int(data.get("issued_count") or 0),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this request for the data layer or JSON output.

        ``remaining`` is included for convenience; it is derived, not stored.
        """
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
