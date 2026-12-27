# DuckBlood Roadmap

DuckBlood is a 100% pure-Blood (`v0.0.24+`), zero-`unsafe`, zero-FFI vectorized SQL OLAP, geospatial (`gpio` / GDAL / GeoParquet 2.0), full-text search, and lakehouse engine targeting full DuckDB 2.0 SQL parity and competitive single-node & cloud-storage OLAP performance.

---

## Completed Milestones (Waves 23–29)

- **Wave 23 (`0.26.0`)**: Reached **4,222 / 6,156** core DuckDB SLT files (95.95% assertions), added corrupt `.db`/WAL validator, perfect hash join, CSR window fast path, expression-key hash joins, and Blood `0.0.23` upgrade.
- **Waves 24–28 (`feat/v0.27-wave24`)**: Expanded verification to **19 upstream SLT suites** (`core-sql`, `core-optimizer`, `core-parquet`, `core-fuzzer`, `core-issues`, `core-geoparquet`, `core-extension`, `spatial`, `sqlite`, `fts`, `httpfs`, `aws`, `delta`, `iceberg`, `postgres`, `ducklake`, `inet`, `vss`, `excel`) and pure-Blood `tools/xtask` tooling; upgraded to Blood `0.0.24`; reached **4,569 / 6,156** `core-sql` files (**96.38%** assertions, 0 crashes, 3 timeouts), `core-optimizer` 244/482 (85.55%), `core-parquet` 52/136 (62.85%), `spatial` 139/159 (93.9%), `core-geoparquet` 8/9 (99.27%), `core-fuzzer` 238/280 (94.04%), `core-issues` 220/252 (95.00%).
- **Wave 29 (In-Flight Merge)**: 6-track systemic conformance sprint across Spatial/Scalars, DuckLake/FTS/SQLite (`+50/-0`), CSV/Parquet/HTTPFS (`+18/-0`), Optimizer/EXPLAIN, Expr/Types/INET, and Core SQL Exec, plus **`bandage v0.2.0`** static analysis & architecture governance across `duckblood` and all 15 sibling Blood repositories.

---

## Strategic Diagnosis (20-Track Deep Architecture Audit)

A comprehensive 20-track architectural and literature audit identified **five foundational bottlenecks** responsible for >85% of remaining conformance gaps, performance ceilings, and compile/velocity drag:

1. **Lossy 8-variant `LogicalType` + JSON-in-`Varchar` type erasure** — collapses integer widths, `DECIMAL`, `VARIANT`, `STRUCT`/`LIST`/`MAP`/`UNION`, `AGGREGATE_STATE`, `GEOMETRY(CRS)`, and collations into untyped strings.
2. **Missing canonical `PlanArena` + `PhysPlan`** — `exec_explain.blood` (19.4k LOC) acts as a duplicate planner detached from execution and optimizer statistics.
3. **9 monolith files (166k LOC, 48% of engine)** — 92.5% of code sits in files >1,500 LOC with 1,727 string-dispatch ladders, creating merge hotspots and slow incremental builds.
4. **Per-row heap `Vec<str>`, eager materialization, unwired `MemoryPool` & RAM-buffered spill** — blocks SIMD autovectorization and external larger-than-RAM queries.
5. **String-rewritten shadow catalogs & stateless file-flush facades** — DuckLake, Iceberg, Delta, SQLite, FTS, and native `.db`/WAL/ART emulate catalogs and transactions via full-table reloads/rewrites instead of authoritative catalog/storage engines.

Waves **30–34** systematically resolve all five unlocks in dependency order across 5–6 parallel zero-overlap tracks per wave.

---

## Wave 30 — Foundation, `bandage` Guardrails & High-ROI Systemic Unlocks (6 Parallel Tracks)

*Goal: Lock in `bandage` architecture guardrails, land the foundational IR/Type/Vector/Memory/Spill abstractions, and capture the largest immediate conformance wins in Parquet, CSV, Optimizer, DuckLake, Iceberg, FTS, and SQLite.*

