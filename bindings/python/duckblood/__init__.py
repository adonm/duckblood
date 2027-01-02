"""DuckBlood native Python binding (DB-API 2.0 + Arrow C Data Interface).

The driver is pure standard-library ``ctypes`` and talks directly to
``libduckblood.so`` (DuckBlood C-ABI v2).
"""

from __future__ import annotations

# DB-API 2.0 module globals
apilevel = "2.0"
threadsafety = 1
paramstyle = "qmark"

__version__ = "0.17.0"

from ._capi import (
    ABI_VERSION,
    TYPE_BLOB,
    TYPE_BOOL,
    TYPE_DOUBLE,
    TYPE_INT64,
    TYPE_NULL,
    TYPE_TEXT,
    load_library,
)


# PEP 249 DB-API type objects
class _DBAPIType:
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"duckblood.{self.name}"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _DBAPIType):
            return self.name == other.name
        return self.name == other

    def __hash__(self) -> int:
        return hash(self.name)


STRING = _DBAPIType("STRING")
BINARY = _DBAPIType("BINARY")
NUMBER = _DBAPIType("NUMBER")
DATETIME = _DBAPIType("DATETIME")
DATE = _DBAPIType("DATE")
TIME = _DBAPIType("TIME")
TIMESTAMP = _DBAPIType("TIMESTAMP")
ROWID = _DBAPIType("ROWID")


class Warning(Exception):
    """DB-API warning."""


class Error(Exception):
    """Base class for all DuckBlood DB-API errors."""


class InterfaceError(Error):
    """Errors related to the database interface rather than the database itself."""


class DatabaseError(Error):
    """Errors related to the database."""


class DataError(DatabaseError):
    """Errors due to problems with processed data, such as invalid parameters."""


class OperationalError(DatabaseError):
    """Errors related to the database's operation, such as SQL execution failures."""


class IntegrityError(DatabaseError):
    """Errors when relational integrity is affected (constraints, keys)."""


class InternalError(DatabaseError):
    """Errors internal to the DuckBlood engine."""


class ProgrammingError(DatabaseError):
    """Errors such as bad SQL syntax, wrong parameter count, or misuse."""


class NotSupportedError(DatabaseError):
    """Errors when an unsupported API or operation is used."""


def connect(path: str = ":memory:", **kwargs) -> Connection:
    """Open a DuckBlood connection.

    ``path`` defaults to ``:memory:``. A non-memory path is a directory-backed
    persistent database that is exported/imported through ``EXPORT/IMPORT DATABASE``.
    """
    return Connection(path, **kwargs)


def sql(query: str, params=None, path: str = ":memory:") -> Relation:
    """Execute a SQL query and return a DuckDB-style :class:`Relation`."""
    conn = Connection(path)
    return Relation(conn, query, params)


def execute(query: str, params=None, path: str = ":memory:") -> Cursor:
    """Execute a SQL statement and return its :class:`Cursor`."""
    conn = Connection(path)
    return conn.execute(query, params)


def prepare(query: str, path: str = ":memory:") -> "PreparedStatement":
    """Prepare ``query`` on a new connection and return a reusable statement."""
    return Connection(path).prepare(query)


def version() -> str:
    """Return the C-ABI library version string."""
    return load_library().version()


def abi_version() -> int:
    """Return the DuckBlood C-ABI version (currently 2)."""
    return load_library().abi_version()


from .connection import Connection, Cursor, PreparedStatement, Relation


__all__ = [
    "ABI_VERSION",
    "Connection",
    "Cursor",
    "PreparedStatement",
    "Relation",
    "apilevel",
    "threadsafety",
    "paramstyle",
    "__version__",
    "connect",
    "sql",
    "execute",
    "prepare",
    "version",
    "abi_version",
    "load_library",
    "Warning",
    "Error",
    "InterfaceError",
    "DatabaseError",
    "DataError",
    "OperationalError",
    "IntegrityError",
    "InternalError",
    "ProgrammingError",
    "NotSupportedError",
    "STRING",
    "BINARY",
    "NUMBER",
    "DATETIME",
    "DATE",
    "TIME",
    "TIMESTAMP",
    "ROWID",
    "TYPE_NULL",
    "TYPE_INT64",
    "TYPE_DOUBLE",
    "TYPE_TEXT",
    "TYPE_BLOB",
    "TYPE_BOOL",
]
