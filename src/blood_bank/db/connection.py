"""
Writer: LifeLink Team

SQLite connection helpers shared by every repository.

The repositories accept an optional connection so a service can run several
writes inside one transaction. When no connection is supplied, each repository
call owns its connection and commits or rolls back automatically.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "blood_bank.db"

DB_PATH: Path = DEFAULT_DB_PATH


def set_db_path(path: str | Path) -> None:
    """Change the database path used by new connections."""
    global DB_PATH
    DB_PATH = Path(path)


def get_connection(path: str | Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with named rows and foreign keys enabled."""
    connection = sqlite3.connect(str(path or DB_PATH))
    connection.row_factory = sqlite3.Row
    # SQLite turns foreign keys off for every new connection.
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    """Create the schema. Safe to call repeatedly."""
    schema_path = Path(__file__).with_name("schema.sql")
    connection = get_connection()
    try:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.commit()
    finally:
        connection.close()


@contextmanager
def connection_scope(
    conn: sqlite3.Connection | None = None,
) -> Iterator[sqlite3.Connection]:
    """Yield an existing connection or a new transactional one.

    When a connection is supplied the caller owns commit/rollback. Otherwise
    this context commits on success, rolls back on failure and closes the
    connection.
    """
    if conn is not None:
        yield conn
        return

    owned = get_connection()
    try:
        yield owned
        owned.commit()
    except Exception:
        owned.rollback()
        raise
    finally:
        owned.close()


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    """Convert one row to a plain dictionary."""
    return dict(row) if row is not None else None


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict]:
    """Convert rows to plain dictionaries."""
    return [dict(row) for row in rows]