> **Conflict-Free Merge Guardrail:** Shared legacy monoliths (`exec.blood`, `exec_opt_storage.blood`, `dml_ext.blood`, `catalog_tvfs.blood`, `expr_eval.blood`) and `engine/sql/package.blood` remain frozen during parallel execution; each track exports self-contained public APIs + unit tests, wired via thin call sites in a single coordinator integration merge.

| Track | Owned Packages / Files | Key Deliverables |
|---|---|---|
| **30A — Guardrails & `TypeArena`** | `bandage.toml`, `workspace.blood`, `justfile`, `tools/xtask/arch_check.blood`, `engine/core/*`, NEW `engine/types/*`, `engine/expr/{strict_types,types_w23,tz_time}.blood` | Enforce target DAG via `bandage` + `xtask arch-check` (≤1,500 LOC/file ratchet); slim `engine/core` deps; build interned `TypeArena`/`TypeId` + `TypeCatalog` + single `parse`/`format`; migrate `strict_types`/`types_w23` (**−1,500+ LOC**). |
| **30B — Canonical `PlanArena` / `PhysPlan` & `StatsProp`** | NEW `engine/sql/{plan_arena,stats,stats_prop,opt_pass,explain_render,phys_planner,plan_arena_tests}.blood`, `engine/sql/{planner,phys_plan,exec_explain,explain_w22,explain_format_w24,opt_w23}.blood` | Flat `PlanArena`/`PlanId` + `PlanVerifier`; canonical `PhysPlan` + single `explain_render` for all 8 EXPLAIN formats; `OptPassId` bitset for `disabled_optimizers`; bottom-up `StatisticsPropagator` (`EMPTY_RESULT`, constant/null folding, zonemaps). |
| **30C — `StringView`, `ValidityBitmap`, `MemoryPool` & ETag Freshness** | `blood-data/pkg/columnar/*`, `engine/expr/{datum_vec,expr_vec}.blood`, `engine/core/{mem_pool,spill,morsel}.blood`, `app/{host_vfs,disk_cache}.blood` | 16B German `StringView` + `StringArena`; `ValidityBitmap(Vec<u64>)` + `trailing_zeros` selvec; stop 2,048-copy constant expansion; wire cooperative `MemoryPool` + streaming LZ4/Zstd block `SpillWriter` + `MorselDispatcher`; `If-Match`/`If-None-Match` VFS freshness. |
| **30D — Parquet Variant/Dremel & CSV 256×19 DFA** | `blood-data/pkg/formats/*`, `engine/sql/{io_w23,exec_scan_fast}.blood` | Parquet Variant binary codec + `typed_value` shredding/pushdown; typed Dremel `STRUCT`/`LIST`/`MAP` reader; cached 256×19 CSV DFA with SWAR scanning + CleverCSV pattern×type multi-hypothesis sniffer. |
| **30E — DuckLake SQL Catalog M1 & Iceberg Native Catalog M1** | `blood-data/pkg/{ducklake,iceberg}/*`, `engine/sql/{ext_exec,ducklake_bind,iceberg_catalog_bind}.blood`, `app/pg_ducklake.blood` | DuckLake authoritative SQL `CatalogConn` (Memory/`bsqlite`/DuckDB/PG), v1.0–2.0 DDL & migrations, transactional snapshots; Iceberg pure-Blood REST + mock catalog (`ATTACH TYPE ICEBERG`, `ICEBERG_BUCKET`/`TRUNCATE`, credential vending). |
| **30F — FTS Shared Analyzer, Live `bsqlite` & `VerifyModes` + SQLancer** | NEW `pkg/fts/*`, `adapters/sqlite_ext/*`, `engine/sql/{v05_ext,shortcuts_diff_tests,pbt_metamorphic_tests}.blood`, `engine/core/{verify,shortcuts}.blood`, `tools/xtask/{sqlancer,diff_fuzz,bench}.blood` | Schema-qualified FTS macros + UCD17/UAX#29 analyzer; persistent `bsqlite` handles eliminating MemFs full-table `DROP`/rewrite; `VerifyModes` bitset (`verify_parallelism`, `verify_external`, `force_spill`) + pure-Blood `xtask sqlancer` (TLP/NoREC/DQP/CERT). |

