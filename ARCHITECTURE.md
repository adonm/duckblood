# DuckBlood Architecture

DuckBlood is a **100% pure-Blood (`v0.0.24+`), zero-`unsafe`, zero-FFI** vectorized columnar SQL OLAP, geospatial (**GEOS/PROJ/MVT + GeoParquet 2.0/1.1 / `gpio` + Tier 1 GDAL/OGR drivers**), full-text search (**BM25**), vector search (**HNSW/VSS**), and lakehouse (**DuckLake, Apache Iceberg, Delta Lake, SQLite, PostgreSQL, AWS S3/S3 Tables**) analytical engine, paired with a `pgvs3`-inspired immutable S3-FIFO + NVMe object-caching data plane.

---

## 1. Core Architectural Invariants

1. **Zero `unsafe`, zero FFI, zero dynamic extension ABI**:
   - No raw pointers, no C/C++ bindings, no Python harnesses, no `dlopen`, and no dynamic linkage against `libstdc++`, `libgdal`, `libproj`, `libgeos`, `libsqlite3`, `libcurl`, `OpenSSL`, `libpq`, or `libavro`. The native CLI binary links solely against `libc.so.6` + `libm.so.6`.
   - All side effects flow strictly through capability-typed Blood services (`ObjectStore`, `CatalogConn`, `HostExt`, `std.sys.Clock`, `std.tasks.Tasks`, `std.sim`).
2. **Compile-time embedded extensions fused with optimizer, catalog, and cache**:
   - Embedding spatial (`geo`/`geoio`/`pmtiles`), FTS (`bm25`), vector (`hnsw`), lakehouse (`ducklake`/`iceberg`/`delta`), SQLite (`bsqlite`), PostgreSQL (`pg`), and cloud (`aws`) directly into the workspace eliminates plugin ABI overhead and lets the optimizer push spatial bounding boxes, FlatGeobuf R-Tree ranges, COG tile rectangles, Iceberg/Delta/DuckLake min/max bounds, and runtime join filters straight into `ObjectCache` range planning *before* issuing origin HTTP GETs.
3. **Flat arenas and pay-for-what-you-use columnar storage**:
   - SQL ASTs (`sqlparser.AstArena`), interned logical types (`TypeArena` / `TypeId`), relational logical/physical plans (`PlanArena` / `PlanId`, `PhysPlan`), and ART/R-Tree index nodes live in flat `Vec` arenas indexed by `@derive(Copy)` `u32` handles — zero reference counting, zero pointer cycles.
4. **Zero-authority immutable object caching (from `pgvs3`)**:
   - Cached blocks are addressed by `(uri_hash, etag_hash, block_idx)` (`block_idx = -1` for whole-file small objects), validated with conditional `If-Match` / `If-None-Match` HTTP semantics so origin mutations can never return stale bytes.
5. **Deterministic offline & simulated verification**:
   - Pure-Blood `ObjectStore.Memory`, `http.Client.Stub`, local `s3sim`, and Blood's `std.sim` virtual clock/network/storage simulator enable deterministic fault injection, crash-recovery testing, exact HTTP request/byte accounting, and zero-flake CI.

---

## 2. Package DAG & Automated Governance (`bandage.toml`)

DuckBlood is structured as a strict top-down acyclic package graph governed in CI by **`bandage v0.2.0`** (`bandage.toml`, `bandage arch`, `bandage audit`) and **`xtask arch-check`** (enforcing ≤1,500 LOC per non-test file via ratchet).

