# DuckBlood Roadmap (Waves 34–50+)

DuckBlood is a 100% pure-Blood (`v0.0.25+`), zero-`unsafe`, zero-FFI vectorized SQL OLAP, geospatial (`gpio` / GDAL / GeoParquet 2.0 / COG Raster / MVT), full-text & vector/graph search, and cloud-native lakehouse engine.

- **Near-Term (Waves 34–37):** Achieve full **DuckDB 2.0 SQL parity** (≥96% runnable across all 19 upstream SLT suites, 0 crashes, 0 timeouts), complete the **12-layer acyclic engine DAG** (0 files >1,500 LOC, 0 `bandage` waivers), and hit **≤1.0× steady-state single-node performance parity** vs DuckDB 2.0.1 C++.
- **10× Horizon (Waves 38–50+):** Surpass DuckDB single-node by **2×–5×** (compressed execution, branchless SIMD, `io_uring` swizzled buffer pool, 2-tier JIT, WCOJ, DBSP IVM), unify **multi-modal analytics** (DiskANN/hybrid vector, `SQL:PGQ` graph, 3D/H3/S2/COG/MVT geo, pure-Blood AI/GGUF/ONNX & WASM UDFs, sub-second streaming HTAP), and scale **10×–100×** across **polyglot/BI ecosystems** (Arrow C-ABI, ADBC 1.1, PGWire v3, Flight SQL, Python/Rust/Go/Node/WASM32), **64-node distributed cloud clusters** (TPC-H SF10000 / ClickBench 1B), **unified Iceberg/DuckLake/Delta control plane**, **formal reliability** (VOPR, Elle, TLA+, 24/7 SQLancer), and a **20-agent autonomous Swarm OS**.

---

## Ground-Truth Baseline (Wave 33 Complete — `51259c3` / `87640f0`)

All figures below are machine-verified from [baselines/wave-history.json](baselines/wave-history.json), [baselines/arch-ratchet.json](baselines/arch-ratchet.json), and [baselines/slt/](baselines/slt/).

### Multi-Wave Conformance Trajectory

| Wave | Blood | All 19 Suites Pass / Total | Assertion Pass % | Runnable File % | `core-sql` | `core-optimizer` | Timeouts | Crashes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **W23** | `0.0.23` | — | 95.95% (core) | — | 4,222 / 6,156 | — | 8 | 0 |
| **W28** | `0.0.24` | 5,960 / 11,769 | 86.48% | — | 4,569 / 6,156 | 244 / 482 | 4 | 0 |
| **W29** | `0.0.24` | 6,239 / 11,769 | 86.89% | — | 4,713 / 6,156 | 298 / 482 | 0 | 0 |
| **W30** | `0.0.25` | 6,273 / 11,769 | 87.25% | — | 4,728 / 6,156 | — | 2 | 0 |
| **W32** | `0.0.25` | 6,413 / 11,769 | 88.30% | — | 4,790 / 6,156 | 306 / 482 | 2 | 0 |
| **W33 (`51259c3`)** | `0.0.25` | **6,658 / 11,769** | **89.06%** | **67.03%** | **4,837 / 6,156** | **401 / 482** | **8** | **0** |

### Per-Suite Ground Truth at Wave 33 (`51259c3`)

| Suite | Pass | Total | Skip | Timeout | Assert % | Status / Primary Remaining Gap |
|---|---:|---:|---:|---:|---:|---|
| `core-geoparquet` | 9 | 9 | 0 | 0 | 100.0% | **100% Closed** |
| `spatial` | 159 | 159 | 0 | 0 | 100.0% | **100% Closed** |
| `excel` | 18 | 18 | 0 | 0 | 100.0% | **100% Closed** |
| `inet` | 12 | 12 | 0 | 0 | 100.0% | **100% Closed** |
| `fts` | 33 | 35 | 2 | 0 | 100.0% | 2 skips (`noalternativeverify` typo) → **35/35 in W34** |
| `vss` | 16 | 17 | 0 | 0 | 99.7% | 1 fail (`setseed(0.1337)` draw order) → **17/17 in W34** |
| `sqlite` | 86 | 93 | 7 | 0 | 99.9% | 100% runnable (7 skips: attach/storage options) |
| `core-fuzzer` | 260 | 280 | 5 | 0 | 94.8% | 15 edge cases |
| `core-issues` | 233 | 252 | 6 | 0 | 95.3% | 13 edge cases |
| `core-optimizer` | 401 | 482 | 1 | 0 | 92.3% | +95 in W33; 80 remaining (statistics/plan passes) |
| `core-parquet` | 106 | 136 | 4 | 0 | 89.2% | +39 in W33; 26 remaining (encryption/geo/metadata/row_id) |
| `core-sql` | 4,837 | 6,156 | 246 | 8 | 97.1% | 1,065 fails + 8 timeouts (ICU/TZ, `AggState`, PIVOT, catalog, spill) |
| `core-extension` | 44 | 81 | 19 | 0 | 85.4% | Extension loading/metadata/http |
| `delta` | 42 | 118 | 28 | 0 | 76.2% | +21 in W33; V2 checkpoints, deletion vectors, DDL/writes |
| `httpfs` | 53 | 122 | 56 | 0 | 78.4% | 56 skips unlockable via local `s3sim` + HTTP range harness |
| `aws` | 12 | 58 | 36 | 0 | 72.0% | 36 skips unlockable via local `s3sim` + STS/IMDS mock |
| `postgres` | 11 | 56 | 45 | 0 | 95.5% | 45 skips unlockable via live local PostgreSQL harness |
| `iceberg` | 177 | 1,661 | 1,280 | 0 | 71.1% | 1,280 skips: `CATALOG_TEST_CONFIG_SETUP` mock unlocks 624+ immediately |
| `ducklake` | 149 | 1,985 | 101 | 0 | 57.6% | Authoritative SQL catalog + multi-version migrations + compaction |

### Architectural Health Audit (Wave 33 Baseline)