**Wave 30 Exit Gate:** `bandage arch` & `xtask arch-check` pass in CI; `core-parquet` **≥85%**, `core-optimizer` **≥90%**, `sqlite` **≥80/86**, `iceberg` **≥125/230**, `ducklake` **≥450/1,985**, `fts` **≥25/33**; **2–5×** string/filter microbench speedup; `xtask sqlancer` 10k-query sweep with 0 crashes/wrong results.

---

## Wave 31 — Deep Planner, Vectorized Kernels, Type/Lambda Parity & Lakehouse Core (6 Parallel Tracks)

*Goal: Land full DPhyp + Neumann-Kemper decorrelation, DuckDB coercion/Decimal128/lambda/`AGGREGATE_STATE` parity, salted/slab HashJoin/HashAgg/RadixSort kernels, Parquet PageIndex/SWAR + SIMD JSON shredder, DuckLake Inlining/Branches, and complete FTS/SQLite/PG conformance.*

| Track | Owned Packages / Files | Key Deliverables |
|---|---|---|
| **31A — Coercion, `Decimal128`, Lambdas & `AGGREGATE_STATE`** | `engine/types/{cast_rules,decimal128,variant,enum,collation}.blood`, `engine/expr/{registry,lambda,agg_state,builtins_ext,expr_eval}.blood` | DuckDB `implicit_cast_cost`/`max_logical_type` + table-driven `FuncId` registry; `Decimal128`/`WideDecimal`; two-pass `list_reduce` lambdas; typed `AGGREGATE_STATE` struct carrier; split `builtins_ext`/`expr_eval` by family. |
| **31B — Decorrelation & DPhyp Join Ordering** | `engine/sql/{binder,logical_plan,opt_domain,opt_pushdown,opt_join_order,opt_joins,exec_subquery}.blood` | Scope-stack `Binder` + Neumann-Kemper `DelimJoin`/`MarkJoin`/`MaterializedCte`/`RecursiveCte` decorrelation; domain lineage + predicate transfer; Moerkotte-Neumann DPhyp `PlanEnumerator`. |
| **31C — Vectorized Execution Kernels** | NEW `engine/col/*`, `engine/sql/{exec_agg,exec_join,exec_join_fast,adaptive_join_w24,kernels_w24,kernels_w24_sort_join,exec_perf_w23}.blood` | `Flat\|Const\|Dict\|Seq` + `ChunkView` late materialization; salted `HashJoin` + scan-embedded SIP + all-width `PerfectBitmap`; SwissTable slab `HashAgg`; `RowEncoder` + parallel IPS⁴o/radix sort + atomic scan-pushed `TopKThreshold`; `MorselDispatcher` work-stealing. |
| **31D — Parquet PageIndex/SWAR & SIMD JSON Shredder** | `blood-data/pkg/formats/*`, `engine/sql/{io_w23,exec_scan_fast}.blood` | Parquet PageIndex + Bloom + late materialization + SWAR decoders + single-pass UTF-8/corrupt validation; CSV rejects/strict/multi-file schema lattice; two-stage SIMD/SWAR JSON/NDJSON columnar shredder. |
| **31E — DuckLake Inlining/Branches & Unified Iceberg/Delta Scanner** | `blood-data/pkg/{ducklake,iceberg,delta,formats/lakehouse}/*`, `engine/sql/{ext_exec,ducklake_bind,iceberg_catalog_bind}.blood` | DuckLake M2 inlined data/delete tables + flush & M3 branch DAG/merge/cherry-pick; shared `TableFormatScanner` + `DeleteVectorFilter(Roaring64)` + `FieldIdMap`; Iceberg eq-deletes/DVs/`iceberg_scan_tasks`; Delta column mapping + Variant/Interval. |
| **31F — FTS VBMW, SQLite/PG Completion & Spatial CRS** | `pkg/fts/*`, `adapters/sqlite_ext/*`, `engine/sql/{export_import,v05_ext}.blood`, `engine/expr/catalog_scalar.blood`, `blood-geo/pkg/geo/crs.blood` | FTS positional/layered/highlight/incremental + BP128/VBMW segments (→**33/33**); catalog-driven `COPY FROM DATABASE` (SQLite →**86/86**); PG `COPY BINARY` + `CatalogProvider` (PG →**11/11**); Spatial `GEOMETRY(CRS)`/`GEOGRAPHY` + `geometry_always_xy`. |

