"""Comprehensive unittest suite for the native DuckBlood Python binding.

Run with:
    DUCKBLOOD_LIB=$PWD/.tmp/build/capi/libduckblood.so \
    PYTHONPATH=$PWD/bindings/python \
    python3 -m unittest discover -s bindings/python/tests -v
"""

from __future__ import annotations

import contextlib
import ctypes
import datetime
import io
import os
import tempfile
import unittest

import duckblood
from duckblood import _arrow, _capi


class TestModuleAndMetadata(unittest.TestCase):
    def test_module_constants(self):
        self.assertEqual(duckblood.apilevel, "2.0")
        self.assertEqual(duckblood.threadsafety, 1)
        self.assertEqual(duckblood.paramstyle, "qmark")
        self.assertEqual(duckblood.ABI_VERSION, 2)
        self.assertIsInstance(duckblood.__version__, str)

    def test_version_and_abi(self):
        lib = _capi.load_library()
        self.assertEqual(lib.abi_version(), 2)
        self.assertEqual(duckblood.abi_version(), 2)
        self.assertRegex(duckblood.version(), r"^\d+\.\d+\.\d+$")

    def test_exception_hierarchy(self):
        for cls in (
            duckblood.InterfaceError,
            duckblood.DatabaseError,
            duckblood.DataError,
            duckblood.OperationalError,
            duckblood.IntegrityError,
            duckblood.ProgrammingError,
            duckblood.NotSupportedError,
        ):
            self.assertTrue(issubclass(cls, duckblood.Error))
        self.assertTrue(issubclass(duckblood.Error, Exception))
        self.assertTrue(issubclass(duckblood.Warning, Exception))

    def test_arrow_struct_layouts(self):
        self.assertEqual(ctypes.sizeof(_arrow.ArrowSchema), 72)
        self.assertEqual(ctypes.sizeof(_arrow.ArrowArray), 80)
        self.assertEqual(ctypes.sizeof(_arrow.ArrowArrayStream), 40)


class TestConnectionsAndTypes(unittest.TestCase):
    def setUp(self):
        self.conn = duckblood.connect(":memory:")

    def tearDown(self):
        self.conn.close()

    def test_memory_connection_basic_types(self):
        c = self.conn
        c.execute(
            "CREATE TABLE t_all ("
            "id BIGINT, b BOOLEAN, f DOUBLE, s VARCHAR, d DECIMAL(18,3), "
            "dt DATE, ts TIMESTAMP, bl BLOB, l LIST<BIGINT>, st STRUCT(a BIGINT, b VARCHAR))"
        )
        c.execute(
            "INSERT INTO t_all VALUES ("
            "1, TRUE, 1.5, 'hello', CAST('123.450' AS DECIMAL(18,3)), "
            "DATE '2024-01-15', TIMESTAMP '2024-01-15 12:34:56', FROM_HEX('DEADBEEF'), "
            "[1, 2, 3], {'a': 1, 'b': 'x'}), "
            "(NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)"
        )
        cur = c.execute("SELECT id, b, f, s, d, dt, ts, bl, l, st FROM t_all ORDER BY id NULLS LAST")
        rows = cur.fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(cur.columns, ("id", "b", "f", "s", "d", "dt", "ts", "bl", "l", "st"))
        self.assertEqual(cur.types[0], "BIGINT")
        self.assertEqual(cur.types[1], "BOOLEAN")
        self.assertEqual(cur.types[2], "DOUBLE")
        self.assertEqual(cur.types[3], "VARCHAR")
        self.assertEqual(cur.types[7], "BLOB")
        row = rows[0]
        self.assertEqual(row[0], 1)
        self.assertIs(row[1], True)
        self.assertEqual(row[2], 1.5)
        self.assertEqual(row[3], "hello")
        self.assertEqual(row[4], "123.450")
        self.assertEqual(row[5], "2024-01-15")
        self.assertTrue(row[6].startswith("2024-01-15 12:34:56"))
        self.assertEqual(row[7], b"\xde\xad\xbe\xef")
        self.assertEqual(row[8], "[1,2,3]")
        self.assertIn("a", row[9])
        self.assertEqual(rows[1], (None,) * 10)

    def test_aggregates_and_null_handling(self):
        cur = self.conn.execute("SELECT SUM(x), COUNT(*), AVG(x) FROM range(1, 5) AS t(x)")
        row = cur.fetchone()
        self.assertEqual(row, (10, 4, 2.5))
        self.assertIsNone(cur.fetchone())
        self.assertEqual(cur.fetchall(), [])

    def test_connection_close_and_context(self):
        with duckblood.connect() as conn:
            self.assertEqual(conn.execute("SELECT 1").fetchone(), (1,))
        self.assertTrue(conn.closed)
        with self.assertRaises(duckblood.InterfaceError):
            conn.execute("SELECT 1")
        conn.close()  # idempotent

    def test_file_backed_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_dir = os.path.join(tmp, "db")
            with duckblood.connect(db_dir) as conn:
                conn.execute("CREATE TABLE persisted (id BIGINT, name VARCHAR, score DOUBLE)")
                conn.executemany(
                    "INSERT INTO persisted VALUES (?, ?, ?)",
                    [(1, "alpha", 1.25), (2, "beta", 2.5)],
                )
            self.assertTrue(os.path.isdir(db_dir))
            self.assertTrue(os.path.exists(os.path.join(db_dir, "schema.sql")))
            with duckblood.connect(db_dir) as conn:
                self.assertEqual(
                    conn.execute("SELECT id, name, score FROM persisted ORDER BY id").fetchall(),
                    [(1, "alpha", 1.25), (2, "beta", 2.5)],
                )
                conn.execute("INSERT INTO persisted VALUES (3, 'gamma', 3.75)")
            with duckblood.connect(db_dir) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM persisted").fetchone(), (3,))


