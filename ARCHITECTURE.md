# DuckBlood Architecture

DuckBlood is a **100% pure-Blood (`v0.0.28`), zero-`unsafe`, zero-FFI** vectorized columnar SQL OLAP, geospatial (**GEOS/PROJ/MVT + GeoParquet 2.0/1.1 / `gpio` + Tier 1 GDAL/OGR drivers**), full-text search (**BM25**), vector search (**HNSW/VSS**), and lakehouse (**DuckLake, Apache Iceberg, Delta Lake, SQLite, PostgreSQL, AWS S3/S3 Tables**) analytical engine, paired with a `pgvs3`-inspired immutable S3-FIFO + NVMe object-caching data plane.

---

## 1. Core Architectural Invariants

1. **Zero `unsafe`, zero FFI, zero dynamic extension ABI**:
   - No raw pointers, no C/C++ bindings, no Python harnesses, no `dlopen`, and no dynamic linkage against `libstdc++`, `libgdal`, `libproj`, `libgeos`, `libsqlite3`, `libcurl`, `OpenSSL`, `libpq`, or `libavro`. The native CLI binary links solely against `libc.so.6` + `libm.so.6`.
   - All host side effects flow through capability-typed Blood services (`s3fifo.ObjectStore`, `HostExt`, `IcebergRestHost`, `ProtoRouter`, `std.sys.*`, `std.tasks.Tasks`, `std.sim`).
2. **Compile-time embedded extensions fused with optimizer, catalog, and cache**:
   - Embedding spatial (`geo`/`geoio`/`pmtiles`), FTS (`bm25`), vector (`hnsw`), lakehouse (`ducklake`/`iceberg`/`delta`), SQLite (`bsqlite`), PostgreSQL (`pg`), and cloud (`aws`) directly into the workspace eliminates plugin ABI overhead and lets the optimizer push spatial bounding boxes, FlatGeobuf R-Tree ranges, COG tile rectangles, Iceberg/Delta/DuckLake min/max bounds, and runtime join filters straight into `ObjectCache` range planning *before* issuing origin HTTP GETs.
3. **Flat arenas, zero-RC ownership, and linear resource lifecycles**:
   - SQL ASTs (`sqlparser.AstArena`), interned logical types (`TypeArena` / `TypeId`), relational logical/physical plans (`PlanArena` / `PlanId`, `PhysPlan`), and ART/R-Tree index nodes live in flat `Vec` arenas indexed by `@derive(Copy)` `u32` handles — zero reference counting, zero pointer cycles.
   - Resource-owning handles (`SpillWriter`, `SpillReader`, `ObjectSpillWriter`, `ObjectSpillReader`, `SpillContext`, `LazyPartWriter`, `MergeRunCursor`, `SpillSort`, `SqliteCatalogHandle`) are `linear struct` types released with `defer` / `errdefer`.
4. **Zero-authority immutable object caching (from `pgvs3`)**:
   - Cached blocks are addressed by `(uri_hash, etag_hash, block_idx)` (`block_idx = -1` for whole-file small objects), validated with conditional `If-Match` / `If-None-Match` HTTP semantics so origin mutations can never return stale bytes.
5. **Deterministic offline & simulated verification**:
   - Pure-Blood `ObjectStore` fakes, `http.Client.Stub`, `std.sys.MemFs`, `std.sys.Clock.Test`, `std.r#test.TempDir`, local `s3sim`, and Blood's `std.tasks.Tasks.Deterministic` + `SimClock` (`blood test --engine vm`) enable deterministic fault injection, crash-recovery testing, exact HTTP request/byte accounting, and zero-flake CI.

---

## 2. Blood-Native Capability, Service & Package Model

DuckBlood aligns its workspace boundaries with Blood `v0.0.28`'s capability system (`caps` / `test_caps` / `grants` in `package.blood` and `workspace.blood`), service/layer effects (`needs { S }` / `provide { L }`), and static governance (`bandage v0.3.2` + `xtask arch-check`).

### Current Workspace Layout (Wave 38 — 19 Blood Packages + Go Driver, 622k LOC, 914 Files)