**Wave 31 Exit Gate:** `core-sql` **≥98.5%**, `core-optimizer` **≥95%**, `core-parquet` **≥94%**, `fts` **33/33**, `sqlite` **86/86**, `postgres` **11/11**, `iceberg` **≥175/230**, `delta` **≥45/66**, `ducklake` **≥900/1,985**; **≥2×** speedup on HashAgg/Join/Sort/String/JSON.

---

## Wave 32 — Persistent `.db` Storage, Full Spatial/GEOS/MVT Parity, Windows/Profiler, External Spill & Cloud I/O (6 Parallel Tracks)

*Goal: Replace `.db`/WAL stubs with real persistent storage & BtrBlocks/ALP/FSST codecs, hit 100% Spatial & GeoParquet conformance, wire push pipelines + external spill, and launch VOPR + statistical `bench-gate` CI.*

| Track | Owned Packages / Files | Key Deliverables |
|---|---|---|
| **32A — Native `.db` Storage, WAL & Codecs** | NEW `engine/storage/*` (`row_group`, `block_alloc`, `db_codec`, `wal`, `codecs/*`), `engine/sql/{storage_w23,storage_pragma_w22}.blood` | Persistent `RowGroupMeta` (`.db` v1.5/2.0 reader/writer, delete masks), real framed CRC `.wal` replay/truncation, BtrBlocks + ALP/ALPRD + FSST + Bitpack/RLE/Roaring codecs. |
| **32B — Spatial GEOS/PROJ/MVT & Persisted R-Tree** | `blood-geo/pkg/{geo,geoio}/*`, NEW `engine/ext/spatial/*` | Shewchuk exact `orient2d`/`incircle` + `PreparedGeometry` + Bentley-Ottmann/DCEL overlay + `ST_CoverageClean` + Karney/PROJ + MVT v2.1 + persisted Hilbert `FlatRTree` (`RTREE_INDEX_SCAN`) + streaming `SPATIAL_JOIN` pushdown (→**159/159** `spatial`, **9/9** `core-geoparquet`). |
| **32C — Advanced Optimizer, Windows & `OperatorProfiler`** | `engine/sql/{opt_common_subplan,opt_mat,opt_prune,exec_window,match_recognize,catalog,catalog_tvfs}.blood`, `engine/expr/window_fast_w23.blood`, `engine/phys/profiler.blood` | `CommonSubplan`, `CompressedMaterialization`, `LateMaterialization`; nested `SchemaData` + typed macros + DAG `DependencyGraph`; NFA `MATCH_RECOGNIZE`; 64-ary `WindowSegmentTree` + DABA + Merge-Sort Tree; arena `OperatorProfiler`. |
| **32D — Push Pipelines & External Spill Operators** | `engine/exec/{pipeline,hash_join_spill,ie_join,asof,hash_agg_radix,distinct_slab,sort_external}.blood` | Push-based `Source->Op*->Sink` pipeline DAG + `FairSpill`; parallel radix Grace join spill + vectorized IEJoin + radix-sorted ASOF; zero-lock radix `HashAgg` finalize/spill + `COUNT(DISTINCT)`/`STRING_AGG` slabs; Loser-Tree external k-way merge. |
| **32E — Partitioned Parquet, DuckLake M4 & Iceberg/Delta Parity** | `blood-data/pkg/{formats/parquet_part_writer,ducklake,iceberg,delta}/*`, `engine/ext/{ducklake,iceberg,delta}/*` | Streaming LRU partitioned Parquet writer; DuckLake M4 schema evolution, partitioning, sorted tables, optimizer stats pruning; Iceberg Puffin Theta/DV + COPY (→**185+/230**); Delta V2 checkpoints/sidecars + DDL/writes (→**55+/66**). |
| **32F — Adaptive Cloud I/O, Corrupt Fuzzer, VOPR & `bench-gate`** | `blood-data/pkg/s3fifo/*`, `engine/core/net_sched.blood`, `app/{host_vfs,disk_cache,s3sim_server}.blood`, `tools/xtask/{fuzz_corrupt,vopr_sim,bench_gate}.blood` | RTT/BW coalescer + AnyBlob AIMD `net_sched` + p95 tail hedging + S3-FIFO decoded page cache + NVMe v2 ring; `std.Tape` corrupt-file fuzzer; production `std.sim` VOPR swarm; pinned-core ABBA `xtask bench-gate`. |

