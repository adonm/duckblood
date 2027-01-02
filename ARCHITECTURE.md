# DuckBlood Architecture

DuckBlood is a **100% pure-Blood (`v0.0.30`), zero-`unsafe`, zero-FFI** vectorized columnar SQL OLAP, geospatial (**GEOS/PROJ/MVT + GeoParquet 2.0/1.1 / `gpio` + Tier 1 GDAL/OGR drivers**), full-text search (**BM25**), vector search (**HNSW/VSS**), and lakehouse (**DuckLake, Apache Iceberg v2/v3, Delta Lake, SQLite, PostgreSQL, AWS S3/S3 Tables**) analytical engine, paired with a `pgvs3`-inspired immutable S3-FIFO + NVMe object-caching data plane.

This document records **both** the verified **Wave 41 (`e129d24` / banked `8c6af81`)** architecture and the **v2 Blood-Native Target Architecture (Waves 42–47)** designed to delete ~155K+ LOC of shadow-stack duplication, multiply engineering velocity, and carry DuckBlood to **2.0 GA**.

---

## 1. Non-Negotiable Architectural Invariants

1. **Zero `unsafe`, zero FFI, zero dynamic plugin ABI**:
   - No raw pointers, no C/C++ bindings, no Python test harnesses, no `dlopen`, and no dynamic linkage against `libstdc++`, `libgdal`, `libproj`, `libgeos`, `libsqlite3`, `libcurl`, `OpenSSL`, `libpq`, `libavro`, or `libngtcp2`.
   - The release binary (`.tmp/duckblood`, **64.3 MB** at Wave 41; target **≤48 MB** post-Wave 42 consolidation) links solely against `libc.so.6` + `libm.so.6` (`ldd`).
   - All host side effects flow through capability-typed Blood `pub shareable service` interfaces (`s3fifo.ObjectStore`, `VfsRouter`, `BlockDevice`, `WalStore`, `SecretStore`, `HostExt`, `IcebergRestHost`, `ProtoRouter`, `PgCatalogConn`, `std.sys.*`, `std.tasks.Tasks`, `std.sim`).
   - Never adopt FFI-backed packages (e.g. `blood/pkg/quic` wraps `libngtcp2`/OpenSSL C shims); network protocols stay 100% pure Blood (`pkg/http`, `pkg/pg`, `pkg/grpc`, `adapters/pgwire`, `adapters/quack`, `adapters/chargewire`).
2. **Compile-time embedded extensions fused with optimizer, catalog, and cache**:
   - Embedding spatial (`geo`/`geoio`/`pmtiles`), FTS (`bm25`), vector (`hnsw`), graph (`pkg/graph`), AI (`pkg/gguf`), lakehouse (`ducklake`/`iceberg`/`delta`), SQLite (`bsqlite`), PostgreSQL (`pg`), and cloud (`aws`) directly into the workspace eliminates plugin ABI boundaries and lets the optimizer push spatial bounding boxes, FlatGeobuf R-Tree ranges, COG tile rectangles, Iceberg/Delta/DuckLake min/max bounds, and runtime join filters straight into `ObjectCache` range planning *before* issuing origin HTTP GETs.
3. **Flat arenas, zero-RC ownership, and linear resource lifecycles**:
   - SQL ASTs (`sqlparser.AstArena`), interned logical types (`TypeArena`/`TypeId`), relational plans (`PlanArena`/`PlanId`), and persistent ART/R-Tree nodes live in flat `Vec` arenas indexed by `@derive(Copy)` `u32` handles.
   - Resource handles (`ObjectSpillWriter`, `ObjectSpillReader`, buffer-pool page guards, `TxGuard`, `MvccSnapshot`, `WalWriter`, `DbFileHandle`, `MemoryReservation`, `Cursor`) are `linear struct` types released via `defer`/`errdefer` so leaked handles fail to compile.
   - Scoped query/morsel scratch uses `provide { std.mem.Arena }`; contended atomics (`MemoryPool`, `MorselDispatcher`, `BufferPool`) use `std.sync.CachePadded<T>` / `@align(128)`.