| Layer / Package | Package Name | Namespace(s) | Current `caps` | Role & Wave 38 Footprint |
|---|---|---|---|---|
| `engine/types` | `duckblood_engine_types` | `engine_types` | **`[]` (pure)** | Interned `TypeArena`, `Decimal128`, `cast_rules`, `TypeCatalog`, collations (12 files) |
| `engine/fts` | `duckblood_engine_fts` | `engine_fts` | **`[]` (pure)** | Pure BM25 tokenization, stemming, stopwords, regex queries (9 files) |
| `engine/plan` | `duckblood_engine_plan` | `engine_plan` | **`[]` (pure)** | Flat `PlanArena`, `LogicalOp`, `StatsProp`, `PhysPlan`, encoding props, `explain_render` (13 files) |
| `engine/opt` | `duckblood_engine_opt` | `engine_opt` | **`[]` (pure)** | Pure logical optimizer passes, `OptPassId`, encoding-propagating late materialization (13 files) |
| `engine/core` | `duckblood_engine_core` | `engine_core` | **`[]` (pure)** | Errors, settings, `VerifyModes`/shortcuts, `CachePadded` `MemoryPool` & `MorselDispatcher` (11 files) |
| `adapters/arrow_abi` | `duckblood_arrow_abi` | `duckblood.arrow_abi` | **`[]` (pure)** | Zero-`unsafe` Apache Arrow C Data / Stream Interface descriptors & conversions (6 files) |
| `engine/runtime` | `duckblood_engine_runtime` | `engine_core` | `[.Clock, .Fs, .Stdio, .Scheduler]` | Detoxed to **5 deps** (`core`, `s3fifo`, `columnar`, `formats`, `sqlparser`); linear `SpillWriter`/`SpillReader` (17 files) |
| `engine/expr` | `duckblood_engine_expr` | `engine_expr` | `[.Clock, .Fs, .Stdio, .Scheduler]` | Scalar/agg/window kernels, `CompressedColumnVector`, `SelectionMask`, `StringViewCol`/`Decimal128Col`, TZ/ICU (**175 files**) |
| `engine/sql` | `duckblood_engine` | `duckblood.engine` | `[.Clock, .Fs, .Stdio, .Scheduler]` | Binder, planner, vectorized/compressed execution, SIMD SwissTable/SBBF, ALP/FSST2/Brotli, `.db`/WAL/MVCC/ART, lakehouse (**545 files**) |
| `adapters/sqlite_ext` | `duckblood_sqlite_ext` | `duckblood.sqlite_ext` | `[.Clock, .Fs, .Stdio, .Scheduler]` | Sole package allowed to import `bsqlite` (`bandage.toml` `only_from` boundary); linear `SqliteCatalogHandle` (6 files) |
| `adapters/slt` | `duckblood_slt` | `duckblood.slt` | `[.Clock, .Env, .Fs, .Stdio, .Scheduler]` | SQLLogicTest runner, multi-connection MVCC harness, extension/optimizer fixtures (12 files) |
| `adapters/slt_cli` | `duckblood_slt_cli` | `duckblood.slt` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | Thin fast-build SLT runner binary (`duckblood.slt.main`) (3 files) |
| `adapters/bench` | `duckblood_bench` | `duckblood.bench` | `[.Clock, .Fs, .Stdio, .Scheduler]` | Speed-of-Light & object-cache benchmark harnesses (3 files) |
| `adapters/quack` | `duckblood_quack` | `duckblood.quack` | `[.Clock, .Fs, .Stdio, .Random, .Scheduler]` | DuckDB Quack v3 binary wire protocol server (4 files) |
| `adapters/chargewire` | `duckblood_chargewire` | `duckblood.chargewire` | `[.Clock, .Fs, .Random, .Stdio, .Scheduler]` | Chargewire 1.0 Arrow IPC protocol server (7 files) |
| `app` | `duckblood` | `duckblood` | `[.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio, .Tty]` | Drop-in CLI/REPL, `duckblood geo`/`gpio`, GDAL/OGR multi-call CLI, `LiveObjectStore`, `LiveHostExt`, `ProtoRouter`, NVMe disk cache, `s3sim` (43 files) |
| `bindings/adbc` | `duckblood_adbc` | `duckblood.adbc` | `[.Clock, .Fs, .Random, .Stdio, .Scheduler]` + `ffi: ["Adbc*"]` | Zero-`unsafe` ADBC 1.1 driver cdylib (`libduckblood_adbc`) over `adapters/arrow_abi` (7 files) |
| `bindings/capi` (+ `bindings/go`) | `duckblood_capi` | `duckblood.capi` | `[.Clock, .Fs, .Random, .Stdio, .Scheduler]` + `ffi: ["duckblood_*"]` | Zero-`unsafe` C-ABI v2 shared library (`libduckblood`) & pure-Go `CGO_ENABLED=0` `database/sql` driver (4 files) |
| `tools/xtask` | `duckblood_xtask` | `duckblood_xtask` | `[.Clock, .Env, .Fs, .Net, .Process, .Scheduler, .Stdio]` | Pure-Blood workspace task runner (`arch-check`, `ext-sweep`, `slt-sweep`, `wave-sched`, `sqlancer`, `bench-gate`, `verify-*`, `ecosystem`) (23 files) |

