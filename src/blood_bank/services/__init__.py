"""
Public API of the service layer.

Services orchestrate repositories and domain models. They own commit/rollback
for multi-step writes, apply business rules, and return UI-friendly results::

    from blood_bank.services import DonationService, MatchingService, StockService

The individual modules are implementation details. Services may import
``core``, ``models`` and ``db``; they must not import ``ui``.
"""

from .compatibility import can_receive, compatible_donor_types
from .donation_service import DonationService
from .matching_service import MatchingService
from .stock_service import StockService

__all__ = (
    "DonationService",
    "MatchingService",
    "StockService",
    "can_receive",
    "compatible_donor_types",
)
