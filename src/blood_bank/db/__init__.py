"""
Public API of the database layer.

The database package owns SQLite details: the configured database path,
connections, schema creation, repositories and CSV reports. Services should
import repositories explicitly::

    from blood_bank.db import donors_repo, units_repo
    from blood_bank.db.connection import get_connection

The connection helpers are re-exported here because they are used by the app,
the seed script and the tests. Repository modules stay separate so importing the
package does not eagerly pull every SQL module into memory.

Transaction ownership is the key convention:

* a repository call without ``conn`` owns its transaction;
* a repository call with ``conn`` leaves commit/rollback to the caller.

See :mod:`blood_bank.db.connection` for the full contract.
"""

from .connection import (
    DB_PATH,
    DEFAULT_DB_PATH,
    PROJECT_ROOT,
    connection_scope,
    get_connection,
    init_db,
    row_to_dict,
    rows_to_dicts,
    set_db_path,
)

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