4. **Single-source Blood `v0.0.30` metaprogramming (`@deriver`) over hand-rolled boilerplate**:
   - Repetitive dispatch tables, catalog TVFs, operator metadata/EXPLAIN renderers, wire codecs, and deterministic fault-injection service layers are generated at compile time via `std.meta.DerivePlan.Items` (`Struct`, `Enum`, `Impl`, `Fn`, `Layer`, `Const`) and `forward_attrs` (`@derive(std.SoA, std.Json, std.Draw)`), not hand-maintained across parallel files.
5. **Zero-authority immutable object caching**:
   - Cached blocks are addressed solely by `(uri_hash, etag_hash, block_idx)` (`-1` for small whole files) with conditional `If-Match` / `If-None-Match` validation; credentials live exclusively in scoped `SecretStore` providers.
6. **Deterministic offline & simulated verification**:
   - Pure packages (`caps: []`, `test_caps: []`) run hermetically under `BLOOD_TEST_VM=1 blood test --engine vm` (`Tasks.Deterministic`, `SimClock`, `std.sys.MemFs`, `std.r#test.TempDir`).
   - Stateful invariants use `pkg/verify` (`property`, `compare`, `spec`/`Model<S, A>`, `linearizable`, DPOR `conc`, `breaks`), `@budget(max_heap_allocs: ..., max_buffer_copies: ...)` wrappers, `blood profile --prove`, and local `blood-floci v0.6.0` (strict SigV4) for S3/HTTP integration.

---

## 2. Current Workspace State (Wave 41 — `e129d24`, 23 Blood Packages, 491,125 LOC, 1,003 Files)

All 23 workspace packages declare explicit least-privilege `caps` (**0 unset-`caps` packages**), including **10 pure `caps: []` VM-testable leaves** (**133/133 VM tests**, **835/835 native tests**):

