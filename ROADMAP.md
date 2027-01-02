# DuckBlood Roadmap (Waves 42–47 → DuckBlood 2.0 GA)

DuckBlood is a **100% pure-Blood (`v0.0.30`), zero-`unsafe`, zero-FFI** vectorized SQL OLAP, geospatial (`gpio` / GDAL / GeoParquet 2.0 / COG / MVT), full-text/vector/graph/AI, and cloud-native lakehouse engine.

This roadmap replaces the sprawling Wave 37–50+ plan with a **hyper-aggressive, 6-wave sprint (Waves 42 → 47)** to **DuckBlood 2.0 GA**. The decisive strategic bet is **Wave 42 first**: deleting **~155K+ LOC** of shadow-stack duplication, dismantling `engine/sql` (308K LOC) and `engine/expr` (111K LOC) into crisp `caps: []` VM-testable packages, and turning Blood `v0.0.30` `@deriver` codegen (`DerivePlan.Items`) into a force multiplier so Waves 43–47 move **3×–5× faster** with far smaller compile times and zero regressions.

---

## 1. Verified Wave 41 Ground Truth (`e129d24` / banked `8c6af81`, Blood `v0.0.30`)

All figures below are machine-verified from [`baselines/wave-history.json`](baselines/wave-history.json), [`baselines/arch-ratchet.json`](baselines/arch-ratchet.json), and [`baselines/slt/`](baselines/slt/).

### Multi-Wave Conformance & Architecture Trajectory

| Wave | Blood | All 19 Suites Pass / Total | Assert % | Runnable % | `core-sql` | `core-optimizer` | `ducklake` | LOC / Files | Timeouts / Crashes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **W28** | `0.0.24` | 5,960 / 11,769 | 86.48% | — | 4,569 / 6,156 | 244 / 482 | — | — | 4 / 0 |
| **W33 (`51259c3`)** | `0.0.25` | 6,658 / 11,769 | 89.06% | 67.03% | 4,861 / 6,156 | 401 / 482 | 312 / 2,247 | — | 8 / 0 |
| **W36 (`a213ce9`)** | `0.0.26` | 7,447 / 11,769 | 91.51% | 73.58% | 5,265 / 6,156 | 477 / 482 | 492 / 2,247 | — | 0 / 0 |
| **W37 (`e73a16a`)** | `0.0.28` | 7,973 / 11,769 | 92.85% | 78.78% | 5,435 / 6,156 | 477 / 482 | 750 / 2,247 | 622K / 914 | 0 / 0 |
| **W38 (`f131b9b`)** | `0.0.28` | 8,142 / 11,769 *(8,531 live)* | 93.66% | 80.45% | 5,482 / 6,156 | 477 / 482 | 849 / 2,247 | 622K / 914 | 0 / 0 |
| **W40 (`422559f`)** | `0.0.30` | 8,143 / 11,769 | 93.66% | 80.46% | 5,482 / 6,156 | 477 / 482 | 850 / 2,247 | 476,383 / 938 | 0 / 0 |
| **W41 (`e129d24`)** | `0.0.30` | **8,191 / 11,769** *(**8,581 live**)* | **93.84%** | **80.93%** | **5,506 / 6,156** | **477 / 482** | **872 / 2,247** | **491,125 / 1,003** | **0 / 0** |

### Per-Suite Ground Truth at Wave 41 (`e129d24`)

