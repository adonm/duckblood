"""Typed ctypes loader and thin wrappers for libduckblood C-ABI v2."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys
from pathlib import Path
from typing import Optional

ABI_VERSION = 2

TRAP = 0
OK = 1
ROW = 100
DONE = 101
ERR = -1
ERR_MISUSE = -2
ERR_NOMEM = -3
ERR_SQL = -4
ERR_RANGE = -5

TYPE_NULL = 0
TYPE_INT64 = 1
TYPE_DOUBLE = 2
TYPE_TEXT = 3
TYPE_BLOB = 4
TYPE_BOOL = 5

TYPE_NAMES = {
    TYPE_NULL: "NULL",
    TYPE_INT64: "BIGINT",
    TYPE_DOUBLE: "DOUBLE",
    TYPE_TEXT: "VARCHAR",
    TYPE_BLOB: "BLOB",
    TYPE_BOOL: "BOOLEAN",
}

_lib: Optional["Lib"] = None
_lib_path: Optional[str] = None


def _repo_root() -> Path:
    # bindings/python/duckblood/_capi.py -> repo root
    return Path(__file__).resolve().parents[3]


def _lib_names() -> list[str]:
    if sys.platform == "darwin":
        return ["libduckblood.dylib"]
    if os.name == "nt":
        return ["duckblood.dll"]
    return ["libduckblood.so"]


def candidate_paths() -> list[str]:
    paths: list[str] = []
    env = os.environ.get("DUCKBLOOD_LIB")
    if env:
        paths.append(env)
    names = _lib_names()
    roots = [
        Path.cwd(),
        _repo_root(),
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parent / "lib",
    ]
    for root in roots:
        for sub in (".tmp/build/capi", ".tmp/build", ".tmp", "build/capi", "target/release", "target/debug", ""):
            for name in names:
                paths.append(str(root / sub / name) if sub else str(root / name))
    found = ctypes.util.find_library("duckblood")
    if found:
        paths.append(found)
    # Keep order, de-duplicate
    seen = set()
    out = []
    for p in paths:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


class Lib:
    """Typed wrapper around the loaded ``libduckblood`` shared library."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.cdll = ctypes.CDLL(path)
        self._bind()
        enter = getattr(self.cdll, "duckblood_thread_enter", None)
        if enter is not None:
            enter.argtypes = []
            enter.restype = ctypes.c_int32
            # Adopt the calling thread's arena for foreign-thread embedding.
            rc = enter()
            if rc < 0:
                raise OSError(f"duckblood_thread_enter failed with {rc}")
        self._trap_msg = getattr(self.cdll, "duckblood_last_trap_msg", None)
        if self._trap_msg is not None:
            self._trap_msg.argtypes = []
            self._trap_msg.restype = ctypes.c_char_p
        self._trap_code = getattr(self.cdll, "duckblood_last_trap_code", None)
        if self._trap_code is not None:
            self._trap_code.argtypes = []
            self._trap_code.restype = ctypes.c_int32

    def _bind(self) -> None:
        c = self.cdll
        i32, u32, u64, i64 = ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_int64
        f64 = ctypes.c_double
        vp, sz = ctypes.c_void_p, ctypes.c_size_t
        u64p = ctypes.POINTER(u64)
        cp = ctypes.c_char_p

        def sig(name, restype, argtypes):
            fn = getattr(c, name, None)
            if fn is None:
                raise AttributeError(f"missing C-ABI symbol: {name}")
            fn.restype = restype
            fn.argtypes = argtypes
            return fn

        sig("duckblood_version_len", u64, [])
        sig("duckblood_version", i32, [vp, sz, u64p])
        sig("duckblood_abi_version", i32, [])
        sig("duckblood_eval_sql_json", i32, [cp, sz, vp, sz, vp, sz])
        sig("duckblood_open", i32, [cp, sz, u64p])
        sig("duckblood_close", i32, [u64])
        sig("duckblood_last_error", i32, [u64, vp, sz, u64p])
        sig("duckblood_exec", i32, [u64, cp, sz])
        sig("duckblood_prepare", i32, [u64, cp, sz, u64p])
        sig("duckblood_bind_parameter_count", i32, [u64])
        sig("duckblood_bind_null", i32, [u64, u32])
        sig("duckblood_bind_int64", i32, [u64, u32, i64])
        sig("duckblood_bind_double", i32, [u64, u32, f64])
        sig("duckblood_bind_bool", i32, [u64, u32, i32])
        sig("duckblood_bind_text", i32, [u64, u32, cp, sz])
        sig("duckblood_bind_blob", i32, [u64, u32, cp, sz])
        sig("duckblood_clear_bindings", i32, [u64])
        sig("duckblood_step", i32, [u64])
        sig("duckblood_reset", i32, [u64])
        sig("duckblood_column_count", i32, [u64])
        sig("duckblood_column_name", i32, [u64, u32, vp, sz, u64p])
        sig("duckblood_column_type", i32, [u64, u32])
        sig("duckblood_column_is_null", i32, [u64, u32])
        sig("duckblood_column_int64", i64, [u64, u32])
        sig("duckblood_column_double", f64, [u64, u32])
        sig("duckblood_column_bool", i32, [u64, u32])
        sig("duckblood_column_text", i32, [u64, u32, vp, sz, u64p])
        sig("duckblood_column_blob", i32, [u64, u32, vp, sz, u64p])
        sig("duckblood_finalize", i32, [u64])

    # ---- helpers ----
    def _read_bytes(self, fn, prefix, pass_null_probe=True) -> bytes:
        needed = ctypes.c_uint64(0)
        if pass_null_probe:
            rc = fn(*prefix, None, 0, ctypes.byref(needed))
        else:
            rc = fn(*prefix, ctypes.byref(needed))
        if rc < 0:
            raise RuntimeError(f"C-ABI call failed with {rc}")
        n = int(needed.value)
        if n == 0:
            return b""
        buf = ctypes.create_string_buffer(n)
        rc = fn(*prefix, ctypes.cast(buf, ctypes.c_void_p), n, ctypes.byref(needed))
        if rc < 0:
            raise RuntimeError(f"C-ABI call failed with {rc}")
        return buf.raw[:n]

    def version(self) -> str:
        n = int(self.cdll.duckblood_version_len())
        if n <= 0:
            return ""
        buf = ctypes.create_string_buffer(n)
        needed = ctypes.c_uint64(0)
        rc = self.cdll.duckblood_version(ctypes.cast(buf, ctypes.c_void_p), n, ctypes.byref(needed))
        if rc != OK:
            return ""
        return buf.raw[: int(needed.value)].decode("utf-8", "replace")

    def abi_version(self) -> int:
        return int(self.cdll.duckblood_abi_version())

    def open(self, path: str) -> tuple[int, int]:
        data = path.encode("utf-8")
        out = ctypes.c_uint64(0)
        rc = self.cdll.duckblood_open(data, len(data), ctypes.byref(out))
        return int(rc), int(out.value)

    def close(self, db: int) -> int:
        return int(self.cdll.duckblood_close(db))

    def exec(self, db: int, sql: str) -> int:
        data = sql.encode("utf-8")
        return int(self.cdll.duckblood_exec(db, data, len(data)))

    def prepare(self, db: int, sql: str) -> tuple[int, int]:
        data = sql.encode("utf-8")
        out = ctypes.c_uint64(0)
        rc = self.cdll.duckblood_prepare(db, data, len(data), ctypes.byref(out))
        return int(rc), int(out.value)

    def last_error(self, handle: int) -> str:
        b = self._read_bytes(self.cdll.duckblood_last_error, (handle,))
        return b.decode("utf-8", "replace")

    def finalize(self, stmt: int) -> int:
        return int(self.cdll.duckblood_finalize(stmt))

    def reset(self, stmt: int) -> int:
        return int(self.cdll.duckblood_reset(stmt))

    def clear_bindings(self, stmt: int) -> int:
        return int(self.cdll.duckblood_clear_bindings(stmt))

    def bind_parameter_count(self, stmt: int) -> int:
        return int(self.cdll.duckblood_bind_parameter_count(stmt))

    def bind_null(self, stmt: int, idx: int) -> int:
        return int(self.cdll.duckblood_bind_null(stmt, idx))

    def bind_int64(self, stmt: int, idx: int, val: int) -> int:
        return int(self.cdll.duckblood_bind_int64(stmt, idx, val))

    def bind_double(self, stmt: int, idx: int, val: float) -> int:
        return int(self.cdll.duckblood_bind_double(stmt, idx, val))

    def bind_bool(self, stmt: int, idx: int, val: bool) -> int:
        return int(self.cdll.duckblood_bind_bool(stmt, idx, 1 if val else 0))

    def bind_text(self, stmt: int, idx: int, val: str) -> int:
        data = val.encode("utf-8")
        return int(self.cdll.duckblood_bind_text(stmt, idx, data, len(data)))

    def bind_blob(self, stmt: int, idx: int, data: bytes) -> int:
        return int(self.cdll.duckblood_bind_blob(stmt, idx, data, len(data)))

    def step(self, stmt: int) -> int:
        return int(self.cdll.duckblood_step(stmt))

    def column_count(self, stmt: int) -> int:
        return int(self.cdll.duckblood_column_count(stmt))

    def column_name(self, stmt: int, col: int) -> str:
        b = self._read_bytes(self.cdll.duckblood_column_name, (stmt, col))
        return b.decode("utf-8", "replace")

    def column_type(self, stmt: int, col: int) -> int:
        return int(self.cdll.duckblood_column_type(stmt, col))

    def column_is_null(self, stmt: int, col: int) -> int:
        return int(self.cdll.duckblood_column_is_null(stmt, col))

    def column_int64(self, stmt: int, col: int) -> int:
        return int(self.cdll.duckblood_column_int64(stmt, col))

    def column_double(self, stmt: int, col: int) -> float:
        return float(self.cdll.duckblood_column_double(stmt, col))

    def column_bool(self, stmt: int, col: int) -> bool:
        v = int(self.cdll.duckblood_column_bool(stmt, col))
        if v < 0:
            raise RuntimeError(f"column_bool failed: {v}")
        return v != 0

    def column_text(self, stmt: int, col: int) -> bytes:
        return self._read_bytes(self.cdll.duckblood_column_text, (stmt, col))

    def column_blob(self, stmt: int, col: int) -> bytes:
        return self._read_bytes(self.cdll.duckblood_column_blob, (stmt, col))

    def eval_sql_json(self, sql: str) -> tuple[int, bytes]:
        data = sql.encode("utf-8")
        out_len = ctypes.c_uint64(0)
        rc = self.cdll.duckblood_eval_sql_json(data, len(data), None, 0, ctypes.byref(out_len), 1)
        # On success rc==1 means buffer too small, 0 means ok. Never trust out_len unless set.
        n = int(out_len.value)
        if n == 0 and rc == -1:
            return int(rc), b""
        buf = ctypes.create_string_buffer(max(n, 1))
        out_len2 = ctypes.c_uint64(0)
        rc2 = self.cdll.duckblood_eval_sql_json(
            data, len(data), ctypes.cast(buf, ctypes.c_void_p), max(n, 1), ctypes.byref(out_len2), 1
        )
        return (int(rc), buf.raw[: int(out_len2.value)])