| Package Path | Package Name | Capabilities | Files | LOC | Role |
|---|---|---|---:|---:|---|
| `engine/derive` | `duckblood_engine_derive` | `[]` *(pure)* | 5 | 2,192 | Compile-time `@deriver` macros (`SqlRow`, `SqlOptions`, `LeCodec`) |
| `engine/types` | `duckblood_engine_types` | `[]` *(pure)* | 14 | 5,290 | Interned `TypeArena`, `Decimal128`, coercion rules, `TypeCatalog`, collations |
| `engine/core` | `duckblood_engine_core` | `[]` *(pure)* | 10 | 2,377 | `ByteSize`, `CachePadded` `MemoryPool`, `MorselDispatcher`, scratch keys |
| `engine/fts` | `duckblood_engine_fts` | `[]` *(pure)* | 8 | 2,055 | Pure BM25 tokenization, stemming, stopwords, regex matching |
| `engine/codecs` | `duckblood_engine_codecs` | `[]` *(pure)* | 26 | 4,339 | **Wave 41:** BtrBlocks2, ALP floats, FSST2 strings, SIMD compressed filters |
| `engine/buffer` | `duckblood_engine_buffer` | `[]` *(pure)* | 8 | 1,753 | **Wave 41:** Swizzled `BufferPool`, `VersionLock`, linear `PageRef`, `BlockDevice` service |
| `engine/plan` | `duckblood_engine_plan` | `[]` *(pure)* | 12 | 3,774 | Flat `PlanArena`, `LogicalOp`, `StatsProp`, `PhysPlan`, `encoding_ir`, `explain_render` |
| `engine/opt` | `duckblood_engine_opt` | `[]` *(pure)* | 12 | 3,297 | Pure logical optimizer passes, `OptPassId`, stats propagation, late materialization |
| `adapters/arrow_abi` | `duckblood_arrow_abi` | `[]` *(pure)* | 5 | 1,625 | Zero-`unsafe` Apache Arrow C Data / Stream Interface descriptors |
| `adapters/pgwire` | `duckblood_pgwire` | `[]` *(pure)* | 11 | 2,309 | **Wave 41:** Pure PostgreSQL v3 wire protocol codec, catalog SQL, COPY text |
| `engine/runtime` | `duckblood_engine_runtime` | `[.Clock, .Fs, .Stdio, .Scheduler]` | 19 | 3,775 | Linear `ObjectSpillWriter`/`Reader`, async spill v2, runtime error & verify toggles |
| `engine/expr` | `duckblood_engine_expr` | `[.Clock, .Env, .Fs, .Stdio, .Scheduler]` | 186 | 111,229 | Scalar/agg/window/vectorized kernels, `StringViewCol`, `Decimal128Col`, TZ/ICU, spatial |
| `engine/sql` | `duckblood_engine` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | 561 | 307,582 | SQL binder, planner, vectorized execution, `.db`/WAL/MVCC/ART, Parquet/CSV/JSON, lakehouse |
| `adapters/sqlite_ext` | `duckblood_sqlite_ext` | `[.Clock, .Fs, .Random, .Stdio, .Scheduler]` | 5 | 1,367 | Sole `bsqlite` boundary (SQLite3 attach/scan + OGC GeoPackage `.gpkg`) |
| `adapters/slt` | `duckblood_slt` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | 11 | 6,819 | Upstream DuckDB SQLLogicTest runner & multi-connection MVCC harness |
| `adapters/slt_cli` | `duckblood_slt_cli` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | 2 | 297 | Thin fast-build SLT binary (`duckblood.slt.main`) |
| `adapters/bench` | `duckblood_bench` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | 2 | 594 | Conformance scoreboard & 10-workload Speed-of-Light benchmark suite |
| `adapters/quack` | `duckblood_quack` | `[.Clock, .Env, .Fs, .Stdio, .Random, .Scheduler]` | 3 | 1,620 | DuckDB Quack v3 binary wire protocol server |
| `adapters/chargewire` | `duckblood_chargewire` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | 6 | 3,429 | Chargewire 1.0 Arrow IPC protocol server |
| `app` | `duckblood` | `[.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio, .Tty]` | 42 | 14,487 | CLI/REPL, `LiveObjectStore`, `VfsRouter`, `--serve` / `--serve-pg`, `gpio` & GDAL CLIs |
| `bindings/adbc` | `duckblood_adbc` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | 6 | 1,939 | Zero-`unsafe` ADBC 1.1 driver cdylib (`libduckblood_adbc`) |
| `bindings/capi` | `duckblood_capi` | `[.Clock, .Env, .Fs, .Random, .Stdio, .Scheduler]` | 3 | 1,257 | Zero-`unsafe` C-ABI v2 `libduckblood.so` + `duckblood.h` (consumed by `bindings/go`, `bindings/python`) |
| `tools/xtask` | `duckblood_xtask` | `[.Clock, .Env, .Fs, .Net, .Process, .Scheduler, .Stdio]` | 22 | 7,081 | Pure-Blood (`std` only) developer CLI: `ext-sweep` (`blood-floci`), `arch-check`, `bench-versus`, `sqlancer`, `verify-rolling` |

*(Non-Blood client shims: pure-Go `CGO_ENABLED=0` driver in `bindings/go/` [4/4 tests] and Python DB-API 2.0 package in `bindings/python/` [23/23 + 1 opt ADBC skip].)*

### Diagnosed Structural Bottlenecks (Why Wave 42 Comes First)

While file-level monoliths are solved (**0 files > 1,200 LOC**), **85.3% of the entire codebase (418,811 / 491,125 LOC)** still sits inside two host-capability packages: `engine/sql` (**307,582 LOC / 561 files**) and `engine/expr` (**111,229 LOC / 186 files**). Five concrete fractures cause unnecessary LOC bloat and slow down compilation, testing, and feature delivery:

1. **Dual Relational IR / Dual Optimizer / Dual EXPLAIN (51,109 LOC):** Clean pure `engine/plan` (3.8K) + `engine/opt` (3.3K) sit beside legacy AST-level `engine/sql/explain/` (25,737 LOC) and `engine/sql/sql_opt/` (25,372 LOC). Every optimizer, pruning, or EXPLAIN fix has to keep two stacks synchronized.
2. **Unwired Wave 41 Pure Storage Engines:** `engine/buffer` (1.75K LOC swizzled buffer pool) and `engine/codecs` (4.34K LOC BtrBlocks2/ALP/FSST2) are built and verified in isolation, while live execution still routes through legacy `engine/sql/storage_exec/` (23,686 LOC) + `engine/sql/storage/` (10,136 LOC).
3. **Host-Tainted & Duplicated Expression Kernels (`engine/expr`, 111.2K LOC):** `eval/` (26.1K), `builtins/` (17.9K), `strict/` (15.3K), `agg/` (11.6K), `vec/` (10.8K), `catalog/` (8.8K), and `window/` (8.1K) duplicate scalar vs. vectorized dispatch tables and drag `[.Clock, .Env, .Fs, .Stdio, .Scheduler]` into 111K LOC of mostly pure compute because a small set of TZ/spatial/format hooks live inline.
4. **Sibling Repo & First-Party `pkg/*` Overlap:** Seven `blood-*` sibling repos (`blood-data`, `blood-sql`, `blood-geo`, `blood-bm25`, `blood-hnsw`, `blood-aws`, `blood-xlsx`) remain pinned to `v0.0.25`-era commits (with mutable branch refs in `blood-geo`), while `engine/sql/{ducklake,iceberg,delta,parquet,io,postgres}` (71.6K LOC combined) overlaps with `blood-data` and Blood's built-in `pkg/{pg,csv}`.
5. **Under-Enforced Blood Hygiene:** `engine/core` and `engine/runtime` still share `namespace engine_core`; `blood-lint.json` still has `"lexicon": false` and `"cache_keys": false`; `bandage.toml` does not yet govern `engine/{buffer,codecs}` or `adapters/pgwire` in `layers`.

---

## 3. Target Blood-Native v2 Architecture (Waves 42–47)

The v2 architecture collapses DuckBlood from a 2-monolith, 491K-LOC workspace into a **~31-package, ~310K–350K-LOC acyclic DAG** where **≥16 packages are pure `caps: []` VM-testable**, **single canonical pipelines** replace every shadow stack, and **compile-time Blood `@deriver` codegen** owns repetitive registration, dispatch, EXPLAIN, codec, and mock layers.

```mermaid
flowchart TD
    app["app / bindings/{capi,adbc,go,python,wasm} / tools/xtask (explicit host caps)"] --> proto["adapters/{pgwire,quack,chargewire,flight_sql,arrow_abi,sqlite_ext,slt}"]
    app --> facade["engine/sql (thin session & SQL facade <= 30K LOC)"]
    proto --> facade
    facade --> ext["engine/ext/{ducklake,iceberg,delta,postgres,httpfs,aws,geo,graph,ai}"]
    facade --> exec["engine/exec (morsel pipelines, compressed exec, WCOJ, DBSP, bytecode VM) [.Scheduler]"]
    facade --> dist["engine/dist (Exchange, StageScheduler, ShuffleTransport, S3-FIFO Ring) [Wave 46]"]
    ext --> io["engine/io (Parquet/CSV/JSON/Arrow/VFS + ObjectCache)"]
    ext --> catalog["engine/catalog [caps: []]"]
    exec --> storage["engine/storage (.db rowgroups, WAL, MVCC, ART)"]
    storage --> buffer["engine/buffer [caps: []] (swizzled BufferPool, VersionLock, BlockDevice)"]
    storage --> codecs["engine/codecs [caps: []] (BtrBlocks2, ALP, FSST2, SIMD)"]
    exec --> opt["engine/opt [caps: []] (single canonical optimizer & stats)"]
    opt --> plan["engine/plan [caps: []] (single PlanArena, PhysPlan, @derive(PlanOp) EXPLAIN)"]
    plan --> binder["engine/binder [caps: []] (scope stack, macros, DDL/DML)"]
    binder --> catalog
    catalog --> expr["engine/expr [caps: []] (@derive(SqlKernel) scalar/vec/agg/window)"]
    expr --> fts["engine/fts [caps: []]"]
    expr --> types["engine/types [caps: []]"]
    storage --> runtime["engine/runtime (Arena/Uring I/O, linear spill, SyncMode)"]
    runtime --> core["engine/core [caps: []] (MemoryPool, MorselDispatcher)"]
    types --> derive["engine/derive [caps: []] (SqlKernel, SqlTvf, PlanOp, SqlCatalogTable, WireCodec, ServiceMock)"]
    core --> derive
```

