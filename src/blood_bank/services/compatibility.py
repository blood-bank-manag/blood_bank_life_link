"""
ABO/RhD compatibility table and helpers (R3).

The table maps a recipient's blood type to the donor types they can receive,
ordered by preference:

* the recipient's own type first;
* the safest alternatives next;
* O- last, because it is the universal donor type and should be conserved for
  emergencies.

This is a simplified educational model. Real transfusion medicine also checks
other antigens and performs a clinical cross-match.
"""

from ..core import BloodType, validate_blood_type

__all__ = ("COMPATIBILITY", "can_receive", "compatible_donor_types")

# Read as: recipient -> donor types that recipient can receive, best first.
COMPATIBILITY: dict[str, list[str]] = {
    "O-": ["O-"],
    "O+": ["O+", "O-"],
    "A-": ["A-", "O-"],
    "A+": ["A+", "A-", "O+", "O-"],
    "B-": ["B-", "O-"],
    "B+": ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
}


def compatible_donor_types(recipient: str | BloodType) -> list[str]:
    """Return compatible donor types in preference order.

    Args:
        recipient: Recipient's ABO/RhD type, as text or ``BloodType``.

    Returns:
        A new list, so callers cannot mutate the shared table.

    Raises:
        ValidationError: When ``recipient`` is not one of the eight types.
    """
    recipient_type = validate_blood_type(recipient)
    return list(COMPATIBILITY[recipient_type.value])


def can_receive(recipient: str | BloodType, donor: str | BloodType) -> bool:
    """Return whether ``recipient`` can receive blood from ``donor``.

    Both arguments are validated, so an unknown blood type raises instead of
    silently returning ``False``.

    Raises:
        ValidationError: When either blood type is invalid.
    """
    return validate_blood_type(donor).value in compatible_donor_types(recipient)