**Wave 32 Exit Gate:** `core-sql` **≥99.1%**, `spatial` **159/159**, `core-geoparquet` **9/9**, `iceberg` **≥185/230**, `delta` **≥55/66**, `ducklake` **≥1,300/1,985**; larger-than-RAM external sort/agg/join verified under tight `MEMORY_LIMIT`; `xtask bench-gate` live in CI.

---

## Wave 33 — MVCC + Persistent ART, Complete 12-Layer Package DAG, DuckLake REST & Cloud Federation (5 Parallel Tracks)

*Goal: Finish native MVCC + ART persistence, eliminate every remaining monolith >1,500 LOC, complete DuckLake M5 REST/compaction, and complete `SecretManager`/`VfsRouter`/AWS/UCA collations.*

| Track | Owned Packages / Files | Key Deliverables |
|---|---|---|
| **33A — Persistent ART & Row-Version MVCC** | `engine/storage/{art,mvcc,tx_manager,constraints}.blood` | Arena-backed persistent ART (duplicate nested ART, expression/decimal keys, WAL replay, planner `INDEX_SCAN`); row-version Neumann-Kemper MVCC + undo chains + deferred PK/UQ/FK checks (deletes full-DB snapshot cloning on `BEGIN`). |
| **33B — Complete 12-Layer Package DAG Split** | `engine/{catalog,binder,plan,opt,phys,exec,storage,ext/*}/package.blood`, facade `engine/sql` | Finish strangler-fig extraction of all remaining monoliths (`exec_opt_storage`, `dml_ext`, `catalog_tvfs`, `exec`, `exec_stmt`, `exec_select`) into strict 12-layer DAG packages; **0 files >1,500 LOC**; remove all baseline waivers in `bandage.toml`. |
| **33C — DuckLake M5 Compaction & Smithy REST** | `blood-data/pkg/ducklake/{maintenance,compaction,rest/*}.blood`, `engine/ext/ducklake/*` | Merge-adjacent partial files, rewrite delete thresholds, cleanup/orphan GC, full Smithy REST client/server + group commit (`ducklake_rest_serve`, →**1,600+/1,985** files). |
| **33D — `SecretManager`, `VfsRouter`, AWS SDK & UCA Collations** | `engine/secrets/*`, `engine/vfs/*`, `pkg/aws/*`, `engine/types/collation.blood`, `engine/ext/{httpfs,aws}/*` | Typed `SecretManager` + `VfsRouter` (S3/GCS/R2/HF/HTTP listing, retries, `COPY` security); AWS model-driven `aws_sdk_call` + S3 Tables/CloudFormation/RDS (offline HTTPFS & AWS **100%**); full UCA/CLDR locale collation tables. |
| **33E — Full `verify-matrix` & Crash-Recovery VOPR** | `tools/xtask/{sqlancer,vopr_sim,verify_matrix}.blood`, `engine/storage/sim_wal_tests.blood` | Run `xtask verify-matrix` across all 19 SLT suites (`verify_parallelism`, `verify_external`, `verify_serializer`, `force_spill`, `--without all`, `--weak-hash-tags`); VOPR crash-recovery simulator for `.db`/WAL/MVCC/ART. |