### Automated Architectural Governance

- **File-level monoliths eliminated (`xtask arch-check`)**: Every non-test `.blood` file is capped at **`<= 1,200` LOC** (**0 legacy monoliths** remaining as of Wave A/35/36, down from 39 monoliths / 328k LOC in Wave 33). `arch-check` also forbids wave-numbered filenames (`*_wNN*.blood`), forbids Postgres protocol-smuggling literals, and monotonically ratchets legacy `__MAGIC__` settings keys.
- **DAG & dependency governance (`bandage v0.3.2` + `bandage.toml`)**: `package-cycle`, `boundary-violation`, `unused-dependency`, and `unlisted-dependency` are hard **errors**. `engine/types`, `engine/fts`, `engine/plan`, `engine/opt`, and `engine/core` are enforced leaf layers free of extension crates and upper adapters; `bsqlite` is isolated strictly to `adapters/sqlite_ext`.
- **Blood-Aligned Package Extraction (Next Architectural Phase)**: While file-level monoliths are solved, **`engine/sql` (~370k LOC, 484 files)** and **`engine/expr` (~124k LOC, 166 files)** remain large compilation units and over-broad capability domains. Following Blood's package-boundary principle (*give each leaf its own `package.blood` at a capability, FFI, optional-dependency, architecture, or format/codec/driver boundary*), Wave 37+ extracts pure (`caps: []`) and capability-bounded packages:

```mermaid
flowchart TD
    app["app / adapters / bindings / tools (explicit caps)"] --> facade["engine/sql (facade & session)"]
    facade --> ext["engine/ext/{ducklake, iceberg, delta, spatial, postgres, httpfs, aws}"]
    facade --> exec["engine/exec (morsel pipelines, hash join/agg, sort, window, match_recognize)"]
    ext --> storage["engine/storage (.db rowgroups, WAL, MVCC, ART, Parquet/CSV/JSON, VFS)"]
    ext --> catalog["engine/catalog (CatalogConn, SecretStore, TVFs)"]
    exec --> storage
    exec --> phys["engine/phys (PhysPlan, OperatorProfiler, EXPLAIN)"]
    phys --> opt["engine/opt [caps: []]"]
    opt --> plan["engine/plan [caps: []]"]
    plan --> binder["engine/binder (scope stack, macros, DDL/DML bind)"]
    binder --> catalog
    catalog --> expr["engine/expr (pure scalar/agg/window kernels -> caps: [])"]
    expr --> fts["engine/fts [caps: []]"]
    expr --> types["engine/types [caps: []]"]
    storage --> runtime["engine/runtime (MemoryPool, linear SpillWriter, ObjectCache)"]
    runtime --> core["engine/core [target caps: []]"]
    types --> core
```

### Key Blood Alignment Priorities (Wave 37)