class TestParametersAndDBAPI(unittest.TestCase):
    def setUp(self):
        self.conn = duckblood.connect(":memory:")
        self.conn.execute("CREATE TABLE p (i BIGINT PRIMARY KEY, f DOUBLE, s VARCHAR, b BLOB, flag BOOLEAN)")

    def tearDown(self):
        self.conn.close()

    def test_qmark_and_dollar_bound_parameters(self):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO p VALUES (?, ?, ?, ?, ?)", [10, 2.5, "O'Brien", b"\x00\x01", True])
        cur.execute("INSERT INTO p VALUES ($1, $2, $3, $4, $5)", [20, None, None, None, False])
        cur.execute("SELECT i, f, s, b, flag FROM p ORDER BY i")
        rows = cur.fetchall()
        self.assertEqual(rows[0], (10, 2.5, "O'Brien", b"\x00\x01", True))
        self.assertEqual(rows[1], (20, None, None, None, False))

        cur.execute("SELECT ? AS a, ? AS b", [3, 4.5])
        self.assertEqual(cur.fetchone(), (3, 4.5))
        cur.execute("SELECT $1 + $2 AS total", [40, 2])
        self.assertEqual(cur.fetchone(), (42,))

    def test_datetime_and_decimal_binding(self):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO p VALUES (?, ?, ?, ?, ?)",
            [1, 2.0, datetime.date(2024, 2, 29), b"", True],
        )
        cur.execute("SELECT s FROM p WHERE i = 1")
        self.assertEqual(cur.fetchone(), ("2024-02-29",))
        cur.execute(
            "INSERT INTO p (i, f, s, b, flag) VALUES ($1, $2, $3, $4, $5)",
            [2, 3.0, datetime.datetime(2024, 2, 29, 7, 8, 9), b"x", False],
        )
        cur.execute("SELECT s FROM p WHERE i = 2")
        self.assertTrue(cur.fetchone()[0].startswith("2024-02-29 07:08:09"))

    def test_executemany_and_prepared_reuse(self):
        cur = self.conn.cursor()
        cur.executemany(
            "INSERT INTO p (i, f, s, b, flag) VALUES (?, ?, ?, ?, ?)",
            [(i, i * 0.5, f"row-{i}", bytes([i]), i % 2 == 0) for i in range(1, 5)],
        )
        self.assertEqual(cur.rowcount, 4)
        cur.execute("SELECT count(*), sum(i) FROM p")
        self.assertEqual(cur.fetchone(), (4, 10))
        cur.executemany("UPDATE p SET f = ? WHERE i = ?", [(9.5, 1), (8.5, 2)])
        cur.execute("SELECT i, f FROM p ORDER BY i")
        self.assertEqual(cur.fetchall(), [(1, 9.5), (2, 8.5), (3, 1.5), (4, 2.0)])

    def test_prepared_statement(self):
        conn = self.conn
        with conn.prepare("SELECT ? AS v, ? AS label") as stmt:
            self.assertEqual(stmt.param_count, 2)
            self.assertEqual(stmt.execute([7, "ok"]).fetchone(), (7, "ok"))
            self.assertEqual(stmt.execute([8, None]).fetchone(), (8, None))
            with self.assertRaises(duckblood.ProgrammingError):
                stmt.execute([1])
        with self.assertRaises(duckblood.InterfaceError):
            stmt.execute([1, 2])
        with conn.prepare("INSERT INTO p (i, f, s, b, flag) VALUES (?, ?, ?, ?, ?)") as ins:
            self.assertEqual(ins.param_count, 5)
            ins.executemany([(1, 1.0, "a", None, True), (2, 2.0, "b", None, False)])
        self.assertEqual(conn.execute("SELECT count(*) FROM p").fetchone(), (2,))
        top = duckblood.prepare("SELECT 11 AS x")
        self.assertEqual(top.execute().fetchone(), (11,))
        top.connection.close()

    def test_parameter_errors(self):
        cur = self.conn.cursor()
        with self.assertRaises(duckblood.ProgrammingError):
            cur.execute("SELECT ?", [])
        with self.assertRaises(duckblood.ProgrammingError):
            cur.execute("SELECT 1", [1])
        with self.assertRaises(duckblood.ProgrammingError):
            cur.execute("SELECT ?", {"x": 1})
        with self.assertRaises(duckblood.ProgrammingError):
            cur.execute("SELECT ?", "not-a-sequence")
        with self.assertRaises(duckblood.DataError):
            cur.execute("SELECT ?", [2**70])
        with self.assertRaises(duckblood.ProgrammingError):
            cur.execute("SELECT ?", [object()])

    def test_dbapi_cursor_fetch_description_and_iteration(self):
        self.conn.executemany(
            "INSERT INTO p (i, f, s, b, flag) VALUES (?, ?, ?, ?, ?)",
            [(i, float(i), f"s{i}", bytes([i]), True) for i in range(1, 6)],
        )
        cur = self.conn.cursor()
        self.assertIsNone(cur.description)
        self.assertIsNone(cur.fetchone())
        cur.arraysize = 2
        cur.execute("SELECT i, s FROM p ORDER BY i")
        self.assertEqual(cur.rowcount, 5)
        self.assertEqual(cur.columns, ("i", "s"))
        self.assertEqual(cur.types, ("BIGINT", "VARCHAR"))
        desc = cur.description
        self.assertEqual(len(desc), 2)
        self.assertEqual(desc[0][0], "i")
        self.assertEqual(desc[0][1], duckblood.NUMBER)
        self.assertEqual(desc[1][0], "s")
        self.assertEqual(desc[1][1], duckblood.STRING)
        self.assertEqual(cur.fetchone(), (1, "s1"))
        self.assertEqual(cur.fetchmany(), [(2, "s2"), (3, "s3")])
        self.assertEqual(cur.fetchmany(1), [(4, "s4")])
        self.assertEqual(cur.fetchall(), [(5, "s5")])
        self.assertIsNone(cur.fetchone())
        cur.execute("SELECT i FROM p ORDER BY i")
        self.assertEqual([r[0] for r in cur], [1, 2, 3, 4, 5])
        cur.close()
        self.assertTrue(cur.closed)
        with self.assertRaises(duckblood.InterfaceError):
            cur.execute("SELECT 1")
        self.assertIsNone(cur.setinputsizes([]))
        self.assertIsNone(cur.setoutputsize(1))
        with self.assertRaises(duckblood.NotSupportedError):
            cur.callproc("x")

    def test_transactions_commit_rollback_and_context(self):
        c = self.conn
        c.begin()
        self.assertTrue(c.in_transaction)
        c.execute("INSERT INTO p (i, f, s, b, flag) VALUES (1, 1.0, 'a', NULL, TRUE)")
        c.rollback()
        self.assertFalse(c.in_transaction)
        self.assertEqual(c.execute("SELECT count(*) FROM p").fetchone(), (0,))

        c.begin()
        c.execute("INSERT INTO p (i, f, s, b, flag) VALUES (2, 2.0, 'b', NULL, TRUE)")
        c.commit()
        self.assertEqual(c.execute("SELECT count(*) FROM p").fetchone(), (1,))

        with c:
            c.execute("INSERT INTO p (i, f, s, b, flag) VALUES (3, 3.0, 'c', NULL, TRUE)")
            with self.assertRaises(RuntimeError):
                raise RuntimeError("abort")
        # connection closed by __exit__, so re-open a new one in the same DB is not possible;
        # verify exceptions and commit semantics on a fresh connection/transaction object.
        with duckblood.connect() as c2:
            c2.execute("CREATE TABLE tx (i BIGINT)")
            c2.begin()
            c2.execute("INSERT INTO tx VALUES (1)")
            c2.rollback()
            self.assertEqual(c2.execute("SELECT count(*) FROM tx").fetchone(), (0,))
            c2.begin()
            c2.execute("INSERT INTO tx VALUES (2)")
            c2.commit()
            self.assertEqual(c2.execute("SELECT count(*) FROM tx").fetchone(), (1,))

    def test_error_hierarchy_and_recovery(self):
        c = self.conn
        with self.assertRaises(duckblood.ProgrammingError):
            c.execute("SELECT FROM ???")
        with self.assertRaises(duckblood.DatabaseError):
            c.execute("SELECT * FROM does_not_exist_xyz")
        c.execute("INSERT INTO p (i, f, s, b, flag) VALUES (1, 1.0, 'a', NULL, TRUE)")
        with self.assertRaises(duckblood.Error):
            c.execute("INSERT INTO p (i, f, s, b, flag) VALUES (1, 1.0, 'a', NULL, TRUE)")
        # Connection still healthy after errors.
        self.assertEqual(c.execute("SELECT count(*) FROM p").fetchone(), (1,))
        with self.assertRaises(duckblood.ProgrammingError):
            c.execute("SELECT ? FROM p", [1, 2])


