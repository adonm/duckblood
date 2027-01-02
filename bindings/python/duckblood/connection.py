"""DB-API 2.0 connection, cursor, and DuckDB-style Relation over C-ABI v2."""

from __future__ import annotations

import datetime as _dt
import decimal as _decimal
import os
import threading
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from . import _capi
from ._arrow import make_stream_capsule
from ._capi import (
    DONE,
    ERR_MISUSE,
    ERR_RANGE,
    ERR_SQL,
    OK,
    ROW,
    TYPE_BLOB,
    TYPE_BOOL,
    TYPE_DOUBLE,
    TYPE_INT64,
    TYPE_NAMES,
    TYPE_NULL,
    TYPE_TEXT,
)

# Populated by duckblood/__init__.py before importing this module.
from . import (
    BINARY,
    NUMBER,
    STRING,
    DataError,
    DatabaseError,
    Error,
    IntegrityError,
    InterfaceError,
    NotSupportedError,
    OperationalError,
    ProgrammingError,
)

_MUTATING_WORDS = {
    "INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "COPY",
    "MERGE", "TRUNCATE", "REPLACE", "IMPORT", "CALL", "GRANT", "REVOKE",
    "VACUUM", "ANALYZE", "ATTACH",
}
_READ_ONLY_WORDS = {
    "SELECT", "SHOW", "DESCRIBE", "DESC", "EXPLAIN", "SUMMARIZE", "PRAGMA",
    "VALUES", "TABLE", "FROM", "SET", "RESET", "USE", "DETACH", "BEGIN",
    "COMMIT", "ROLLBACK", "END", "START",
}


def _strip_leading_comments(sql: str) -> str:
    s = sql.lstrip()
    while True:
        if s.startswith("--"):
            nl = s.find("\n")
            if nl < 0:
                return ""
            s = s[nl + 1 :].lstrip()
        elif s.startswith("/*"):
            end = s.find("*/")
            if end < 0:
                return ""
            s = s[end + 2 :].lstrip()
        else:
            return s


def _first_keyword(sql: str) -> str:
    s = _strip_leading_comments(sql)
    out = []
    for ch in s:
        if ch.isalpha() or ch == "_":
            out.append(ch.upper())
        else:
            break
    return "".join(out)


def _is_mutating(sql: str) -> bool:
    up = _strip_leading_comments(sql).upper()
    kw = _first_keyword(sql)
    if kw in _READ_ONLY_WORDS or kw in ("WITH",):
        if kw == "WITH":
            return any(w in up for w in ("INSERT", "UPDATE", "DELETE", "MERGE"))
        return False
    if kw in _MUTATING_WORDS:
        return True
    return not kw.startswith("SELECT")


def _error_for(message: str, rc: int = 0) -> Error:
    msg = message or f"DuckBlood C-ABI error {rc}"
    low = msg.lower()
    if any(k in low for k in ("primary key", "unique", "constraint", "not null", "foreign key", "duplicate key", "integrity")):
        return IntegrityError(msg)
    if rc == ERR_RANGE:
        return ProgrammingError(msg)
    if rc == ERR_MISUSE:
        return InterfaceError(msg)
    if any(
        k in low
        for k in (
            "syntax", "parse", "expected", "unexpected", "no such", "unknown",
            "does not exist", "not found", "not supported", "cannot prepare",
            "invalid input", "empty sql", "binder", "column", "table",
            "parameter index", "out of range",
        )
    ):
        return ProgrammingError(msg)
    if any(k in low for k in ("invalid utf-8", "unsupported type", "cannot bind")):
        return DataError(msg)
    if rc == ERR_SQL:
        return OperationalError(msg)
    return DatabaseError(msg)