- **Codebase size:** `446,856` LOC across `272` `.blood` files; **`39` legacy monoliths** (>1,500 LOC) account for `328,563` LOC (**73.5%** of codebase; `engine/sql` alone is `229k` LOC).
- **Root DAG poisoning:** `engine/runtime/error.blood` holds 11 extension variants forcing `engine/runtime` to depend on **16 crates**, transitively poisoning `engine/expr` and `engine/sql`.
- **Unwired Wave 30 infrastructure:** `90` `bandage` `unused-export` warnings (`engine/types`, `PlanArena`, `StatisticsPropagator`, `PhysicalPlanner`, `explain_render`, `MorselDispatcher`, `MemoryPool`, `SpillWriter`, `SqliteCatalogHandle`), `2,929` `bandage` baseline hits, `615` functions >25 complexity, `6.4%` duplication.
- **Verification & benchmark gaps:** `bench-versus` measures cold CLI startup (~35–45 ms), masking true steady-state engine throughput; `blood-slot.sh` previously serialized light `xtask`/VM builds behind 16 GiB heavy builds.

---

# Part I: Near-Term Execution Plan (Waves 34–37 — DuckDB 2.0 Parity & Single-Node Parity)

```mermaid
flowchart LR
    W34["W34: Velocity Detox, 0 Timeouts,\nFTS/VSS 100%, Arena Wiring"] --> W35["W35: Native StringView/Decimal,\nReal Zstd Spill, Parquet/Delta/Iceberg"]
    W35 --> W36["W36: DuckLake Authoritative SQL,\nPersistent .db/WAL/MVCC/ART"]
    W36 --> W37["W37: Complete 12-Layer DAG (0 >1500 LOC),\nSingle-Node <=1.0x Perf Parity"]
```

## Wave 34 — Velocity Infrastructure, Root DAG Detox, Zero Timeouts & Arena Wiring (In Progress)

*Theme: Unblock 2–3× faster builds & verification, detox the bottom of the DAG, kill all 8 `core-sql` timeouts, close FTS/VSS to 100%, unlock local SLT harnesses, and wire Wave 30's `TypeArena`/`PlanArena`/`MorselDispatcher` into production.*

| Track | Branch / Owned Files | Deliverables |
|---|---|---|
| **W34-V1 — Velocity & Repo-Tracked Verification** | `wave34/integration` (`b0cff58` **LANDED**): `scripts/blood-slot.sh`, `scripts/verify/*`, `baselines/*` | 3-tier `blood-slot.sh` (unlocked light, 2-slot medium, exclusive 8-thread heavy); versioned `verify-rolling.sh`, `verify-baselines.py`, `verify-postgres.sh`, `bench-parity.py`; seeded `baselines/wave-history.json`, `baselines/arch-ratchet.json`, and 19 v2 `baselines/slt/*.json`. |
| **W34-V2 — DAG Root Detox & `bandage.toml`** | `wave34/runtime-detox`: `engine/runtime/*`, `engine/sql/geoio_bridge.blood`, `bandage.toml`, extension error call sites | Replace 11 extension variants on `engine_core.Error` with generic `Ext { ext, message }`; move `geoio_bridge.blood` out of `engine/runtime` into `engine/sql`; prune `engine/runtime/package.blood` from **16 → ~4–5 core deps**; harden `bandage.toml` layer governance. |
| **W34-T1 — Zero Timeouts, Compact `AggState` & `MorselDispatcher`** | `wave34/timeouts-morsel`: `engine/core/morsel.blood`, `engine/expr/{agg_core,agg_state}.blood`, `engine/sql/{exec_agg*,exec_perf_w23,kernels_w24*}.blood` | Unblock `FastGroupTable` under `memory_limit` with fast byte-budget checks; compact `AggState` & remove per-row `to_upper_ascii` / O(N²) loops; incremental hash index for recursive CTE `USING KEY`; wire `MorselDispatcher` replacing static chunk ranges. Eliminates all **8 `core-sql` timeouts**. |
| **W34-T2 — Wire `engine/types` (`TypeArena`, `Decimal128`, `cast_rules`)** | `wave34/type-arena`: `engine/types/*`, `engine/expr/{types_w23,datum_vec,expr_vec,type_arena_bridge}.blood` | Wire canonical `TypeArena`/`Decimal128`/`cast_rules`/`TypeCatalog` into `engine/expr/types_w23.blood`, pushing `types_w23.blood` below 1,500 LOC and eliminating internal `engine/types` duplication. |
| **W34-T3 — Pure-Blood IANA TZ, UCA Collations & `PIVOT`/`UNPIVOT`** | `wave34/icu-parser`: `engine/expr/{tz_time,tz_iana_db}.blood`, `engine/types/collation.blood`, `engine/sql/{reconstruct_sql_w33,pivot_rewrite}.blood` | Full pure-Blood IANA timezone DB (~400–638 zones + `pg_timezone_names()`), UCA/ICU collations (`NOCASE`/`NOACCENT`/`NFC`/locale sort keys), and `PIVOT`/`UNPIVOT` multi-agg/alias/`INCLUDE NULLS` fixes. |
| **W34-T4 — Wire `PlanArena` → `StatsProp` → `PhysPlanner` → `explain_render`** | `wave34/plan-arena`: `engine/sql/{plan_arena,stats_prop,phys_plan,phys_planner,explain_render,opt_pass,planner}.blood` | Connect Wave 30B's 4,500 LOC canonical planner pipeline end-to-end into `EXPLAIN (SQL)` and canonical EXPLAIN/optimizer flows, eliminating unused-export dead weight. |
| **W34-T5 — FTS 35/35, VSS 17/17, Harness Unlocks & `xtask bench-gate`** | `wave34/harness-fts-vss`: `adapters/slt/*`, `tools/xtask/{ext_sweep,bench_gate,main}.blood`, `engine/sql/exec_select_helpers_w33.blood` | Whitelist `noalternativeverify` (**FTS 35/35**); exact DuckDB `setseed()`/`random()` draw order (**VSS 17/17**); generalize `CATALOG_TEST_CONFIG_SETUP` mock unlock (624+ Iceberg tests) + opt-in local S3Sim/PG switches; add in-session steady-state `xtask bench-gate` (eliminating CLI startup bias). |

**Wave 34 Exit Gate:** **0 timeouts**, **0 crashes**, **FTS 35/35 (100%)**, **VSS 17/17 (100%)**, `core-sql` **≥5,150/6,156**, `core-optimizer` **≥435/482**, `engine/runtime` ≤5 deps, `xtask bench-gate` producing steady-state ABBA baselines, `bandage` + `arch-check` 0 errors, unused exports reduced from 90 → <45.

---

## Wave 35 — Native `StringViewCol`, Streaming Zstd Spill, Iceberg/Delta/Parquet & Monolith Split I (6 Parallel Tracks)

