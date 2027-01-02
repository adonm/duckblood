# DuckBlood Python Binding

Native, zero-runtime-dependency Python binding for **DuckBlood** over the zero-unsafe
**C-ABI v2** shared library (`libduckblood.so`), with DB-API 2.0 compatibility,
DuckDB-style relations, and **Arrow C Data Interface** export through the
`__arrow_c_stream__` PyCapsule protocol.

## Install

```bash
# Build the C-ABI shared library from the repository root
blood build bindings/capi --emit cdylib --rt-prefix duckblood --opt 1 --lto off \
  -o .tmp/build/capi/libduckblood.so

# Optional: install the pure-Python package (no runtime dependencies)
pip install -e bindings/python
```

The loader searches `DUCKBLOOD_LIB`, then repository `.tmp/build/capi/`,
`.tmp/`, `.tmp/build/`, `build/capi/`, and the system library path.

Optional ecosystem extras (the core driver itself only uses `ctypes`):

```bash
pip install -e 'bindings/python[arrow]'   # pyarrow
pip install -e 'bindings/python[polars]'  # polars
pip install -e 'bindings/python[pandas]'  # pandas
```

## Quickstart

```python
import duckblood

with duckblood.connect(":memory:") as conn:
    conn.execute("CREATE TABLE items (id BIGINT, name VARCHAR, price DOUBLE)")
    conn.executemany("INSERT INTO items VALUES (?, ?, ?)",
                     [(1, "alpha", 10.5), (2, None, 20.0), (3, "gamma", 30.25)])

    cur = conn.execute("SELECT id, name, price FROM items ORDER BY id")
    print(cur.columns)  # ('id', 'name', 'price')
    print(cur.fetchall())

    # DuckDB-style Relation
    rel = conn.sql("SELECT * FROM items").filter("price > 15").order("id DESC").limit(5)
    print(rel.to_dicts())
    rel.show()

# File-backed persistent database (directory exported/imported via DuckDB EXPORT/IMPORT DATABASE)
with duckblood.connect("/path/to/db_dir") as conn:
    conn.execute("SELECT count(*) FROM items").fetchone()
```

Top-level helpers:

```python
duckblood.sql("SELECT 42 AS answer").fetchall()   # [(42,)]
duckblood.execute("SELECT ? + ?", [20, 22]).fetchone()  # (42,)
```

## DB-API 2.0

- `apilevel = "2.0"`, `threadsafety = 1`, `paramstyle = "qmark"`
- Positional parameters: `?` and numbered `$1`, `?1` (bound through `duckblood_bind_*`)
- `Connection.cursor()`, `execute()`, `executemany()`, `commit()`, `rollback()`, `begin()`,
  context managers, `closed`, `in_transaction`
- `Cursor.execute()`, `executemany()`, `fetchone()`, `fetchmany()`, `fetchall()`,
  `description`, `rowcount`, `lastrowid`, `columns`, `types`, iteration, `close()`
- Exception hierarchy: `Warning`, `Error`, `InterfaceError`, `DatabaseError`,
  `DataError`, `OperationalError`, `IntegrityError`, `InternalError`,
  `ProgrammingError`, `NotSupportedError`
- Type objects: `STRING`, `BINARY`, `NUMBER`, `DATETIME`, `DATE`, `TIME`,
  `TIMESTAMP`, `ROWID`

## Relation API

- `.columns`, `.types`, `.description`, `.rowcount`
- `.fetchone()`, `.fetchmany()`, `.fetchall()`, `.to_dicts()`, iteration
- Chaining: `.filter(expr)`, `.limit(n)`, `.order(expr)`, `.project(cols)`, `.count()`
- Display: `.show(max_rows=None)`
- Arrow/BI adapters: `.arrow()`, `.pl()`, `.df()`
- Arrow PyCapsule: `. __arrow_c_stream__()` (named `arrow_array_stream`) — also on `Cursor`

## Types

DuckBlood's C-ABI v2 maps values to `NULL`, `BIGINT` (int64), `DOUBLE`,
`VARCHAR`, `BLOB`, and `BOOLEAN` (plus `Date`/`Timestamp` rendered as
ISO text and composite/decimal values rendered as their SQL display text).
Python parameters accept `None`, `bool`, `int` (int64 range), `float`, `str`,
`bytes`/`bytearray`/`memoryview`, `date`, `datetime`, `time`, and `Decimal`.

## Testing

```bash
DUCKBLOOD_LIB=$PWD/.tmp/build/capi/libduckblood.so \
PYTHONPATH=$PWD/bindings/python \
python3 -m unittest discover -s bindings/python/tests -v
```