| Suite | Pass / Total | Skip | Fail | Assert % | Runnable % | Δ vs W40 | Primary Remaining Gap / Target Wave |
|---|---:|---:|---:|---:|---:|---:|---|
| `core-geoparquet` | **9 / 9** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `spatial` | **159 / 159** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `excel` | **36 / 36** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `fts` | **35 / 35** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `vss` | **17 / 17** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `inet` | **12 / 12** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `core-fuzzer` | **280 / 280** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `core-issues` | **252 / 252** | 0 | 0 | 100.00% | **100.00%** | +0 | Closed |
| `core-optimizer` | **477 / 482** | 5 | 0 | 100.00% | **100.00%** | +0 | Closed (all runnable pass) |
| `delta` | **74 / 118** | 44 | 0 | 100.00% | **100.00%** | +0 | All runnable pass |
| `core-extension` | **33 / 44** | 11 | 0 | 100.00% | **100.00%** | +0 | All runnable pass |
| `sqlite` | **87 / 136** | 49 | 0 | 100.00% | **100.00%** | +0 | All runnable pass |
| `postgres` | **11 / 239** | 228 | 0 | 100.00% | **100.00%** | +0 | Wire live PG19 harness (W43D) |
| `core-parquet` | **135 / 136** | 0 | 1 | 99.96% | 99.26% | +0 | 1 file: `parquet_long_string_stats.test` (W43A → 100%) |
| `aws` | **39 / 93** *(**53 live**)* | 51 *(36)* | 3 | 84.61% | 92.86% | +0 | Credential chain external access + RDS ARN (W43D) |
| `core-sql` | **5,506 / 6,156** | 39 | 611 | **98.30%** | **90.01%** | **+24** | Top clusters: `copy/parquet` (39), `copy/csv` (23), `aggregate_state`/agg (26), `index/art` (12), `cte/materialized` (11), `pragma/profiling` (10), `storage/types` (10) (W43A) |
| `httpfs` | **45 / 116** *(**103 live**)* | 43 *(5)* | 28 *(5+3 TO)* | 90.06% *(99.6%)* | 61.64% | +0 | 5 live fails (`copy/parquet`, `copy/s3`) + 3 timeouts (W43D → 100%) |
| `ducklake` | **872 / 2,247** | 218 | 1,157 | 85.96% | 42.98% | **+22** | Nested schema `field_id` evolution, `add_files` stats/paths, conflict retry, compaction/inlining (W43B) |
| `iceberg` | **112 / 1,202** *(**430 live**)* | 960 *(467)* | 130 *(305)* | 82.00% *(88.4%)* | 46.28% | **+2** | `native_catalog` DML (68), `catalog_test_config_setup` (203 live), `iceberg_scans` (15), equality deletes (W43C) |
| **ALL 19 SUITES** | **8,191 / 11,769** *(**8,581 live**)* | **1,648** *(1,102)* | **1,930** | **93.84%** | **80.93%** | **+48** | **13/19 suites 100% runnable; 0 crashes, 0 timeouts, 0 regressions** |

### Wave 41 Engineering & Performance Scorecard

- **Tests & Quality:** **835/835** native workspace tests, **133/133** pure VM tests, **39** `pkg/verify` suites, **33** `@budget` files, **161/161 (100%)** differential conformance vs DuckDB v2.0.1, **27/27** built-in conformance, **160/160** SQLancer (32 seeds), **4/4** live Go driver tests, **23/23** (+1 optional ADBC skip) Python DB-API tests.
- **Performance (`bench-versus`, 5 rounds, cores 0–3, 4 threads, THP):** **8/8 result parity** and **2.6×–5.6× faster than DuckDB v2.0.1** (`0.18×–0.38×`: `join_selective` 0.18×, `window_200k` 0.20×, `join_i64` 0.21×, `agg_high_card` 0.23×, `agg_case_filter` 0.26×, `agg_runs` 0.27×, `topn_i64` 0.29×, `agg_low_card` 0.38×).
- **Blood `v0.0.30` Alignment:** **23 packages** (**10 pure `caps: []`**, **0 unset-`caps`**), **8 `pub shareable service`**, **24 linear types**, **33 `errdefer` files**, **10 `std.mem.Arena` files**, **10 `@derive(std.SoA)` types**, **7 `CachePadded` files**, **13 `std.simd` files**, **0 raw `/tmp/` tests**, **0 monoliths >1,200 LOC**, **0 `bandage` errors/warnings**, **1.7% duplication**, **64.3 MB** release binary (`libc.so.6` + `libm.so.6` only).
- **Wave 41 New Foundations:** Shipped pure `engine/buffer` (swizzled buffer pool + `BlockDevice`), pure `engine/codecs` (BtrBlocks2/ALP/FSST2), pure `adapters/pgwire` (`--serve-pg`), `bindings/python`, and replaced 1,030 LOC of bespoke `s3sim` with **`blood-floci v0.6.0`** (strict SigV4, 16-way sharded S3 cache).