### Current Workspace Layout (Wave 29)
- `engine/core` (`engine_core`) — errors, settings metadata, `VerifyModes`/shortcuts, `MemoryPool`, streaming `SpillWriter`, `MorselDispatcher`, THP hints
- `engine/expr` (`engine_expr`) — types, casts, scalar/aggregate/window evaluation kernels, vectorized `Datum`/`expr_vec`
- `engine/sql` (`duckblood.engine`) — binder, logical/physical planner, optimizer, canonical EXPLAIN/profiler, vectorized operators, storage, catalog & embedded extension glue
- `adapters/{sqlite_ext,slt,bench,quack,chargewire}` — pure-Blood SQLite (`bsqlite`), SQLLogicTest runner, benchmarks, Quack v3 & Chargewire 1.0 wire servers
- `app` (`duckblood`) — CLI, REPL, `duckblood geo`/`gpio`, BusyBox-style GDAL/OGR CLI (`ogr2ogr`/`ogrinfo`/`gdalinfo`/`gdal_translate`/`gdal`), host VFS, NVMe disk cache, `s3sim` server
- `bindings/{capi,go}` — C-ABI shared library (`libduckblood`) & pure-Go `database/sql` driver
- `tools/xtask` (`duckblood_xtask`) — pure-Blood workspace task runner (unit tests, SLT/extension sweeps, worktrees, SQLancer, benchmarks, arch checks)

### Target 12-Layer Acyclic Engine DAG (Waves 30–33 Strangler-Fig Extraction)

```mermaid
flowchart TD
    app["app / adapters / bindings / tools"] --> facade["engine/sql (facade)"]
    facade --> ext["engine/ext/{spatial, fts, ducklake, iceberg, delta, sqlite, pg, httpfs, aws}"]
    facade --> exec["engine/exec (morsels, pipelines, hash join/agg, sort, window)"]
    ext --> storage["engine/storage (.db, WAL, MVCC, ART, Parquet/CSV/JSON, VFS)"]
    ext --> catalog["engine/catalog (CatalogProvider, SecretManager, TVFs)"]
    exec --> storage
    exec --> phys["engine/phys (canonical PhysPlan, EXPLAIN, OperatorProfiler)"]
    phys --> opt["engine/opt (StatsProp, DelimJoin, DPhyp, Rewrite Rules)"]
    opt --> plan["engine/plan (PlanArena, BoundExpr, LogicalOp)"]
    plan --> binder["engine/binder (Scope Stack, Macros, DDL/DML Bind)"]
    binder --> catalog
    catalog --> expr["engine/expr (FuncRegistry, Casts, AggSpec, WindowSpec)"]
    expr --> col["engine/col (StringView, ValidityBitmap, Flat/Const/Dict/Seq, SIMD)"]
    col --> types["engine/types (TypeArena, Decimal128, Variant, Collation, GeoCRS)"]
    types --> core["engine/core (Error, VerifyModes, MemoryPool, Spill, Morsel)"]
```

- **External Thorn library boundaries**: Sibling pure-Blood repositories (`blood-data/{s3fifo,columnar,formats,ducklake,iceberg,delta,tpch,slt}`, `blood-geo/{geo,geoio,pmtiles}`, `blood-sql/{sqlparser,quack_wire,chargewire}`, `blood-bm25`, `blood-hnsw`, `blood-aws`, `blood-inet`, `blood-url`, `blood-xlsx`) remain leaf packages depended upon only by their corresponding layer — never by `core`, `types`, `plan`, or `opt`.
- **CI Guardrails**: Every PR runs `bandage arch --fail-on error`, `bandage --baseline bandage-baseline.json --fail-on error`, and `bandage audit --base origin/<base>` (checking dead code, unused/unlisted deps, package cycles, layer/boundary violations, cognitive complexity, and new manifest capability grants).

---

## 3. Unified Type System & Function Registry (`engine/types`, `engine/expr`)

