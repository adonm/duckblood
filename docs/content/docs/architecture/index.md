---
title: Architecture Overview
description: Core invariants, Wave 41 23-package Blood v0.0.30 workspace, and Wave 42–47 Blood-native v2 architecture.
---

## Core Architectural Invariants

1. **Zero `unsafe`, zero FFI, zero dynamic extension ABI:** No raw pointers, no C/C++ bindings, no Python harnesses, no `dlopen`, and no FFI-backed packages (including C-wrapped QUIC). The native binary (**64.3 MB** at Wave 41; target **≤48 MB** post-Wave 42) links solely against `libc.so.6` and `libm.so.6`. All host side effects flow through `pub shareable service` interfaces (`s3fifo.ObjectStore`, `VfsRouter`, `BlockDevice`, `WalStore`, `SecretStore`, `HostExt`, `IcebergRestHost`, `ProtoRouter`, `PgCatalogConn`, `std.sys.*`, `std.tasks.Tasks`, `std.sim`).
2. **Compile-time embedded extensions fused with optimizer and cache:** Embedding spatial, FTS, VSS, lakehouse, SQLite, PostgreSQL, cloud, and (Wave 45+) pure-Blood `pkg/graph`, `pkg/gguf`, `pkg/gpu`+`pkg/shader`, and `pkg/grpc` directly in the workspace lets the optimizer push spatial bounding boxes, FlatGeobuf R-Tree ranges, COG tiles, lakehouse min/max bounds, and runtime join filters straight into `ObjectCache` range planning before origin HTTP GETs.
3. **Flat arenas, zero-RC ownership, and linear resource lifecycles:** SQL ASTs (`sqlparser.AstArena`), interned logical types (`TypeArena`/`TypeId`), relational plans (`PlanArena`/`PlanId`), and ART/R-Tree nodes live in flat `Vec` arenas indexed by `@derive(Copy)` `u32` handles. Resource handles (`ObjectSpillWriter`, `ObjectSpillReader`, buffer-pool `PageRef` guards, `TxGuard`, `WalWriter`, `MemoryReservation`) are `linear struct` types released via `defer`/`errdefer`.
4. **Single-source Blood `v0.0.30` `@deriver` codegen:** Repetitive kernel dispatch (`SqlKernel`), catalog TVFs (`SqlTvf`), operator EXPLAIN/IR glue (`PlanOp`), metadata tables (`SqlCatalogTable`), binary wire frames (`WireCodec`), and deterministic fault-injection layers (`ServiceMock` on `DefShape.Service`) are generated via `std.meta.DerivePlan.Items`.
5. **Deterministic offline & simulated verification:** Pure `caps: []` packages run hermetically under `BLOOD_TEST_VM=1 blood test --engine vm` (`Tasks.Deterministic`, `SimClock`, `std.sys.MemFs`, `std.r#test.TempDir`), paired with `pkg/verify` (`Model`, DPOR `conc`, `linearizable`), `@budget` wrappers, `blood profile --prove`, and local `blood-floci v0.6.0` (strict SigV4).

## Wave 41 Workspace Layout (23 Blood Packages, 491,125 LOC, 1,003 Files)

All 23 packages declare explicit least-privilege `caps` (**0 unset-`caps`**, **10 pure `caps: []` VM-testable leaves**):

