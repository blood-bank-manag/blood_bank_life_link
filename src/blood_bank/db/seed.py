"""
Writer: LifeLink Team

Demo data for the LifeLink presentation.

The seed writes through the repositories, except for the deliberately
underweight donor, which is inserted directly so the demo can show the R4
rejection when someone tries to donate.

Run with:
    uv run python -m blood_bank.db.seed
"""

import os
from datetime import date, timedelta

from . import connection, donors_repo, requests_repo, units_repo
from .connection import get_connection, init_db, set_db_path

TODAY = date.today()


def _ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def reset_db() -> None:
    """Delete the current database file and create an empty schema."""
    path = connection.DB_PATH
    if os.path.exists(path):
        os.remove(path)
    init_db()


def seed_donors(conn) -> dict[str, int]:
    """Insert the eight demo donors and return their IDs by name."""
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
            # 48 kg is valid in the model but intentionally underweight for
            # registration, so the demo can exercise R4 at donation time.
            cursor = conn.execute(
                """
                INSERT INTO donors
                (name, blood_type, birth_date, weight_kg, phone, last_donation)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name, blood_type, birth_date, weight, phone, last_donation),
            )
            ids[name] = cursor.lastrowid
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


def seed_units(donors: dict[str, int], conn) -> int:
    """Insert 35 units across six blood types."""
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


def _available_unit_ids(conn, blood_type: str, limit: int) -> list[int]:
    rows = conn.execute(
        """
        SELECT id FROM blood_units
        WHERE blood_type = ? AND status = 'available' AND expires >= ?
        ORDER BY collected ASC, id ASC
        LIMIT ?
        """,
        (blood_type, TODAY.isoformat(), limit),
    ).fetchall()
    return [int(row["id"]) for row in rows]


def seed_requests(conn) -> None:
    """Create three requests: partial, pending and fulfilled."""
    request_one, _, _ = _create(conn, "General Hospital", "A+", 3, True)
    # Two of three A+ units issued, so request 1 stays pending.
    requests_repo.issue_units(
        request_one,
        _available_unit_ids(conn, "A+", 2),
        conn,
    )

    _create(conn, "City Hospital", "O-", 1, False)

    request_three, _, _ = _create(conn, "Children's Hospital", "A+", 2, False)
    requests_repo.issue_units(
        request_three,
        _available_unit_ids(conn, "A+", 2),
        conn,
    )


def _create(conn, hospital: str, blood_type: str, units: int, urgent: bool):
    # The service normally wraps this message; the seed only needs the ID.
    request_id = requests_repo.create_request(
        hospital,
        blood_type,
        units,
        urgent,
        conn,
    )
    return request_id, "", []


def seed_demo_data(db_path: str | None = None) -> None:
    """Reset the database and insert the complete demo dataset."""
    if db_path is not None:
        set_db_path(db_path)

    reset_db()
    connection = get_connection()
    try:
        donors = seed_donors(connection)
        unit_count = seed_units(donors, connection)
        seed_requests(connection)
        connection.commit()
        print(f"Seed complete: {len(donors)} donors, {unit_count} units, 3 requests")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    seed_demo_data()
