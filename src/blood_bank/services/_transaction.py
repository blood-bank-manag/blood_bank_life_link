"""
Transaction boundary for service-layer writes.

Repositories accept an optional connection and deliberately leave commit and
rollback to the caller when one is supplied. Services therefore wrap each
multi-step write in :func:`transaction`, so a failure cannot leave a partial
change behind.

This module is private. Import the public services from ``blood_bank.services``.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

__all__ = ("transaction",)


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Yield ``conn`` and commit on success, rolling back on any exception.

    The connection is not closed: the service owns its lifetime. The original
    exception is re-raised after the rollback so callers see the real failure.
    """
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