*Theme: Replace per-row heap `Vec<str>` and RAM-buffered spill with real vectorized memory/spill execution, unlock Iceberg/Delta/Parquet/HTTPFS/AWS/Postgres local suites, and begin systematic monolith extraction.*

| Track | Disjoint Ownership | Deliverables |
|---|---|---|
| **35A — Native `StringViewCol` & `Decimal128` Vectors** | `blood-data/pkg/columnar/*`, `engine/expr/{strict_types,expr_vec,datum_vec}.blood` | 16-byte German `StringView` + `StringArena` and unboxed `i128` `Decimal128` columns wired through filter, hash-join, hash-agg, and sort hot loops (retiring JSON-in-`Varchar` type erasure in `strict_types.blood`). |
| **35B — Cooperative `MemoryPool` & Real Streaming Zstd Spill** | `engine/core/{mem_pool,spill}.blood`, `engine/exec/{hash_join_spill,hash_agg_radix,sort_external}.blood` | Wire `MemoryPool` arbitration across hash join, hash agg, and external sort; stream compressed Zstd/LZ4 temp runs to disk under tight `MEMORY_LIMIT` (verified by `verify_external` + `force_spill`). |
| **35C — Iceberg Native Catalog M2 & Local Mock Sweep** | `blood-data/pkg/iceberg/*`, `engine/sql/iceberg_catalog_bind.blood`, `adapters/slt/slt_iceberg_w33.blood` | Full Iceberg REST v2/v3 catalog ops, partition transforms (`bucket`/`truncate`/`day`/`hour`), Puffin deletion vectors, time-travel & DML (`→ ≥750/1,661` Iceberg passing with local mock catalog). |
| **35D — Parquet v2/Variant/Encryption & Delta V2 Parity** | `blood-data/pkg/formats/*`, `blood-data/pkg/delta/*`, `engine/sql/{io_w23,parquet_variant*,delta_scan*}.blood` | Close `core-parquet` to **≥128/136** (shredded Variant pushdown, `row_id`, modular encryption, multi-file hive/union-by-name); Delta V2 checkpoints, deletion vectors, column mapping, DDL/writes (`→ ≥90/118`). |
| **35E — Live Postgres, `s3sim` HTTPFS/AWS & `SecretManager`/`VfsRouter`** | `engine/secrets/*`, `engine/vfs/*`, `app/{host_vfs,s3sim_server,http_range_server}.blood`, `engine/sql/postgres_*.blood` | Promote live local PG + `s3sim` into standard `ext-sweep`; typed `SecretManager` + `VfsRouter` (S3/GCS/R2/HF retries, ETag freshness, STS/IMDS mock) pushing `postgres` **≥48/56**, `httpfs` **≥100/122**, `aws` **≥45/58**. |
| **35F — Monolith Strangler Split I (`engine/catalog`, `engine/binder`, `engine/opt`)** | NEW `engine/{catalog,binder,opt}/package.blood`, extract from `catalog_tvfs`, `opt_w23`, `exec_explain` | Extract first three clean engine packages from legacy monoliths; shrink total legacy monolith LOC by **≥60,000 LOC** and drop `bandage` unused exports to `<15`. |

**Wave 35 Exit Gate:** All-19 passes **≥8,200 / 11,769** (**≥84% runnable**), `core-sql` **≥5,550/6,156**, `core-parquet` **≥128/136**, `iceberg` **≥750**, `delta` **≥90**, larger-than-RAM external sort/agg/join verified under tight `MEMORY_LIMIT`, and `xtask bench-gate` showing **1.5×–2.5×** speedup over Wave 33.

---

## Wave 36 — DuckLake Authoritative SQL Engine, Persistent `.db`/WAL/MVCC/ART & Monolith Split II (6 Parallel Tracks)

*Theme: Conquer DuckLake (the largest remaining conformance block at 1,985 tests), land real persistent `.db`/WAL/MVCC/ART storage, and retire the bulk of legacy monoliths.*

| Track | Disjoint Ownership | Deliverables |
|---|---|---|
| **36A — DuckLake Authoritative SQL Catalog & Multi-Version Migrations** | `blood-data/pkg/ducklake/*`, `engine/sql/ducklake_bind.blood`, `app/pg_ducklake.blood` | Authoritative SQL `CatalogConn` (Memory/`bsqlite`/DuckDB/PG), v0.1–v2.0 schema migrations, transactional snapshots, time-travel, schema evolution, partitioning, inlined tables, and stats pruning (`→ ≥1,400/1,985`). |
| **36B — DuckLake Compaction, Maintenance & Smithy REST** | `blood-data/pkg/ducklake/{maintenance,compaction,rest/*}.blood` | Merge-adjacent files, rewrite-delete thresholds, orphan cleanup/GC, expire snapshots, and Smithy REST client/server with group commit (`→ ≥1,750/1,985` combined with 36A). |
| **36C — Persistent `.db` RowGroups, Framed CRC WAL & Columnar Codecs** | NEW `engine/storage/{db_file,wal,row_group,codecs}.blood`, `engine/sql/storage_w23.blood` | Persistent `.db` v1.5/2.0 `RowGroupMeta` + delete masks, real framed CRC `.wal` replay/checkpoint/truncation, and BtrBlocks + ALP + FSST + Bitpack/RLE/Roaring compression. |
| **36D — Row-Version MVCC & Persistent Arena ART** | `engine/storage/{mvcc,tx_manager,art,constraints}.blood` | Neumann-Kemper row-version MVCC + undo chains (deleting full-DB snapshot cloning on `BEGIN`), deferred PK/UQ/FK checks, and persistent arena ART wired to planner `INDEX_SCAN`. |
| **36E — Push-Based Morsel Pipelines, Windows & `MATCH_RECOGNIZE`** | NEW `engine/exec/{pipeline,window_seg,match_nfa,asof,ie_join}.blood` | Push-based `Source → Op* → Sink` pipeline DAG over `MorselDispatcher`; 64-ary `WindowSegmentTree`/DABA; NFA `MATCH_RECOGNIZE`; vectorized IEJoin & radix ASOF join. |
| **36F — Monolith Strangler Split II (`engine/phys`, `engine/exec`, `engine/ext/*`)** | NEW `engine/{phys,exec,ext/*}/package.blood`, extract from `exec_opt_storage`, `dml_ext`, `ext_exec`, `exec_stmt`, `exec_select`, `exec` | Extract remaining execution/DML/extension monoliths into strict 12-layer DAG packages, leaving `<10` monoliths and halving incremental `blood check` times. |

