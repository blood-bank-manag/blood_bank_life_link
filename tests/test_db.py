"""
Focused tests for the database layer.

These tests cover the connection contract and the repository guards that the
service tests do not exercise directly. Service-level behaviour lives in
``tests/test_services.py``.
"""

import sqlite3
from datetime import date

import pytest

from blood_bank.core import ValidationError
from blood_bank.db import donors_repo, reports, requests_repo, units_repo
from blood_bank.db.connection import (
    connection_scope,
    get_connection,
    init_db,
    set_db_path,
)

# --------------------------------------------------------------------------
# Connection ownership
# --------------------------------------------------------------------------


def _insert_scope_donor(connection) -> None:
    connection.execute(
        """
        INSERT INTO donors (name, blood_type, birth_date, weight_kg, phone)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("Scope Donor", "A+", "1990-01-01", 70, "1111111111"),
    )


def test_get_connection_enables_foreign_keys(db_path):
    connection = get_connection(db_path)
    try:
        assert connection.row_factory is sqlite3.Row
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        connection.close()


def test_connection_scope_commits_owned_transaction(tmp_path):
    set_db_path(tmp_path / "scope.db")
    init_db()

    with connection_scope() as connection:
        _insert_scope_donor(connection)

    with connection_scope() as connection:
        row = connection.execute(
            "SELECT name FROM donors WHERE phone = ?",
            ("1111111111",),
        ).fetchone()
        assert row["name"] == "Scope Donor"


def test_connection_scope_rolls_back_owned_transaction(tmp_path):
    set_db_path(tmp_path / "scope.db")
    init_db()

    with pytest.raises(RuntimeError):
        with connection_scope() as connection:
            _insert_scope_donor(connection)
            raise RuntimeError("simulated failure")

    with connection_scope() as connection:
        count = connection.execute("SELECT COUNT(*) FROM donors").fetchone()[0]
        assert count == 0


def test_connection_scope_does_not_commit_caller_connection(db_path):
    connection = get_connection(db_path)
    try:
        with connection_scope(connection) as same:
            assert same is connection
            _insert_scope_donor(connection)

        # The context yielded the caller's connection without committing.
        connection.rollback()
    finally:
        connection.close()

    with connection_scope() as check:
        count = check.execute(
            "SELECT COUNT(*) FROM donors WHERE phone = ?",
            ("1111111111",),
        ).fetchone()[0]
        assert count == 0


# --------------------------------------------------------------------------
# Repository invariants
# --------------------------------------------------------------------------


def test_add_donor_normalizes_blood_type(conn):
    donor_id = donors_repo.add_donor(
        "Lower Case",
        "a+",
        "1990-01-01",
        70,
        "2222222222",
        conn=conn,
    )

    assert donors_repo.get_donor(donor_id, conn)["blood_type"] == "A+"


def test_create_request_normalizes_blood_type(conn):
    request_id = requests_repo.create_request(
        "Lower Hospital",
        "a+",
        1,
        conn=conn,
    )

    assert requests_repo.get_request(request_id, conn)["blood_type"] == "A+"


def test_insert_unit_normalizes_blood_type(conn):
    unit_id = units_repo.insert_unit(
        donor_id=1,
        blood_type="o-",
        collected=date.today(),
        conn=conn,
    )

    unit = units_repo.get_unit(unit_id, conn)
    assert unit["blood_type"] == "O-"


def test_insert_unit_rejects_donor_blood_type_mismatch(conn):
    # Donor 1 is O-; inserting an A+ unit would break the donor/unit invariant.
    with pytest.raises(ValidationError) as caught:
        units_repo.insert_unit(
            donor_id=1,
            blood_type="A+",
            conn=conn,
        )

    assert caught.value.field == "blood_type"


def test_update_donor_rejects_duplicate_phone(conn):
    # Donor 1 is Karim; 1234567891 belongs to Sara.
    with pytest.raises(ValidationError) as caught:
        donors_repo.update_donor(1, phone="1234567891", conn=conn)

    assert caught.value.field == "phone"


def test_issue_units_rejects_non_pending_request(conn):
    # Seeded request 3 is fulfilled.
    with pytest.raises(ValidationError):
        requests_repo.issue_units(3, [], conn=conn)


def test_cancelled_request_cannot_be_issued_or_cancelled_again(conn):
    request_id = requests_repo.create_request(
        "Guard Hospital",
        "A+",
        1,
        conn=conn,
    )
    requests_repo.cancel_request(request_id, conn=conn)

    with pytest.raises(ValidationError):
        requests_repo.cancel_request(request_id, conn=conn)
    with pytest.raises(ValidationError):
        requests_repo.issue_units(request_id, [], conn=conn)


# --------------------------------------------------------------------------
# Reports use the supplied connection
# --------------------------------------------------------------------------


def test_export_requests_csv_sees_uncommitted_rows_on_supplied_connection(conn, tmp_path):
    requests_repo.create_request(
        "Connection Hospital",
        "A+",
        1,
        conn=conn,
    )

    target = tmp_path / "requests.csv"
    reports.export_requests_csv(target, conn=conn)

    text = target.read_text(encoding="utf-8-sig")
    assert "Connection Hospital" in text

    # The fixture owns the connection; roll back the uncommitted test row.
    conn.rollback()
