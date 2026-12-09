"""
Writer: LifeLink Team

Central catalogue of user-facing message templates.

Messages are grouped by display severity (error, warning, info). Keeping the
wording here avoids drift between the UI, services and tests, and makes the
specification's exact text easy to verify.

Usage::

    from blood_bank.core import ErrorMessage, error_message

    raise ValidationError(error_message(ErrorMessage.FIELD_REQUIRED, field="name"))

Templates use ``str.format`` placeholders. The ``*_message`` helpers are thin,
typed wrappers around :meth:`MessageTemplate.render`; they exist so call sites
stay readable and the intended severity is obvious.
"""

from enum import StrEnum

__all__ = (
    "ErrorMessage",
    "InfoMessage",
    "MessageTemplate",
    "WarningMessage",
    "error_message",
    "info_message",
    "warning_message",
)


class MessageTemplate(StrEnum):
    """Base class for message templates that support ``str.format`` values.

    ``StrEnum`` already makes ``str(template)`` return the raw template text,
    so a template can be passed anywhere a plain string is expected. Use
    :meth:`render` when the template contains ``{placeholders}``.
    """

    def render(self, **values: object) -> str:
        """Return the template with its ``{placeholders}`` filled in."""
        return self.value.format(**values)


class ErrorMessage(MessageTemplate):
    """Messages displayed as an error dialog."""

    DONATED_LESS_THAN_90_DAYS_AGO = "Donated less than 90 days ago"
    DONOR_NOT_ELIGIBLE = "Donor not eligible"
    BARCODE_EXISTS = "Barcode exists"
    FIELD_REQUIRED = "{field} is required"
    INVALID_BLOOD_TYPE = "Invalid blood type"
    DATE_FORMAT = "Date must be YYYY-MM-DD"
    DATE_IN_FUTURE = "Date cannot be in the future"
    BIRTH_DATE_IN_PAST = "Birth date must be in the past"
    POSITIVE_NUMBER_REQUIRED = "{field} must be a positive number"
    BLOOD_TYPE_MISMATCH = "Blood type does not match donor record"
    DONOR_NOT_FOUND = "Donor not found"
    REQUEST_NOT_FOUND = "Request not found"
    REQUEST_NOT_PENDING = "Request is not pending"
    DONOR_HAS_BLOOD_UNITS = "Donor has blood units and cannot be deleted"
    PHONE_ALREADY_REGISTERED = "Phone number already registered"
    NO_COMPATIBLE_UNITS = "No compatible units available"
    BAD_VALUE = "Invalid value for {field}"
    INVALID_PHONE = "Valid phone number required"
    PHONE_TOO_SHORT = "Phone number too short"
    INVALID_EXPIRY = "Expiry date must be after collection date"
    UNEXPECTED = "Unexpected error: {detail}"


class WarningMessage(MessageTemplate):
    """Messages displayed as a warning dialog."""

    CRITICAL_STOCK = "Critical stock: {blood_type} has {count} unit(s) left"
    UNITS_EXPIRING = "{count} unit(s) expire in {days}d or less"
    PARTIAL_ISSUE = "Issued {issued} of {needed} units. Request stays pending"


class InfoMessage(MessageTemplate):
    """Messages displayed as an information dialog."""

    OLDEST_UNIT_ISSUED = "Oldest unit issued"
    MARKED_URGENT = "Marked urgent"
    DONATION_RECORDED = "Donation recorded: unit {barcode}, expires {expires}"
    DONOR_REGISTERED = "Donor registered (ID {donor_id})"
    REQUEST_CREATED = "Request #{request_id} created"
    REQUEST_FULFILLED = "Request #{request_id} fulfilled"
    REQUEST_CANCELLED = "Request #{request_id} cancelled"
    EXPIRED_UNITS_REMOVED = "{count} expired unit(s) removed"
    STOCK_EXPORTED = "Stock exported to {path}"
    REQUESTS_EXPORTED = "Requests exported to {path}"
    DONOR_ELIGIBILITY = "Eligible: {days} days since last"
    ELIGIBLE_NO_PREVIOUS_DONATION = "Eligible: no previous donation"
    COMPATIBLE_NOTE = "{blood_type} is compatible"
    ONLY_AVAILABLE = "Only {available} of {needed} units available"


def error_message(message: ErrorMessage, **values: object) -> str:
    """Render an error template with the given placeholder values."""
    return message.render(**values)


def warning_message(message: WarningMessage, **values: object) -> str:
    """Render a warning template with the given placeholder values."""
    return message.render(**values)


def info_message(message: InfoMessage, **values: object) -> str:
    """Render an information template with the given placeholder values."""
    return message.render(**values)