**Wave 36 Exit Gate:** `ducklake` **≥1,750/1,985**, `core-sql` **≥5,800/6,156**, `core-optimizer` **≥465/482**; crash-recovery VOPR passing on `.db`/WAL/MVCC/ART; zero snapshot-cloning overhead on `BEGIN`.

---

## Wave 37 — Complete 12-Layer DAG, DuckDB 2.0 Parity & Single-Node Performance Parity (6 Parallel Tracks)

*Theme: Close the final DuckDB 2.0 conformance tail, achieve 0 files >1,500 LOC & 0 `bandage` waivers, and lock in ≤1.0× steady-state single-node parity vs DuckDB 2.0.1 C++.*

| Track | Disjoint Ownership | Deliverables |
|---|---|---|
| **37A — Zero Monoliths & 12-Layer DAG Completion** | `engine/*`, `bandage.toml`, `tools/xtask/arch_check.blood` | Retire all remaining files >1,500 LOC (**0 legacy monoliths**), delete all `bandage-baseline.json` waivers (**0 warnings, 0 unused exports, 0 duplicate functions**), and freeze the 5 Horizon A↔B SPI packages (`engine/{catalog,vfs,secrets,exec/exchange_spi,plan/policy_spi}`). |
| **37B — Single-Node Hot-Kernel & LLVM Autovectorization** | `engine/col/*`, `engine/exec/{agg,join,sort,window}_kernels.blood` | Profile-guided kernel polish: pre-sized `mut [T]` slices, `@inline(always)` inner loops, branchless radix hash join/agg/top-N, S3-FIFO decoded page cache + NVMe v2 ring. Hit **≤1.0×** vs DuckDB 2.0.1 on TPC-H SF1/10, ClickBench 10M, and H2O 10M. |
| **37C — Core SQL, Optimizer, Fuzzer & Issues Final Tail** | `engine/{types,binder,opt,phys}/*` | Close remaining `core-sql` (**≥99.5% assert / ≥5,950+ pass**), `core-optimizer` (**≥98.5%**), `core-fuzzer` (**≥98%**), `core-issues` (**≥98%**). |
| **37D — Lakehouse & Extension Final Parity** | `engine/ext/{ducklake,iceberg,delta,parquet,postgres,httpfs,aws,sqlite}/*` | Push `ducklake` **>1,850/1,985**, `iceberg` **>950**, `delta` **≥108/118**, `core-parquet` **≥132/136**, `postgres`/`sqlite`/`httpfs`/`aws`/`spatial`/`fts`/`vss`/`excel`/`inet` **95%–100%**. |
| **37E — Full `VerifyModes` Matrix, SQLancer & Corrupt-File Fuzzer** | `tools/xtask/{verify_matrix,sqlancer,fuzz_corrupt,vopr_sim}.blood` | Clean sweep under `verify_parallelism`, `verify_external`, `verify_serializer`, `force_spill`, `weak_hash_tags`; 500k+ SQLancer queries & `std.Tape` corrupt `.db`/Parquet/WAL fuzzing with 0 crashes/wrong results. |
| **37F — Audited Parity Benchmarks & v1.0 Release Prep** | `BENCHMARKS.md`, `ARCHITECTURE.md`, `baselines/v1.0-parity.json` | Publish A/A-calibrated, SHA-256-verified steady-state `xtask bench-gate` report (TPC-H SF1/10, ClickBench 10M, H2O 10M, GeoBench, `s3sim`) proving single-node parity vs DuckDB 2.0.1. |

**Wave 37 Parity Gate (Entry to 10× Horizon):** **≥96% runnable** across all 19 SLT suites, **0 crashes, 0 timeouts**, **0 files >1,500 LOC**, **0 `bandage` waivers**, **≤1.0×** steady-state single-node parity vs DuckDB 2.0.1 C++, and frozen Horizon A↔B SPI boundaries.

---

# Part II: 10× Horizon Roadmap (Waves 38–50+ — Beyond DuckDB 2.0)

Waves 38–50+ run two strictly decoupled hemispheres in parallel under `bandage.toml` governance, scaling to **10–20 concurrent zero-conflict tracks per wave**:
- **Horizon A (Engine & Multi-Modal):** `engine/{core..storage,buffer,jit,wcoj,ivm,autonomy,tiering,hwaccel,gpu_exec,ext/*}`, `blood-data`, `blood-geo`, `blood-bm25`, `blood-hnsw`, `blood-ml`, `blood-wasm`.
- **Horizon B (Ecosystem, Cloud Distributed, Control Plane, Formal Reliability & Swarm OS):** `adapters/*`, `bindings/*`, `services/*`, `cluster/*`, `controlplane/*`, `security/*`, `sim/*`, `integrations/*`, `thorn/*`, `tools/xtask/*`, `baselines/*`, `waves/*`.
- **Frozen SPI Seam:** Horizon B calls Horizon A exclusively through `engine/{catalog,vfs,secrets,exec/exchange_spi,plan/policy_spi}` (`package-cycle = error`, `boundary-violation = error`).

### 10× North-Star Progression (Wave 37 → Wave 50)

| Dimension | Wave 37 (Parity) | Wave 40 (Speed-of-Light) | Wave 44 (Multi-Modal + Ecosystem) | Wave 50 (Cloud-Scale 2.0 GA) | Gain vs W37 |
|---|---:|---:|---:|---:|---:|
| **Single-Node OLAP Speed** | ≤1.0× DuckDB 2.0 | **2×–5× faster** than DuckDB | 2×–5× + DiskANN/PGQ/Raster/AI | **3×–8×** w/ HW accel + auto-tuning | **3–8× faster** |
| **Compute Scale** | 1 node (16 cores) | 1 node + NUMA (128 cores) | 16-node elastic + WASM browser | **64+ nodes (1,024+ vCPUs)** | **64× cores** |
| **Verified Dataset Scale** | TPC-H SF10–100 | SF100 / ClickBench 100M | TPC-H SF1000 / 10M vectors / 100M edges | **TPC-H SF10000 (10 TB), ClickBench 1B** | **10–100× data** |
| **Concurrent Clients** | ~100 local IPC | 2,000 PGWire + ADBC | 5,000 Flight SQL + PGWire + MVT | **10,000+ multi-tenant sessions** | **100× sessions** |
| **Verification Depth** | 10k SQLancer | 50k SQLancer + Elle SI/SER | 100k SQLancer + 50k VOPR hrs | **250k+ SQLancer/nt, 1B fuzz/wk, 250k VOPR hrs, TLA+** | **25× rigor** |
| **Autonomous Swarm** | 5–6 tracks/wave | 10-agent scheduler + merge train | 15-agent self-bisecting train | **20-agent autonomous hill-climbing OS** | **10× velocity** |
| **OCI / Binary Footprint** | ~20 MiB Linux | ≤18 MiB multi-arch distroless | ≤6 MiB gz WASM32 + ≤22 MiB OCI | **≤25 MiB SLSA L3 zero-C++ OCI** | **~15× leaner** |

