"""
SQLite connection and transaction helpers shared by every repository.

The database layer owns SQL. Services decide *when* a workflow starts and ends;
repositories decide *how* rows are read or written. To support both use cases,
every repository accepts an optional ``conn``:

* ``conn=None`` -- the repository opens a connection through
  :func:`connection_scope`, commits on success, rolls back on failure and closes
  it.
* ``conn=<connection>`` -- the caller owns the connection and its transaction;
  the repository only executes statements.

The database path is process-global (``DB_PATH``). That is convenient for this
single-user desktop application and for tests, which call :func:`set_db_path`
to point at a temporary file.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

__all__ = (
    "DB_PATH",
    "DEFAULT_DB_PATH",
    "PROJECT_ROOT",
    "connection_scope",
    "get_connection",
    "init_db",
    "row_to_dict",
    "rows_to_dicts",
    "set_db_path",
)

# ``connection.py`` lives in ``src/blood_bank/db/``, so ``parents[3]`` is the
# repository root. Keeping the database next to the project makes the demo
# database easy to find and reseed.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "blood_bank.db"

# Mutable process-wide setting. ``set_db_path`` changes it for *new*
# connections; existing connections keep the file they were opened against.
DB_PATH: Path = DEFAULT_DB_PATH


def set_db_path(path: str | Path) -> None:
    """Change the database path used by new connections.

    Args:
        path: SQLite file path. Existing connections are not affected.

    Notes:
        This is global state. It is acceptable for a single-window desktop app
        and for tests, but it is not thread-safe.
    """
    global DB_PATH
    DB_PATH = Path(path)


def get_connection(path: str | Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with named rows and foreign keys enabled.

    Args:
        path: Database file to open. Defaults to the current :data:`DB_PATH`.
            ``":memory:"`` opens a private in-memory database for that one
            connection.

    Returns:
        An open connection. The caller owns it and must close it.

    Notes:
        SQLite disables foreign-key enforcement for every new connection, so
        the pragma is applied here rather than once at module import.
    """
    connection = sqlite3.connect(str(path or DB_PATH))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    """Create the schema on the configured database.

    Safe to call repeatedly: ``schema.sql`` uses ``CREATE TABLE IF NOT EXISTS``
    and ``CREATE INDEX IF NOT EXISTS``. This function does **not** migrate an
    existing table when its columns change; that requires a migration or a
    reseed.
    """
    schema_path = Path(__file__).with_name("schema.sql")
    schema = schema_path.read_text(encoding="utf-8")
    with connection_scope() as connection:
        connection.executescript(schema)


@contextmanager
def connection_scope(
    conn: sqlite3.Connection | None = None,
) -> Iterator[sqlite3.Connection]:
    """Yield an existing connection or a new transactional one.

    Args:
        conn: Optional caller-owned connection.

    Yields:
        The supplied connection, or a new connection to :data:`DB_PATH`.

    Notes:
        When ``conn`` is supplied, this context does **not** commit, roll back
        or close it. The caller owns the transaction. When ``conn`` is omitted,
        this context commits on success, rolls back on failure and always
        closes the connection.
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


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """Convert one row to a plain dictionary, preserving ``None``."""
    return dict(row) if row is not None else None


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert a list of rows to a list of plain dictionaries."""
    return [dict(row) for row in rows]