- **Interned `TypeArena` + `@derive(Copy)` `TypeId(u32)`**: Hash-consed algebraic `TypeKind` covering all exact signed/unsigned integer widths (`i8..i128`, `u8..u128`), `Float(32|64)`, `Decimal{width, scale}` (`Decimal128` + `WideDecimal`), `Bignum`, `Varchar{collation}`, `Enum{dict}`, `Bit/Blob/Uuid`, `Date/Time(p,tz)/Timestamp(p,tz)/Interval`, `AggregateState{fn_name, arg_types, phys}`, `Geometry{crs}/Geography{crs}`, `Struct/Tuple`, `List`, `Array`, `Map`, `Union`, `Variant`, and `Lambda`.
- **Single-source coercion & overload dispatch**: `TypeCatalog` replaces ad-hoc type-alias settings; DuckDB-exact `implicit_cast_cost(src, dst)` and `max_logical_type` drive expression binding; table-driven `FuncId`/`TvfId` registries replace string `if name ==` dispatch ladders; two-pass lambda binding handles `list_reduce`/higher-order list functions; `VariantVal` binary codec and typed `AGGREGATE_STATE` carriers eliminate JSON-in-`Varchar` type erasure.
- **Unicode & Collations**: Single-pass UTF-8 validation, NFC normalization, and UCA/CLDR collation weight generation (`NOACCENT`, `NOCASE`, `NFC`, locale rules).

---

## 4. Relational IR, Optimizer & Canonical EXPLAIN (`engine/binder`, `engine/plan`, `engine/opt`, `engine/phys`)

- **Scope-stack Binder & Logical IR**: Flat `PlanArena`/`PlanId` with resolved `ColumnBinding(table_idx, col_idx)`, typed macro expansion, dependency DAG (`DependencyGraph`), and `LogicalOp` nodes (`Scan`, `Filter`, `Project`, `HashJoin`, `DelimJoin`, `MarkJoin`, `Aggregate`, `Window`, `MaterializedCte`, `RecursiveCte`, `EmptyResult`).
- **Bottom-up Statistics & Cost-Based Optimizer**:
  - `OptPassId` bitset registry governing `disabled_optimizers` validation and execution.
  - `StatisticsPropagator` carrying `BaseStatistics` (`NullInfo`, `NumericStats`, `StringStats`, `GeoBbox`, NDV/HLL, fixed domains) for constant/all-null folding, `EMPTY_RESULT` pruning, zonemap selectivity, and equality-group cardinality estimation.
  - Neumann-Kemper `DelimJoin` general subquery decorrelation, `DomainLineage` + predicate transfer across joins, Moerkotte-Neumann `DPhyp` join enumerator, `CommonSubplan`, `CompressedMaterialization`, and `LateMaterialization`.
- **Single Canonical `PhysPlan`**: One physical operator tree drives execution, `OperatorProfiler` (arena-allocated timing/row/memory tree), and all 8 `EXPLAIN` / `EXPLAIN ANALYZE` output formats (`TEXT`, `JSON`, `YAML`, `HTML`, `GRAPHVIZ`, `MERMAID`, `COMPACT`, and semantic `EXPLAIN (SQL)`), eliminating explain/execution drift.

---

## 5. Vectorized Execution Engine, Memory Governor & Spill (`engine/col`, `engine/exec`, `engine/core`)

- **Vectorized Columnar Core (`STANDARD_VECTOR_SIZE = 2048`)**:
  - **16-byte German `StringView`** (4B length + 4B inline prefix + 8B inline tail or chunk-local `StringArena` offset) eliminates per-row heap `Vec<str>` allocations and enables fast prefix comparison/sorting.
  - **Bit-packed `ValidityBitmap(Vec<u64>)`** with word-wise 3VL `AND`/`OR`/`NOT` and `trailing_zeros` selection-vector extraction into pre-sized `mut [u32]`.
  - **Vector encodings & late materialization**: `Flat | Constant | Dictionary | Sequence` vectors paired with zero-copy `ChunkView` selection propagation and `mut [T]` slice loops (`@inline(always)` inner helpers) for LLVM SIMD autovectorization.
- **Morsel-Driven Push Pipelines, `MemoryPool` & External Spill**:
  - Push-based `Source -> Operator* -> Sink` pipelines scheduled by atomic `MorselDispatcher` with mid-flight morsel splitting (work-stealing) for skewed inputs.
  - Cooperative `MemoryPool` coordinating S3-FIFO object cache, decoded page cache, and operator budgets (`HashAgg`, `HashJoin`, `Sort`, `Window`) under `memory_limit`: shrinks caches first under pressure, then spills cleanly via streaming 64–256 KiB LZ4/Zstd block `SpillWriter`/`SpillReader` with atomic temp-dir quota enforcement.
