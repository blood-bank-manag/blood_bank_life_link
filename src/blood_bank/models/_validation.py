"""
Internal validation helpers shared by the domain models.

The models expose domain-specific properties, but several checks are the same
everywhere: positive integer IDs, enum values, non-empty text and required
dictionary keys. Keeping those checks here means the error wording and the
``ValidationError.field`` contract stay consistent.

This module is private (the leading underscore). Import the public models from
``blood_bank.models`` instead.
"""

from collections.abc import Mapping, Set
from enum import StrEnum
from typing import Any, TypeVar

from ..core import ErrorMessage, ValidationError, error_message

EnumT = TypeVar("EnumT", bound=StrEnum)


def require_positive_int(value: object, *, field: str, owner: str) -> int:
    """Return ``value`` as a positive integer or raise ``ValidationError``.

    ``bool`` is rejected explicitly because ``True`` and ``False`` are
    integers in Python, but they are not valid database IDs.

    Args:
        value: Candidate ID.
        field: Field name used in the error message (for example ``"id"``).
        owner: Model name stored in ``ValidationError.field``.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(
            error_message(ErrorMessage.BAD_VALUE, field=field),
            field=owner,
        )
    return value


def optional_positive_int(value: object, *, field: str, owner: str) -> int | None:
    """Return ``None`` or a positive integer, using the same rules as IDs."""
    if value is None:
        return None
    return require_positive_int(value, field=field, owner=owner)


def require_non_empty_text(value: object, *, field: str, owner: str) -> str:
    """Return stripped text, or raise when the value is missing or blank."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(
            error_message(ErrorMessage.FIELD_REQUIRED, field=field),
            field=owner,
        )
    return value.strip()


def require_bool(value: object, *, field: str, owner: str) -> bool:
    """Return a real ``bool``; truthy/falsy non-booleans are rejected."""
    if not isinstance(value, bool):
        raise ValidationError(f"{field} must be a boolean.", field=owner)
    return value


def parse_enum(value: object, enum_type: type[EnumT], *, field: str, owner: str) -> EnumT:
    """Return an enum member, accepting an existing member or its string value.

    This is used for status fields so an unknown string cannot enter the
    system silently.
    """
    if isinstance(value, enum_type):
        return value

    try:
        return enum_type(str(value))
    except ValueError:
        raise ValidationError(
            error_message(ErrorMessage.BAD_VALUE, field=field),
            field=owner,
        ) from None


def raise_for_missing_fields(data: Mapping[str, Any], required: Set[str], *, owner: str) -> None:
    """Raise when a database row or serialized dictionary lacks required keys."""
    missing = required - data.keys()
    if missing:
        raise ValidationError(
            f"Missing required fields: {', '.join(sorted(missing))}",
            field=owner,
        )