1. **Least-privilege `caps` everywhere**: Add explicit `caps` manifests to `app`, `adapters/slt_cli`, and `bindings/capi` (currently unset = unrestricted); drop `.Fs`/`.Stdio` from `engine/core` (`caps: []`) and decouple pure expression kernels in `engine/expr` from `iceberg`/`geo`/`time(.Fs)` so pure expression packages stay `caps: []` and VM-testable.
2. **1:1 Package-to-Namespace & Blood Lexicon Hygiene**: Separate `engine/core` and `engine/runtime` into distinct namespaces (retiring the shared `engine_core` namespace), migrate layer names to Blood's `Service.Impl` convention (`ObjectStore.Live`, `HostExt.Live`, `HostExt.Fake`), and prepare packages for `"lexicon": true` in `blood-lint.json`.
3. **First-class Capability Services (`service` / `layer`)**: Promote `CatalogConn`, `SecretStore`, `VfsRouter`, and `WalStore` into `pub shareable service` interfaces with `.Live` / `.Memory` / `.Sim` layers so `Engine` stops carrying host state or `__MAGIC__` string keys.
4. **Linear Resource Lifecycles & `errdefer`**: Extend the linear handle pattern (`SpillWriter`, `SqliteCatalogHandle`) to `MemoryReservation`, `TxGuard`/`MvccSnapshot`, `WalWriter`, `DbFileHandle`, and `Cursor` with `defer`/`errdefer` unwinding so leaked reservations, transactions, or fds fail to compile.
5. **Blood `0.0.28` Memory & Kernel Primitives**: Adopt `provide { std.mem.Arena }` for per-statement/morsel scratch, `std.sync.CachePadded<T>` / `@align(128)` on hot atomics (`MorselDispatcher`, `MemoryPool`), `@derive(std.SoA)` for columnar operator state, expanded `std.simd.*` (two-`u8x32` + `boolx32.bitmask()` on x86-64-v3) with 3-line `// Kernel:` / `// Reference:` / `// Test:` headers, and native `std.sys.Uring` (falling back to `std.sys.Poll`) + `std.sys.caps_snapshot()` + `std.os.SyncMode`.

---

## 3. Unified Type System & Function Registry (`engine/types`, `engine/expr`)

- **Interned `TypeArena` + `@derive(Copy)` `TypeId(u32)`**: Hash-consed algebraic `TypeKind` covering signed/unsigned integer widths (`i8..i128`, `u8..u128`), `Float(32|64)`, `Decimal{width, scale}` (`Decimal128` + `WideDecimal`), `Bignum`, `Varchar{collation}`, `Enum{dict}`, `Bit/Blob/Uuid`, `Date/Time(p,tz)/Timestamp(p,tz)/Interval`, `AggregateState{fn_name, arg_types, phys}`, `Geometry{crs}/Geography{crs}`, `Struct/Tuple`, `List`, `Array`, `Map`, `Union`, `Variant`, and `Lambda`.
- **Single-source coercion & overload dispatch**: `TypeCatalog`, DuckDB-exact `implicit_cast_cost(src, dst)`, and `max_logical_type` drive expression binding; table-driven dispatch and two-pass lambda binding handle higher-order list functions; `VariantVal` binary codec and typed `AGGREGATE_STATE` carriers replace JSON-in-`Varchar` type erasure.
- **Unicode, Timezones & Collations**: Single-pass UTF-8 validation, NFC normalization, UCA/CLDR collation keys (`NOACCENT`, `NOCASE`, `NFC`, locale rules), and pure-Blood IANA timezone database (`pg_timezone_names()`).

---

## 4. Relational IR, Optimizer & Canonical EXPLAIN (`engine/plan`, `engine/opt`, `engine/sql`)

- **Scope-stack Binder & Logical IR**: Flat `PlanArena`/`PlanId` (`engine/plan`, `caps: []`) with resolved `ColumnBinding(table_idx, col_idx)`, typed macro expansion, dependency DAG, and `LogicalOp` nodes (`Scan`, `Filter`, `Project`, `HashJoin`, `DelimJoin`, `MarkJoin`, `Aggregate`, `Window`, `MaterializedCte`, `RecursiveCte`, `EmptyResult`).
- **Bottom-up Statistics & Cost-Based Optimizer (`engine/opt`, `caps: []` + `engine/sql/sql_opt`)**:
  - `OptPassId` bitset registry governing `disabled_optimizers` validation and execution (**477/482 `core-optimizer` passing — 100% of runnable files**).
  - `StatisticsPropagator` carrying `BaseStatistics` (`NullInfo`, `NumericStats`, `StringStats`, `GeoBbox`, NDV/HLL, fixed domains) for constant/all-null folding, `EMPTY_RESULT` pruning, zonemap selectivity, and equality-group cardinality estimation.
  - `DelimJoin` general subquery decorrelation, `DomainLineage` + predicate transfer across joins, `DPhyp` join enumerator, `CommonSubplan`, `CompressedMaterialization`, and `LateMaterialization`.