def load_library(path: Optional[str] = None) -> Lib:
    """Load (and cache) the DuckBlood shared library.

    ``DUCKBLOOD_LIB`` overrides discovery. Otherwise repo ``.tmp/build/capi``,
    ``.tmp``, and system search paths are tried.
    """
    global _lib, _lib_path
    if _lib is not None and path is None:
        return _lib
    if path is None:
        candidates = candidate_paths()
    else:
        candidates = [path]
    errors = []
    for cand in candidates:
        if cand and not (os.path.sep in cand and not os.path.exists(cand)):
            pass
        try:
            if os.path.sep in cand and not os.path.exists(cand):
                raise FileNotFoundError(cand)
            lib = Lib(cand)
            if path is None:
                _lib = lib
                _lib_path = cand
            return lib
        except OSError as exc:
            errors.append(f"{cand}: {exc}")
        except Exception as exc:  # DLL load errors / missing symbols
            errors.append(f"{cand}: {exc}")
    if not errors and candidate_paths():
        # find_library short name failed existence check above; try raw names
        for name in _lib_names():
            try:
                lib = Lib(name)
                if path is None:
                    _lib = lib
                    _lib_path = name
                return lib
            except Exception as exc:
                errors.append(f"{name}: {exc}")
    detail = "; ".join(errors[:6])
    raise OSError(
        "unable to load libduckblood (C-ABI v2). Build it with "
        "`blood build bindings/capi --emit cdylib --rt-prefix duckblood --opt 1 --lto off "
        "-o .tmp/build/capi/libduckblood.so` or set DUCKBLOOD_LIB. Tried: " + detail
    )
