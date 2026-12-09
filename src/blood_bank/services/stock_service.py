"""
Stock board queries, expiry cleanup and CSV exports.

This module is the laboratory-technician part of the service layer. Reads
return model objects or plain dictionaries; ``remove_expired`` owns a
transaction. CSV writing is delegated to :mod:`blood_bank.db.reports`, which
receives ``self.conn`` so exports read the same database as the service.
"""

import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from ..core import (
    InfoMessage,
    Rules,
    WarningMessage,
    info_message,
    parse_date,
    warning_message,
)
from ..db import reports, units_repo
from ..db.connection import get_connection
from ..models import BloodUnit
from ._transaction import transaction

__all__ = ("StockService",)


class StockService:
    """Valid stock, low-stock alerts, expiry warnings and CSV export.

    Read methods accept an optional reference date so tests and demos can
    simulate the passage of time. The service shares one SQLite connection and
    commits writes atomically.
    """

    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        """Use ``conn`` or open a connection to the configured database."""
        self.conn = conn if conn is not None else get_connection()

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def valid_units(
        self,
        today: date | str | None = None,
        blood_type: str | None = None,
    ) -> list[BloodUnit]:
        """Return valid units in oldest-first order (R5).

        Args:
            today: Reference date; defaults to today.
            blood_type: Optional exact ABO/RhD filter.
        """
        due_date = parse_date(today) if today else date.today()
        return [
            BloodUnit.from_dict(row)
            for row in units_repo.valid_units(due_date, blood_type, self.conn)
        ]

    def stock_by_type(self, today: date | str | None = None) -> dict[str, int]:
        """Return valid unit counts for all eight blood types."""
        due_date = parse_date(today) if today else date.today()
        return units_repo.stock_by_type(due_date, self.conn)

    @staticmethod
    def _filter_low_stock(stock: dict[str, int], threshold: int) -> dict[str, int]:
        """Return the stock entries at or below ``threshold``."""
        return {blood_type: count for blood_type, count in stock.items() if count <= threshold}

    def low_stock_alerts(
        self,
        threshold: int = Rules.LOW_STOCK_THRESHOLD,
        today: date | str | None = None,
    ) -> dict[str, int]:
        """Return blood types at or below the low-stock threshold (R8).

        Args:
            threshold: Inclusive maximum count considered low.
            today: Reference date; defaults to today.
        """
        return self._filter_low_stock(self.stock_by_type(today), threshold)

    def expiry_warnings(
        self,
        days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
        today: date | str | None = None,
    ) -> list[BloodUnit]:
        """Return valid units expiring within ``days`` days.

        The window includes units expiring today and units expiring on the
        final day. Expired units are excluded by the repository.
        """
        due_date = parse_date(today) if today else date.today()
        return [
            BloodUnit.from_dict(row) for row in units_repo.expiring_soon(days, due_date, self.conn)
        ]

    def get_board(self, today: date | str | None = None) -> dict[str, Any]:
        """Return everything the stock page needs in one call.

        The stock counts are fetched once and reused for the low-stock filter,
        avoiding a duplicate query.

        Returns:
            A dictionary with ``stock``, ``units``, ``low_stock``,
            ``expiring`` and ``warnings``.
        """
        due_date = parse_date(today) if today else date.today()
        stock = self.stock_by_type(due_date)
        low_stock = self._filter_low_stock(stock, Rules.LOW_STOCK_THRESHOLD)
        expiring = self.expiry_warnings(today=due_date)
        units = self.valid_units(due_date)

        warnings = [
            warning_message(
                WarningMessage.CRITICAL_STOCK,
                blood_type=blood_type,
                count=count,
            )
            for blood_type, count in sorted(low_stock.items())
        ]
        if expiring:
            warnings.append(
                warning_message(
                    WarningMessage.UNITS_EXPIRING,
                    count=len(expiring),
                    days=Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
                )
            )

        return {
            "stock": stock,
            "units": units,
            "low_stock": low_stock,
            "expiring": expiring,
            "warnings": warnings,
        }

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------

    def remove_expired(self, today: date | str | None = None) -> tuple[int, str]:
        """Mark expired units and return ``(count, message)``.

        Units are marked ``expired``; their rows are not deleted, so history
        and request links remain intact. The update is committed atomically.
        """
        due_date = parse_date(today) if today else date.today()
        with transaction(self.conn):
            count = units_repo.mark_expired(due_date, self.conn)
        return count, info_message(InfoMessage.EXPIRED_UNITS_REMOVED, count=count)

    def export_csv(
        self,
        path: str | Path | None = None,
        today: date | str | None = None,
    ) -> tuple[str, str]:
        """Export valid stock and return ``(path, message)``.

        Args:
            path: Destination file. Defaults to
                ``exports/stock_YYYY-MM-DD.csv``.
            today: Reference date for valid units and ``days_left``.
        """
        due_date = parse_date(today) if today else date.today()
        if path is None:
            path = Path("exports") / f"stock_{due_date.isoformat()}.csv"

        exported = reports.export_stock_csv(path, due_date, conn=self.conn)
        return exported, info_message(InfoMessage.STOCK_EXPORTED, path=exported)

    def export_requests_csv(
        self,
        path: str | Path | None = None,
        today: date | str | None = None,
    ) -> tuple[str, str]:
        """Export the request queue and return ``(path, message)``.

        ``today`` currently only selects the default filename; the report
        exports the whole queue and is reserved for future date filtering.
        """
        due_date = parse_date(today) if today else date.today()
        if path is None:
            path = Path("exports") / f"requests_{due_date.isoformat()}.csv"

        exported = reports.export_requests_csv(path, due_date, conn=self.conn)
        return exported, info_message(InfoMessage.REQUESTS_EXPORTED, path=exported)