---

## Wave 38 — Compressed-Domain Execution, Branchless SIMD & Zero-Copy Arrow/ADBC/OCI

*Theme: Never decompress vectors unnecessarily, go branchless with AVX-512/NEON/SVE, and ship the zero-copy Arrow C-ABI + ADBC 1.1 + distroless OCI + 10-agent Swarm OS v1 substrate.*

- **Horizon A (Engine — 7 tracks):**
  - `38A` Compressed `ColumnVector` ABI (`Bitpack`/`RLE`/`Dict`/`FSST2`/`ALP`/`ALPRD` + 64-bit `SelectionMask` + late materialization).
  - `38B` Compressed-domain filter, prefix/regex, and dictionary/RLE aggregation kernels (`≥35 GB/s/core`).
  - `38C` Branchless AVX-512 / NEON / SVE kernels (`vpcompress`, SwissTable 64B probe, SIMD `wyhash`, `@multiversion` dispatch).
  - `38D` FSST2 & ALP/ALPRD streaming codecs + `38E` split-block SIMD Bloom & learned correlated zonemaps.
  - `38F` Encoding-propagating late-materialization optimizer + `38G` PMU micro-bench gate (`cycles`/`branch-misses`/`GB/s`).
- **Horizon B (Platform — 5 tracks):**
  - `38H` Zero-copy Arrow C Data/Stream ABI (`adapters/arrow_abi`) + `38I` native **ADBC 1.1** cdylib driver (`bindings/adbc`).
  - `38J` Drop-in DuckDB/SQLite CLI REPL, formatters & live progress (`app/cli_*`).
  - `38K` Hermetic multi-arch (`amd64`/`arm64`) **≤18 MiB distroless OCI** with SLSA L2 provenance (`thorn/image.js`).
  - `38L` **Swarm OS v1**: `baselines/schema.json`, `waves/wave-NN.json` disjoint-lease DAG scheduler & shared Git/Thorn worktree pool (`tools/xtask/wave_sched.blood`).
- **Blood Co-Design:** `std/simd` (`vpcompress`/`gather`/`scatter`/`vpermb`), `@multiversion` ISA dispatch, `std/perf` PMU service.
- **Exit Gate:** **≥2.0×** faster than DuckDB 2.0.1 on ClickBench 10M & TPC-H SF10 scan/filter/agg; 100% Apache Arrow `adbc_validation` (0 bytes copied); ≤18 MiB reproducible OCI; 10 conflict-free worktrees provisioned in <5s.

---

## Wave 39 — `io_uring` Swizzled Buffer Pool, Vortex/Lance/BtrBlocks2, PGWire v3 & Polyglot Drivers

*Theme: Saturate PCIe Gen4/5 NVMe with zero page-cache copies, adopt post-Parquet formats, and unlock the entire BI & polyglot application ecosystem.*

- **Horizon A (Engine — 7 tracks):**
  - `39A` Zero-`unsafe` LeanStore/Umbra swizzled buffer pool (`engine/buffer`: 64-bit tagged `PageRef`, optimistic `VersionLock`, `@prove`-checked slot bounds).
  - `39B` `io_uring` `O_DIRECT` async NVMe engine (`READ_FIXED`/`WRITE_FIXED`/`SQPOLL` + `SimNvme` VOPR fault injector).
  - `39C` BtrBlocks2 cascading `.db` v2.1 format + `39D` native **Vortex** reader/writer + `39E` native **Lance v2** & **Parquet v3** reader/writer.
  - `39F` NUMA-aware morsel scheduler & L3-local work stealing + `39G` `O_DIRECT` async spill v2 & storage crash VOPR.
- **Horizon B (Platform — 5 tracks):**
  - `39H` Pure-Blood **PostgreSQL Wire Protocol v3** server (`--serve-pg :5432`: Extended Query, portals, `COPY IN/OUT` binary, SCRAM-SHA-256 + TLS 1.3, `pg_catalog` introspection).
  - `39I` Native **Python wheel** (`duckblood` DB-API 2.0 + zero-copy PyArrow/Polars/Pandas replacement scans).
  - `39J` Native **Rust** (`duckblood-rs` + `arrow-rs`), **Go** (embedded C-ABI + ADBC), and **Node/Bun N-API** bindings.
  - `39K` Live BI compatibility CI (`psql`, `psycopg3`, `pgjdbc`, `psqlODBC`, Superset, Metabase, Grafana, Tableau traces).
  - `39L` Overnight `xtask sqlancer` daemon (**≥50k queries/night** across TLP/NoREC/DQP/CERT/PQS + delta-shrinking).
- **Blood Co-Design:** `std/sys/uring` block/file `READ_FIXED`/`O_DIRECT`; `std/mem` 4KB/2MB NUMA-bound `AlignedPool`; `std/cpu.topology()`.
- **Exit Gate:** **≥12 GB/s** single-NVMe scan; **≥2.5×** faster out-of-core TPC-H SF100 (16 GB cap); ≥92% multi-socket NUMA scaling; ≥2,000 concurrent PGWire sessions at <150 MiB RSS; 100% BI smoke matrix; 7 green overnight SQLancer runs.

---

## Wave 40 — 2-Tier Adaptive JIT, WCOJ, DBSP IVM, Arrow Flight SQL, WASM32 Browser & VOPR + Elle

*Theme: Break 2×–5× single-node superiority over DuckDB C++, launch Arrow Flight SQL & zero-install WASM32 browser analytics, and prove transactional correctness with VOPR + Elle.*

