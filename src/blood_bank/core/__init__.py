"""
Writer: LifeLink Team

Public API of the shared ``core`` package.

Import domain primitives from this package root::

    from blood_bank.core import BloodType, Rules, ValidationError, parse_date

The submodule layout (``constants``, ``exceptions``, ``messages``) is an
implementation detail. Keeping imports pointed here lets the internals be
reorganised without touching every layer of the application.
"""

from .constants import (
    BLOOD_TYPE_VALUES,
    BLOOD_TYPES,
    HOSPITALS,
    BloodType,
    BloodUnitStatus,
    RequestStatus,
    Rules,
    UserRole,
    age_on,
    parse_date,
    validate_blood_type,
)
from .exceptions import ValidationError
from .messages import (
    ErrorMessage,
    InfoMessage,
    MessageTemplate,
    WarningMessage,
    error_message,
    info_message,
    warning_message,
)

__all__ = (
    "BLOOD_TYPE_VALUES",
    "BLOOD_TYPES",
    "HOSPITALS",
    "BloodType",
    "BloodUnitStatus",
    "ErrorMessage",
    "InfoMessage",
    "MessageTemplate",
    "RequestStatus",
    "Rules",
    "UserRole",
    "ValidationError",
    "WarningMessage",
    "age_on",
    "error_message",
    "info_message",
    "parse_date",
    "validate_blood_type",
    "warning_message",
)