- **High-Throughput Analytical Operators**:
  - **Joins**: Adaptive stage-at-a-time join planning, salted linear-probing `HashJoin` with row-major payload packing, scan-embedded SIP runtime filters (bloom + min/max + exact key set), all-width `PerfectHashJoin`, parallel radix Grace spill, vectorized `IEJoin`, and radix-sorted `ASOF` join.
  - **Aggregates**: Adaptive SwissTable slab `HashAgg` with `key_runs` adjacent-key collapsing, cardinality pre-sizing, zero-lock radix partition finalize/spill, shared `CASE -> FILTER` rewrite with bitmask evaluation, and slab-backed `COUNT(DISTINCT)`/`STRING_AGG`.
  - **Sort & Top-N**: Normalized big-endian `RowEncoder`, parallel sample-partitioned 64-bit radix / IPS⁴o sort, cross-join atomic `TopKThreshold` pushdown, and Loser-Tree external k-way merge.
  - **Windows & Match Recognize**: Shared-sort `WindowPlan`, 64-ary `WindowSegmentTree`, DABA sliding-window aggregation, Merge-Sort Tree for percentiles/quantiles, and NFA `MATCH_RECOGNIZE`.

---

## 6. Storage Engine, Ingestion Formats & `pgvs3` Object-Caching Data Plane

### Native Persistent Storage (`engine/storage`)
- Persistent `RowGroupMeta` (`.db` v1.5/2.0 block allocator, delete bitmaps, column statistics) with BtrBlocks, ALP/ALPRD float compression, FSST string compression, Bitpacking, RLE, Dictionary, and Roaring bitmaps.
- Framed CRC `.wal` replay/checkpointing, Neumann-Kemper row-version MVCC with undo chains and deferred PK/UQ/FK verification, and arena-backed persistent Adaptive Radix Trees (**ART**) with planner `INDEX_SCAN` pushdown.

### Ingestion Formats (`blood-data/pkg/formats`)
- **Parquet**: Native GeoParquet 2.0/1.1/`parquet-geo-only`, Parquet Variant binary codec + `typed_value` shredding & pushdown, typed Dremel nested `STRUCT`/`LIST`/`MAP` assembly, PageIndex + Bloom + late materialization, SWAR/SIMD decoders (`RLE_DICTIONARY`, `DELTA_*`, `BYTE_STREAM_SPLIT`, `LZ4_RAW`/`ZSTD`), and streaming LRU partitioned writer.
- **CSV & JSON**: Cached 256×19 state-transition CSV DFA with SWAR delimiter/newline skip and CleverCSV pattern×type multi-hypothesis sniffer; two-stage SIMD/SWAR JSON/NDJSON columnar shredder.

### `pgvs3`-Inspired Object-Caching Data Plane (`blood-data/pkg/s3fifo`, `app/{host_vfs,disk_cache}.blood`)
- **16-Way Sharded S3-FIFO**: `std.sync.CachePadded<Mutex<S3FifoShard>>` (10% Small, 90% Main, Ghost ring) preventing sequential scans from evicting hot footers, dictionaries, R-Trees, COG IFDs, and manifests, plus a coordinated decoded-page cache tier.
- **Aligned Range Coalescing, Adaptive Readahead & Hedging**: RTT/bandwidth-aware gap coalescing, AnyBlob AIMD concurrency scheduling with p95 tail-latency hedging, `Singleflight` deduplication, conditional `If-Match`/`If-None-Match` freshness, and persistent NVMe disk cache (`--disk-cache-dir`).
- **Archive Virtual Folders**: Zero-extraction ZIP32/ZIP64 (CRC32 + Store/Deflate/Zstd, powering `.zip/*.parquet` and `.shp.zip`), TAR (USTAR/PAX/GNU), and seekable `.tar.zst`.

---

## 7. Embedded Pure-Blood Extensions & Federation