- **Canonical `PhysPlan` & EXPLAIN**: Unified physical operator tree and `explain_render` supporting `TEXT`, `JSON`, `YAML`, `HTML`, `GRAPHVIZ`, `MERMAID`, `COMPACT`, and semantic `EXPLAIN (SQL)`.

---

## 5. Vectorized Execution Engine, Memory Governor & Spill (`engine/core`, `engine/runtime`, `engine/sql`)

- **Vectorized Columnar Core (`STANDARD_VECTOR_SIZE = 2048`)**:
  - **16-byte German `StringViewCol`** (4B length + 4B inline prefix + 8B inline tail or chunk-local `StringArena` offset) and unboxed `i128` **`Decimal128Col`** wired through vectorized expressions, hash agg, hash join, and hot kernels.
  - **Bit-packed `ValidityBitmap(Vec<u64>)`** with word-wise 3VL `AND`/`OR`/`NOT` and `trailing_zeros` selection-vector extraction into pre-sized `mut [u32]`.
  - **Zero-copy `Datum` (`Scalar | Column | InputRef`)** and pre-sized `mut [T]` slice loops (`@inline(always)` inner helpers) for LLVM autovectorization.
- **Morsel-Driven Pipelines, `MemoryPool` & Linear External Spill**:
  - Atomic `MorselDispatcher` over `std.tasks.Tasks` (`PoolTasks` natively, `Tasks.Deterministic` on VM) with adaptive chunk sizing and work-stealing.
  - Cooperative `MemoryPool` coordinating cache and operator budgets (`HashAgg`, `HashJoin`, `Sort`, `Window`) under `memory_limit`, spilling via linear `SpillWriter`/`SpillReader` (`engine/runtime/spill.blood`, `engine/sql/spill/`) with LZ4/Zstd block compression and atomic temp-dir quota enforcement.
- **Analytical Operators**:
  - **Joins (`engine/sql/join/`)**: Adaptive stage-at-a-time join planning, salted linear-probing `HashJoin`, scan-embedded SIP runtime filters, `PerfectHashJoin`, parallel radix spill, vectorized `IEJoin`, and radix-sorted `ASOF` join.
  - **Aggregates (`engine/sql/agg/`)**: Adaptive SwissTable slab `HashAgg` with adjacent-key run collapsing, cardinality pre-sizing, radix partition finalize/spill, `CASE -> FILTER` rewrite, and slab-backed `COUNT(DISTINCT)`/`STRING_AGG`.
  - **Sort, Top-N, Windows & `MATCH_RECOGNIZE`**: Normalized big-endian `RowEncoder`, parallel radix sort, atomic `TopKThreshold` pushdown, Loser-Tree external k-way merge, 64-ary `WindowSegmentTree` (`engine/expr/window/`), and NFA `MATCH_RECOGNIZE` (`engine/sql/match_recognize/`).

---

## 6. Storage, MVCC, ART & Embedded Extensions (`engine/sql/storage`, `engine/sql/index`, `engine/sql/{ducklake,iceberg,delta,parquet,postgres,ext}`)

- **Persistent `.db`, Framed CRC WAL, MVCC & Persistent Arena ART (Landed Wave 36)**:
  - Binary `.db` row-group persistence (`engine/sql/storage/db_rowgroup.blood`, `binary_catalog.blood`, `binary_segment_decode.blood`, `row_group_codecs.blood`) with Bitpack/RLE/Dict/FSST/ALP codecs and delete masks.
  - Framed CRC32 WAL (`engine/sql/storage/wal_frame.blood`) with replay, checkpoint, and truncation.
  - Row-version MVCC undo chains (`engine/sql/dml/mvcc_undo.blood`) with multi-connection snapshot isolation and deferred PK/UQ/FK constraint validation (`alter_constraint_validate.blood`).
  - Persistent flat-arena Adaptive Radix Tree (`engine/sql/index/art_{arena,key,persist,registry,scan}.blood`) supporting point lookups, range scans, and `INDEX_SCAN` integration.
