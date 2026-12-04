"""
Writer: LifeLink Team

CSV reporting for stock and requests.
"""

import csv
from datetime import date
from pathlib import Path

from . import requests_repo, units_repo


def export_stock_csv(
    path: str | Path,
    today: date | None = None,
) -> str:
    """Write the valid stock board to a CSV file and return its path.

    ``utf-8-sig`` keeps Arabic and other non-ASCII donor names readable in
    Excel on Windows.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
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

        for unit in units_repo.valid_units(today_date):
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
) -> str:
    """Write the request queue to a CSV file and return its path."""
    del today  # reserved for future date-filtered reports
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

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

        for request in requests_repo.list_requests():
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
