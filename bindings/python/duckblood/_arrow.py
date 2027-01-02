"""Arrow C Data Interface structures and PyCapsule export (zero-dependency).

Implements the Apache Arrow C Data Interface layout for ArrowSchema, ArrowArray,
and ArrowArrayStream, plus the Arrow PyCapsule Interface
(``__arrow_c_stream__`` returning a capsule named ``arrow_array_stream``).
"""

from __future__ import annotations

import ctypes
import itertools
import threading
from typing import Any, Dict, List, Optional, Sequence, Tuple

ARROW_FLAG_DICTIONARY_ORDERED = 1
ARROW_FLAG_NULLABLE = 2
ARROW_FLAG_MAP_KEYS_SORTED = 4

CAPSULE_NAME = b"arrow_array_stream"


class ArrowSchema(ctypes.Structure):
    pass


class ArrowArray(ctypes.Structure):
    pass


class ArrowArrayStream(ctypes.Structure):
    pass


ArrowSchema._fields_ = [
    ("format", ctypes.c_char_p),
    ("name", ctypes.c_char_p),
    ("metadata", ctypes.c_void_p),
    ("flags", ctypes.c_int64),
    ("n_children", ctypes.c_int64),
    ("children", ctypes.POINTER(ctypes.POINTER(ArrowSchema))),
    ("dictionary", ctypes.POINTER(ArrowSchema)),
    ("release", ctypes.c_void_p),
    ("private_data", ctypes.c_void_p),
]

ArrowArray._fields_ = [
    ("length", ctypes.c_int64),
    ("null_count", ctypes.c_int64),
    ("offset", ctypes.c_int64),
    ("n_buffers", ctypes.c_int64),
    ("n_children", ctypes.c_int64),
    ("buffers", ctypes.POINTER(ctypes.c_void_p)),
    ("children", ctypes.POINTER(ctypes.POINTER(ArrowArray))),
    ("dictionary", ctypes.POINTER(ArrowArray)),
    ("release", ctypes.c_void_p),
    ("private_data", ctypes.c_void_p),
]

ArrowArrayStream._fields_ = [
    ("get_schema", ctypes.c_void_p),
    ("get_next", ctypes.c_void_p),
    ("get_last_error", ctypes.c_void_p),
    ("release", ctypes.c_void_p),
    ("private_data", ctypes.c_void_p),
]

# Expected 64-bit sizes per the Arrow C Data Interface ABI.
if ctypes.sizeof(ctypes.c_void_p) == 8:
    assert ctypes.sizeof(ArrowSchema) == 72
    assert ctypes.sizeof(ArrowArray) == 80
    assert ctypes.sizeof(ArrowArrayStream) == 40


# ---- global pin registry keeping Python owners alive across C callbacks ----
_PIN_LOCK = threading.Lock()
_PINNED: Dict[int, Any] = {}
_PIN_IDS = itertools.count(1)
_CAPSULES: Dict[int, "_StreamState"] = {}


def _pin(obj: Any) -> int:
    token = next(_PIN_IDS)
    with _PIN_LOCK:
        _PINNED[token] = obj
    return token


def _unpin(token: int) -> Any:
    if not token:
        return None
    with _PIN_LOCK:
        return _PINNED.pop(int(token), None)


def _pin_address(obj: Any) -> int:
    return _pin(obj)


# ---- release / stream callbacks (module-level so their addresses stay valid) ----
_SCHEMA_RELEASE_TYPE = ctypes.CFUNCTYPE(None, ctypes.POINTER(ArrowSchema))
_ARRAY_RELEASE_TYPE = ctypes.CFUNCTYPE(None, ctypes.POINTER(ArrowArray))
_STREAM_GET_SCHEMA_TYPE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ArrowArrayStream), ctypes.POINTER(ArrowSchema))
_STREAM_GET_NEXT_TYPE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ArrowArrayStream), ctypes.POINTER(ArrowArray))
_STREAM_GET_LAST_ERROR_TYPE = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.POINTER(ArrowArrayStream))
_STREAM_RELEASE_TYPE = ctypes.CFUNCTYPE(None, ctypes.POINTER(ArrowArrayStream))