- **Horizon A (Engine — 8 tracks):**
  - `40A` Tier-1 baseline pipeline JIT (`engine/jit/tier1` via `dev_x64`/`dev_arm64`, **<0.8 ms** compile latency) + `40B` async Tier-2 LLVM ORC-JIT with morsel-boundary OSR.
  - `40C` Runtime cardinality feedback & mid-query plan re-optimization (dynamic join reorder & broadcast↔partitioned switch).
  - `40D` **WCOJ / Free Join** (`engine/wcoj`) for cyclic/triangle/clique queries (10×–100× over binary joins).
  - `40E` Cost-based persistent secondary indexes (covering/partial/expression ART) + `40F` **DBSP Incremental Materialized Views (`engine/ivm`)** (<5 ms refresh on 10k-row deltas).
  - `40G` Fused regex/JSON/expression JIT + `40H` TPC-H SF100 / ClickBench 100M / JOB / LSQB proof suite.
- **Horizon B (Platform — 6 tracks):**
  - `40I` Pure-Blood HTTP/2 + QUIC & **Arrow Flight / Flight SQL 1.1** server/client (`adapters/flight*`, `services/flight_srv`).
  - `40J` **WASM32/WASI browser engine** (`bindings/wasm`: ≤6 MiB gz, OPFS + HTTP Range Parquet/DuckLake/GeoParquet in-browser!).
  - `40K` Modern Data Stack adapters: **`dbt-duckblood`**, **SQLMesh**, Jupyter/Marimo magics, and **VS Code / OpenCode SQL LSP & live profiler UI**.
  - `40L` **VOPR Deterministic Simulator + Elle SI/SER Checker** (`sim/{vopr,elle,nemesis}`: single-seed crash/torn-write/OOM/skew fault injection for MVCC, WAL, ART, DuckLake).
- **Blood Co-Design:** Capability-gated `pkg/jit` (W^X sealed in stdlib + `Jit.Sim` BIR VM fallback), BIR SIMD ops, `pkg/{h2,quic}`, WASM32 OPFS/WASI target.
- **Exit Gate:** **≥2.0×–5.0×** geomean faster than DuckDB 2.0.1 on TPC-H SF100, ClickBench 100M, JOB, and ≥15× on LSQB; Flight SQL streaming ≥4 GB/s loopback; WASM32 runs 10M-row HTTP-Range Parquet in Chrome/Firefox; 0 Elle anomalies across 10k VOPR seeds.

---

## Wave 41 — DiskANN & Hybrid Vector Search + Distributed Shuffle Prototype

*Theme: Billion-scale SSD vector + hybrid BM25/SPLADE search inside ACID MVCC, paired with the first distributed coordinator/worker morsel shuffle over QUIC & Arrow Flight.*

- **Horizon A (Engine — 7 tracks):** DiskANN (Vamana) SSD graph on `engine/buffer` (`io_uring`), IVF-PQ / RaBitQ / 1-bit binary-quantized SIMD HNSW (`vpopcnt`/VNNI), cost-based filtered vector planner (pre/post/ACORN), sparse SPLADE + native BM25/dense RRF hybrid fusion, FreshDiskANN live MVCC delta compaction, Lance embedding zero-copy, and BigANN-10M / BEIR benchmark suite.
- **Horizon B (Cloud — 4 tracks):** Distributed fragment planner & coordinator/worker protocol (`cluster/{proto,scheduler}`, `services/{coordinator,worker}`), QUIC / Arrow Flight hash/range/broadcast distributed shuffle (`cluster/shuffle`), stateless worker execution over `exchange_spi`, and distributed VOPR network-partition simulator.
- **Blood Co-Design:** `std/simd` `vpopcntq` / `vpshufb` PQ LUTs / `f16`/`bf16` FMA; `pkg/kmeans` SIMD codebook training.
- **Exit Gate:** **10M 768-d vectors <8 ms p99 @ ≥95% recall@10 in <4 GB RAM**; 100% `vss`/`fts` suites; 4-node distributed TPC-H SF100 end-to-end with 100% SHA-256 parity vs single-node.

---

## Wave 42 — Native Graph Analytics (`SQL:PGQ`) + Cooperative S3-FIFO Cache Ring & Elastic Autoscaling

*Theme: First-class `SQL:2023` Property Graph Queries over delta-CSR + WCOJ, paired with multi-node consistent-hashed NVMe cache rings and elastic fault-tolerant workers.*

- **Horizon A (Engine — 6 tracks):** `SQL/PGQ` parser/binder (`CREATE PROPERTY GRAPH`, `GRAPH_TABLE`, `MATCH`, `ANY/ALL SHORTEST`, quantified path patterns), delta-CSR persistent graph storage over `engine/buffer`, 512-lane SIMD multi-source BFS & QPP automaton, WCOJ cyclic pattern lowering, NUMA-parallel graph TVFs (`pagerank`, `wcc`, `scc`, `louvain`, `k_core`, `triangle_count`), and LDBC SNB / DuckPGQ benchmark suite.
- **Horizon B (Cloud — 5 tracks):** Consistent-hashed cooperative **S3-FIFO + NVMe object cache ring** across workers (`cluster/cache_ring` cutting S3 egress ≥85%), stage-level fault-tolerant retries & speculative straggler execution (`cluster/fault`), Kubernetes/elastic 1→16 node autoscaler (`cluster/autoscaler`), and **Swarm OS v2** (15-agent speculative rolling merge train + auto-bisect).
- **Exit Gate:** 100% DuckPGQ/SQL:PGQ conformance; LDBC SNB ≥2× faster than DuckPGQ; **TPC-H SF1000 (1 TB)** on 16 nodes with ≥85% warm cache-ring S3 reduction and transparent single-worker kill recovery.

---

## Wave 43 — Next-Gen Geospatial (3D/Z/M, H3/S2, COG Raster, Live MVT/PMTiles) + Unified Lakehouse Control Plane I

*Theme: Pure-Blood replacement for PostGIS + GDAL + Rasterio + Martin tile server, paired with a standalone multi-engine Iceberg REST V3/V4 & DuckLake v2+ catalog server.*