---

## 2. Six-Wave Sprint Summary (Waves 42 → 47 = DuckBlood 2.0 GA)

| Wave | Theme | Primary Targets | Net LOC / Binary Ratchet |
|---|---|---|---|
| **Wave 42** | **The Great Blood Unification & Structural Reset** | 6 `@deriver` engines (`SqlKernel`, `SqlTvf`, `PlanOp`, `SqlCatalogTable`, `WireCodec`, `ServiceMock`); kill dual `explain/`+`sql_opt/`; detox `engine/expr` → `caps: []`; split `engine/sql` into ~31 packages; pin all 7 `blood-*` repos to `v0.0.30`; flip `lexicon: true` + `cache_keys: true` | **491K → ≤335K LOC (−155K+)**; binary **≤48 MB**; **≥16 `caps: []` pkgs** |
| **Wave 43** | **DuckDB 2.0 & Lakehouse Conformance Blitz** | `core-sql` **≥5,950/6,156** (≥97% runnable), `core-parquet` **136/136**, `httpfs` live **100%**, `ducklake` **≥1,750/2,247**, `iceberg` **≥350 default / ≥950 live**, `aws` **≥80/93**, live PG19 harness | **≥9,300 default / ≥10,100 live PASS** (**≥97% asserts, 15/19 suites 100%**); LOC ≤350K |
| **Wave 44** | **Speed-of-Light Execution Engine** | Live cutover to `engine/buffer` (`std.sys.Uring`) + `engine/codecs` (BtrBlocks2/ALP/FSST2 compressed exec); branchless AVX2/NEON `std.simd` + `blood profile --prove`; 2-tier expression bytecode VM; WCOJ; DBSP IVM; VOPR + DPOR + Elle | **3×–8× vs DuckDB v2.0.1**; TPC-H SF10/100 & ClickBench ≤0.5× DuckDB; **0 VOPR/Elle anomalies** |
| **Wave 45** | **Polyglot BI & Pure-Blood Multi-Modal** | Arrow Flight SQL (`pkg/grpc`), hardened PGWire v3 + ADBC 1.1; Python (PyCapsule/Polars), Go, Rust, Node, WASM32, `dbt-duckblood`; `SQL:PGQ` (`pkg/graph`); in-SQL AI (`pkg/gguf` + DiskANN/RRF); 3D Geo/H3/S2/MVT + GPU (`pkg/gpu`+`pkg/shader`) | Zero FFI (`libc`+`libm` only); end-to-end BI/polyglot/PGQ/GGUF/GPU suites green; LOC ≤375K |
| **Wave 46** | **Distributed Cloud & Unified Lakehouse** | Distributed `Exchange` + pure-Blood `ShuffleTransport` (`pkg/grpc` + Chargewire/Arrow IPC, zero FFI); consistent-hash S3-FIFO cache ring; unified DuckLake + Iceberg v3 + Delta 4.0 UniForm control plane; streaming HTAP; RLS/RBAC/KMS + tenant isolation | **1 → 64 node >0.85 scaling** (TPC-H SF1000 / ClickBench 1B); multi-node VOPR + linearizability |
| **Wave 47** | **Autonomous Engine, Formal Lab & 2.0 GA** | Mid-query adaptive re-optimization & autonomous codec/tiering; 24/7 SQLancer + VOPR/DPOR/Elle + TLA+ specs; multi-arch binaries (`amd64`/`arm64`/`wasm32`) + signed OCI + full docs/benchmarks | **≥10,500/11,769 PASS (≥98% asserts, ≥95% runnable)**; **≤380K LOC**; **DuckBlood 2.0 GA** |

---

## 3. Detailed Wave Execution Blueprint

### Wave 42 — The Great Blood Unification & −155K LOC Structural Reset *(Velocity Multiplier)*