| Package Path | Package Name | Capabilities | Role |
|---|---|---|---|
| `engine/derive` | `duckblood_engine_derive` | `[]` (pure) | Compile-time `@deriver` macros (`SqlRow`, `SqlOptions`, `LeCodec` → Wave 42: 6 derivers) |
| `engine/types` | `duckblood_engine_types` | `[]` (pure) | Interned `TypeArena`, `Decimal128`, coercion rules, `TypeCatalog`, collations |
| `engine/core` | `duckblood_engine_core` | `[]` (pure) | `ByteSize`, `CachePadded` `MemoryPool`, `MorselDispatcher` |
| `engine/fts` | `duckblood_engine_fts` | `[]` (pure) | Pure BM25 tokenization, stemming, stopwords, regex matching |
| `engine/codecs` | `duckblood_engine_codecs` | `[]` (pure) | **Wave 41:** BtrBlocks2, ALP floats, FSST2 strings, SIMD compressed filters |
| `engine/buffer` | `duckblood_engine_buffer` | `[]` (pure) | **Wave 41:** Swizzled `BufferPool`, `VersionLock`, linear `PageRef`, `BlockDevice` service |
| `engine/plan` | `duckblood_engine_plan` | `[]` (pure) | Flat `PlanArena`, `LogicalOp`, `StatsProp`, `PhysPlan`, `encoding_ir`, `explain_render` |
| `engine/opt` | `duckblood_engine_opt` | `[]` (pure) | Pure logical optimizer passes, `OptPassId`, late-materialization rewrites |
| `adapters/arrow_abi` | `duckblood_arrow_abi` | `[]` (pure) | Zero-`unsafe` Apache Arrow C Data / Stream Interface descriptors |
| `adapters/pgwire` | `duckblood_pgwire` | `[]` (pure) | **Wave 41:** Pure PostgreSQL v3 wire protocol codec, catalog SQL, COPY text |
| `engine/runtime` | `duckblood_engine_runtime` | `[.Clock, .Fs, .Stdio, .Scheduler]` | Linear `ObjectSpillWriter`/`Reader`, async spill v2, verify toggles |
| `engine/expr` | `duckblood_engine_expr` | host *(Wave 42 → `[]`)* | Scalar/agg/window/vectorized kernels, `StringViewCol`/`Decimal128Col`, TZ/ICU |
| `engine/sql` | `duckblood_engine` | host *(Wave 42 → split)* | Binder, planner, vectorized execution, `.db`/WAL/MVCC/ART, Parquet/CSV/JSON, lakehouse |
| `adapters/sqlite_ext` | `duckblood_sqlite_ext` | host (sole `bsqlite`) | Isolated pure-Blood SQLite3 (`bsqlite`) boundary & GeoPackage `.gpkg` |
| `adapters/slt` / `slt_cli` | `duckblood_slt*` | host | Upstream DuckDB SQLLogicTest runner & thin fast-build CLI |
| `adapters/bench` | `duckblood_bench` | host | Conformance scoreboard & 10-workload Speed-of-Light suite |
| `adapters/quack` / `chargewire` | `duckblood_{quack,chargewire}` | host | DuckDB Quack v3 binary & Chargewire 1.0 Arrow IPC servers |
| `app` | `duckblood` | explicit host | CLI/REPL, `LiveObjectStore`, `VfsRouter`, `--serve`/`--serve-pg`, `gpio` & GDAL CLIs |
| `bindings/adbc` / `capi` | `duckblood_{adbc,capi}` | explicit host | Zero-`unsafe` ADBC 1.1 & C-ABI v2 cdylibs (`bindings/go`, `bindings/python`) |
| `tools/xtask` | `duckblood_xtask` | std-only host | `ext-sweep` (`blood-floci v0.6.0`), `arch-check`, `bench-versus`, `sqlancer`, `verify-rolling` |

## Target v2 DAG (Wave 42 Unification — −155K+ LOC)

File monoliths (`> 1,200` LOC) are at **0**, but **85.3% of the repo** still lives in `engine/sql` (307.6K LOC) and `engine/expr` (111.2K LOC). Wave 42 retires dual `explain/`+`sql_opt/`, detoxes `engine/expr` to `caps: []`, carves `engine/sql` into a ≤35K facade over clean packages, and cuts live storage over to `engine/buffer` + `engine/codecs`:

```mermaid
flowchart TD
    app["app / bindings / tools/xtask"] --> proto["adapters/{pgwire,quack,chargewire,flight_sql,arrow_abi,sqlite_ext}"]
    app --> facade["engine/sql (thin facade <= 30K LOC)"]
    proto --> facade
    facade --> ext["engine/ext/{ducklake,iceberg,delta,postgres,httpfs,aws,geo,graph,ai}"]
    facade --> exec["engine/exec (morsel, compressed exec, WCOJ, DBSP, bytecode VM)"]
    exec --> storage["engine/storage (.db, WAL, MVCC, ART)"]
    storage --> buffer["engine/buffer [caps: []]"]
    storage --> codecs["engine/codecs [caps: []]"]
    exec --> opt["engine/opt [caps: []]"]
    opt --> plan["engine/plan [caps: []]"]
    plan --> binder["engine/binder [caps: []]"]
    binder --> catalog["engine/catalog [caps: []]"]
    catalog --> expr["engine/expr [caps: []]"]
    expr --> types["engine/types [caps: []]"]
    storage --> runtime["engine/runtime (Uring/Arena/Spill)"]
    runtime --> core["engine/core [caps: []]"]
    types --> derive["engine/derive [caps: []] (6 @deriver engines)"]
```

See root `ARCHITECTURE.md` for full subsystem details and `ROADMAP.md` for the Waves 42–47 execution plan.