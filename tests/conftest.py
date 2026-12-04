"""
Writer: LifeLink Team

Shared pytest fixtures: an isolated seeded database and service instances.
"""

from __future__ import annotations

import pytest

from blood_bank.db.connection import get_connection, set_db_path
from blood_bank.db.seed import seed_demo_data
from blood_bank.services import DonationService, MatchingService, StockService


@pytest.fixture()
def db_path(tmp_path):
    """Create a fresh, seeded database in a temporary directory."""
    path = tmp_path / "test_blood_bank.db"
    set_db_path(path)
    seed_demo_data(path)
    return path


@pytest.fixture()
def conn(db_path):
    """Open a connection to the seeded test database."""
    connection = get_connection(db_path)
    yield connection
    connection.close()


@pytest.fixture()
def donation(conn) -> DonationService:
    return DonationService(conn)


@pytest.fixture()
def stock(conn) -> StockService:
    return StockService(conn)


@pytest.fixture()
def matching(conn) -> MatchingService:
    return MatchingService(conn)