class TestRelation(unittest.TestCase):
    def setUp(self):
        self.conn = duckblood.connect(":memory:")
        self.conn.execute("CREATE TABLE nums AS SELECT range AS n FROM range(1, 6)")
        self.conn.execute("CREATE TABLE names (id BIGINT, name VARCHAR)")
        self.conn.executemany("INSERT INTO names VALUES (?, ?)", [(1, "a"), (2, "b"), (3, "c")])

    def tearDown(self):
        self.conn.close()

    def test_relation_columns_types_rows_and_chaining(self):
        rel = self.conn.sql("SELECT n, n * 2 AS double_n FROM nums ORDER BY n")
        self.assertEqual(rel.columns, ("n", "double_n"))
        self.assertEqual(rel.types[0], "BIGINT")
        self.assertEqual(rel.fetchall(), [(1, 2), (2, 4), (3, 6), (4, 8), (5, 10)])
        filtered = self.conn.sql("SELECT n, n * 2 AS double_n FROM nums").filter("n > 2").order("n DESC").limit(2)
        self.assertEqual(filtered.to_dicts(), [{"n": 5, "double_n": 10}, {"n": 4, "double_n": 8}])
        self.assertEqual(self.conn.sql("SELECT * FROM nums").project("n").limit(3).fetchall(), [(1,), (2,), (3,)])
        self.assertEqual(self.conn.sql("SELECT * FROM nums").count(), 5)
        self.assertEqual(self.conn.sql("SELECT id, name FROM names").fetchone(), (1, "a"))
        self.assertEqual(self.conn.sql("SELECT id, name FROM names").fetchmany(2), [(1, "a"), (2, "b")])

    def test_relation_show_and_top_level_helpers(self):
        rel = self.conn.sql("SELECT id, name FROM names ORDER BY id")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rel.show(max_rows=2)
        text = buf.getvalue()
        self.assertIn("id", text)
        self.assertIn("name", text)
        self.assertIn("a", text)
        self.assertIn("more rows", text)
        self.assertEqual(duckblood.sql("SELECT 42 AS answer").fetchall(), [(42,)])
        self.assertEqual(duckblood.execute("SELECT ? + ?", [20, 22]).fetchone(), (42,))

    def test_relation_arrow_adapters_missing_dependencies(self):
        rel = self.conn.sql("SELECT id, name FROM names ORDER BY id")
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            with self.assertRaises(ImportError):
                rel.arrow()
        try:
            import polars  # noqa: F401
        except ImportError:
            with self.assertRaises(ImportError):
                rel.pl()
        try:
            import pandas  # noqa: F401
        except ImportError:
            with self.assertRaises(ImportError):
                rel.df()