### Blood `v0.0.30` Compile-Time Metaprogramming Engine (`engine/derive`)

Blood `v0.0.30` provides `std.meta.DerivePlan.Items` emitting `Struct`, `Enum`, `Impl`, `Fn`, `Layer`, and `Const` items, `forward_attrs` (composing with `@derive(std.SoA, std.Json, std.Draw)`), and `@deriver` directly on `DefShape.Struct`, `Enum`, `Fn`, and `Service`. DuckBlood consolidates boilerplate into **6 domain derivers**:

| Deriver | Target | Generated Artifacts (`DerivePlan.Items`) | LOC Eliminated |
|---|---|---|---|
| **`@derive(SqlKernel)`** | Typed kernel `fn`/`struct` | Catalog signature + overload cost + vectorized `DataChunk` loop (validity bitmap & selection vector) + scalar fallback + compressed-domain dict/RLE fast-path + `pkg/verify` differential fuzz hook | `engine/expr/{eval,builtins,strict,vec,catalog}` (~30K–40K LOC) |
| **`@derive(SqlTvf)`** | TVF row + params `struct` | Unifies `SqlRow` + `SqlOptions`: emits schema, option parser, binder entry, and `DataChunk` materializer | `engine/sql/catalog_tvf` (~8K–10K LOC) |
| **`@derive(PlanOp)`** | Logical/physical op `struct` | `PlanArena` node glue, child visitor, stats/binding hook, `EXPLAIN` (`TEXT`/`JSON`/`YAML`/`MERMAID`/`GRAPHVIZ`/`SQL`) renderer, `std.Json` | `engine/sql/explain` + `engine/sql/sql_opt` (~35K–45K LOC) |
| **`@derive(SqlCatalogTable)`** | Metadata table `struct` | Modeled on `blood/pkg/sql`: typed DDL, snapshot CRUD, and `CatalogConn` bind/decode queries for DuckLake/Iceberg/internal catalog | `engine/sql/{ducklake,iceberg}` (~10K–15K LOC) |
| **`@derive(WireCodec)`** | Binary frame `struct` | Generalizes `LeCodec` + `Item.Const` header tags: zero-alloc encoder/decoder + `@budget(max_heap_allocs: 0)` test for `.db`/WAL/PGWire/Quack/Chargewire/Shuffle | Wire & storage codecs (~5K–8K LOC) |
| **`@derive(ServiceMock)`** | `pub shareable service` | Emits deterministic `.Sim`, `.FaultInject` (crash/torn-write/drop/reorder), and `.Recorder` layers over `DefShape.Service` | Manual fake layers + enables VOPR/DPOR everywhere |

### First-Party Blood `v0.0.30` Package Integration (Zero FFI)

Rather than hand-rolling new subsystems from scratch, DuckBlood embeds verified pure-Blood first-party packages from `blood/pkg/*`:

| Subsystem | Blood First-Party Package | Status | DuckBlood Role |
|---|---|---|---|
| **Arrow / Bitmaps / Decimals / Sketches** | `pkg/arrow`, `pkg/bitmap`, `pkg/decimal`, `pkg/sketch` | **Active** | Arrow IPC, Roaring64 bitmaps, 96-bit exact decimals, HLL/KLL/CMS/Bloom |
| **SQLite / PostgreSQL / HTTP / XML / Regex** | `pkg/bsqlite`, `pkg/pg`, `pkg/http`, `pkg/xml`, `pkg/regex` | **Active** | Isolated `adapters/sqlite_ext`, federated PG & DuckLake catalog, S3/HTTP, Excel |
| **Formal & Concurrency Verification** | `pkg/verify` (`Model`, DPOR `conc`, `linearizable`, `breaks`) | **Active (39 suites)** | Expanded in Wave 44–47 to BufferPool/MVCC/WAL VOPR + cluster linearizability |
| **Arrow Flight SQL & Distributed RPC** | `pkg/grpc` *(23.8K LOC, HTTP/2+TLS, pure Blood)* | **Wave 45–46** | Native Arrow Flight SQL server & distributed `Exchange` control/data plane |
| **Property Graph Analytics (`SQL:PGQ`)** | `pkg/graph` *(9.0K LOC, DiGraph/CSR, shortest/SCC)* | **Wave 45** | `CREATE PROPERTY GRAPH` + `GRAPH_TABLE` fused with WCOJ |
| **In-Engine Quantized AI (`EMBED`/`RERANK`)** | `pkg/gguf` *(2.8K LOC, `@budget(max_heap_allocs: 0)`)* | **Wave 45** | Zero-copy GGUF v2/v3 tensor loader + `std.simd` Q4_K/Q8_0 matmul |
| **GPU / WGSL Compute Offload** | `pkg/gpu` + `pkg/shader` *(12.6K LOC, `Gpu.Sim`)* | **Wave 45** | Pure-Blood WGSL shader IR + deterministic `Gpu.Sim` + host Vulkan/Metal/WebGPU |
| **Exact Rationals & Prefix/IP Routing** | `pkg/rational`, `pkg/trie` | **Wave 42–45** | Exact rational arithmetic & radix/CIDR routing tables |

*(Explicit exclusion: `blood/pkg/quic` relies on C FFI shims (`libngtcp2`/OpenSSL) and is excluded by Invariant 1.)*

---

## 4. Core Engine Subsystems

### 4.1 Unified Type System & Pure Expression Kernels (`engine/types`, `engine/expr`)
- **Interned `TypeArena` + `@derive(Copy)` `TypeId(u32)`**: Hash-consed algebraic `TypeKind` covering `i8..i128`, `u8..u128`, `Float(32|64)`, `Decimal{width, scale}` (`Decimal128` + `WideDecimal`), `Bignum`, `Varchar{collation}`, `Enum{dict}`, `Bit/Blob/Uuid`, `Date/Time/Timestamp(p,tz)/Interval`, `AggregateState`, `Geometry{crs}/Geography{crs}`, `Struct/Tuple`, `List`, `Array`, `Map`, `Union`, `Variant`, and `Lambda`.
- **Single-source coercion & overload dispatch**: `TypeCatalog`, DuckDB-exact `implicit_cast_cost(src, dst)`, and `max_logical_type` drive expression binding; Wave 42 extracts host TZ/spatial/format hooks so `engine/expr` becomes `caps: []` and `@derive(SqlKernel)` eliminates duplicate scalar/vectorized tables.
- **Unicode, Timezones & Collations**: Single-pass UTF-8 validation, NFC normalization, UCA/CLDR collation keys (`NOACCENT`, `NOCASE`, `NFC`), and pure-Blood IANA timezone database (`pg_timezone_names()`).