def _schema_release(ptr: ctypes.POINTER(ArrowSchema)) -> None:
    try:
        schema = ptr.contents
        token = int(schema.private_data or 0)
        schema.release = None
        schema.private_data = None
        _unpin(token)
    except Exception:
        pass


def _array_release(ptr: ctypes.POINTER(ArrowArray)) -> None:
    try:
        arr = ptr.contents
        token = int(arr.private_data or 0)
        arr.release = None
        arr.private_data = None
        _unpin(token)
    except Exception:
        pass


def _stream_get_schema(stream_ptr: ctypes.POINTER(ArrowArrayStream), out_schema: ctypes.POINTER(ArrowSchema)) -> int:
    try:
        token = int(stream_ptr.contents.private_data or 0)
        state = _PINNED.get(token)
        if state is None or not isinstance(state, _StreamState):
            return 22  # EINVAL
        template = state.schema_template
        ctypes.memmove(out_schema, ctypes.byref(template), ctypes.sizeof(ArrowSchema))
        delivered = out_schema.contents
        delivered.release = ctypes.cast(_SCHEMA_RELEASE_CB, ctypes.c_void_p).value
        delivered.private_data = _pin(state)
        return 0
    except Exception:
        return 5  # EIO


def _stream_get_next(stream_ptr: ctypes.POINTER(ArrowArrayStream), out_array: ctypes.POINTER(ArrowArray)) -> int:
    try:
        token = int(stream_ptr.contents.private_data or 0)
        state = _PINNED.get(token)
        if state is None or not isinstance(state, _StreamState):
            return 22
        ctypes.memset(out_array, 0, ctypes.sizeof(ArrowArray))
        if state.batch_index >= len(state.row_batches):
            return 0
        batch_rows = state.row_batches[state.batch_index]
        state.batch_index += 1
        template = state._build_array(batch_rows)
        ctypes.memmove(out_array, ctypes.byref(template), ctypes.sizeof(ArrowArray))
        delivered = out_array.contents
        delivered.release = ctypes.cast(_ARRAY_RELEASE_CB, ctypes.c_void_p).value
        delivered.private_data = _pin(state)
        return 0
    except Exception as exc:
        try:
            token = int(stream_ptr.contents.private_data or 0)
            state = _PINNED.get(token)
            if isinstance(state, _StreamState):
                state._set_error(str(exc))
        except Exception:
            pass
        return 5


def _stream_get_last_error(stream_ptr: ctypes.POINTER(ArrowArrayStream)) -> int:
    try:
        token = int(stream_ptr.contents.private_data or 0)
        state = _PINNED.get(token)
        if isinstance(state, _StreamState) and state.last_error:
            return ctypes.cast(state.last_error, ctypes.c_void_p).value or 0
    except Exception:
        pass
    return 0


def _stream_release(ptr: ctypes.POINTER(ArrowArrayStream)) -> None:
    try:
        s = ptr.contents
        token = int(s.private_data or 0)
        s.release = None
        s.private_data = None
        _unpin(token)
    except Exception:
        pass


_SCHEMA_RELEASE_CB = _SCHEMA_RELEASE_TYPE(_schema_release)
_ARRAY_RELEASE_CB = _ARRAY_RELEASE_TYPE(_array_release)
_STREAM_GET_SCHEMA_CB = _STREAM_GET_SCHEMA_TYPE(_stream_get_schema)
_STREAM_GET_NEXT_CB = _STREAM_GET_NEXT_TYPE(_stream_get_next)
_STREAM_GET_LAST_ERROR_CB = _STREAM_GET_LAST_ERROR_TYPE(_stream_get_last_error)
_STREAM_RELEASE_CB = _STREAM_RELEASE_TYPE(_stream_release)


