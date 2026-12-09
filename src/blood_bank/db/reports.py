"""
CSV reporting for stock and requests.

Reports are read-only. They delegate row selection to the repositories so the
same filters (valid stock, urgent-first queue) are used by the UI and by an
export. Both functions accept an optional ``conn``; the stock service passes its
connection so an export sees the same database state as the rest of the
service.
"""

import csv
import sqlite3
from datetime import date
from pathlib import Path

from . import requests_repo, units_repo

__all__ = ("export_requests_csv", "export_stock_csv")


def _prepare_target(path: str | Path) -> Path:
    """Create the destination directory and return the file path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def export_stock_csv(
    path: str | Path,
    today: date | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Write the valid stock board to a CSV file and return its path.

    Args:
        path: Destination file; parent directories are created.
        today: Date used to select valid units and compute ``days_left``.
        conn: Optional caller-owned connection. When omitted, the repository
            opens its own connection.

    Returns:
        The path as text, matching the value stored in the UI message.

    Notes:
        ``utf-8-sig`` keeps Arabic and other non-ASCII donor names readable in
        Excel on Windows. ``newline=""`` lets the ``csv`` module handle line
        endings correctly.
    """
    target = _prepare_target(path)
    today_date = today or date.today()

    with target.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "barcode",
                "blood_type",
                "donor_name",
                "collected",
                "expires",
                "days_left",
                "status",
            ]
        )

        for unit in units_repo.valid_units(today_date, conn=conn):
            days_left = (date.fromisoformat(unit["expires"]) - today_date).days
            writer.writerow(
                [
                    unit["barcode"],
                    unit["blood_type"],
                    unit.get("donor_name") or "",
                    unit["collected"],
                    unit["expires"],
                    days_left,
                    unit["status"],
                ]
            )

    return str(target)


def export_requests_csv(
    path: str | Path,
    today: date | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Write the request queue to a CSV file and return its path.

    Args:
        path: Destination file; parent directories are created.
        today: Reserved for future date-filtered reports. The current export
            includes the whole queue.
        conn: Optional caller-owned connection. When omitted, the repository
            opens its own connection.

    Returns:
        The path as text, matching the value stored in the UI message.
    """
    del today  # reserved for future date-filtered reports
    target = _prepare_target(path)

    with target.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "id",
                "hospital",
                "blood_type",
                "units",
                "issued_count",
                "remaining",
                "status",
                "urgent",
            ]
        )

        for request in requests_repo.list_requests(conn=conn):
            writer.writerow(
                [
                    request["id"],
                    request["hospital"],
                    request["blood_type"],
                    request["units"],
                    request["issued_count"],
                    int(request["units"]) - int(request["issued_count"]),
                    request["status"],
                    "yes" if request["urgent"] else "no",
                ]
            )

    return str(target)
