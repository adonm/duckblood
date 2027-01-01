---
title: Architecture Overview
description: Core invariants, 20-package Blood v0.0.30 capability workspace, and Wave 39+ package extraction plan.
---

## Core Architectural Invariants

1. **Zero `unsafe`, zero FFI, zero dynamic extension ABI:** No raw pointers, no C/C++ bindings, no Python harnesses, and no `dlopen`. The native binary links solely against `libc.so.6` and `libm.so.6`. All host side effects flow through capability-typed Blood services (`s3fifo.ObjectStore`, `HostExt`, `IcebergRestHost`, `ProtoRouter`, `tls.Tls`, `crypto.Crypto`, `std.sys.*`, `std.tasks.Tasks`, `std.sim`).
2. **Compile-time embedded extensions fused with optimizer and cache:** Embedding spatial, FTS, VSS, lakehouse, SQLite, PostgreSQL, and cloud support directly in the workspace lets the optimizer push spatial bounding boxes, FlatGeobuf R-Tree ranges, COG tile rectangles, Iceberg/Delta/DuckLake min/max bounds, and runtime join filters straight into `ObjectCache` range planning before origin HTTP GETs.
3. **Flat arenas, zero-RC ownership, and linear resource lifecycles:** SQL ASTs (`sqlparser.AstArena`), interned logical types (`TypeArena`/`TypeId`), relational plans (`PlanArena`/`PlanId`), and ART/R-Tree nodes live in flat `Vec` arenas indexed by `@derive(Copy)` `u32` handles. Resource handles (`SpillWriter`, `SpillReader`, `SqliteCatalogHandle`, etc.) are `linear struct` types released via `defer`/`errdefer`.
4. **Zero-authority immutable object caching:** Cached blocks are addressed by `(uri_hash, etag_hash, block_idx)` (`-1` for small whole files) with conditional `If-Match` / `If-None-Match` validation.
5. **Deterministic offline & simulated verification:** Pure-Blood fakes, `http.Client.Stub`, `std.sys.MemFs`, `std.sys.Clock.Test`, `std.r#test.TempDir`, local `s3sim`, and `std.tasks.Tasks.Deterministic` + `SimClock` under `--engine vm`.

## Workspace Layout (20 Blood Packages + Go Driver)