def _bind_one(lib: _capi.Lib, stmt: int, idx: int, value: Any) -> int:
    if value is None:
        return lib.bind_null(stmt, idx)
    if isinstance(value, bool):
        return lib.bind_bool(stmt, idx, value)
    if isinstance(value, int):
        if value < -(2**63) or value > 2**63 - 1:
            raise DataError(f"integer parameter out of int64 range: {value}")
        return lib.bind_int64(stmt, idx, value)
    if isinstance(value, float):
        return lib.bind_double(stmt, idx, value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return lib.bind_blob(stmt, idx, bytes(value))
    if isinstance(value, str):
        return lib.bind_text(stmt, idx, value)
    if isinstance(value, _dt.datetime):
        return lib.bind_text(stmt, idx, value.isoformat(" "))
    if isinstance(value, _dt.date):
        return lib.bind_text(stmt, idx, value.isoformat())
    if isinstance(value, _dt.time):
        return lib.bind_text(stmt, idx, value.isoformat())
    if isinstance(value, _decimal.Decimal):
        return lib.bind_text(stmt, idx, str(value))
    raise ProgrammingError(f"unsupported parameter type: {type(value).__name__}")


class Cursor:
    """DB-API 2.0 cursor with eager row materialization."""

    def __init__(self, connection: "Connection") -> None:
        self.connection = connection
        self.arraysize = 1
        self._closed = False
        self._rows: List[Tuple[Any, ...]] = []
        self._index = 0
        self._columns: Tuple[str, ...] = ()
        self._raw_types: List[Optional[int]] = []
        self._types: Tuple[str, ...] = ()
        self._description: Optional[Tuple[Tuple[Any, ...], ...]] = None
        self._rowcount = -1
        self._lastrowid: Optional[int] = None

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def columns(self) -> Tuple[str, ...]:
        return self._columns

    @property
    def types(self) -> Tuple[str, ...]:
        return self._types

    @property
    def description(self) -> Optional[Tuple[Tuple[Any, ...], ...]]:
        return self._description

    @property
    def rowcount(self) -> int:
        return self._rowcount

    @property
    def lastrowid(self) -> Optional[int]:
        return self._lastrowid

    def _ensure_open(self) -> None:
        if self._closed:
            raise InterfaceError("cursor is closed")
        if self.connection.closed:
            raise InterfaceError("connection is closed")

    def _install_result(
        self,
        columns: Tuple[str, ...],
        raw_types: List[Optional[int]],
        rows: List[Tuple[Any, ...]],
        rowcount: int,
    ) -> None:
        self._columns = tuple(columns)
        self._raw_types = list(raw_types)
        self._types = tuple(TYPE_NAMES.get(t, "NULL") if t is not None else "NULL" for t in self._raw_types)
        self._rows = list(rows)
        self._index = 0
        self._rowcount = rowcount
        if self._columns:
            desc = []
            for i, name in enumerate(self._columns):
                raw = self._raw_types[i] if i < len(self._raw_types) else None
                if raw in (TYPE_INT64, TYPE_DOUBLE, TYPE_BOOL):
                    tc = NUMBER
                elif raw == TYPE_BLOB:
                    tc = BINARY
                else:
                    tc = STRING
                desc.append((name, tc, None, None, None, None, True))
            self._description = tuple(desc)
        else:
            self._description = None

    def execute(self, query: str, params: Any = None) -> "Cursor":
        self._ensure_open()
        if not isinstance(query, str):
            raise ProgrammingError("SQL query must be a string")
        columns, raw_types, rows = self.connection._run_statement(query, params)
        is_result = bool(columns)
        self._install_result(columns, raw_types, rows, len(rows) if is_result else -1)
        self.connection._after_sql(query)
        return self

    def executemany(self, query: str, seq_of_params: Sequence[Any]) -> "Cursor":
        self._ensure_open()
        if not isinstance(query, str):
            raise ProgrammingError("SQL query must be a string")
        seq = list(seq_of_params)
        columns, raw_types, rows = self.connection._run_many(query, seq)
        if columns:
            self._install_result(columns, raw_types, rows, len(rows))
        else:
            self._install_result((), [], [], len(seq))
        self.connection._after_sql(query)
        return self

    def _rows_left(self) -> List[Tuple[Any, ...]]:
        self._ensure_open()
        return self._rows[self._index :]

    def fetchone(self) -> Optional[Tuple[Any, ...]]:
        self._ensure_open()
        if self._index >= len(self._rows):
            return None
        row = self._rows[self._index]
        self._index += 1
        return row

    def fetchmany(self, size: Optional[int] = None) -> List[Tuple[Any, ...]]:
        self._ensure_open()
        n = self.arraysize if size is None else int(size)
        if n < 0:
            n = 0
        out = self._rows[self._index : self._index + n]
        self._index += len(out)
        return list(out)

    def fetchall(self) -> List[Tuple[Any, ...]]:
        self._ensure_open()
        out = list(self._rows[self._index :])
        self._index = len(self._rows)
        return out

    def to_dicts(self) -> List[Dict[str, Any]]:
        rows = self.fetchall()
        cols = self._columns
        return [dict(zip(cols, row)) for row in rows]

    def __iter__(self) -> Iterator[Tuple[Any, ...]]:
        self._ensure_open()
        return self

    def __next__(self) -> Tuple[Any, ...]:
        row = self.fetchone()
        if row is None:
            raise StopIteration
        return row

    def __arrow_c_stream__(self, requested_schema: Any = None) -> Any:
        self._ensure_open()
        if not self._columns:
            raise ProgrammingError("cursor has no result set to export as Arrow")
        return make_stream_capsule(self._columns, self._rows, self._types)

    def close(self) -> None:
        self._closed = True
        self._rows = []
        self._description = None
        self._index = 0

    def setinputsizes(self, sizes: Any) -> None:
        return None

    def setoutputsize(self, size: Any, column: Any = None) -> None:
        return None

    def callproc(self, procname: str, parameters: Any = None) -> Any:
        raise NotSupportedError("stored procedures are not supported")

    def __enter__(self) -> "Cursor":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


class Relation:
    """Lazy DuckDB-style relation wrapper with Arrow/Polars/Pandas adapters."""

    def __init__(self, connection: "Connection", sql: str, params: Any = None) -> None:
        self._conn = connection
        self._sql = sql
        self._params = params
        self._cursor: Optional[Cursor] = None
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise InterfaceError("relation is closed")
        if self._conn.closed:
            raise InterfaceError("connection is closed")

    def _materialize(self) -> Cursor:
        self._ensure_open()
        if self._cursor is None:
            cur = self._conn.cursor()
            cur.execute(self._sql, self._params)
            self._cursor = cur
        return self._cursor

    @property
    def columns(self) -> Tuple[str, ...]:
        return self._materialize().columns

    @property
    def types(self) -> Tuple[str, ...]:
        return self._materialize().types

    @property
    def description(self) -> Optional[Tuple[Tuple[Any, ...], ...]]:
        return self._materialize().description

    @property
    def rowcount(self) -> int:
        return self._materialize().rowcount

    def fetchone(self) -> Optional[Tuple[Any, ...]]:
        return self._materialize().fetchone()

    def fetchmany(self, size: Optional[int] = None) -> List[Tuple[Any, ...]]:
        return self._materialize().fetchmany(size)

    def fetchall(self) -> List[Tuple[Any, ...]]:
        return self._materialize().fetchall()

    def to_dicts(self) -> List[Dict[str, Any]]:
        cur = self._materialize()
        cols = cur.columns
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def __iter__(self) -> Iterator[Tuple[Any, ...]]:
        return iter(self._materialize())

    def filter(self, condition: str) -> "Relation":
        if not isinstance(condition, str) or not condition.strip():
            raise ProgrammingError("filter condition must be a non-empty SQL expression")
        return Relation(self._conn, f"SELECT * FROM ({self._sql}) AS _rel WHERE {condition}", self._params)

    def limit(self, n: int) -> "Relation":
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ProgrammingError("limit must be a non-negative integer")
        return Relation(self._conn, f"SELECT * FROM ({self._sql}) AS _rel LIMIT {int(n)}", self._params)

    def order(self, expression: str) -> "Relation":
        if not isinstance(expression, str) or not expression.strip():
            raise ProgrammingError("order expression must be a non-empty SQL expression")
        return Relation(self._conn, f"SELECT * FROM ({self._sql}) AS _rel ORDER BY {expression}", self._params)

    def project(self, columns: Any) -> "Relation":
        if isinstance(columns, str):
            cols = columns
        else:
            cols = ", ".join(str(c) for c in columns)
        if not cols.strip():
            raise ProgrammingError("project requires at least one column")
        return Relation(self._conn, f"SELECT {cols} FROM ({self._sql}) AS _rel", self._params)

    def count(self) -> int:
        cur = self._conn.cursor()
        cur.execute(f"SELECT count(*) FROM ({self._sql}) AS _rel", self._params)
        row = cur.fetchone()
        return int(row[0]) if row else 0

    def show(self, max_rows: Optional[int] = None) -> None:
        cur = self._materialize()
        rows = cur._rows_left()
        cols = cur.columns
        if max_rows is not None and len(rows) > max_rows:
            display = rows[:max_rows]
            truncated = True
        else:
            display = rows
            truncated = False
        widths = [len(str(c)) for c in cols]
        for row in display:
            for i, v in enumerate(row):
                if i < len(widths):
                    widths[i] = max(widths[i], len("NULL" if v is None else str(v)))
        def fmt_row(vals: Sequence[Any]) -> str:
            cells = []
            for i, v in enumerate(vals):
                s = "NULL" if v is None else str(v)
                cells.append(s.ljust(widths[i]))
            return " | ".join(cells)
        print(fmt_row(cols))
        print("-+-".join("-" * w for w in widths))
        for row in display:
            print(fmt_row(row))
        if truncated:
            print(f"... ({len(rows) - len(display)} more rows)")

    def arrow(self) -> Any:
        try:
            import pyarrow as pa  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "pyarrow is required for Relation.arrow(); install with: pip install duckblood[arrow]"
            ) from exc
        try:
            return pa.table(self)
        except Exception:
            try:
                return pa.RecordBatchReader.from_stream(self).read_all()
            except Exception:
                return pa.Table.from_pydict({c: [r[i] for r in self.fetchall()] for i, c in enumerate(self.columns)})

    def pl(self) -> Any:
        try:
            import polars as pl  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "polars is required for Relation.pl(); install with: pip install duckblood[polars]"
            ) from exc
        try:
            return pl.from_arrow(self)
        except Exception:
            return pl.DataFrame(self.to_dicts())

    def df(self) -> Any:
        try:
            import pandas as pd  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "pandas is required for Relation.df(); install with: pip install duckblood[pandas]"
            ) from exc
        try:
            pa_tbl = self.arrow()
            return pa_tbl.to_pandas()
        except Exception:
            return pd.DataFrame(self.to_dicts())

    def __arrow_c_stream__(self, requested_schema: Any = None) -> Any:
        cur = self._materialize()
        if not cur.columns:
            raise ProgrammingError("relation has no result set to export as Arrow")
        return make_stream_capsule(cur.columns, cur._rows, cur._types)

    def close(self) -> None:
        self._closed = True
        if self._cursor is not None:
            self._cursor.close()
            self._cursor = None

    def __enter__(self) -> "Relation":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


