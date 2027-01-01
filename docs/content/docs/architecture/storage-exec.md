---
title: Storage & Vectorized Execution
description: Columnar DataChunk, StringViewCol/Decimal128Col, .db RowGroup codecs, CRC WAL, MVCC undo chains, ART indexes, and streaming spill.
---

## Unified Type System & Columnar Representation

- **Interned `TypeArena` + `@derive(Copy)` `TypeId(u32)`** in `engine/types` (`caps: []`): exact signed/unsigned integers (`i8..i128`, `u8..u128`), `Float(32|64)`, `Decimal{width, scale}` (`Decimal128` + `WideDecimal`), `Bignum`, `Varchar{collation}`, `Enum`, `Bit/Blob/Uuid`, `Date/Time/Timestamp/Interval`, `AggregateState`, `Geometry/Geography`, `Struct`, `List`, `Array`, `Map`, `Union`, `Variant`, and `Lambda`.
- **2048-row `DataChunk`** with typed vectors, German-style `StringViewCol` (4-byte prefix + inline <=12B strings), and unboxed `Decimal128Col`.

## Vectorized Operators & Parallelism

- **Morsel-driven parallelism** via `MorselDispatcher` over Blood `std.tasks.PoolTasks`.
- **HashJoin** (perfect-hash fast path, probe-side runtime bloom/min-max filter pushdown, mark/semi/anti/asof/spatial joins).
- **HashAggregate** (dense `i64` fast path, partitioned parallel hash aggregate, `EXPORT_STATE`/`COMBINE`/`FINALIZE`, Blood `sketch` HLL/KLL/CountMin).
- **Window & Sorting** (CSR shared-sort windows, 64-ary `WindowSegmentTree` for sliding frames, Top-N heap, radix/parallel sort).
- **Streaming Spill** via `MemoryPool` and linear `ObjectSpillWriter`/`ObjectSpillReader` with LZ4/Zstd block frames.

## Durable `.db` Storage, WAL, MVCC & ART

- **Binary `.db` RowGroup storage** (`engine/sql/storage/`) with per-column codecs (Uncompressed, Dictionary, RLE, Bitpacking, FOR, FSST, ALP) and zonemaps.
- **Framed CRC32 WAL** (`wal_frame.blood`) with checkpoint recovery and corruption validation.
- **Row-version MVCC undo chains** (`mvcc_undo.blood`) supporting multi-connection snapshot isolation and write-write conflict detection.
- **Persistent Arena ART indexes** (`engine/sql/index/`) for primary/unique key enforcement and selective index lookups.