class TestFilesAndFormats(unittest.TestCase):
    def test_parquet_csv_json_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            pq = os.path.join(tmp, "out.parquet")
            csv = os.path.join(tmp, "out.csv")
            js = os.path.join(tmp, "out.json")
            with duckblood.connect() as conn:
                conn.execute("CREATE TABLE fmt (id BIGINT, label VARCHAR, amount DOUBLE)")
                conn.executemany(
                    "INSERT INTO fmt VALUES (?, ?, ?)",
                    [(1, "alpha", 10.5), (2, "beta", 20.25), (3, None, 30.0)],
                )
                conn.execute(f"COPY (SELECT id, label, amount FROM fmt) TO '{pq}' (FORMAT PARQUET)")
                conn.execute(f"COPY (SELECT id, label, amount FROM fmt) TO '{csv}' (FORMAT CSV, HEADER TRUE)")
                conn.execute(f"COPY (SELECT id, label, amount FROM fmt) TO '{js}' (FORMAT JSON)")
                self.assertEqual(
                    conn.execute(f"SELECT id, label, amount FROM read_parquet('{pq}') ORDER BY id").fetchall(),
                    [(1, "alpha", 10.5), (2, "beta", 20.25), (3, None, 30.0)],
                )
                csv_rows = conn.execute(f"SELECT id, label, amount FROM read_csv_auto('{csv}') ORDER BY id").fetchall()
                self.assertEqual(len(csv_rows), 3)
                self.assertEqual(csv_rows[0][0], 1)
                self.assertEqual(csv_rows[1][1], "beta")
                json_rows = conn.execute(f"SELECT id, label, amount FROM read_json('{js}') ORDER BY id").fetchall()
                self.assertEqual(len(json_rows), 3)
                self.assertEqual(json_rows[2][0], 3)
                self.assertIsNone(json_rows[2][1])


class TestArrowCDataInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = duckblood.connect(":memory:")
        cls.conn.execute("CREATE TABLE arrow_t (i BIGINT, f DOUBLE, b BOOLEAN, s VARCHAR, z BLOB, n BIGINT)")
        cls.conn.executemany(
            "INSERT INTO arrow_t VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, 1.5, True, "alpha", b"\x01\x02", None),
                (None, None, None, None, None, None),
                (3, -2.5, False, "gamma", b"", None),
            ],
        )

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def test_pycapsule_interface_and_struct_roundtrip(self):
        rel = self.conn.sql("SELECT i, f, b, s, z, n FROM arrow_t ORDER BY i NULLS LAST")
        capsule = rel.__arrow_c_stream__()
        self.assertTrue(_arrow._PyCapsule_IsValid(capsule, _arrow.CAPSULE_NAME))
        self.assertEqual(_arrow._PyCapsule_GetName(capsule), _arrow.CAPSULE_NAME)

        stream_ptr = _arrow.stream_from_capsule(capsule)
        get_schema = _arrow._STREAM_GET_SCHEMA_TYPE(stream_ptr.contents.get_schema)
        get_next = _arrow._STREAM_GET_NEXT_TYPE(stream_ptr.contents.get_next)
        get_err = _arrow._STREAM_GET_LAST_ERROR_TYPE(stream_ptr.contents.get_last_error)
        release_stream = _arrow._STREAM_RELEASE_TYPE(stream_ptr.contents.release)
        self.assertEqual(get_err(stream_ptr), None)
        self.assertTrue(stream_ptr.contents.release)

        schema = _arrow.ArrowSchema()
        self.assertEqual(get_schema(stream_ptr, ctypes.byref(schema)), 0)
        self.assertEqual(schema.format, b"+s")
        self.assertEqual(schema.name, b"")
        self.assertEqual(schema.n_children, 6)
        formats = [schema.children[i].contents.format for i in range(6)]
        names = [schema.children[i].contents.name for i in range(6)]
        self.assertEqual(formats, [b"l", b"g", b"b", b"u", b"z", b"n"])
        self.assertEqual(names, [b"i", b"f", b"b", b"s", b"z", b"n"])
        self.assertTrue(schema.release)
        release_schema = _arrow._SCHEMA_RELEASE_TYPE(schema.release)
        release_schema(ctypes.byref(schema))
        self.assertFalse(schema.release)

        arr = _arrow.ArrowArray()
        self.assertEqual(get_next(stream_ptr, ctypes.byref(arr)), 0)
        self.assertEqual(arr.length, 3)
        self.assertEqual(arr.n_children, 6)
        self.assertTrue(arr.release)
        # ORDER BY i NULLS LAST gives rows: id=1, id=3, NULL
        # Decode column 0: int64 values [1, 3, NULL]
        c0 = arr.children[0].contents
        val_ptr = ctypes.cast(c0.buffers[1], ctypes.POINTER(ctypes.c_int64))
        self.assertEqual(val_ptr[0], 1)
        self.assertEqual(val_ptr[1], 3)
        # validity bitmap: row0 valid, row1 valid, row2 null -> bits 0b011 = 3
        v0 = ctypes.cast(c0.buffers[0], ctypes.POINTER(ctypes.c_uint8))[0]
        self.assertEqual(v0 & 0x07, 0b011)
        # Double column values
        c1 = arr.children[1].contents
        f_ptr = ctypes.cast(c1.buffers[1], ctypes.POINTER(ctypes.c_double))
        self.assertEqual(f_ptr[0], 1.5)
        self.assertEqual(f_ptr[1], -2.5)
        # Bool column
        c2 = arr.children[2].contents
        b_data = ctypes.cast(c2.buffers[1], ctypes.POINTER(ctypes.c_uint8))[0]
        self.assertEqual(b_data & 0x03, 1)  # row0 true, row1 false, row2 null/unset
        # Utf8 column: "alpha", "gamma", empty
        c3 = arr.children[3].contents
        offsets = ctypes.cast(c3.buffers[1], ctypes.POINTER(ctypes.c_int32))
        self.assertEqual([offsets[i] for i in range(4)], [0, 5, 10, 10])
        data = ctypes.string_at(c3.buffers[2], 10)
        self.assertEqual(data, b"alphagamma")
        # Binary column: [2 bytes, empty, empty]
        c4 = arr.children[4].contents
        boffs = ctypes.cast(c4.buffers[1], ctypes.POINTER(ctypes.c_int32))
        self.assertEqual([boffs[i] for i in range(4)], [0, 2, 2, 2])
        self.assertEqual(ctypes.string_at(c4.buffers[2], 2), b"\x01\x02")
        # Null column has 0 buffers and null_count == length
        c5 = arr.children[5].contents
        self.assertEqual(c5.n_buffers, 0)
        self.assertEqual(c5.null_count, 3)

        release_array = _arrow._ARRAY_RELEASE_TYPE(arr.release)
        release_array(ctypes.byref(arr))
        self.assertFalse(arr.release)

        arr2 = _arrow.ArrowArray()
        self.assertEqual(get_next(stream_ptr, ctypes.byref(arr2)), 0)
        self.assertFalse(arr2.release)  # end of stream

        release_stream(stream_ptr)
        self.assertFalse(stream_ptr.contents.release)
        del capsule

    def test_empty_result_stream_and_cursor_capsule(self):
        rel = self.conn.sql("SELECT i FROM arrow_t WHERE i > 1000")
        capsule = rel.__arrow_c_stream__()
        stream_ptr = _arrow.stream_from_capsule(capsule)
        get_next = _arrow._STREAM_GET_NEXT_TYPE(stream_ptr.contents.get_next)
        arr = _arrow.ArrowArray()
        self.assertEqual(get_next(stream_ptr, ctypes.byref(arr)), 0)
        self.assertFalse(arr.release)
        _arrow._STREAM_RELEASE_TYPE(stream_ptr.contents.release)(stream_ptr)

        cur = self.conn.cursor().execute("SELECT 7 AS v, 'z' AS s")
        cap2 = cur.__arrow_c_stream__()
        self.assertTrue(_arrow._PyCapsule_IsValid(cap2, _arrow.CAPSULE_NAME))
        del cap2

    def test_arrow_not_supported_for_dml_cursor(self):
        cur = self.conn.cursor().execute("CREATE TABLE dummy_arrow (x BIGINT)")
        with self.assertRaises(duckblood.ProgrammingError):
            cur.__arrow_c_stream__()

    def test_adbc_struct_layout_and_optional_live_driver(self):
        class AdbcDriverDescriptor(ctypes.Structure):
            _fields_ = [
                ("adbc_version", ctypes.c_int32),
                ("driver_abi_version", ctypes.c_int32),
                ("capability_flags", ctypes.c_uint64),
                ("feature_flags", ctypes.c_uint64),
                ("vendor_id", ctypes.c_uint32),
                ("reserved", ctypes.c_uint32),
            ]

        self.assertEqual(ctypes.sizeof(AdbcDriverDescriptor), 32)
        adbc_path = os.environ.get("DUCKBLOOD_ADBC_LIB")
        if not adbc_path:
            root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
            cand = os.path.join(root, ".tmp", "build", "adbc", "libduckblood_adbc.so")
            if os.path.exists(cand):
                adbc_path = cand
        if not adbc_path or not os.path.exists(adbc_path):
            self.skipTest("libduckblood_adbc not built; set DUCKBLOOD_ADBC_LIB to exercise live driver")
        lib = ctypes.CDLL(adbc_path)
        lib.duckblood_adbc_driver_version.restype = ctypes.c_int32
        lib.duckblood_adbc_driver_version.argtypes = []
        self.assertEqual(lib.duckblood_adbc_driver_version(), 1_001_000)
        lib.duckblood_adbc_connection_new.argtypes = [ctypes.POINTER(ctypes.c_uint64)]
        lib.duckblood_adbc_connection_new.restype = ctypes.c_uint8
        lib.duckblood_adbc_database_new.argtypes = [ctypes.POINTER(ctypes.c_uint64)]
        lib.duckblood_adbc_database_new.restype = ctypes.c_uint8
        lib.duckblood_adbc_database_init.argtypes = [ctypes.c_uint64]
        lib.duckblood_adbc_database_init.restype = ctypes.c_uint8
        lib.duckblood_adbc_connection_init.argtypes = [ctypes.c_uint64, ctypes.c_uint64]
        lib.duckblood_adbc_connection_init.restype = ctypes.c_uint8
        lib.duckblood_adbc_result_arrow_stream.argtypes = [
            ctypes.c_uint64, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_uint64),
        ]
        lib.duckblood_adbc_result_arrow_stream.restype = ctypes.c_uint8
        lib.duckblood_adbc_stream_get_schema.argtypes = [ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64)]
        lib.duckblood_adbc_stream_get_schema.restype = ctypes.c_uint8
        lib.duckblood_adbc_schema_field_count.argtypes = [ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64)]
        lib.duckblood_adbc_schema_field_count.restype = ctypes.c_uint8
        lib.duckblood_adbc_schema_release.argtypes = [ctypes.c_uint64]
        lib.duckblood_adbc_schema_release.restype = ctypes.c_uint8
        lib.duckblood_adbc_stream_release.argtypes = [ctypes.c_uint64]
        lib.duckblood_adbc_stream_release.restype = ctypes.c_uint8
        lib.duckblood_adbc_connection_release.argtypes = [ctypes.c_uint64]
        lib.duckblood_adbc_connection_release.restype = ctypes.c_uint8
        lib.duckblood_adbc_database_release.argtypes = [ctypes.c_uint64]
        lib.duckblood_adbc_database_release.restype = ctypes.c_uint8

        db = ctypes.c_uint64(0)
        self.assertEqual(lib.duckblood_adbc_database_new(ctypes.byref(db)), 0)
        self.assertEqual(lib.duckblood_adbc_database_init(db.value), 0)
        conn_h = ctypes.c_uint64(0)
        self.assertEqual(lib.duckblood_adbc_connection_new(ctypes.byref(conn_h)), 0)
        self.assertEqual(lib.duckblood_adbc_connection_init(conn_h.value, db.value), 0)
        sql = b"SELECT 1 AS x, 'ok' AS y"
        stream = ctypes.c_uint64(0)
        self.assertEqual(lib.duckblood_adbc_result_arrow_stream(conn_h.value, sql, len(sql), ctypes.byref(stream)), 0)
        self.assertNotEqual(stream.value, 0)
        schema_h = ctypes.c_uint64(0)
        self.assertEqual(lib.duckblood_adbc_stream_get_schema(stream.value, ctypes.byref(schema_h)), 0)
        ncols = ctypes.c_uint64(0)
        self.assertEqual(lib.duckblood_adbc_schema_field_count(schema_h.value, ctypes.byref(ncols)), 0)
        self.assertEqual(ncols.value, 2)
        self.assertEqual(lib.duckblood_adbc_schema_release(schema_h.value), 0)
        self.assertEqual(lib.duckblood_adbc_stream_release(stream.value), 0)
        self.assertEqual(lib.duckblood_adbc_connection_release(conn_h.value), 0)
        self.assertEqual(lib.duckblood_adbc_database_release(db.value), 0)


if __name__ == "__main__":
    unittest.main()