class PreparedStatement:
    """Reusable prepared SQL statement bound to a Connection."""

    def __init__(self, connection: "Connection", query: str) -> None:
        if not isinstance(query, str):
            raise ProgrammingError("SQL query must be a string")
        self.connection = connection
        self.query = query
        self._closed = False
        self.param_count = 0
        with connection._lock:
            connection._ensure_open()
            rc, stmt = connection._lib.prepare(connection._db, query)
            if rc != OK or stmt == 0:
                msg = connection._lib.last_error(connection._db) or "failed to prepare SQL statement"
                raise _error_for(msg, rc)
            try:
                count = connection._lib.bind_parameter_count(stmt)
                self.param_count = 0 if count < 0 else count
            finally:
                connection._lib.finalize(stmt)

    @property
    def closed(self) -> bool:
        return self._closed

    def _ensure_open(self) -> None:
        if self._closed:
            raise InterfaceError("prepared statement is closed")
        if self.connection.closed:
            raise InterfaceError("connection is closed")

    def execute(self, params: Any = None) -> Cursor:
        self._ensure_open()
        return self.connection.execute(self.query, params)

    def executemany(self, seq_of_params: Sequence[Any]) -> Cursor:
        self._ensure_open()
        return self.connection.executemany(self.query, seq_of_params)

    def close(self) -> None:
        self._closed = True

    def __enter__(self) -> "PreparedStatement":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