# ---- PyCapsule helpers ----
_PyCapsule_New = ctypes.pythonapi.PyCapsule_New
_PyCapsule_New.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
_PyCapsule_New.restype = ctypes.py_object
_PYAPI = ctypes.pythonapi
_PYRAW = ctypes.PyDLL(None)
_PyCapsule_GetPointer = _PYAPI.PyCapsule_GetPointer
_PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
_PyCapsule_GetPointer.restype = ctypes.c_void_p
_PyCapsule_GetPointerRaw = _PYRAW.PyCapsule_GetPointer
_PyCapsule_GetPointerRaw.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
_PyCapsule_GetPointerRaw.restype = ctypes.c_void_p
_PyCapsule_GetName = _PYAPI.PyCapsule_GetName
_PyCapsule_GetName.argtypes = [ctypes.py_object]
_PyCapsule_GetName.restype = ctypes.c_char_p
_PyCapsule_IsValid = _PYAPI.PyCapsule_IsValid
_PyCapsule_IsValid.argtypes = [ctypes.py_object, ctypes.c_char_p]
_PyCapsule_IsValid.restype = ctypes.c_int

_CAPSULE_DESTRUCTOR_TYPE = ctypes.CFUNCTYPE(None, ctypes.c_void_p)


def _capsule_destructor(capsule_obj: int) -> None:
    try:
        ptr = _PyCapsule_GetPointerRaw(ctypes.c_void_p(capsule_obj), CAPSULE_NAME)
        if not ptr:
            return
        addr = int(ptr)
        state = _CAPSULES.pop(addr, None)
        if state is None:
            return
        stream = state.root_stream
        if stream.release:
            release = ctypes.cast(stream.release, _STREAM_RELEASE_CB)
            release(ctypes.byref(stream))
    except Exception:
        pass


_CAPSULE_DESTRUCTOR = _CAPSULE_DESTRUCTOR_TYPE(_capsule_destructor)


# ---- format inference and buffer construction ----
def infer_format(values: Sequence[Any]) -> str:
    """Infer an Arrow format string from Python column values."""
    kinds = set()
    for v in values:
        if v is None:
            continue
        if isinstance(v, bool):
            kinds.add("b")
        elif isinstance(v, int):
            kinds.add("l")
        elif isinstance(v, float):
            kinds.add("g")
        elif isinstance(v, str):
            kinds.add("u")
        elif isinstance(v, (bytes, bytearray, memoryview)):
            kinds.add("z")
        else:
            kinds.add("u")
    if not kinds:
        return "n"
    if kinds <= {"u"}:
        return "u"
    if "u" in kinds:
        return "u"
    if "z" in kinds:
        return "z"
    if "g" in kinds or ("l" in kinds and "g" in kinds):
        return "g"
    if "l" in kinds:
        return "l"
    if "b" in kinds:
        return "b"
    return "u"


def _sqltype_to_format(type_name: Optional[str]) -> Optional[str]:
    if not type_name:
        return None
    t = type_name.upper()
    if t in ("BOOLEAN", "BOOL"):
        return "b"
    if t in ("BIGINT", "INT64", "INTEGER", "INT", "SMALLINT", "TINYINT", "HUGEINT"):
        return "l"
    if t in ("DOUBLE", "FLOAT64", "FLOAT", "REAL", "DECIMAL"):
        return "g"
    if t in ("BLOB", "BYTEA", "BINARY"):
        return "z"
    if t in ("VARCHAR", "TEXT", "STRING"):
        return "u"
    return None


