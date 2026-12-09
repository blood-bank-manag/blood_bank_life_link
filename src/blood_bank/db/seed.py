"""
Demo data for the LifeLink presentation.

The seed writes through the repositories, except for the deliberately
underweight donor, which is inserted directly so the demo can show the R4
rejection when someone tries to donate.

The seed is destructive: :func:`reset_db` deletes the configured database file
and recreates the schema before inserting anything. Do not run it against data
you want to keep.

Run with::

    uv run python -m blood_bank.db.seed
"""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

from ..core import BloodUnitStatus
from . import connection, donors_repo, requests_repo, units_repo
from .connection import connection_scope, init_db, set_db_path

__all__ = (
    "reset_db",
    "seed_demo_data",
    "seed_donors",
    "seed_requests",
    "seed_units",
)

# Captured once when the module is imported. Tests seed a fresh database in a
# fixture, so a single stable reference date keeps the demo data deterministic
# for the duration of that test.
TODAY = date.today()


def _ago(days: int) -> str:
    """Return the ISO date ``days`` days before the seed reference date."""
    return (TODAY - timedelta(days=days)).isoformat()


def reset_db() -> None:
    """Delete the configured database file and create an empty schema."""
    path = Path(connection.DB_PATH)
    if path.exists():
        path.unlink()
    init_db()


def seed_donors(conn: sqlite3.Connection) -> dict[str, int]:
    """Insert the eight demo donors and return their IDs by name.

    Hana A- is inserted directly rather than through
    :func:`donors_repo.add_donor`: her 48 kg weight would fail R4 registration,
    but the demo needs her in the table so a later donation attempt can show
    the rejection.
    """
    rows: list[tuple[str, str, str, float, str, str | None]] = [
        ("Karim M", "O-", "1985-03-10", 75, "1234567890", _ago(97)),
        ("Sara A", "A+", "1990-05-15", 65, "1234567891", _ago(30)),
        ("Nile B", "B+", "1992-08-20", 68, "1234567892", None),
        ("Mona AB", "AB+", "1988-12-05", 80, "1234567893", None),
        ("Omar O", "O+", "1995-01-20", 70, "1234567894", None),
        ("Hana A-", "A-", "1987-06-12", 48, "1234567895", None),
        ("Yara B-", "B-", "1991-03-28", 62, "1234567896", None),
        ("Ziad AB-", "AB-", "1993-07-18", 85, "1234567897", None),
    ]

    ids: dict[str, int] = {}
    for name, blood_type, birth_date, weight, phone, last_donation in rows:
        if name == "Hana A-":
            cursor = conn.execute(
                """
                INSERT INTO donors
                (name, blood_type, birth_date, weight_kg, phone, last_donation)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name, blood_type, birth_date, weight, phone, last_donation),
            )
            if cursor.lastrowid is None:  # pragma: no cover - SQLite invariant
                raise RuntimeError("SQLite did not return a donor ID")
            ids[name] = int(cursor.lastrowid)
            continue

        ids[name] = donors_repo.add_donor(
            name,
            blood_type,
            birth_date,
            weight,
            phone,
            last_donation=last_donation,
            conn=conn,
        )

    return ids


def seed_units(donors: dict[str, int], conn: sqlite3.Connection) -> int:
    """Insert 35 units across six blood types and return the unit count."""
    unit_counts = {
        "O-": 3,
        "A+": 18,
        "A-": 2,
        "B+": 5,
        "AB+": 3,
        "O+": 4,
    }
    donor_by_type = {
        "O-": donors["Karim M"],
        "A+": donors["Sara A"],
        "A-": donors["Hana A-"],
        "B+": donors["Nile B"],
        "AB+": donors["Mona AB"],
        "O+": donors["Omar O"],
    }

    number = 1
    for blood_type, count in unit_counts.items():
        donor_id = donor_by_type[blood_type]
        for index in range(count):
            collected = TODAY - timedelta(days=index * 3 + 1)
            units_repo.insert_unit(
                donor_id=donor_id,
                blood_type=blood_type,
                collected=collected,
                barcode=f"U-{number:03d}",
                conn=conn,
            )
            number += 1

    # U-028 is the last B+ unit: make it expire in two days so the expiry
    # warning and the "expiring soon" card have something to show.
    conn.execute(
        "UPDATE blood_units SET collected = ?, expires = ? WHERE barcode = 'U-028'",
        (_ago(33), (TODAY + timedelta(days=2)).isoformat()),
    )
    return number - 1


def _available_unit_ids(
    conn: sqlite3.Connection,
    blood_type: str,
    limit: int,
) -> list[int]:
    """Return IDs of the oldest available units of one blood type."""
    rows = conn.execute(
        """
        SELECT id FROM blood_units
        WHERE blood_type = ? AND status = ? AND expires >= ?
        ORDER BY collected ASC, id ASC
        LIMIT ?
        """,
        (blood_type, BloodUnitStatus.AVAILABLE.value, TODAY.isoformat(), limit),
    ).fetchall()
    return [int(row["id"]) for row in rows]


def seed_requests(conn: sqlite3.Connection) -> None:
    """Create three requests: partial, pending and fulfilled."""
    request_one = requests_repo.create_request(
        "General Hospital",
        "A+",
        3,
        True,
        conn,
    )
    # Two of three A+ units issued, so request 1 stays pending.
    requests_repo.issue_units(
        request_one,
        _available_unit_ids(conn, "A+", 2),
        conn,
    )

    requests_repo.create_request("City Hospital", "O-", 1, False, conn)

    request_three = requests_repo.create_request(
        "Children's Hospital",
        "A+",
        2,
        False,
        conn,
    )
    requests_repo.issue_units(
        request_three,
        _available_unit_ids(conn, "A+", 2),
        conn,
    )


def seed_demo_data(db_path: str | Path | None = None) -> None:
    """Reset the database and insert the complete demo dataset.

    Args:
        db_path: Optional database path. When supplied, :func:`set_db_path`
            is called first so the whole seed targets that file.

    The seed commits once at the end. A failure rolls the whole dataset back,
    leaving the empty schema created by :func:`reset_db` rather than a partial
    demo.
    """
    if db_path is not None:
        set_db_path(db_path)

    reset_db()
    with connection_scope() as conn:
        donors = seed_donors(conn)
        unit_count = seed_units(donors, conn)
        seed_requests(conn)

    print(f"Seed complete: {len(donors)} donors, {unit_count} units, 3 requests")


if __name__ == "__main__":
    seed_demo_data()