- **Geospatial (`blood-geo/{geo,geoio,pmtiles}`, `engine/ext/spatial`)**:
  - Typed `GEOMETRY(CRS)` / `GEOGRAPHY(CRS)` with `geometry_always_xy`, Shewchuk exact adaptive `orient2d`/`incircle`, `PreparedGeometry`, Bentley-Ottmann/snap-rounding DCEL overlay & `ST_CoverageClean`, Karney geodesics + analytical WGS84 PROJ transforms (`<= 0.3 mm` vs C++ PROJ), struct-aware MVT v2.1, persisted Hilbert `FlatRTree` (`RTREE_INDEX_SCAN`), and streaming bbox-pushed `SPATIAL_JOIN`.
  - Pure-Blood GIS I/O: GeoParquet 2.0/1.1, FlatGeobuf v3 (Packed Hilbert R-Tree HTTP range pruning), OGC GeoPackage 1.3 (`bsqlite` inside `MemFs`), Shapefile (`.shp.zip`), GeoJSON/GeoJSONSeq, KML/GPX, Cloud-Optimized GeoTIFF (Classic/BigTIFF + LZW/Deflate/ZSTD + overview pyramids), plus `duckblood geo` (`gpio`) and GDAL/OGR CLI (`ogr2ogr`/`ogrinfo`/`gdalinfo`/`gdal_translate`/`gdal`) with `/vsicurl/`, `/vsis3/`, `/vsizip/`, `/vsitar/`.
- **Full-Text Search (`pkg/fts`, `blood-bm25`)**: Shared UCD17/UAX#29 analyzer with offset-preserving normalizer, DuckDB FTS schema macros (`match_bm25`, `highlight`, `snippet`, `search_layered_*`), and Zstd/BP128 Block-Max WAND (VBMW) segments over `ObjectCache`.
- **Lakehouse (`blood-data/pkg/{ducklake,iceberg,delta}`)**:
  - **DuckLake**: Authoritative SQL `CatalogConn` (Memory, `bsqlite`, DuckDB, PostgreSQL via pure-Blood `pkg/pg`), v1.0–2.0 DDL & migrations, transactional snapshots, data inlining & flush, branch DAG/merge, compaction, and Smithy REST server/client.
  - **Apache Iceberg & Delta Lake**: Shared `TableFormatScanner` + `FieldIdMap` + `Roaring64` deletion vectors; pure-Blood Avro OCF, REST catalog + credential vending, Puffin Theta-sketch NDV stats, equality/positional deletes, and Delta V2 checkpoints/sidecars.
- **Federation & Cloud (`adapters/sqlite_ext`, `pkg/pg`, `blood-aws`)**: Unified `CatalogProvider`, `SecretManager`, and `VfsRouter` (S3/GCS/R2/HF/HTTP) powering live `bsqlite` attached catalogs, PostgreSQL `COPY BINARY` streaming, and SigV4/STS/S3 Tables.

---

## 8. Verification, Fuzzing & Performance CI (`tools/xtask`, `engine/core/verify.blood`)

- **Toggleable `VerifyModes` & Shortcut Equivalence**: Single `VerifyModes` bitset gating `verify_parallelism`, `verify_external`, `verify_serializer`, `force_spill`, `--without NAME`, and `--weak-hash-tags` (4-bit adversarial hash collisions), verified bit-identical across runs.
- **SQLancer & Property Fuzzing**: Pure-Blood `xtask sqlancer` implementing TLP, NoREC, DQP, and CERT oracles with `std.Tape` deterministic shrinking, plus Tape-driven corrupt-file mutation fuzzing (Parquet/CSV/JSON/`.db`).
- **Deterministic Simulation (`std.sim` VOPR)**: Simulated clock, network stalls/retries, and crash-recovery invariant checks for WAL/MVCC/ART/S3-FIFO.
- **Statistically Rigorous Benchmarks (`xtask bench-gate`)**: Pinned-core ABBA interleaved runs (`n >= 15`, SHA-256 result verification, 95% bootstrap CI + Mann-Whitney U) against DuckDB across TPC-H, ClickBench, H2O, GeoBench, and deterministic local `s3sim`.