**Wave 33 Exit Gate:** **0 monolith files >1,500 LOC** (`bandage` + `xtask arch-check` 0 errors, 0 waivers); `core-sql` **≥99.5%**, `core-optimizer` **≥98.5%**, `ducklake` **≥1,600/1,985**, offline HTTPFS/AWS **100%**; incremental `blood check` leaf builds 3–5× faster.

---

## Wave 34 — LLVM Kernel Autovectorization, Final Conformance Tail & GA Hardening (5 Parallel Tracks)

*Goal: Close the final 0.5% conformance tail, tune hot kernels for LLVM SIMD autovectorization, and publish statistically verified TPC-H / ClickBench / GeoBench / `s3sim` results.*

| Track | Owned Packages / Files | Key Deliverables |
|---|---|---|
| **34A — LLVM SIMD & Hot-Kernel Polish** | `engine/col/*`, `engine/exec/{agg,join,sort,window}_kernels.blood` | Callgrind/perf audit; convert remaining hot loops to pre-sized `mut [T]` slices, `@inline(always)` inner helpers, `@overflow(wrap)` safe integer ops, SIMD `f64`/`i64`/`StringView` kernels; TPC-H SF10/SF100 & ClickBench parity/lead vs DuckDB. |
| **34B — Core SQL / Optimizer / Fuzzer Final Tail** | `engine/{types,binder,opt,phys}/*` | Close remaining <1% `core-sql`/`core-optimizer`/`core-fuzzer`/`core-issues` edge cases; 0 timeouts across all 6,156 core tests. |
| **34C — Format & Lakehouse Final Tail** | `engine/ext/{ducklake,iceberg,delta}/*`, `blood-data/pkg/formats/*` | Close remaining Parquet/CSV/JSON/DuckLake/Iceberg/Delta edge cases (optional Parquet modular encryption AES-GCM, Arrow IPC REST codec, Iceberg v3). |
| **34D — GeoBench, FTS Compaction & NVMe Ring Tuning** | `engine/ext/{spatial,fts}/*`, `app/{host_vfs,disk_cache,s3sim_server}.blood` | Hilbert tile spill for large spatial joins, FTS tiered segment compaction tuning, NVMe v2 10–50 GiB churn p99 <1 ms validation. |
| **34E — VOPR, SQLancer & Published Benchmarks** | `tools/xtask/*`, `BENCHMARKS.md`, `ARCHITECTURE.md`, `ROADMAP.md` | 10,000+ simulated VOPR cluster-hours, 1M+ SQLancer queries with 0 findings, A/A-validated `xtask bench-gate` report in `BENCHMARKS.md` (95% CIs + SHA-256 verified outputs), plus C-ABI ADBC (`bindings/adbc`) & OTLP statement tracing. |

**Wave 34 GA Exit Gate:** **≥99.7%** `core-sql`, **≥99%** `core-optimizer`/`core-parquet`, **≥95%** across all extensions (**≥90%** `ducklake`), **0 crashes**, **0 timeouts**, **0 `bandage` violations**, and verified competitive/leading TPC-H, ClickBench, GeoBench, and `s3sim` performance against DuckDB.
