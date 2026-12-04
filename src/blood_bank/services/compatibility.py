"""
Writer: LifeLink Team

Blood compatibility table and helper functions (R3).

The list is ordered by preference: the recipient's own type first, then the
safest alternatives, with O- always last because it is the universal donor
type and must be conserved for emergencies.
"""

from ..core import BloodType, validate_blood_type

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
    """Return compatible donor types in preference order."""
    recipient_type = validate_blood_type(recipient)
    return list(COMPATIBILITY[recipient_type.value])


def can_receive(recipient: str | BloodType, donor: str | BloodType) -> bool:
    """Return whether ``recipient`` can receive blood from ``donor``."""
    return validate_blood_type(donor).value in compatible_donor_types(recipient)
