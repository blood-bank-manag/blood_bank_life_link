"""
Writer: LifeLink Team

Stock board, expiry warnings, low-stock alerts and CSV export.
"""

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


class StockService:
    """Application service for the laboratory technician."""

    def __init__(self, conn=None) -> None:
        self.conn = conn or get_connection()

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def valid_units(
        self,
        today: date | str | None = None,
        blood_type: str | None = None,
    ) -> list[BloodUnit]:
        """Return valid units in oldest-first order (R5)."""
        due_date = parse_date(today) if today else date.today()
        return [
            BloodUnit.from_dict(row)
            for row in units_repo.valid_units(due_date, blood_type, self.conn)
        ]

    def stock_by_type(self, today: date | str | None = None) -> dict[str, int]:
        """Return valid unit counts for all eight blood types."""
        due_date = parse_date(today) if today else date.today()
        return units_repo.stock_by_type(due_date, self.conn)

    def low_stock_alerts(
        self,
        threshold: int = Rules.LOW_STOCK_THRESHOLD,
        today: date | str | None = None,
    ) -> dict[str, int]:
        """Return blood types at or below the low-stock threshold (R8)."""
        stock = self.stock_by_type(today)
        return {blood_type: count for blood_type, count in stock.items() if count <= threshold}

    def expiry_warnings(
        self,
        days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
        today: date | str | None = None,
    ) -> list[BloodUnit]:
        """Return units expiring within ``days`` days."""
        due_date = parse_date(today) if today else date.today()
        return [
            BloodUnit.from_dict(row) for row in units_repo.expiring_soon(days, due_date, self.conn)
        ]

    def get_board(self, today: date | str | None = None) -> dict[str, Any]:
        """Return everything the stock page needs in one call."""
        due_date = parse_date(today) if today else date.today()
        stock = self.stock_by_type(due_date)
        low_stock = self.low_stock_alerts(today=due_date)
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
        """Mark expired units and return ``(count, message)``."""
        due_date = parse_date(today) if today else date.today()
        count = units_repo.mark_expired(due_date, self.conn)
        self.conn.commit()
        return count, info_message(InfoMessage.EXPIRED_UNITS_REMOVED, count=count)

    def export_csv(
        self,
        path: str | Path | None = None,
        today: date | str | None = None,
    ) -> tuple[str, str]:
        """Export valid stock and return ``(path, message)``."""
        due_date = parse_date(today) if today else date.today()
        if path is None:
            path = Path("exports") / f"stock_{due_date.isoformat()}.csv"

        exported = reports.export_stock_csv(path, due_date)
        return exported, info_message(InfoMessage.STOCK_EXPORTED, path=exported)

    def export_requests_csv(
        self,
        path: str | Path | None = None,
        today: date | str | None = None,
    ) -> tuple[str, str]:
        """Export the request queue and return ``(path, message)``."""
        due_date = parse_date(today) if today else date.today()
        if path is None:
            path = Path("exports") / f"requests_{due_date.isoformat()}.csv"

        exported = reports.export_requests_csv(path, due_date)
        return exported, info_message(InfoMessage.STOCK_EXPORTED, path=exported)