**Why first:** `engine/sql` (307.6K LOC) and `engine/expr` (111.2K LOC) hold **85.3% of the repo** and contain massive dual-path duplication (`explain/` 25.7K, `sql_opt/` 25.4K, `storage_exec/` 23.7K, `eval/`+`builtins/`+`strict/` 59.3K). Resetting the architecture now cuts rebuild times, turns >50% of the engine into millisecond VM-testable `caps: []` packages, and eliminates dual-path tax for all of Waves 43–47.

- **Track 42A — Blood `v0.0.30` `@deriver` Engine (`engine/derive`):** Expand `engine/derive` using `std.meta.DerivePlan.Items` + `forward_attrs` + `DefShape.Service`:
  - `@derive(SqlKernel)`: single-source typed kernel → catalog signature, coercion cost, vectorized `DataChunk` loop (validity + selection vector), scalar fallback, compressed-domain dict/RLE specialization, and `pkg/verify` differential fuzz hook.
  - `@derive(SqlTvf)`: unifies `SqlRow` + `SqlOptions` into complete TVF schema, option parser, binder registration, and chunk emitter.
  - `@derive(PlanOp)`: logical/physical operator → `PlanArena` glue, child visitor, multi-format `EXPLAIN` (`TEXT`/`JSON`/`YAML`/`MERMAID`/`GRAPHVIZ`/`SQL`), `std.Json`.
  - `@derive(SqlCatalogTable)`: typed DDL + snapshot CRUD + `CatalogConn` bind/decode (modeled on `blood/pkg/sql`).
  - `@derive(WireCodec)`: generalizes `LeCodec` + `Item.Const` into zero-alloc frame codecs + `@budget(max_heap_allocs: 0)` tests.
  - `@derive(ServiceMock)`: emits deterministic `.Sim`, `.FaultInject`, and `.Recorder` layers for any `pub shareable service`.
- **Track 42B — Kill Dual Optimizer & Dual EXPLAIN (−35K to −45K LOC):** Retire `engine/sql/explain/` (25.7K) and `engine/sql/sql_opt/` (25.4K). Fold all remaining pruning, domain-cardinality, and profiling rules into canonical `engine/plan` + `engine/opt` (`caps: []`) backed by `@derive(PlanOp)`. Unblocks `pragma/profiling` tests as a direct side effect.
- **Track 42C — `engine/expr` Detox to `caps: []` & Kernel Collapse (−30K to −40K LOC):** Extract the small host-dependent TZ/spatial/format hooks out of `engine/expr` so the entire expression, aggregate, and window library compiles with `caps: []` and runs on `blood test --engine vm`. Migrate scalar/vec/strict/builtins dispatch tables onto `@derive(SqlKernel)` and catalog TVFs (`engine/sql/catalog_tvf`, 12.8K) onto `@derive(SqlTvf)`.
- **Track 42D — Decompose `engine/sql` into Clean Capability-Bounded Packages (23 → ~31 Packages):** Carve `engine/sql` (308K → **≤35K facade**) into:
  - `engine/catalog` (`caps: []`), `engine/binder` (`caps: []`), `engine/exec` (`caps: [.Scheduler]`), `engine/storage` (clean seam to `engine/buffer` + `engine/codecs`), `engine/io` (Parquet/CSV/JSON/Arrow/VFS), and `engine/ext/{ducklake,iceberg,delta,postgres,httpfs,aws}`.
  - Split `engine/core` and `engine/runtime` into distinct namespaces (retiring shared `engine_core`).
- **Track 42E — Sibling Repo Upgrade & Deduplication (−25K to −35K LOC):** Upgrade all 7 `blood-*` repos (`blood-data`, `blood-sql`, `blood-geo`, `blood-bm25`, `blood-hnsw`, `blood-aws`, `blood-xlsx`) to Blood `v0.0.30` pinned commits (remove mutable `branch:` ref in `blood-geo`), tag `blood-floci v0.6.0`, and delete duplicated format/protocol/lakehouse code across `engine/sql/{ducklake,iceberg,delta,parquet,io,postgres}` vs `blood-data` & `blood/pkg/{pg,csv}`.
- **Track 42F — Strict Blood Hygiene, Linear Handles & Bandage Burn-Down:**
  - Flip `"lexicon": true` and `"cache_keys": true` in `blood-lint.json` (0 findings).
  - Add all new pure/engine packages (`engine/{buffer,codecs,catalog,binder,exec,storage}`, `adapters/pgwire`) to `bandage.toml` `layers` and `public_packages`.
  - Burn `bandage` baseline findings **3,401 → ≤1,500**, `complexity > 25` **610 → ≤300**, duplication **1.7% → ≤1.5%**.
  - Promote `TxGuard`, `MvccSnapshot`, `WalWriter`, `DbFileHandle`, `MemoryReservation`, and `Cursor` to `linear struct` + `errdefer`; expand `provide { std.mem.Arena }` across per-statement/morsel scratch.