### 4.2 Single Relational IR, Optimizer & Canonical EXPLAIN (`engine/binder`, `engine/plan`, `engine/opt`)
- **Scope-stack Binder & Flat `PlanArena`**: Resolved `ColumnBinding(table_idx, col_idx)`, typed macros, dependency DAG, and `LogicalOp` / `PhysPlan` nodes (`Scan`, `Filter`, `Project`, `HashJoin`, `DelimJoin`, `MarkJoin`, `WCOJ`, `Aggregate`, `Window`, `MaterializedCte`, `RecursiveCte`, `Exchange`, `EmptyResult`).
- **Single Cost-Based Optimizer (`engine/opt`, `caps: []`)**: `OptPassId` bitset registry governing `disabled_optimizers` (**477/477 runnable `core-optimizer` passing**), bottom-up `StatisticsPropagator` (`NullInfo`, `NumericStats`, `StringStats`, `GeoBbox`, HLL NDV), `DelimJoin` decorrelation, `DomainLineage` predicate transfer, `DPhyp` join enumeration, `CommonSubplan`, `CompressedMaterialization`, and `LateMaterialization`.
- **Canonical `EXPLAIN`**: Generated via `@derive(PlanOp)` across `TEXT`, `JSON`, `YAML`, `HTML`, `GRAPHVIZ`, `MERMAID`, `COMPACT`, and semantic `EXPLAIN (SQL)`.

### 4.3 Vectorized & Compressed Execution, Buffer Pool & Codecs (`engine/core`, `engine/codecs`, `engine/buffer`, `engine/exec`)
- **Columnar Vector Core (`STANDARD_VECTOR_SIZE = 2048`)**:
  - 16-byte German `StringViewCol` (4B len + 4B inline prefix + 8B inline tail or chunk-local `StringArena` offset), unboxed `i128` `Decimal128Col`, bit-packed `ValidityBitmap(Vec<u64>)`, and zero-copy `Datum` (`Scalar | Column | InputRef`).
  - `engine/codecs` (`caps: []`): **BtrBlocks2** adaptive recursive encoding, **ALP** lossless floating-point compression, **FSST2** fast symbol-table string compression, RLE/Dict/Bitpack, and compressed-domain SIMD filters (`btrblocks_filter.blood`) operating directly on encoded pages.
- **Swizzled Buffer Pool (`engine/buffer`, `caps: []`) & Async I/O (`engine/runtime`)**:
  - LeanStore/Umbra-style swizzled `BufferPool` with optimistic `VersionLock`, linear `PageRef` pin guards, and `pub shareable service BlockDevice` (`.SimNvme` for deterministic VM/VOPR testing; `std.sys.Uring` + `Poll` fallback and `std.os.SyncMode` barriers natively).
  - Cooperative `CachePadded` `MemoryPool` + `MorselDispatcher` (`std.tasks.Tasks`) coordinating buffer pool, S3-FIFO cache, and operator spill via linear `ObjectSpillWriter`/`ObjectSpillReader` with LZ4/Zstd block compression.
- **Analytical Operators & Kernel Proof Discipline**:
  - **Joins**: Adaptive stage-at-a-time join planning, salted SwissTable `HashJoin`, scan-embedded SIP runtime filters, `PerfectHashJoin`, parallel radix spill, vectorized `IEJoin`, radix-sorted `ASOF`, plus Wave 44 **WCOJ** (Generic/Trie-Join) and **DBSP** Z-set incremental view maintenance.
  - **Aggregates, Sort, Window & `MATCH_RECOGNIZE`**: Adaptive slab `HashAgg` with adjacent-key run collapsing, radix partition spill, normalized big-endian `RowEncoder`, parallel radix sort, atomic `TopKThreshold` pushdown, 64-ary `WindowSegmentTree`, and NFA `MATCH_RECOGNIZE`.
  - **Kernel Contracts & Prover Hygiene**: In Blood `v0.0.30`, `requires`/`ensures` check purity at compile time and trap at runtime (they do not perform static caller elision); **bounds/overflow/div/shift check elision** is audited with `blood profile --prove`. Tuned SIMD/SWAR kernels (`u8x32`/`i64x4`/`f64x4` + `boolx32.bitmask()`) carry 3-line `// Kernel:` / `// Reference:` / `// Test:` headers and `@budget(max_heap_allocs: 0, max_buffer_copies: 0)` test wrappers.