- **Horizon A (Engine — 7 tracks):** Full ISO 3D/Z/M/ZM + TIN + PROJ v9 datum grids, pure-Blood **H3 v4 & S2** spatial join pushdown (≥10× faster 100M spatial joins), **COG tiled SIMD raster algebra** (`engine/ext/raster`: `ST_MapAlgebra`, `ST_Slope`, `ST_ZonalStats` at ≥8 GB/s), **live SQL-to-MVT / PMTiles v3 streaming tile server** (`adapters/mvt`, ≥15k tiles/s), **zero-copy GeoArrow** + FlatGeobuf/Zarr v3/NetCDF4, persistent Hilbert R-Tree + Karney SIMD, and PostGIS/GDAL differential suite.
- **Horizon B (Lakehouse Control Plane — 5 tracks):** Standalone pure-Blood **`services/catalog_srv`** serving **Iceberg REST (V3/V4)** + **DuckLake v2+ Smithy/SQL/REST** (zero-copy branching/tagging, multi-table ACID CAS transactions, credential vending), verified cross-engine with Apache Spark, Trino, and DuckDB clients.
- **Exit Gate:** 100% PostGIS/GDAL vector+3D+raster diff suite; ≥15k tiles/s live MVT; Spark + Trino + DuckDB + DuckBlood concurrently reading/writing the same `catalog_srv` branch with 0 Elle anomalies.

---

## Wave 44 — In-Engine Pure-Blood AI/ML (GGUF/ONNX) & Sandboxed WASM UDFs + Delta 4.0 UniForm & Federation

*Theme: Run quantized embeddings/LLMs/ONNX & portable zero-C++ WASM 2.0/WASI extensions inside SQL pipelines, and federate across every major enterprise lakehouse catalog.*

- **Horizon A (Engine — 7 tracks):** Pure-Blood quantized tensor & **GGUF** runner (`blood-ml/pkg/tensor`: Q4_K/Q8_0/F16 FlashAttention-2 CPU), pure-Blood **ONNX** runtime (`blood-ml/pkg/onnx`), vectorized AI SQL operators (`AI_EMBED`, `AI_CLASSIFY`, `AI_SUMMARIZE`, `AI_EXTRACT`, `AI_RERANK`, `AI_PREDICT` with KV-prefix & semantic cache), optional **`pkg/gpu`** Vulkan/Metal/WebGPU compute backend, zero-`unsafe` **WASM 2.0 + WASI Preview 2** runtime (`blood-wasm`), vectorized Arrow-ABI `CREATE FUNCTION ... LANGUAGE WASM` & `LOAD EXTENSION '*.wasm'`, and 100% WebAssembly spec + logit-parity suite.
- **Horizon B (Lakehouse Federation — 4 tracks):** **Delta 4.0 UniForm & Liquid Clustering** bidirectional catalog sync (`controlplane/delta_uniform`), federation connectors for **Apache Polaris, Unity Catalog, AWS Glue / S3 Tables, BigLake**, and **autonomous background lakehouse compactor/vacuum/Z-order/manifest-rewriter** (`controlplane/compactor`).
- **Blood Co-Design:** `pkg/blas` SIMD-tiled GEMM (VNNI/AMX/NEON/SME), `pkg/gpu` + `pkg/shader` Vulkan/Metal compute drivers, sandboxed `pkg/jit` profile.
- **Exit Gate:** 100% WASM 2.0 spec (vectorized WASM UDF ≤1.1× native); `AI_EMBED` ≥80% llama.cpp CPU (≥3× GPU); single-SQL RAG (`AI_EMBED` + `HYBRID_SEARCH` + `AI_RERANK` + `AI_SUMMARIZE`); live federation across Iceberg/DuckLake/Delta/Polaris/Unity/Glue.

---

## Wave 45 — Continuous Streaming & Sub-Second OLAP HTAP Unification + Multi-Tenant Governance I

*Theme: Replace separate Kafka-Connect/Debezium/Flink pipelines with native sub-second streaming HTAP into live DuckLake/Iceberg tables, secured by enterprise RLS/CLS and KMS encryption.*

- **Horizon A (Streaming HTAP — 7 tracks):** Pure-Blood Kafka/Redpanda & NATS JetStream connectors, native Postgres `pgoutput` / MySQL binlog CDC into DBSP Z-sets, hot/cold MVCC HTAP delta-merge storage, continuous streaming SQL (`TUMBLE`/`HOP`/`SESSION`, watermarks, `CREATE STREAMING TABLE`), epoch-barrier DBSP state checkpointing, sub-second DuckLake inlined streaming compaction, and 22-query Nexmark + exactly-once VOPR chaos suite.
- **Horizon B (Security & Governance — 5 tracks):** `security/{rls_cls,masking,kms,oidc,audit}` enforcing **Row/Column-Level Security (RLS/CLS)** & dynamic masking via `policy_spi`, OAuth2/OIDC/SigV4/STS auth, envelope-KMS encrypted Parquet/WAL/spill-at-rest, and streaming tamper-evident audit logs.
- **Exit Gate:** **≥1.5M events/s/node**, **<250 ms p99** event-to-SQL freshness, 22/22 Nexmark, 0 duplicate/lost records under VOPR kill-9; 100% RLS/CLS/KMS enforcement verified across PGWire, Flight SQL, and `catalog_srv`.

---

## Wave 46 — Autonomous Physical Design & Workload-Driven Self-Tuning

*Theme: Zero-DBA self-optimizing engine that observes live workloads and automatically evolves clustering, indexes, codecs, and plans with provable zero-regression guards.*

- **Tracks (6 parallel):** Online zero-alloc query digest & residual telemetry (`engine/autonomy/telemetry`), automatic multi-column **Hilbert/Z-order clustering**, budget-constrained **auto-indexing advisor** (ART/Bloom/zonemap/DiskANN/CSR), adaptive hot-segment codec promotion (`BtrBlocks2`/`FSST2`/`ALP`), persistent learned cardinality store + canary plan-regression guard with automatic rollback, and 72-hour shifting-workload replay benchmark.
- **Blood Co-Design:** `std/tasks` `TaskPriority.Background` QoS lanes yielding immediately to foreground morsels.
- **Exit Gate:** **≥2.0×** automatic latency reduction on cold unindexed shifting workloads within 10 minutes; **<3% CPU / <5% I/O** foreground overhead; **0 p95 regressions** across 72h drift soak.

---

## Wave 47 — Autonomous Hot/Warm/Cold Multi-Tier Storage & Adaptive QUIC Cloud Data Plane

*Theme: Unify RAM, local NVMe, and S3/R2/GCS/Azure into one self-tiering, QUIC-accelerated analytical hierarchy scaling seamlessly from 1 laptop to 64 cloud nodes.*