- **Wave 42 Exit Gate:** **Total LOC ≤335,000 (−155K+ net)**, release binary **≤48 MB**, **≥16 pure `caps: []` VM-testable packages**, `engine/sql` facade **≤35K LOC**, **0 SLT regressions (target ≥8,250 PASS)**, `blood-lint` (`lexicon: true`, `cache_keys: true`) **0 findings**, `bandage` **0 errors / 0 warnings**, `bench-versus` parity or faster vs Wave 41.

---

### Wave 43 — DuckDB 2.0 & Lakehouse Conformance Blitz (≥10,100 Live PASS, 15/19 Suites at 100%)

Attack every remaining SLT failure cluster structurally on top of the clean Wave 42 packages:

- **Track 43A — Core SQL & Parquet Closure (`5,506 → ≥5,950 / 6,156`, `core-parquet` 136/136):**
  - Close `parquet_long_string_stats.test` (**`core-parquet` → 136/136 100%**).
  - Eliminate the top 7 `core-sql` clusters from Wave 41 telemetry: `copy/parquet` (39), `copy/csv` (23), `aggregate/aggregate_state_export` + `aggregates` (26), `index/art` (12), `cte/materialized` (11), `pragma/profiling` (10), `storage/types` + DDL/alter/enum/union/pivot (10+), pushing `core-sql` to **≥97% runnable / ≥99.3% assertions**.
- **Track 43B — DuckLake Full Engine (`872 → ≥1,750 / 2,247`, ≥85% runnable):**
  - Rewrite metadata catalog tables onto `@derive(SqlCatalogTable)` over `CatalogConn` (Memory/`bsqlite`/PostgreSQL).
  - Implement full nested schema `field_id` evolution (`STRUCT`/`LIST`/`MAP` drop/readd/promote/rename), `add_files` Parquet stats & remote path handling, optimistic multi-writer conflict detection/retry, partitioning, compaction, data inlining, branches/tags, and REST catalog endpoints.
- **Track 43C — Apache Iceberg v2/v3 Full DML & Catalog (`112 → ≥350` default, `430 → ≥950 / 1,202` live):**
  - Complete `native_catalog` DML (`INSERT`, `UPDATE`, `DELETE`, `MERGE`, `ALTER TABLE`, transactions — 68 files), `catalog_test_config_setup` mock/REST catalog lifecycle (203 live files), nested-field equality deletes, `FIXED` type, v3 row lineage + initial defaults, and Puffin deletion vectors.
- **Track 43D — Live Harness & Skip Burn-Down (`httpfs` 100%, `aws` ≥80/93, live PG19):**
  - Fix the 5 remaining `httpfs` live failures (`copy/parquet`, `copy/s3`) and 3 timeouts (`connection_caching*` → **111/111 runnable, 100%!**).
  - Close `aws` credential chain external-access and RDS ARN attach tests (**53 → ≥80/93**).
  - Wire `blood-floci v0.6.0` + `--iceberg-mock` + live PostgreSQL 19 into standard CI verification tiers, slashing combined skips **1,648 → ≤650**.
- **Wave 43 Exit Gate:** **≥9,300 / 11,769 default PASS** (**≥10,100+ live PASS**, **≥97.0% assertions**, **≥92% runnable**), **15 of 19 suites at 100% runnable**, **0 crashes, 0 timeouts**, **161/161 diff conformance**, **64-seed SQLancer 0 failures**, **LOC ≤350K**.

---