### 4.4 Storage, MVCC, ART, Object Cache & Embedded Extensions
- **Persistent `.db`, Framed CRC WAL, MVCC & Arena ART**: Binary `.db` rowgroups (cutting over to `engine/buffer` + `engine/codecs` in Wave 44), framed CRC32 WAL (`WalStore` service + `std.os.SyncMode`), MVCC undo chains with snapshot isolation, and persistent flat-arena Adaptive Radix Tree (`INDEX_SCAN`).
- **Parquet, CSV, JSON & S3-FIFO Object Cache**: Ranged Parquet R/W (Page Index, Bloom filters, shredded `VARIANT` stats/pushdown, modular encryption, GeoParquet 2.0/1.1, Hive pruning), RFC 4180 CSV sniffer/reader, streaming JSON/NDJSON, sharded S3-FIFO RAM + persistent NVMe disk cache (`app/disk_cache.blood`), aligned range coalescing, singleflight fills, and zero-extraction `.zip`/`.tar` virtual folders.
- **Embedded Extensions**:
  - **DuckLake**: Authoritative SQL catalog (Memory/`bsqlite`/PostgreSQL), snapshots, time travel, data inlining, partitioning, branches/tags, compaction, REST hooks.
  - **Apache Iceberg v2/v3**: Avro OCF manifests, `field_id` schema evolution, partition/min-max pruning, v3 row lineage, Puffin deletion vectors, local/REST/S3 Tables catalogs.
  - **Delta Lake**: `_delta_log` + V2 Parquet checkpoints, deletion vectors, column mapping, Variant stats (**74/74 runnable — 100%**).
  - **Geospatial, FTS, Vector, SQLite, PostgreSQL, Excel & Cloud**: Full `ST_*`/`H3_*` + BusyBox GDAL/OGR & `gpio` CLIs (**159/159 spatial, 9/9 geoparquet**), BM25 FTS (**35/35**), HNSW VSS (**17/17**), Excel (**36/36**), Inet (**12/12**), `bsqlite` (**87/87 runnable**), `pkg/pg` (**11/11 runnable**), and AWS SigV4/S3/S3 Tables.

### 4.5 Protocols, Bindings & Governance
- **Wire Protocols & Interfaces**: Native CLI/REPL, `duckblood geo` (`gpio`), BusyBox GDAL/OGR CLI, HTTP/1.1 dual-protocol `--serve` (Chargewire 1.0 + DuckDB Quack v3), **PGWire v3 `--serve-pg`** (`adapters/pgwire`, Wave 41), zero-`unsafe` C-ABI v2 (`libduckblood.so` + `duckblood.h`) + ADBC 1.1 (`libduckblood_adbc`), pure-Go `bindings/go`, Python DB-API `bindings/python`, and Wave 45 Arrow Flight SQL (`pkg/grpc`) + WASM32.
- **Automated Architecture Governance**:
  - `bandage.toml`: Enforces acyclic `layers` and deny `[[boundary]]` rules (`errors_max: 0`, `warnings_max: 0`, `unused_exports_max: 0`, `duplicate_functions_max: 0`, `duplication_pct_max: 2.0` → `1.5` in W42).
  - `xtask arch-check` (`baselines/arch-ratchet.json`): Enforces `<= 1,200` LOC per non-test file (**0 monoliths**), `<= 800` LOC target for new modules, zero wave-suffix files, zero PG protocol-smuggling literals, and monotonically shrinking magic-key ratchets.
  - `blood-lint.json`: Enforces 0 lint findings workspace-wide (flipping `"lexicon": true` and `"cache_keys": true` in Wave 42).
  - `xtask ext-sweep` + `xtask verify-rolling`: Runs all 19 upstream DuckDB SLT suites against `baselines/slt/*.json` (plus opt-in `--enable-local-harnesses` via `blood-floci v0.6.0` + `--iceberg-mock` + `--live-pg`), `sqlancer`, `bench-versus`, `blood check`, `blood lint`, and `bandage`.