- **Parquet, CSV, JSON & Object Cache**:
  - Ranged Parquet reader/writer (`engine/sql/parquet/`, `engine/sql/io/`): Page Index, Bloom filters, shredded `VARIANT` stats/pushdown, modular encryption, GeoParquet 2.0/1.1, and Hive partition pruning.
  - RFC 4180 CSV sniffer/parallel reader and streaming JSON/NDJSON reader (`engine/sql/scan/`, `engine/sql/io/`).
  - Sharded **S3-FIFO** memory cache + persistent NVMe disk cache (`app/disk_cache.blood`) with aligned range coalescing, singleflight fill, ETag freshness, and zero-extraction `.zip`/`.tar` virtual folders.
- **Embedded Lakehouse & Multi-Modal Extensions**:
  - **DuckLake (`engine/sql/ducklake/`)**: Authoritative SQL catalog (Memory/`bsqlite`/PostgreSQL), snapshots, time travel, data inlining, partitioning, branches/tags, compaction, and REST hooks.
  - **Apache Iceberg (`engine/sql/iceberg/`)**: v2/v3 metadata, Avro manifest bounds pruning, partition transforms, Puffin deletion vectors, and local/REST catalog binding.
  - **Delta Lake (`engine/sql/delta/`)**: V2 checkpoints, deletion vectors, column mapping, and Variant reads (**73/74 runnable passing**).
  - **Geospatial, FTS, Vector, SQLite, PostgreSQL, Excel & Cloud**: Full `ST_*`/`H3_*` + GDAL/OGR CLI (**159/159 spatial, 9/9 geoparquet**), BM25 FTS (**35/35**), HNSW VSS (**17/17**), Excel (**36/36**), Inet (**12/12**), `bsqlite` (**87/87 runnable**), PostgreSQL wire (`pkg/pg`), and AWS SigV4/S3/S3 Tables.

---

## 7. Interfaces, Tooling & Verification (`adapters/*`, `app/`, `bindings/*`, `tools/xtask/`)

- **Interfaces**: Native CLI/REPL, `duckblood geo` (`gpio`), BusyBox-style GDAL/OGR CLI (`ogr2ogr`/`ogrinfo`/`gdalinfo`/`gdal_translate`/`gdal`), dual-protocol HTTP/1.1 server (`--serve`: Chargewire 1.0 + DuckDB Quack v3), zero-`unsafe` C-ABI v2 (`libduckblood` + `duckblood.h`), and pure-Go `CGO_ENABLED=0` `database/sql` + binary `Appender` (`bindings/go`).
- **Pure-Blood Verification & Profiling Stack**:
  - **Cohorted `blood test`**: VM lane (`BLOOD_TEST_VM=1`, `Tasks.Deterministic`, `SimClock`) for pure packages and fast inner loops; native lane for I/O and integration suites; `--fuzz`, `--replay`, `--trace`, `--guard`/`--asan`/`--tsan`.
  - **Property, Model & Differential Verification**: `pkg/verify` (`property`, `compare`, `spec`/`Model<S, A>`, `explore`, `liveness`, `conform`, `linearizable`, `breaks`), `xtask sqlancer` (TLP/NoREC/DQP/CERT), `xtask fuzz-damage`, and `--without <shortcut>` / `duckblood_weak_hash_tags = true` stress toggles.
  - **Performance & Regression Gates**: `blood bench --save/--compare`, `blood profile --lines/--alloc/--heap-live/--static/--prove/--asm/--against`, `@budget(max_heap_allocs: ..., max_buffer_copies: ...)` test wrappers, and pinned-core `xtask bench-versus` / `bench-gate`.
  - **19 Upstream SLT Suites (`xtask ext-sweep`)**: Machine-verified baselines under `baselines/slt/*.json` and `baselines/wave-history.json`, compared via `xtask verify-baselines` with zero-regression enforcement.