### Wave 44 — Speed-of-Light Execution Engine (3×–8× vs DuckDB 2.x, Proved Hot Loops & VOPR)

Wire Wave 41's pure storage/codec foundations into live execution and push single-node performance far past C++ baselines:

- **Track 44A — Live Cutover to Swizzled `engine/buffer` + `std.sys.Uring`:**
  - Cut `.db` rowgroups, ART indexes, and external spill over from legacy `storage_exec` to swizzled `BufferPool` + optimistic `VersionLock` + linear `PageRef` guards.
  - Implement `BlockDevice.Uring` (`std.sys.Uring` batched async prefetch/writeback with automatic `std.sys.Poll` fallback), `std.os.SyncMode` WAL durability barriers, and unified `MemoryPool` pressure coordination across BufferPool, S3-FIFO ObjectCache, and operator spill.
- **Track 44B — Live Cutover to `engine/codecs` (BtrBlocks2 / ALP / FSST2) & Compressed-Domain Execution:**
  - Wire `BtrBlocks2`, `ALP` floats, `FSST2` strings, `RLE`, `Dict`, and `Bitpack` directly into `.db` segments and Parquet scan adapters.
  - Execute filters, group-by hash aggregation, and selective semi-joins directly on dictionary codes, RLE runs, and ALP/Bitpack frames without decompressing non-matching rows (`LateMaterialization` + `CompressedMaterialization`).
- **Track 44C — Branchless AVX2/NEON `std.simd` + `blood profile --prove` & PGO:**
  - Expand `u8x32`/`i64x4`/`f64x4` + `boolx32.bitmask()` SIMD kernels across selection filters, SwissTable hash probes, `StringViewCol` prefix compares, `Decimal128`, radix partitioning, and Geo bbox checks.
  - Enforce 3-line `// Kernel:` / `// Reference:` / `// Test:` headers, `@budget(max_heap_allocs: 0, max_buffer_copies: 0)` wrappers, and **`blood profile --prove` audits** eliminating unchecked bounds/overflow/div traps in hot loops. Automate `--opt 3 --lto thin --pgo` release builds (`just build-pgo`).
- **Track 44D — 2-Tier Expression Bytecode VM, WCOJ & DBSP Incremental Views:**
  - Replace AST-walking expression fallback with a register-based vectorized bytecode VM + hot-expression specialization.
  - Implement **Worst-Case Optimal Join (WCOJ / Trie-Join)** for multi-way cyclic joins and graph patterns.
  - Implement **DBSP Z-set incremental view maintenance** (`CREATE MATERIALIZED VIEW ... INCREMENTAL`) with sub-millisecond delta propagation on DML/streaming appends.
- **Track 44E — Deterministic VOPR Fault Injection, `pkg/verify` DPOR & Elle:**
  - Use `@derive(ServiceMock)` on `BlockDevice`, `WalStore`, `ObjectStore`, and `CatalogConn` to run TigerBeetle-style deterministic crash, torn-write, reorder, and latency fault-injection simulations (VOPR).
  - Run `pkg/verify` **DPOR (`conc`)** across `BufferPool`, MVCC, and `MemoryPool` plus **Elle** snapshot-isolation/serializability cycle checking.
- **Wave 44 Exit Gate:** **3×–8× faster than DuckDB v2.0.1** on pinned-core `bench-versus`, **≤0.5× DuckDB geomean on TPC-H SF10/SF100 & ClickBench**, **0 allocations** in `@budget` hot kernels, **0 data-loss / 0 Elle anomalies** across 10,000 VOPR crash seeds.

---

### Wave 45 — Polyglot BI Ecosystem & Pure-Blood Multi-Modal Analytics (Graph, AI/GGUF, 3D Geo, GPU)

Unlock mainstream BI/data-science adoption and multi-modal workloads using Blood's first-party `pkg/*` crown jewels with **zero FFI**:

- **Track 45A — Pure-Blood Arrow Flight SQL (`pkg/grpc`), Production PGWire v3 & ADBC 1.1:**
  - Build `adapters/flight_sql` on Blood's pure-Blood `pkg/grpc` (HTTP/2 + TLS + zero-copy Arrow IPC batches).
  - Harden `adapters/pgwire` (`--serve-pg`) for `psql`, `psycopg3`, SQLAlchemy, DBeaver, Metabase, and Grafana; ship versioned `libduckblood_adbc` (ADBC 1.1) and C-ABI v2 `libduckblood`.