class Connection:
    """DB-API 2.0 connection over a libduckblood C-ABI v2 handle."""

    def __init__(self, path: str = ":memory:", **kwargs: Any) -> None:
        self._lib = _capi.load_library(kwargs.get("lib"))
        raw_path = "" if path is None else str(path)
        self.path = raw_path or ":memory:"
        self._memory = self.path in ("", ":memory:", "file::memory:")
        self._persistent_path = None if self._memory else self.path
        self._closed = False
        self._db = 0
        self._dirty = False
        self._in_tx = False
        self._lock = threading.RLock()
        self._prepared_sql: Optional[str] = None
        rc, db = self._lib.open(":memory:")
        if rc != OK or db == 0:
            raise OperationalError(f"duckblood_open failed with rc={rc}")
        self._db = db
        if self._persistent_path:
            try:
                schema = os.path.join(self._persistent_path, "schema.sql")
                if os.path.isdir(self._persistent_path) and os.path.exists(schema):
                    self._exec_raw(f"IMPORT DATABASE '{self._quote_path(self._persistent_path)}'")
                    self._dirty = False
            except Exception:
                self._close_handle()
                raise

    @staticmethod
    def _quote_path(path: str) -> str:
        return path.replace("'", "''")

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def in_transaction(self) -> bool:
        return self._in_tx

    def _ensure_open(self) -> None:
        if self._closed or not self._db:
            raise InterfaceError("connection is closed")

    def _close_handle(self) -> None:
        db = self._db
        self._db = 0
        if db:
            try:
                self._lib.close(db)
            except Exception:
                pass

    def _exec_raw(self, sql: str) -> None:
        with self._lock:
            self._ensure_open()
            rc = self._lib.exec(self._db, sql)
            if rc != OK:
                msg = self._lib.last_error(self._db)
                raise _error_for(msg, rc)
            self._dirty = True

    def _bind_params(self, stmt: int, params: Any, sql: str = "") -> None:
        lib = self._lib
        count = lib.bind_parameter_count(stmt)
        if count < 0:
            msg = lib.last_error(stmt) or "cannot inspect statement parameters"
            raise InterfaceError(msg)
        if params is None:
            vals: Tuple[Any, ...] = ()
        elif isinstance(params, Mapping):
            raise ProgrammingError("named parameter mappings are unsupported; paramstyle is qmark")
        elif isinstance(params, (str, bytes, bytearray, memoryview)):
            raise ProgrammingError("parameters must be a sequence, not a scalar")
        else:
            vals = tuple(params)
        if len(vals) != count:
            raise ProgrammingError(f"SQL expects {count} bound parameter(s), got {len(vals)}")
        for idx, val in enumerate(vals, 1):
            rc = _bind_one(lib, stmt, idx, val)
            if rc != OK:
                msg = lib.last_error(stmt) or f"bind failed for parameter {idx}"
                raise _error_for(msg, rc)
            if rc == ERR_RANGE:
                raise ProgrammingError(lib.last_error(stmt))

    def _result_meta(self, stmt: int) -> Tuple[Tuple[str, ...], int]:
        lib = self._lib
        ncols = lib.column_count(stmt)
        if ncols < 0:
            msg = lib.last_error(stmt) or "failed to read column count"
            raise _error_for(msg, ncols)
        names = []
        for c in range(ncols):
            names.append(lib.column_name(stmt, c))
        return tuple(names), ncols

    def _decode_row(self, stmt: int, ncols: int, raw_types: List[Optional[int]]) -> Tuple[Any, ...]:
        lib = self._lib
        out: List[Any] = []
        for c in range(ncols):
            isnull = lib.column_is_null(stmt, c)
            if isnull < 0:
                msg = lib.last_error(stmt) or "no active row on statement"
                raise InterfaceError(msg)
            if isnull == 1:
                out.append(None)
                continue
            typ = lib.column_type(stmt, c)
            if typ < 0:
                msg = lib.last_error(stmt) or "failed to decode column type"
                raise InterfaceError(msg)
            if raw_types[c] is None:
                raw_types[c] = typ
            if typ == TYPE_INT64:
                out.append(lib.column_int64(stmt, c))
            elif typ == TYPE_DOUBLE:
                out.append(lib.column_double(stmt, c))
            elif typ == TYPE_BOOL:
                out.append(lib.column_bool(stmt, c))
            elif typ == TYPE_TEXT:
                out.append(lib.column_text(stmt, c).decode("utf-8", "replace"))
            elif typ == TYPE_BLOB:
                out.append(lib.column_blob(stmt, c))
            elif typ == TYPE_NULL:
                out.append(None)
            else:
                msg = lib.last_error(stmt) or f"unknown column type {typ}"
                raise InterfaceError(msg)
        return tuple(out)

    def _drain(self, stmt: int) -> Tuple[Tuple[str, ...], List[Optional[int]], List[Tuple[Any, ...]]]:
        lib = self._lib
        columns: Tuple[str, ...] = ()
        raw_types: List[Optional[int]] = []
        rows: List[Tuple[Any, ...]] = []
        meta_done = False
        ncols = 0
        first = True
        while True:
            rc = lib.step(stmt)
            if rc == ROW:
                if not meta_done:
                    columns, ncols = self._result_meta(stmt)
                    raw_types = [None] * ncols
                    meta_done = True
                rows.append(self._decode_row(stmt, ncols, raw_types))
            elif rc == DONE:
                if not meta_done:
                    columns, ncols = self._result_meta(stmt)
                    raw_types = [None] * ncols
                    meta_done = True
                break
            elif rc == ERR_SQL or rc < 0:
                msg = lib.last_error(stmt) or lib.last_error(self._db) or f"SQL execution failed ({rc})"
                raise _error_for(msg, rc)
            else:
                msg = lib.last_error(stmt) or f"unexpected step status {rc}"
                raise InterfaceError(msg)
            first = False
        return columns, raw_types, rows

    def _run_statement(self, sql: str, params: Any = None) -> Tuple[Tuple[str, ...], List[Optional[int]], List[Tuple[Any, ...]]]:
        with self._lock:
            self._ensure_open()
            lib = self._lib
            rc, stmt = lib.prepare(self._db, sql)
            if rc != OK or stmt == 0:
                msg = lib.last_error(self._db) or "failed to prepare SQL statement"
                raise _error_for(msg, rc)
            try:
                self._bind_params(stmt, params, sql)
                return self._drain(stmt)
            finally:
                lib.finalize(stmt)

    def _run_many(self, sql: str, seq: Sequence[Any]) -> Tuple[Tuple[str, ...], List[Optional[int]], List[Tuple[Any, ...]]]:
        with self._lock:
            self._ensure_open()
            lib = self._lib
            rc, stmt = lib.prepare(self._db, sql)
            if rc != OK or stmt == 0:
                msg = lib.last_error(self._db) or "failed to prepare SQL statement"
                raise _error_for(msg, rc)
            columns: Tuple[str, ...] = ()
            raw_types: List[Optional[int]] = []
            all_rows: List[Tuple[Any, ...]] = []
            try:
                first = True
                for params in seq:
                    if not first:
                        rc_reset = lib.reset(stmt)
                        if rc_reset != OK:
                            raise InterfaceError(lib.last_error(stmt) or "failed to reset statement")
                        rc_clear = lib.clear_bindings(stmt)
                        if rc_clear != OK:
                            raise InterfaceError(lib.last_error(stmt) or "failed to clear bindings")
                    first = False
                    self._bind_params(stmt, params, sql)
                    cols, rtypes, rows = self._drain(stmt)
                    if not columns and cols:
                        columns = cols
                        raw_types = rtypes
                    elif columns and rtypes:
                        for i, t in enumerate(rtypes):
                            if i < len(raw_types) and raw_types[i] is None and t is not None:
                                raw_types[i] = t
                    all_rows.extend(rows)
                if not seq:
                    # Still surface parse/empty-statement errors for zero-row executemany.
                    pass
            finally:
                lib.finalize(stmt)
            return columns, raw_types, all_rows

    def _after_sql(self, sql: str) -> None:
        kw = _first_keyword(sql)
        up = _strip_leading_comments(sql).upper()
        if kw == "BEGIN" or up.startswith("START TRANSACTION"):
            self._in_tx = True
        elif kw in ("COMMIT", "ROLLBACK", "END"):
            self._in_tx = False
        if _is_mutating(sql):
            self._dirty = True

    def cursor(self) -> Cursor:
        self._ensure_open()
        return Cursor(self)

    def execute(self, query: str, params: Any = None) -> Cursor:
        return self.cursor().execute(query, params)

    def executemany(self, query: str, seq_of_params: Sequence[Any]) -> Cursor:
        return self.cursor().executemany(query, seq_of_params)

    def sql(self, query: str, params: Any = None) -> Relation:
        self._ensure_open()
        return Relation(self, query, params)

    def prepare(self, query: str) -> PreparedStatement:
        self._ensure_open()
        return PreparedStatement(self, query)

    def begin(self) -> None:
        with self._lock:
            self._ensure_open()
            if self._in_tx:
                raise ProgrammingError("transaction already active")
            self._exec_raw("BEGIN")
            self._in_tx = True

    def commit(self) -> None:
        with self._lock:
            self._ensure_open()
            if self._in_tx:
                lib = self._lib
                rc = lib.exec(self._db, "COMMIT")
                if rc != OK:
                    msg = lib.last_error(self._db) or "commit failed"
                    raise _error_for(msg, rc)
                self._in_tx = False
                self._dirty = True

    def rollback(self) -> None:
        with self._lock:
            self._ensure_open()
            if self._in_tx:
                lib = self._lib
                rc = lib.exec(self._db, "ROLLBACK")
                if rc != OK:
                    msg = lib.last_error(self._db) or "rollback failed"
                    raise _error_for(msg, rc)
                self._in_tx = False

    def export_database(self, directory: str) -> None:
        with self._lock:
            self._ensure_open()
            os.makedirs(directory, exist_ok=True)
            self._exec_raw(f"EXPORT DATABASE '{self._quote_path(directory)}'")

    def import_database(self, directory: str) -> None:
        with self._lock:
            self._ensure_open()
            self._exec_raw(f"IMPORT DATABASE '{self._quote_path(directory)}'")

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            export_err: Optional[BaseException] = None
            if self._persistent_path and self._dirty and self._db:
                try:
                    os.makedirs(self._persistent_path, exist_ok=True)
                    rc = self._lib.exec(self._db, f"EXPORT DATABASE '{self._quote_path(self._persistent_path)}'")
                    if rc != OK:
                        msg = self._lib.last_error(self._db) or "failed to persist database"
                        export_err = _error_for(msg, rc)
                    else:
                        self._dirty = False
                except BaseException as exc:  # pragma: no cover - filesystem errors
                    export_err = exc
            self._closed = True
            self._close_handle()
            self._in_tx = False
            if export_err is not None:
                raise export_err

    def __del__(self) -> None:
        try:
            if not getattr(self, "_closed", True) and getattr(self, "_db", 0):
                self.close()
        except Exception:
            pass

    def __enter__(self) -> "Connection":
        self._ensure_open()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            if exc_type is None and self._in_tx:
                self.commit()
            elif exc_type is not None and self._in_tx:
                try:
                    self.rollback()
                except Exception:
                    pass
        finally:
            self.close()
