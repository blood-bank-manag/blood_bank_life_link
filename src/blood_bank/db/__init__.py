"""
Writer: LifeLink Team

Public API of the database layer.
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