- **Track 45B — First-Class Polyglot SDKs, WASM32 & Transformation Ecosystem:**
  - Production `bindings/python` (DB-API 2.0 + zero-copy Arrow PyCapsule `__arrow_c_stream__` + Polars/PyArrow interoperability), `bindings/go`, `bindings/rust`, `bindings/node`, **WASM32 browser bundle** (OPFS + HTTP Range `ObjectCache`), and **`dbt-duckblood` / SQLMesh** adapters.
- **Track 45C — Native Property Graph Analytics (`SQL:PGQ`) on `blood/pkg/graph`:**
  - Embed pure-Blood `pkg/graph` (`DiGraph`/`UnGraph`/CSR, shortest paths, SCC, BFS, PageRank) into SQL: `CREATE PROPERTY GRAPH` and `GRAPH_TABLE (MATCH (a)-[e]->(b) ...)`, fused with Wave 44 WCOJ and Roaring bitmaps.
- **Track 45D — Pure-Blood In-Engine AI & Hybrid Vector Search (`blood/pkg/gguf` + DiskANN):**
  - Embed zero-alloc `pkg/gguf` + `std.simd` quantized matmul (Q4_K/Q8_0) for in-SQL `EMBED()`, `CLASSIFY()`, `RERANK()`, and `PREDICT()` over local GGUF models with zero Python/CUDA/FFI dependencies.
  - Upgrade `blood-hnsw` with DiskANN + product quantization and fused filtered BM25 + Vector Reciprocal Rank Fusion (`HYBRID_SEARCH`).
- **Track 45E — Next-Gen Geospatial & Pure-Blood GPU Compute (`pkg/gpu` + `pkg/shader`):**
  - 3D/Z/M geometry, H3/S2 spatial indexing, live `ST_AsMVT` / PMTiles tile server (`--serve-tiles`), and COG/Zarr raster algebra.
  - Pure-Blood WGSL compute kernel generation via `pkg/gpu` + `pkg/shader` (deterministically verified on `Gpu.Sim`, host-pluggable for Vulkan/Metal/WebGPU backends).
- **Wave 45 Exit Gate:** Live end-to-end compatibility suites passing (`psql`, SQLAlchemy, Arrow Flight SQL, PyArrow/Polars, Go, WASM32, `dbt-duckblood`), `SQL:PGQ` LDBC-SNB micro-suite passing, GGUF + DiskANN hybrid search verified with `@budget` tests, **0 FFI deps added** (`ldd` still `libc`+`libm` only), **LOC ≤375K**.

---

### Wave 46 — Distributed Cloud Execution, Cooperative Cache Ring & Unified Lakehouse Control Plane

Scale DuckBlood cleanly from 1 node to 64+ elastic stateless compute nodes over S3/Iceberg/DuckLake/Delta:

- **Track 46A — Distributed Planner, Stage Scheduler & Pure-Blood `ShuffleTransport`:**
  - Add distributed `Exchange` (`HashPartition`, `Broadcast`, `RangePartition`, `Gather`) to `engine/plan` + `engine/opt`.
  - Implement `pub shareable service ShuffleTransport` over pure-Blood `pkg/grpc` + Chargewire/Arrow IPC (`io_uring` sockets natively; `@derive(ServiceMock)` `.FaultInject` network layer for deterministic multi-node VOPR — zero FFI, no C QUIC).
  - Stage-level speculative retry and fault recovery on spot/preemptible worker loss.
- **Track 46B — Cooperative Consistent-Hash S3-FIFO Cache Ring:**
  - Extend `s3fifo` + `disk_cache` into a cluster-wide consistent-hash RAM+NVMe cache ring with affinity-aware Parquet/Iceberg split placement (>95% cache hit rate across autoscaling without duplicate origin GETs).
