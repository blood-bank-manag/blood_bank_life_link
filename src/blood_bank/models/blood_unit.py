"""
Blood-unit domain model.

A :class:`BloodUnit` represents one collected bag of blood. The model owns:

* identity and barcode validation,
* the R2 shelf-life rule (35 days after collection),
* expiry helpers used by the stock and matching services,
* conversion to and from database-row dictionaries.

The model does not decide compatibility or issue units; those are service
concerns. It also does not write status changes back to SQLite. Services call
``update_status``/repository methods when they want to persist a change.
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
from ._validation import (
    optional_positive_int,
    parse_enum,
    raise_for_missing_fields,
    require_positive_int,
)

__all__ = ("BloodUnit",)

_REQUIRED_FIELDS = frozenset(
    {
        "id",
        "barcode",
        "donor_id",
        "blood_type",
        "collected",
        "expires",
        "status",
    }
)


class BloodUnit:
    """A single collected unit of blood and its lifecycle.

    Lifecycle: ``available`` -> ``issued`` or ``expired``. Issued units are
    linked to a request; expired units stay in the database for history but are
    excluded from valid stock by the repository queries.

    Attributes:
        id: Positive database ID.
        barcode: Human-readable identifier in ``U-XXX`` format.
        donor_id: ID of the donor who provided the unit.
        blood_type: ABO/RhD type of the unit.
        collected: Collection date; cannot be in the future.
        expires: Expiry date; must be after ``collected``.
        status: Current lifecycle state.
        request_id: Request the unit was issued for, or ``None``.
        donor_name: Optional display name supplied by repository joins.
    """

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
        """Create a validated blood unit.

        ``collected`` is assigned before ``expires`` so the cross-field date
        check runs during construction. Both setters also enforce the invariant
        when a unit is changed later.

        Raises:
            ValidationError: On the first invalid field.
        """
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
        self._id = require_positive_int(value, field="id", owner="BloodUnit")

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
        self._donor_id = require_positive_int(value, field="donor_id", owner="BloodUnit")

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

        # If expires was assigned first, keep the invariant in this direction
        # too. The constructor assigns collected first, so this branch is only
        # for later re-assignment.
        if hasattr(self, "_expires") and self._expires <= parsed:
            raise ValidationError(
                error_message(ErrorMessage.INVALID_EXPIRY),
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
        self._status = parse_enum(
            value,
            BloodUnitStatus,
            field="status",
            owner="BloodUnit",
        )

    @property
    def request_id(self) -> int | None:
        """Request this unit was issued for, or ``None``."""
        return self._request_id

    @request_id.setter
    def request_id(self, value: int | None) -> None:
        self._request_id = optional_positive_int(
            value,
            field="request_id",
            owner="BloodUnit",
        )

    # --------------------------------------------------
    # Expiry rules
    # --------------------------------------------------

    def days_left(self, today: date | None = None) -> int:
        """Return days until expiry; negative values mean already expired.

        Args:
            today: Reference date; defaults to today.
        """
        return (self.expires - (today or date.today())).days

    def is_expired(self, today: date | None = None) -> bool:
        """Return ``True`` when the unit is past its expiry date.

        A unit is still valid on its expiry date; it expires the following day.
        """
        return (today or date.today()) > self.expires

    def is_expiring_soon(
        self,
        today: date | None = None,
        days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
    ) -> bool:
        """Return ``True`` when the unit expires within ``days`` days.

        The window is inclusive: a unit expiring today or in exactly ``days``
        days counts as expiring soon.
        """
        days_left = self.days_left(today)
        return 0 <= days_left <= days

    def update_status(self, today: date | None = None) -> None:
        """Mark an available unit as expired when its date has passed.

        This changes the in-memory model only. The repository's ``mark_expired``
        performs the equivalent database update.
        """
        if self.status == BloodUnitStatus.AVAILABLE and self.is_expired(today):
            self.status = BloodUnitStatus.EXPIRED

    # --------------------------------------------------
    # Factories
    # --------------------------------------------------

    @classmethod
    def make_barcode(cls, number: int) -> str:
        """Build a barcode such as ``U-042`` from a positive integer.

        Raises:
            ValidationError: When ``number`` is not a positive integer.
        """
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
        """Create an available unit with the R2 expiry calculated.

        The expiry is ``collected + 35 days``; callers should use this factory
        instead of duplicating the shelf-life rule.
        """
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
        """Create a unit from a database row or JSON-style dictionary.

        The status is refreshed in memory after construction, so a stale
        ``available`` row whose expiry date has passed becomes ``expired`` in
        the model. The database row is not modified.

        Raises:
            ValidationError: When required keys are missing or a field is
                invalid.
        """
        raise_for_missing_fields(data, _REQUIRED_FIELDS, owner="BloodUnit")

        unit = cls(
            id=data["id"],
            barcode=data["barcode"],
            donor_id=data["donor_id"],
            blood_type=data["blood_type"],
            collected=data["collected"],
            expires=data["expires"],
            status=data["status"],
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