class _StreamState:
    """Owns Arrow C Data Interface structs and buffers for one exported stream."""

    BATCH_SIZE = 1024

    def __init__(
        self,
        columns: Sequence[str],
        rows: Sequence[Sequence[Any]],
        type_names: Optional[Sequence[str]] = None,
    ) -> None:
        self.columns = [str(c) for c in columns]
        self.rows = [tuple(r) for r in rows]
        self._keep: List[Any] = []
        self.last_error = ctypes.create_string_buffer(0)
        self.batch_index = 0
        formats = []
        for idx, _name in enumerate(self.columns):
            colvals = [r[idx] if idx < len(r) else None for r in self.rows]
            fmt = infer_format(colvals)
            if fmt in ("n", "u") or fmt == "g" and all(
                (v is None or isinstance(v, (int, float)) and not isinstance(v, bool)) for v in colvals
            ):
                hint = _sqltype_to_format(type_names[idx]) if type_names and idx < len(type_names) else None
                if hint is not None and (fmt == "n" or (fmt == "g" and hint == "l" and all(
                    v is None or isinstance(v, int) for v in colvals
                ))):
                    fmt = hint
            formats.append(fmt)
        self.formats = formats
        # Build schema template.
        self._child_schemas = [ArrowSchema() for _ in self.columns]
        for i, child in enumerate(self._child_schemas):
            child.format = self._cstr(formats[i])
            child.name = self._cstr(self.columns[i])
            child.metadata = None
            child.flags = ARROW_FLAG_NULLABLE
            child.n_children = 0
            child.children = None
            child.dictionary = None
            child.release = None
            child.private_data = None
        child_arr = (ctypes.POINTER(ArrowSchema) * max(len(self.columns), 1))()
        for i, child in enumerate(self._child_schemas):
            child_arr[i] = ctypes.pointer(child)
        self._keep.append(child_arr)
        root = ArrowSchema()
        root.format = self._cstr("+s")
        root.name = self._cstr("")
        root.metadata = None
        root.flags = 0
        root.n_children = len(self.columns)
        root.children = ctypes.cast(child_arr, ctypes.POINTER(ctypes.POINTER(ArrowSchema)))
        root.dictionary = None
        root.release = None
        root.private_data = None
        self.schema_template = root
        self._keep.append(root)
        # Batch rows into Arrow arrays.
        bs = self.BATCH_SIZE
        if not self.rows:
            self.row_batches: List[List[Tuple[Any, ...]]] = []
        else:
            self.row_batches = [self.rows[i : i + bs] for i in range(0, len(self.rows), bs)]
        # Root stream struct (owned here; capsule points to it).
        self.root_stream = ArrowArrayStream()
        token = _pin(self)
        self.root_stream.get_schema = ctypes.cast(_STREAM_GET_SCHEMA_CB, ctypes.c_void_p).value
        self.root_stream.get_next = ctypes.cast(_STREAM_GET_NEXT_CB, ctypes.c_void_p).value
        self.root_stream.get_last_error = ctypes.cast(_STREAM_GET_LAST_ERROR_CB, ctypes.c_void_p).value
        self.root_stream.release = ctypes.cast(_STREAM_RELEASE_CB, ctypes.c_void_p).value
        self.root_stream.private_data = token

    def _cstr(self, s: str) -> ctypes.c_char_p:
        buf = ctypes.create_string_buffer(s.encode("utf-8"))
        self._keep.append(buf)
        return ctypes.cast(buf, ctypes.c_char_p)

    def _set_error(self, msg: str) -> None:
        buf = ctypes.create_string_buffer(msg.encode("utf-8"))
        self._keep.append(buf)
        self.last_error = buf

    def _alloc(self, size: int) -> Tuple[int, int]:
        """Allocate a zeroed 64-byte aligned buffer; return (addr, usable_size)."""
        size = max(int(size), 1)
        raw = ctypes.create_string_buffer(size + 64)
        addr = ctypes.addressof(raw)
        aligned = (addr + 63) & ~63
        self._keep.append(raw)
        return aligned, size

    def _validity(self, values: Sequence[Any]) -> Tuple[int, int]:
        n = len(values)
        nbytes = max((n + 7) // 8, 1)
        addr, _ = self._alloc(nbytes)
        nulls = 0
        for i, v in enumerate(values):
            if v is None:
                nulls += 1
            else:
                ctypes.cast(addr + (i // 8), ctypes.POINTER(ctypes.c_uint8))[0] |= 1 << (i % 8)
        return addr, nulls

    def _build_array(self, batch_rows: Sequence[Tuple[Any, ...]]) -> ArrowArray:
        n = len(batch_rows)
        child_arrays: List[ArrowArray] = []
        child_ptrs = (ctypes.POINTER(ArrowArray) * max(len(self.columns), 1))()
        for ci, fmt in enumerate(self.formats):
            vals = [r[ci] if ci < len(r) else None for r in batch_rows]
            arr = ArrowArray()
            arr.length = n
            arr.offset = 0
            arr.dictionary = None
            arr.children = None
            arr.release = None
            arr.private_data = None
            if fmt == "n":
                arr.null_count = n
                arr.n_buffers = 0
                arr.buffers = None
            else:
                validity, nulls = self._validity(vals)
                buffers: List[int] = [validity]
                if fmt == "b":
                    nbytes = max((n + 7) // 8, 1)
                    data_addr, _ = self._alloc(nbytes)
                    for i, v in enumerate(vals):
                        if v:
                            ctypes.cast(data_addr + (i // 8), ctypes.POINTER(ctypes.c_uint8))[0] |= 1 << (i % 8)
                    buffers.append(data_addr)
                elif fmt == "l":
                    data_addr, _ = self._alloc(n * 8)
                    ptr = ctypes.cast(data_addr, ctypes.POINTER(ctypes.c_int64))
                    for i, v in enumerate(vals):
                        if v is not None:
                            ptr[i] = int(v)
                    buffers.append(data_addr)
                elif fmt == "g":
                    data_addr, _ = self._alloc(n * 8)
                    ptr = ctypes.cast(data_addr, ctypes.POINTER(ctypes.c_double))
                    for i, v in enumerate(vals):
                        if v is not None:
                            ptr[i] = float(v)
                    buffers.append(data_addr)
                elif fmt in ("u", "z"):
                    encoded: List[bytes] = []
                    for v in vals:
                        if v is None:
                            encoded.append(b"")
                        elif fmt == "u":
                            encoded.append(str(v).encode("utf-8"))
                        else:
                            encoded.append(bytes(v))
                    off_addr, _ = self._alloc((n + 1) * 4)
                    off_ptr = ctypes.cast(off_addr, ctypes.POINTER(ctypes.c_int32))
                    total = 0
                    off_ptr[0] = 0
                    for i, b in enumerate(encoded):
                        total += len(b)
                        off_ptr[i + 1] = total
                    data_addr, _ = self._alloc(total)
                    if total:
                        joined = b"".join(encoded)
                        ctypes.memmove(data_addr, joined, total)
                    buffers.extend([off_addr, data_addr])
                else:
                    raise ValueError(f"unsupported Arrow format {fmt!r}")
                buf_arr = (ctypes.c_void_p * len(buffers))(*[ctypes.c_void_p(b) for b in buffers])
                self._keep.append(buf_arr)
                arr.n_buffers = len(buffers)
                arr.buffers = ctypes.cast(buf_arr, ctypes.POINTER(ctypes.c_void_p))
                arr.null_count = nulls
            self._keep.append(arr)
            child_arrays.append(arr)
            child_ptrs[ci] = ctypes.pointer(arr)
        self._keep.append(child_arrays)
        self._keep.append(child_ptrs)
        root_bufs = (ctypes.c_void_p * 1)(None)
        self._keep.append(root_bufs)
        root = ArrowArray()
        root.length = n
        root.null_count = 0
        root.offset = 0
        root.n_buffers = 1
        root.n_children = len(self.columns)
        root.buffers = ctypes.cast(root_bufs, ctypes.POINTER(ctypes.c_void_p))
        root.children = ctypes.cast(child_ptrs, ctypes.POINTER(ctypes.POINTER(ArrowArray)))
        root.dictionary = None
        root.release = None
        root.private_data = None
        self._keep.append(root)
        return root


def make_stream_capsule(
    columns: Sequence[str],
    rows: Sequence[Sequence[Any]],
    type_names: Optional[Sequence[str]] = None,
) -> Any:
    """Build an ArrowPyCapsule ``arrow_array_stream`` exporting the given rows."""
    state = _StreamState(columns, rows, type_names)
    stream_ptr = ctypes.addressof(state.root_stream)
    _CAPSULES[stream_ptr] = state
    capsule = _PyCapsule_New(
        stream_ptr,
        CAPSULE_NAME,
        ctypes.cast(_CAPSULE_DESTRUCTOR, ctypes.c_void_p).value,
    )
    return capsule


def stream_from_capsule(capsule: Any) -> ctypes.POINTER(ArrowArrayStream):
    """Return a typed ArrowArrayStream pointer from an Arrow PyCapsule."""
    if not _PyCapsule_IsValid(capsule, CAPSULE_NAME):
        raise ValueError("not a valid arrow_array_stream capsule")
    ptr = _PyCapsule_GetPointer(capsule, CAPSULE_NAME)
    if not ptr:
        raise ValueError("null arrow_array_stream pointer")
    return ctypes.cast(ptr, ctypes.POINTER(ArrowArrayStream))