- **Track 46C — Unified Lakehouse Control Plane & Sub-Second Streaming HTAP:**
  - Cross-format ACID federation across **DuckLake + Iceberg v3 + Delta 4.0 UniForm** (unified catalog, cross-format time travel, autonomous background compaction & Z-Order/Hilbert clustering).
  - Continuous Arrow-Stream/Kafka/CDC ingestion into sub-second HTAP micro-batches feeding Wave 44 DBSP incremental materialized views.
- **Track 46D — Enterprise Governance & Multi-Tenant Isolation:**
  - Row-Level Security (`CREATE POLICY`), dynamic column masking, RBAC, envelope encryption / KMS (`SecretStore`), per-tenant `MemoryPool` + `Tasks` CPU/IO resource groups, and OpenTelemetry tracing/metrics.
- **Wave 46 Exit Gate:** Multi-node deterministic cluster VOPR (partitions, packet drop, worker kill, leader failover — **0 wrong results** via `pkg/verify` linearizability), **TPC-H SF1000 / ClickBench 100M–1B** scaling at **>0.85 parallel efficiency** (1 → 16 → 64 nodes), cross-format Iceberg↔DuckLake↔Delta ACID suite green.

---

### Wave 47 — Autonomous Engine, 24/7 Formal Lab & DuckBlood 2.0 GA Certification

Harden, self-tune, certify, and ship **DuckBlood 2.0 GA**:

- **Track 47A — Workload-Driven Autonomous Physical Design & Adaptive Execution:**
  - Runtime cardinality feedback and mid-query morsel re-optimization (switching join order/build side dynamically on skew/misestimation).
  - Autonomous BtrBlocks2 codec selection, index/clustering recommendations, and S3-FIFO histogram-driven NVMe↔S3 hot/warm/cold tiering.
- **Track 47B — 24/7 Formal Verification & Chaos Lab:**
  - Continuous `xtask sqlancer` (TLP/NoREC/DQP/CERT) + VOPR/DPOR/Elle + differential fuzzing against DuckDB, PostgreSQL, and SQLite.
  - Formal `pkg/verify` `Model<S, A>` + TLA+ specs for MVCC, WAL crash recovery, swizzled `BufferPool`, and distributed catalog 2PC.
- **Track 47C — DuckBlood 2.0 GA Release & Certification:**
  - **0 `bandage` errors/warnings**, **<1.0% duplication**, **≤380K LOC** across the entire distributed/multi-modal workspace.
  - Signed multi-arch (`linux-amd64`, `linux-arm64`, `darwin-arm64`, `wasm32`) binaries, distroless OCI images (`thorn`, SLSA L2), PyPI/Go/ADBC/dbt packages, and full Bloody docs + audited benchmark report.
- **Wave 47 Exit Gate (DuckBlood 2.0 GA):** **≥10,500 / 11,769 upstream SLT PASS (≥98% assertions, ≥95% runnable, 0 crashes, 0 timeouts)**, **3×–8× single-node** vs DuckDB 2.x, **64-node TPC-H SF10000 / ClickBench 1B** certified, **zero `unsafe`, zero FFI**, 100% pure Blood.

---

## 4. Blood Compiler Co-Design Wishlist (Optional Accelerators, Not Blockers)

Everything in Waves 42–47 runs on **today's Blood `v0.0.30`** without waiting on compiler changes. Future Blood compiler features that will further compound DuckBlood's edge when they land:

1. **Static `requires`/`ensures` caller elision & SMT contract proving:** Today contracts check purity at compile time and trap at runtime while `blood profile --prove` discharges BIR bounds/overflow checks; unifying them removes remaining defensive checks across package boundaries.
2. **`@sealed` traits & closed extension hierarchies:** Planned in Blood style docs (not yet in `v0.0.30`); enables exhaustiveness and devirtualization over sealed engine interfaces.
3. **First-class portable SIMD masks & gather/scatter + `wasm32` SIMD128 backend:** Simplifies cross-arch x86-64-v3 / ARM64 NEON / WASM32 hot loops.
4. **Native zero-FFI pure-Blood QUIC (`std`/pkg):** Enables UDP/0-RTT distributed shuffle without compromising Invariant 1 (zero C FFI).