- **Tracks (6 parallel):** Hot/warm/cold S3-FIFO + NVMe↔S3 automatic tiering policy (`engine/tiering`), AnyBlob-class AIMD adaptive concurrency + p95 tail-hedging over HTTP/3 QUIC, predictive prefetching from `PhysPlan` lookahead, cross-AZ bandwidth-aware distributed scan placement (`cluster/scheduler`), zero-copy Parquet/Vortex range-coalesced remote scan pushdown, and `s3sim` + live S3/R2/GCS 10 TB cold/warm soak.
- **Exit Gate:** **≥90% warm cache-ring S3 request reduction**; **≥25 GB/s** aggregate 16-node S3 scan throughput; sub-second cold-start query time on 10 TB partitioned lakehouse tables.

---

## Wave 48 — Hardware Acceleration, Hybrid CPU+GPU Execution & 24/7 Formal Verification Lab

*Theme: Unlock silicon-level decompression/crypto/GPU offload while establishing a continuous 24/7 formal verification, fuzzing, and SLSA Level 3 supply-chain fortress.*

- **Horizon A (Hardware Frontiers — 5 tracks):** `engine/hwaccel` (hardware AES-GCM, CRC32C, SHA-256, QAT/IAA/NEON crypto/decompress), `engine/gpu_exec` (hybrid CPU+GPU morsel offload for scan/filter/hash-agg/radix-sort/AI/vector via `pkg/gpu` with automatic PCIe transfer cost modeling), zero-copy pinned-buffer DMA, and heterogeneous scheduling.
- **Horizon B (Formal Reliability — 4 tracks):** 24/7 distributed SQLancer farm (**≥250k queries/night**), continuous `std.Tape` corrupt-file & protocol fuzzer (**≥1B inputs/week**) + automated ABBA perf-bisect/revert lab, **TLA+/Quint formal specifications** cross-checked against live `sim/vopr` + `sim/elle` traces (MVCC, WAL recovery, DuckLake/Iceberg CAS commit, distributed stage-retry idempotency), and bit-identical **SLSA Build Level 3** dual-builder provenance + CycloneDX SBOM.
- **Exit Gate:** **3×–8×** speedup on GPU-offloadable scan/agg/vector/AI queries; 14-day burn-in (**≥3.5M SQLancer, ≥2B fuzz inputs, ≥100k VOPR cluster-hrs**) with **0 P0/P1 findings** and **100% TLA+ trace conformance**; bit-identical SLSA L3 artifacts.

---

## Wave 49 — Multi-Tenant Workload Isolation & 20-Agent Autonomous Hill-Climbing OS

*Theme: Enterprise multi-tenant fairness (DRF) and full 20-agent self-healing engineering velocity over shared caches, automated merge trains, and monotonic baseline ratchets.*

- **Horizon A/B Governance (3 tracks):** Dominant Resource Fairness (DRF) CPU/memory/I/O/NVMe/S3 multi-tenant scheduler (`engine/gov`), per-tenant query queues/quotas/admission control, and deterministic fuel/memory isolation for untrusted SQL + WASM UDFs.
- **Horizon B Swarm OS v3 (3 tracks):** 20-agent `waves/wave-NN.json` DAG scheduler & `bandage` lease manager (`tools/xtask/swarm_os`), content-addressed shared Git + `.blood/pkgs` + incremental LLVM object cache (<2.5× disk & <15s median incremental test across 20 workers), and closed-loop **speculative rolling merge train → `xtask bench-gate` + VOPR → `xtask ratchet` → auto-bisect/revert → auto-synced `ROADMAP.md` & `BENCHMARKS.md`**.
- **Exit Gate:** Zero noisy-neighbor p99 degradation (>5%) across 100 concurrent multi-tenant workloads; 20-agent autonomous wave lands ≥15 disjoint tracks in <24h with **0 human merge conflicts** and **100% monotonic ratchet progress**.

---

## Wave 50 — DuckBlood 2.0 GA ("Cloud-Scale Pure-Blood Lakehouse") & 10× Certification

*Theme: 72-hour full-stack multi-tenant chaos soak, 64-node TPC-H SF10000 / ClickBench 1B certification, and multi-channel SLSA L3 public GA release.*

- **Tracks (3 parallel):**
  - `50A` 72-hour full-stack chaos soak (64-node cluster + `catalog_srv` + PGWire + Flight SQL + MVT + streaming CDC + autonomous compaction + live BI/dbt/SQLMesh/WASM + continuous VOPR/Elle/SQLancer).
  - `50B` Signed SLSA L3 multi-channel release pipeline (Linux/macOS static binaries <25 MiB, ≤25 MiB distroless OCI images `duckblood`/`duckblood-worker`/`duckblood-catalog`, PyPI `duckblood` + `dbt-duckblood`, crates.io, Go module, npm `@duckblood/wasm` + `@duckblood/node`, VS Code Marketplace LSP/Profiler).
  - `50C` Publicly reproducible audited benchmark report (`BENCHMARKS.md`) + Jepsen/VOPR/Elle/TLA+ reliability report (`docs/RELIABILITY_REPORT.md`).
- **Wave 50 GA Certification Gate:**
  - **Reliability:** ≥250,000 VOPR cluster-hours, ≥10M cumulative SQLancer queries, 0 Elle anomalies, 0 crashes/panics/OOMs in 72h chaos soak.
  - **Scale & Speed:** Verified **TPC-H SF10000 (10 TB)** & **ClickBench 1B** on 64 nodes, **≥10,000 concurrent sessions**, **≥90% warm cache-ring S3 reduction**, and **2×–5× single-node lead** over DuckDB 2.x.
  - **Ecosystem & Supply Chain:** Full polyglot/BI/lakehouse/multi-modal matrix green, 0 C/C++ runtime deps, 0 `unsafe`, bit-identical SLSA L3 artifacts, and 20-agent Swarm OS continuously hill-climbing on `main`.

---

## Post-Wave 50 Frontier (Waves 51+)

1. **Wave 51 — Multi-Region Active-Active DuckLake & Geo-Distributed Catalog:** Cross-region CRDT/Raft branch replication, WAN-aware cache rings, and data-residency-enforced routing.
2. **Wave 52 — Confidential Computing (Zero-C++ TCB Enclaves):** Pure-Blood verifiable execution inside AMD SEV-SNP / Intel TDX enclaves with remote attestation bound to `security/kms` and SLSA L3 provenance.
3. **Wave 53 — RDMA / RoCEv2 Zero-Copy Shuffle & Computational Storage:** Sub-millisecond kernel-bypass cluster shuffles and NVMe-oF / SmartSSD pushdown filtering.