| Package Path | Package Name | Capabilities | Role |
|---|---|---|---|
| `engine/derive` | `duckblood_engine_derive` | `[]` (pure) | Compile-time `@deriver` macros: `SqlRow`, `SqlOptions`, `LeCodec` |
| `engine/types` | `duckblood_engine_types` | `[]` (pure) | Interned `TypeArena`, `Decimal128`, `cast_rules`, `TypeCatalog`, collations |
| `engine/fts` | `duckblood_engine_fts` | `[]` (pure) | Pure BM25 tokenization, stemming, stopwords, regex matching |
| `engine/plan` | `duckblood_engine_plan` | `[]` (pure) | Flat `PlanArena`, `LogicalOp`, `StatsProp`, `PhysPlan`, encoding props, `explain_render` |
| `engine/opt` | `duckblood_engine_opt` | `[]` (pure) | Pure logical optimizer passes, `OptPassId`, late-materialization rewrites |
| `engine/core` | `duckblood_engine_core` | `[]` (pure) | Errors, settings, `VerifyModes`/shortcuts, `CachePadded` `MemoryPool`, `MorselDispatcher` |
| `adapters/arrow_abi` | `duckblood_arrow_abi` | `[]` (pure) | Zero-`unsafe` Apache Arrow C Data / Stream Interface descriptors & conversions |
| `engine/runtime` | `duckblood_engine_runtime` | `[.Clock, .Fs, .Stdio, .Scheduler]` | Detoxed runtime (5 deps): linear `SpillWriter`/`SpillReader`, object-store helpers |
| `engine/expr` | `duckblood_engine_expr` | host | Vectorized/compressed scalar/agg/window kernels, `SelectionMask`, `StringViewCol`/`Decimal128Col`, TZ/ICU |
| `engine/sql` | `duckblood_engine` | host | Binder, planner, vectorized/compressed execution, SIMD SwissTable/SBBF, `.db`/WAL/MVCC/ART, lakehouse |
| `adapters/sqlite_ext` | `duckblood_sqlite_ext` | host (sole `bsqlite`) | Isolated pure-Blood SQLite3 (`bsqlite`) boundary & linear `SqliteCatalogHandle` |
| `adapters/slt` | `duckblood_slt` | host | Upstream DuckDB SQLLogicTest runner & multi-connection MVCC harness |
| `adapters/slt_cli` | `duckblood_slt_cli` | explicit host | Thin fast-build SLT binary (`duckblood.slt.main`) |
| `adapters/bench` | `duckblood_bench` | host | Conformance scoreboard & 10-workload Speed-of-Light benchmark suite |
| `adapters/quack` | `duckblood_quack` | host | DuckDB Quack v3 binary wire protocol server |
| `adapters/chargewire` | `duckblood_chargewire` | host | Chargewire 1.0 Arrow IPC protocol server |
| `app` | `duckblood` | explicit host | Drop-in CLI/REPL, `LiveObjectStore`, `LiveHostExt`, `--serve`, `gpio` & GDAL/OGR CLIs, `s3sim` |
| `bindings/adbc` | `duckblood_adbc` | explicit host + FFI | Zero-`unsafe` ADBC 1.1 driver cdylib (`libduckblood_adbc`) over `adapters/arrow_abi` |
| `bindings/capi` | `duckblood_capi` | explicit host + FFI | Zero-`unsafe` C-ABI v2 `libduckblood.so` + pure-Go `bindings/go` |
| `tools/xtask` | `duckblood_xtask` | `std`-only host | Pure-Blood task runner (`arch-check`, `ext-sweep`, `slt-sweep`, `wave-sched`, `sqlancer`, `bench-gate`, `ecosystem`) |

## Package Extraction Target (Wave 37+)

File monoliths (`> 1,200` LOC) are at **0**. Next, Wave 37+ splits `engine/sql` and `engine/expr` along capability and format boundaries:

```mermaid
flowchart TD
    app["app / adapters / bindings / tools (explicit caps)"] --> facade["engine/sql (facade & session)"]
    facade --> ext["engine/ext/{ducklake, iceberg, delta, spatial, postgres, httpfs, aws}"]
    facade --> exec["engine/exec (morsel pipelines, join/agg, sort, window)"]
    ext --> storage["engine/storage (.db rowgroups, WAL, MVCC, ART, Parquet/CSV/JSON)"]
    ext --> catalog["engine/catalog (CatalogConn, SecretStore, TVFs)"]
    exec --> storage
    exec --> phys["engine/phys (PhysPlan, OperatorProfiler, EXPLAIN)"]
    phys --> opt["engine/opt [caps: []]"]
    opt --> plan["engine/plan [caps: []]"]
    plan --> binder["engine/binder (scope stack, macros, DDL/DML)"]
    binder --> catalog
    catalog --> expr["engine/expr (pure scalar/agg/window kernels)"]
    expr --> fts["engine/fts [caps: []]"]
    expr --> types["engine/types [caps: []]"]
    storage --> runtime["engine/runtime (MemoryPool, linear SpillWriter, ObjectCache)"]
    runtime --> core["engine/core"]
    types --> core
```

## External Pure-Blood Ecosystem (8 Apache-2.0 Repos)

- **Monorepos:** `adonm/blood-data` (`s3fifo`, `columnar`, `formats`, `iceberg`, `delta`, `ducklake`, `tpch`, `slt`), `adonm/blood-geo` (`geo`, `geoio`, `pmtiles`), `adonm/blood-sql` (`sqlparser`, `quack_wire`, `chargewire`).
- **Leaf primitives:** `adonm/blood-inet`, `adonm/blood-aws`, `adonm/blood-hnsw`, `adonm/blood-bm25`, `adonm/blood-xlsx`.
