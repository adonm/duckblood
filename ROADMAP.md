# DuckBlood Roadmap (Waves 37–50+)

DuckBlood is a **100% pure-Blood (`v0.0.28`), zero-`unsafe`, zero-FFI** vectorized SQL OLAP, geospatial (`gpio` / GDAL / GeoParquet 2.0 / COG Raster / MVT), full-text & vector/graph search, and cloud-native lakehouse engine.

- **Near-Term (Wave 37 — Parity & Blood Alignment):** Push DuckDB 2.0 conformance to **≥8,800 / 11,769 PASS (≥90% runnable, ≥93% assertions, 0 crashes, 0 timeouts)**, complete **Blood `v0.0.28` capability/service/linear/arena/kernel alignment**, break up the remaining package-level monoliths (`engine/sql` 370k LOC, `engine/expr` 124k LOC) along capability boundaries, and establish audited **steady-state single-node parity (`≤1.0×` vs DuckDB 2.0.1 C++)** via `blood bench`, `blood profile`, and `xtask bench-gate`.
- **10× Horizon (Waves 38–50+):** Surpass DuckDB single-node by **2×–5×** (compressed execution, branchless SIMD, `io_uring` swizzled buffer pool, 2-tier JIT, WCOJ, DBSP IVM), unify **multi-modal analytics** (DiskANN/hybrid vector, `SQL:PGQ` graph, 3D/H3/S2/COG/MVT geo, pure-Blood AI/GGUF/ONNX & WASM UDFs, sub-second streaming HTAP), and scale **10×–100×** across **polyglot/BI ecosystems** (Arrow C-ABI, ADBC 1.1, PGWire v3, Flight SQL, Python/Rust/Go/Node/WASM32), **64-node distributed cloud clusters** (TPC-H SF10000 / ClickBench 1B), **unified Iceberg/DuckLake/Delta control plane**, **formal reliability** (`pkg/verify` `Model`/`linearizable`, VOPR, Elle, TLA+, 24/7 SQLancer), and a **20-agent autonomous Swarm OS**.

---

## Ground-Truth Baseline (Wave 38 Complete — `f131b9b`)

All figures below are machine-verified from [baselines/wave-history.json](baselines/wave-history.json), [baselines/arch-ratchet.json](baselines/arch-ratchet.json), and [baselines/slt/](baselines/slt/).

### Multi-Wave Conformance Trajectory

| Wave | Blood | All 19 Suites Pass / Total | Assertion Pass % | Runnable File % | `core-sql` | `core-optimizer` | `ducklake` | Timeouts | Crashes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **W23** | `0.0.23` | — | 95.95% (core) | — | 4,222 / 6,156 | — | — | 8 | 0 |
| **W28** | `0.0.24` | 5,960 / 11,769 | 86.48% | — | 4,569 / 6,156 | 244 / 482 | — | 4 | 0 |
| **W29** | `0.0.24` | 6,239 / 11,769 | 86.89% | — | 4,713 / 6,156 | 298 / 482 | — | 0 | 0 |
| **W30** | `0.0.25` | 6,273 / 11,769 | 87.25% | — | 4,728 / 6,156 | — | — | 2 | 0 |
| **W32** | `0.0.25` | 6,413 / 11,769 | 88.30% | — | 4,790 / 6,156 | 306 / 482 | — | 2 | 0 |
| **W33 (`51259c3`)** | `0.0.25` | 6,658 / 11,769 | 89.06% | 67.03% | 4,861 / 6,156 | 401 / 482 | 312 / 2,247 | 8 | 0 |
| **W35 (`2282f13`)** | `0.0.28` | 7,021 / 11,769 | 90.34% | 69.37% | 5,060 / 6,156 | 472 / 482 | 320 / 2,247 | 1 | 0 |
| **W36 (`a213ce9`)** | `0.0.26` | 7,447 / 11,769 | 91.51% | 73.58% | 5,265 / 6,156 | 477 / 482 | 492 / 2,247 | 0 | 0 |
| **W37 (`e73a16a`)** | `0.0.28` | 7,973 / 11,769 | 92.85% | 78.78% | 5,435 / 6,156 | 477 / 482 | 750 / 2,247 | 0 | 0 |
| **W38 (`f131b9b`)** | `0.0.28` | 8,142 / 11,769 *(8,531 live)* | 93.66% | 80.45% | 5,482 / 6,156 | 477 / 482 | 849 / 2,247 | 0 | 0 |
| **W39 (`ffcc54a`)** | `0.0.28` | 8,143 / 11,769 | 93.66% | 80.46% | 5,482 / 6,156 | 477 / 482 | 850 / 2,247 | 0 | 0 |
| **W40 (`422559f`)** | `0.0.30` | **8,143 / 11,769** | **93.66%** | **80.46%** | **5,482 / 6,156** | **477 / 482** | **850 / 2,247** | **0** | **0** |

### Per-Suite Ground Truth at Wave 40 (`422559f`)

| Suite | Pass | Total | Skip | Fail | Timeout | Assert % | Runnable % | Status / Primary Remaining Gap |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `core-geoparquet` | 9 | 9 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `spatial` | 159 | 159 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `excel` | 36 | 36 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `fts` | 35 | 35 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `vss` | 17 | 17 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `inet` | 12 | 12 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `core-fuzzer` | **280** | 280 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `core-issues` | **252** | 252 | 0 | 0 | 0 | 100.00% | **100.00%** | Closed |
| `core-optimizer` | 477 | 482 | 5 | 0 | 0 | 100.00% | **100.00%** | Closed (all runnable pass; 5 skip) |
| `delta` | **74** | 118 | 44 | 0 | 0 | 100.00% | **100.00%** | All runnable pass (44 skip) |
| `core-extension` | **33** | 44 | 11 | 0 | 0 | 100.00% | **100.00%** | All runnable pass (11 skip) |
| `sqlite` | 87 | 136 | 49 | 0 | 0 | 100.00% | **100.00%** | All runnable pass (49 skip: attach/storage opts) |
| `postgres` | 11 | 239 | 228 | 0 | 0 | 100.00% | **100.00%** | All runnable pass (228 skip: live PG harness) |
| `core-parquet` | **135** | 136 | 0 | 1 | 0 | 99.96% | 99.26% | +1 in W38 (pure-Blood RFC 7932 Brotli); 1 fail remaining |
| `aws` | **39** *(53 live)* | 93 | 51 | 3 | 0 | 84.61% | 92.86% | **53/93 (+14)** with `--enable-local-harnesses` (36 skip) |
| `core-sql` | **5,482** | 6,156 | 39 | 635 | 0 | 98.18% | 89.62% | +3 asserts in W40 (142,304 pass); remaining tail across copy/parquet, sql_export, parser, struct |
| `httpfs` | **45** *(103 live)* | 116 | 43 | 28 | 0 | 90.06% | 61.64% | **103/116 (+58)** with `--enable-local-harnesses` (5 skip) |
| `ducklake` | **850** | 2,247 | 218 | 1,179 | 0 | 85.60% | 41.89% | +4 asserts in W40 (76,711 pass); +100 files since W37 |
| `iceberg` | **110** *(427 live)* | 1,202 | 960 | 132 | 0 | 81.89% | 45.45% | +22 default; **427/1,202 (+339 vs W37)** with `--enable-local-harnesses` (467 skip, 88.22% asserts) |
| **TOTAL (All 19)** | **8,143** | **11,769** | **1,648** | **1,978** | **0** | **93.66%** | **80.46%** | **+7 net asserts vs W39 (0 regressions); 0 crashes, 0 timeouts, 13/19 suites at 100% runnable** |

### Architectural Health & Blood `v0.0.30` Alignment Scorecard (Wave 40)

| Dimension | Wave 39 (`ffcc54a`) | Wave 40 (`422559f`) | Wave 41 Target |
|---|---:|---:|---:|
| **Workspace packages** | 20 Blood pkgs + Go driver | **20 Blood pkgs + Go driver** (7 `caps: []`) | ≥22 (modularization + `engine/buffer`) |
| **Codebase size** | 626,376 LOC / 930 files | **476,383 LOC / 938 files (−149,993 LOC / −23.95%)** | Hold ≤500K LOC while expanding conformance |
| **File monoliths (`>1,200` LOC)** | **0** (all ≤1,200 LOC) | **0** (all ≤1,189 LOC!) | **0** (hold 1,200 LOC cap) |
| **Pure `caps: []` packages** | 7 (`derive`, `types`, `fts`, `plan`, `opt`, `core`, `arrow_abi`) | **7** (all leaf packages pure) | **≥8** (pure `expr`, pure codecs) |
| **Packages with unset `caps`** | **0** | **0** (explicit `caps` everywhere!) | **0** |
| **`bandage` errors / warnings / dup %** | 0 / 278 / 4.93% | **0 / 0 vs refreshed baseline (253 pre-refresh) / 1.64%** (**0** dup fns!) | **0 / 0 / ≤1.5%** |
| **`bandage` baseline findings / stale** | 4,216 / 249 gone | **3,077 (−1,139 / −27.0%) / 0 stale** (1,904 burned down) | **≤2,500 / 0 stale** |
| **Blood `v0.0.30` derives & metaprogramming** | 214 `Json`, 88 `SqlRow`, 13 `LeCodec`, 70 `Draw`, 28 `cli.Command` | **219** `std.Json`, **193 (+105)** `SqlRow`, **11** `LeCodec`, **67** `std.Draw`, **29** `cli.Command`, **29** `std.Enum`, **4** `BitFlags` | Expand across remaining codecs/options |
| **Blood services / linear types / `errdefer` files** | 3 services / 15 linear / 4 `errdefer` | **3 services / 13 linear / 3 `errdefer`** (legacy block spill retired; +1 ADBC linear) | **≥7 services / ≥20 linear / ≥25 `errdefer`** |
| **Blood `0.0.30` perf primitives** (`Arena` / `SoA` / `CachePadded` / `std.simd`) | 4 / 3 / 2 / 5 | **4 / 3 / 2 / 5** (**+7.2%** geomean OLAP speedup vs W39) | **≥8 Arena / ≥8 SoA / ≥4 CachePadded / ≥10 SIMD** |
| **Blood-native benches, budgets & verify** (`*_bench` / `@budget` / `pkg/verify` / tests) | 14 / 26 / 22 / 676 tests | **14 / 26 / 29 (+7) / 756 tests (+80; 80/80 VM)** | **≥16 bench / ≥35 `@budget` / ≥35 `pkg/verify`** |
| **Hermetic tests** (test files with raw `/tmp/`) | **0** | **0** (100% `MemFs` / `TempDir` / `Clock.Test`!) | **0** |
| **`blood-lint.json` `lexicon`** | `false` | `false` | Audited & enabled (`true`) on leaf/public packages |

---

# Part I: Near-Term Execution Plan (Waves 34–37 — Completed & Active)

## Completed Milestones (Waves A, 34, 35 & 36)

- **Wave A (Blood Ethos Alignment — `dca18b7`):** Upgraded to Blood `0.0.28`, decomposed all **39 legacy monoliths** under the **1,200 LOC** cap (**0 legacy monoliths**), retired shell/Python verification scripts in favor of pure-Blood `tools/xtask` + native Blood RAM-aware scheduling, wired `blood-lint.json`, added `pkg/verify` + `@budget` + `blood bench` seeds, and enforced `engine/{types,fts,plan,opt}` as `caps: []` pure packages.
- **Waves 34–35 (`2282f13`, `5522d01`):** Detoxed `engine/runtime` from 16 → **5 deps**; closed `fts` (35/35), `vss` (17/17), `excel` (36/36), `spatial` (159/159), `core-geoparquet` (9/9), `inet` (12/12); wired German `StringViewCol` and unboxed `Decimal128Col` into expression, agg, join, and kernel pipelines; wired `MemoryPool` + linear `SpillWriter`/`SpillReader` streaming LZ4/Zstd spill; reached **7,021 / 11,769 PASS**.
- **Wave 36 (`a213ce9` / `8464e15`, 8 parallel tracks):** Eliminated the last timeout (**0 timeouts, 0 crashes** across all 19 suites); closed `core-optimizer` to **477/482 (100% runnable)**; landed binary `.db` RowGroup + codecs, framed CRC WAL, row-version MVCC undo chains, persistent arena ART, 64-ary `WindowSegmentTree`, and copy/CSV/JSON/Parquet/Iceberg/Delta/DuckLake conformance gains (**+426 PASS → 7,447 / 11,769**, `core-sql` **+205 → 5,265/6,156**, `ducklake` **+172 → 492/2,247**).
- **Wave 37 (`e73a16a`, 8 parallel tracks + Blood `v0.0.28` / `bandage v0.3.2` / `bloody v0.3.3` alignment):** Reached **7,973 / 11,769 PASS (+526)** (**92.85% assertions**, **78.78% runnable**, **0 regressions**, **0 timeouts**, **0 crashes**); closed **4 more suites to 100% runnable** (`core-fuzzer` **280/280**, `core-issues` **252/252**, `delta` **74/74 runnable**, `core-extension` **33/33 runnable** — now **13/19 suites at 100% runnable**); pushed `ducklake` **+258 → 750/2,247**, `core-sql` **+170 → 5,435/6,156**, `aws` **+19 → 39/93**, `httpfs` **+11 → 45/116**, `core-parquet` **+7 → 134/136**, `iceberg` **+4 → 88/1,202**; landed Track 37H fused scan/filter/join/agg/Top-N + StringView perf (**1.18×–21.76×** on `bench-gate`, TPC-H RSS **−800 MiB**); tightened `engine/core` to `caps: []` (**0 unset-`caps` packages**), cleared all `bandage v0.3.2` errors / unused exports / duplicate functions, and launched the Bloody docs site.
- **Wave 38 (`f131b9b`, Compressed Execution, SIMD, Arrow/ADBC, OCI/REPL/Swarm OS & Lakehouse Push):** Reached **8,142 / 11,769 PASS (+169 vs W37, 80.45% runnable, 93.66% assertions, 0 regressions, 0 timeouts, 0 crashes)** and **8,531 / 11,769 PASS (+558 vs W37)** with `--enable-local-harnesses` (`iceberg` **427/1,202**, `httpfs` **103/116**, `aws` **53/93**); pushed `ducklake` **+99 → 849/2,247**, `core-sql` **+47 → 5,482/6,156**, `iceberg` **+22 → 110/1,202** (Iceberg COPY v2/v3 7/7, `iceberg_scan_tasks`, DuckDB v2.0.1 Avro interop), and `core-parquet` **+1 → 135/136 (99.96% asserts, pure-Blood RFC 7932 Brotli)**; shipped compressed-domain execution (`Bitpack`/`RLE`/`Dict` + `SelectionMask` + encoding-propagating late materialization), branchless `std.simd` SwissTable/SBBF/ALP/ALPRD/FSST2 codecs, zero-`unsafe` Arrow C Data Interface (`adapters/arrow_abi`, `caps: []`) + ADBC 1.1 (`bindings/adbc`), drop-in CLI REPL, multi-arch distroless OCI + SLSA L2, Swarm OS v1 (`tools/xtask/wave_sched.blood`, `baselines/schema.json`), `terrio-blood`/`terrio-crs-blood` geo upgrade, **0** raw `/tmp/` test files, **161/161** DuckDB v2.0.1 differential conformance, **27/27** built-in conformance, and **125/125** built-in SLT.
- **Wave 39 (`ffcc54a`, Blood `v0.0.28` Metaprogramming, Custom `@deriver` & `pkg/verify` Modernization — 7 Parallel Tracks):** Added pure `caps: []` `engine/derive` (`duckblood_engine_derive`, 20th workspace package, 7th pure package) providing compile-time `@deriver` macros for `SqlRow` (**91** structs), `SqlOptions` (**11**), and `LeCodec` (**16**); adopted `@derive(cli.Command)` (**29** CLI/GDAL commands), `@derive(std.Json)` DTOs (**217**) + `std.json.Cursor`, `@derive(std.Enum)` (**28**) + `@derive(std.BitFlags)` (**4**) + `std.bytes.Reader` + `std.meta.derive_dispatch`; expanded `@derive(std.Draw)` (**76**) and stateful/differential `pkg/verify` suites across core/expr/fts/plan/opt/MVCC/index/WAL (**21** verify files, **32** `@budget` files, **14** bench files, zero-alloc WAL checksum); reached **8,143 / 11,769 PASS (+1: `ducklake` 850/2,247, 0 regressions, 0 timeouts, 0 crashes)**, **676/676** workspace tests (**63/63** VM), **161/161** differential conformance, **0** new `bandage` findings (**4.93%** duplication, **−163** baseline hits, **−10** complex functions, duplicate functions **3 → 1**).
- **Wave 40 (`422559f`, Blood `v0.0.30` Upgrade, −150K LOC Codebase Diet & Hygiene):** Upgraded workspace to Blood `v0.0.30`; cut **−149,993 net LOC (−23.95%)** from 626,376 → **476,383 LOC** across **938 files** (**0** non-test files >1,200 LOC, max 1,189 LOC; release binary **68.8 MB → 63.8 MB / −7.2%**); burned `bandage` duplication from **4.93% → 1.64%**, eliminated all `duplicate-function` (**1 → 0**), `test-only-dependency` (**1 → 0**), `unused-needs` (**3 → 0**), and **1,904** stale baseline entries (refreshed `bandage-baseline.json` **4,216 → 3,077** findings, **0** errors, **0** warnings); replaced custom Brotli with `std.compress.brotli` and adopted `pkg/lz4` in runtime spill, list comprehensions, `blood rewrite` passes (`bare-match-variant`, `leading-dot`), AST visit/rewrite combinators, and **193** `@derive(SqlRow)` structs (**+105**); expanded `pkg/verify` suites (**22 → 29**) with anti-vacuity `verify.check`/`ReachTracker` and mutation gates (**756/756** workspace tests, **+80**; **80/80** pure VM tests, **+17**); preserved **8,143 / 11,769 PASS (+7 net assertions: `core-sql` +3, `ducklake` +4; 0 regressions, 0 timeouts, 0 crashes)**, **161/161** differential conformance, **27/27** built-in conformance, **125/125** built-in SLT, **160/160** `sqlancer`, **4/4** pure-Go driver tests, and **+7.2% geomean speedup** across pinned-core OLAP `bench-versus` (**2.8×–6.3× faster** than DuckDB v2.0.1).

---

## Wave 37 (Active) — DuckDB 2.0 Conformance Push, Blood `v0.0.28` Alignment & Package Extraction (8 Parallel Tracks)

*Theme: Drive conformance past 8,800 / 11,769 (≥90% runnable), burn down skips, and execute a deep Blood `v0.0.28` architectural alignment across capabilities, services, linear lifecycles, package extraction, SIMD/Arena/SoA primitives, and `pkg/verify` model checking.*

| Track | Disjoint Ownership | Deliverables & Targets |
|---|---|---|
| **37A — DuckLake Branching, REST & Migrations** | `engine/sql/ducklake/{branch*,rest*,migration*}`, `blood-data/pkg/ducklake/*` | Close commit-conflict validation, branch isolation/cherry-pick/merge semantics, schema migration ordering (`branches` 579, `rest` 109, `migration` 75). Target: **DuckLake +500 files**. |
| **37B — DuckLake DML, Stats, Inlining & Compaction** | `engine/sql/ducklake/{inlin*,stats*,compact*,add_files*,partition*}` | Close `stats` (65), `data_inlining` (59), `add_files` (53), `compaction` (52), `alter` (37), `partitioning` (37), transactions/deletes. Target: **DuckLake +250 files** (combined **≥1,250 / 2,247**). |
| **37C — Core SQL I/O, Export, Attach & Catalog** | `engine/sql/{io,export_import,storage_exec,catalog_tvf,scan}/*` | Close `copy/parquet` (48), `sql_export` (41), `copy/csv` (23), `attach` (19), `logging` (18), catalog errors. Target: **Core SQL +220 files**. |
| **37D — Core SQL Expressions, Parser, Types & Optimizer Tail** | `engine/expr/{eval,builtins,tz,strict}/*`, `engine/sql/{select,agg,sql_opt}/*` | Close `optimizer` (23), `parser` (22), `aggregate` (18), `function/list` (17), `cte` (16), `function/timestamp` (16), `types/struct` (16). Target: **Core SQL +230 files** (combined **≥5,700 / 6,156**). |
| **37E — Iceberg, Parquet/Variant, Delta, Fuzzer & Issues Tail** | `engine/sql/{iceberg,parquet,delta}/*`, `engine/expr/eval/*` | Iceberg `native_catalog`/scans/partitioning (**≥200 / 1,202**); Parquet variant stats/pushdown & encryption (**≥134 / 136**); last Delta fail (**74 / 74 runnable**); `core-fuzzer` **≥272 / 280**; `core-issues` **≥245 / 252**. |
| **37F — Harness & Skip Burn-Down** | `adapters/slt/*`, `tools/xtask/ext_sweep.blood`, `app/{s3sim*,pg_*}` | Enable `--iceberg-mock`, `--enable-s3sim`, `--live-pg`, and local DuckLake REST harness in standard `ext-sweep`; refresh v2 skipped-file baselines. Target: **skips 1,648 → ≤1,000**, **runnable ≥88–90%**. |
| **37G — Blood `v0.0.28` Capability, Service, Linear & Package Alignment** | `package.blood` manifests, `bandage.toml`, `blood-lint.json`, `engine/{core,runtime,expr,sql}` boundaries, 12 `/tmp/` test files | 1) Explicit `caps` on `app`, `adapters/slt_cli`, `bindings/capi` (**0 unset**); 2) Detox `engine/core` to `caps: []` and split shared `engine_core` namespace from `engine/runtime`; 3) Decouple pure expression kernels in `engine/expr` from `.Fs`/`iceberg`/`geo` and extract initial capability-bounded sub-packages (`engine/storage`, `engine/catalog`, `engine/exec`); 4) Promote `CatalogConn`, `SecretStore`, `VfsRouter`, `WalStore` to `pub shareable service` with `Service.Impl` layers; 5) Linear `MemoryReservation`, `TxGuard`, `WalWriter`, `DbFileHandle` with `defer`/`errdefer`; 6) Replace `/tmp/` in all 12 test files with `MemFs`/`TempDir`; 7) Burn down `bandage` duplicate functions (**9 → 0**), unused exports (**29 → 0**), stale baseline hits (**166 → 0**), warnings (**390 → ≤250**), and run `lexicon: true` audit. |
| **37H — Blood-Native Perf, Profiling & Verification Gate** | `*_bench.blood`, `*_verify_tests.blood`, `engine/sql/{kernels,agg,join,storage}`, `tools/xtask/{bench_gate,sqlancer,verify_*}`, `BENCHMARKS.md` | 1) Adopt `provide { std.mem.Arena }` in parser/binder/EXPLAIN scratch, `CachePadded<T>` on `MorselDispatcher`/`MemoryPool` atomics, `@derive(std.SoA)` on hot operator state, and `std.simd.*` (two-`u8x32` + `boolx32.bitmask()`) with 3-line `// Kernel:`/`Reference:`/`Test:` headers; 2) Add `pub fn bench_*` suites + `@budget(max_heap_allocs: 0)` wrappers across hot operators and gate via `blood bench --save/--compare` & `blood profile --alloc/--static/--prove/--against`; 3) Add `pkg/verify` `Model<S, A>` + `linearizable` + `breaks` mutation tests for MVCC/ART/S3-FIFO/WAL; 4) Run `VerifyModes` matrix + `blood build --opt 3 --lto thin --pgo` steady-state parity report (`BENCHMARKS.md`). |

**Wave 37 Exit Gate (Entry to 10× Horizon):** **≥8,800 / 11,769 PASS**, **≥90% runnable**, **≥93% assertions**, **0 regressions, 0 crashes, 0 timeouts**, `ducklake` **≥1,250 / 2,247**, `core-sql` **≥5,700 / 6,156**, `iceberg` **≥200 / 1,202**, `core-parquet` **≥134 / 136**, **0 files >1,200 LOC**, **0 unset-`caps` packages**, **0 `bandage` errors / 0 duplicate functions / 0 unused exports / 0 `/tmp/` test leaks**, and audited steady-state parity baseline vs DuckDB 2.0.1 C++.

---

# Part II: 10× Horizon Roadmap (Waves 38–50+ — Beyond DuckDB 2.0)

Waves 38–50+ run two strictly decoupled hemispheres in parallel under `bandage.toml` governance, scaling to **10–20 concurrent zero-conflict tracks per wave**:
- **Horizon A (Engine & Multi-Modal):** `engine/{core..storage,buffer,jit,wcoj,ivm,autonomy,tiering,hwaccel,gpu_exec,ext/*}`, `blood-data`, `blood-geo`, `blood-bm25`, `blood-hnsw`, `blood-ml`, `blood-wasm`.
- **Horizon B (Ecosystem, Cloud Distributed, Control Plane, Formal Reliability & Swarm OS):** `adapters/*`, `bindings/*`, `services/*`, `cluster/*`, `controlplane/*`, `security/*`, `sim/*`, `integrations/*`, `thorn/*`, `tools/xtask/*`, `baselines/*`, `waves/*`.
- **Frozen SPI Seam:** Horizon B calls Horizon A exclusively through capability-typed service packages (`engine/{catalog,vfs,secrets,exec/exchange_spi,plan/policy_spi}` with `package-cycle = error`, `boundary-violation = error`, and least-privilege `caps`).

### Blood `v0.0.28` Ready-Now Primitives vs Future Compiler Co-Design

| Category | Already Available in Blood `v0.0.28` (Adopt in W37–W39) | Genuine Blood Compiler / Stdlib Co-Design (W38–W48) |
|---|---|---|
| **I/O & Storage** | `std.sys.Uring.open` (with `std.sys.Poll` fallback), `std.sys.caps_snapshot()`, `std.os.SyncMode.{Stable, Ordered}`, `std.sys.Fs.{mmap_ro_os, mmap_ro_fd, mmap_shm_ro_fd}` | `io_uring` `O_DIRECT` + `READ_FIXED`/`WRITE_FIXED`/`SQPOLL` registered buffers; NUMA-bound `AlignedPool` & `std.cpu.topology()` |
| **Memory & Layout** | `provide { std.mem.Arena }`, `linear struct` + `defer`/`errdefer`, `@derive(std.SoA)`, `std.sync.CachePadded<T>`, `@align(128)`, `std.mem.take`/`replace`, `Bytes.write_spare` | Custom allocator/hugepage NUMA pools for swizzled buffer pool |
| **SIMD & Codegen** | `std.simd.*` (`x86-64-v3` AVX2, NEON, WASM SIMD128; two-`u8x32` + `boolx32.bitmask()`), `@inline(always)`, `@cold`, `@overflow(wrap)`, `--opt 3 --lto thin --pgo` | AVX-512 `vpcompress`/`gather`/`scatter`/`vpermb`, `@multiversion` runtime ISA dispatch, Tier-1/2 pipeline JIT (`dev_x64`/`dev_arm64` / ORC-JIT), `pkg/gpu` compute |
| **Concurrency & WASM** | `std.tasks.{PoolTasks, Tasks.Deterministic, SimClock, scope(max_concurrency=N), par_for_chunks_mut, par_map_dynamic}`, `std.sync.{Atomic, Mutex, Shared, Channel, WaitFlag}`; WASM32 cooperative tasks (`width() == 1`) + SIMD128 | WASM32 multi-threaded workers / `SharedArrayBuffer` when WASI/browser threads land |
| **Verification & Governance** | `blood test --engine vm`/`--fuzz`/`--replay`/`--trace`/`--guard`/`--asan`/`--tsan`, `pkg/verify` (`property`, `compare`, `spec`/`Model<S,A>`, `explore`, `liveness`, `conform`, `linearizable`, `breaks`), `@budget`, `blood bench`, `blood profile` (`--lines`/`--alloc`/`--heap-live`/`--static`/`--prove`/`--asm`/`--against`/`--save`/`--compare`), `bandage 0.2.0` (`audit`), `blood-lint.json` (`lexicon`) | Hardware PMU counters in `std.perf` (`--hw` expansion across CI runners) |

### 10× North-Star Progression (Wave 37 → Wave 50)

| Dimension | Wave 37 (Parity) | Wave 40 (Speed-of-Light) | Wave 44 (Multi-Modal + Ecosystem) | Wave 50 (Cloud-Scale 2.0 GA) | Gain vs W37 |
|---|---:|---:|---:|---:|---:|
| **Single-Node OLAP Speed** | ≤1.0× DuckDB 2.0 | **2×–5× faster** than DuckDB | 2×–5× + DiskANN/PGQ/Raster/AI | **3×–8×** w/ HW accel + auto-tuning | **3–8× faster** |
| **Compute Scale** | 1 node (16 cores) | 1 node + NUMA (128 cores) | 16-node elastic + WASM browser | **64+ nodes (1,024+ vCPUs)** | **64× cores** |
| **Verified Dataset Scale** | TPC-H SF10–100 | SF100 / ClickBench 100M | TPC-H SF1000 / 10M vectors / 100M edges | **TPC-H SF10000 (10 TB), ClickBench 1B** | **10–100× data** |
| **Concurrent Clients** | ~100 local IPC | 2,000 PGWire + ADBC | 5,000 Flight SQL + PGWire + MVT | **10,000+ multi-tenant sessions** | **100× sessions** |
| **Verification Depth** | 10k SQLancer + `pkg/verify` | 50k SQLancer + Elle SI/SER | 100k SQLancer + 50k VOPR hrs | **250k+ SQLancer/nt, 1B fuzz/wk, 250k VOPR hrs, TLA+** | **25× rigor** |
| **Autonomous Swarm** | 6–8 tracks/wave | 10-agent scheduler + merge train | 15-agent self-bisecting train | **20-agent autonomous hill-climbing OS** | **3× velocity** |
| **OCI / Binary Footprint** | ~20–35 MiB Linux | ≤18 MiB multi-arch distroless | ≤6 MiB gz WASM32 + ≤22 MiB OCI | **≤25 MiB SLSA L3 zero-C++ OCI** | **~15× leaner** |

---

## Wave 38 — Compressed-Domain Execution, Branchless SIMD & Zero-Copy Arrow/ADBC/OCI

*Theme: Never decompress vectors unnecessarily, go branchless with `std.simd` (AVX2/NEON now, AVX-512/SVE co-design), and ship zero-copy Arrow C-ABI + ADBC 1.1 + distroless OCI + 10-agent Swarm OS v1.*

- **Horizon A (Engine — 7 tracks):**
  - `38A` Compressed `ColumnVector` ABI (`Bitpack`/`RLE`/`Dict`/`FSST2`/`ALP`/`ALPRD` + 64-bit `SelectionMask` + late materialization, `@derive(std.SoA)` metadata).
  - `38B` Compressed-domain filter, prefix/regex, and dictionary/RLE aggregation kernels (`≥35 GB/s/core`, each carrying `// Kernel:`/`Reference:`/`Test:` headers & `@budget(max_heap_allocs: 0)`).
  - `38C` Branchless `std.simd` kernels (two-`u8x32` + `boolx32.bitmask()`, SwissTable 64B probe, SIMD `wyhash`; AVX-512 `vpcompress` / `@multiversion` dispatch as co-design lands).
  - `38D` FSST2 & ALP/ALPRD streaming codecs + `38E` split-block SIMD Bloom & learned correlated zonemaps.
  - `38F` Encoding-propagating late-materialization optimizer + `38G` `blood bench` + `blood profile --static/--prove/--hw` micro-bench gate.
- **Horizon B (Platform — 5 tracks):**
  - `38H` Zero-copy Arrow C Data/Stream ABI (`adapters/arrow_abi`) + `38I` native **ADBC 1.1** cdylib driver (`bindings/adbc`).
  - `38J` Drop-in DuckDB/SQLite CLI REPL, formatters & live progress (`app/cli_*`).
  - `38K` Hermetic multi-arch (`amd64`/`arm64`) **≤18 MiB distroless OCI** with SLSA L2 provenance (`thorn/image.js`).
  - `38L` **Swarm OS v1**: `baselines/schema.json`, `waves/wave-NN.json` disjoint-lease DAG scheduler & shared Git/Thorn worktree pool (`tools/xtask/wave_sched.blood`).
- **Exit Gate:** **≥2.0×** faster than DuckDB 2.0.1 on ClickBench 10M & TPC-H SF10 scan/filter/agg; 100% Apache Arrow `adbc_validation` (0 bytes copied); ≤18 MiB reproducible OCI; 10 conflict-free worktrees provisioned in <5s.

### Post-Wave 38 Ecosystem Modularization (Low-Churn Phased Execution)

*Executed sequentially after Wave 38 lands on `main`, keeping `blood-data` and `blood-sql` as cohesive multi-package monorepos to minimize repo churn:*

- **Phase 1 — Stdlib & Internal Deduplication (Net Negative LOC):**
  - Replace `engine/sql/parquet/brotli_*.blood` with official `brotli` (`source: .Blood`) inside `blood-data/pkg/formats` (-1,000 LOC).
  - Delete duplicate `blood-data/pkg/formats/arrow_ipc.blood` in favor of official `arrow` (`source: .Blood`) (-1,300 LOC).
  - Migrate `blood-inet` → official `trie` CIDR (`Ipv4Net`/`Ipv6Net`), align `simd_bloom` with `sketch.Bloom`, delegate low-level CSV lexing to official `csv`, and replace bespoke `app/s3sim*` with `adonm/blood-floci/pkg/s3`.
- **Phase 2 — Community Convergence & Upstream PRs:**
  - Reconcile `blood-hnsw` ↔ `superintelligenceco/hnsw` and evaluate `elcoosp/glotte` for CLDR/UCA collation.
  - Upstream GDAL/OGR/CRS improvements into `opengeos/terrio-blood` + `opengeos/terrio-crs-blood` and thin `blood-geo` + `app/gdal_*`.
  - Upstream PRs to `anomalyco/blood` for `arrow` (C Data/Stream Interface), `sketch` (SIMD batch probe), and `parquet` (Brotli/stats).
- **Phase 3 — Cohesive Monorepo Extraction:**
  - Split `object_store` (VFS + DP range coalescer + singleflight + virtual archives + HTTP/S3/MemFs) out of `blood-data/pkg/s3fifo` + `app/host_vfs*`.
  - Consolidate generic `codecs` (ALP/ALPRD/FSST2/compressed vectors/SwissTable), `parquet`, `avro`, `iceberg`, `delta`, and `ducklake` inside `blood-data`, and `pgwire`/`slt` inside `blood-sql`, leaving DuckBlood focused on query planning, vectorized/compressed execution, and thin bindings.

---

## Wave 39 — `io_uring` Swizzled Buffer Pool, Vortex/Lance/BtrBlocks2, PGWire v3 & Polyglot Drivers

*Theme: Saturate PCIe Gen4/5 NVMe via `std.sys.Uring` (with `std.sys.Poll` fallback), adopt post-Parquet formats, and unlock the entire BI & polyglot application ecosystem.*

- **Horizon A (Engine — 7 tracks):**
  - `39A` Zero-`unsafe` LeanStore/Umbra swizzled buffer pool (`engine/buffer`: 64-bit tagged `PageRef`, optimistic `VersionLock`, `CachePadded` epoch counters, linear `PageGuard`, `blood profile --prove`-checked slot bounds).
  - `39B` Async NVMe engine built on `std.sys.Uring.open` + `std.sys.Poll` fallback + `std.sys.caps_snapshot()` + `std.os.SyncMode.{Stable, Ordered}` (adopting `O_DIRECT`/`READ_FIXED`/`SQPOLL` as Blood extends `Uring`) + `SimNvme` VOPR fault injector + **Skarve-inspired fail-closed remote object-store I/O**: DP optimal byte-range coalescing (≤8 MiB window, zero unselected-gap reads across protected boundaries), strong `ETag`/`If-Match` + post-query generation verification (`fused_open`) with reader quarantine on remote mutation, per-query I/O & working-memory admission budgets, and zero credential leakage outside `blood-aws`.
  - `39C` BtrBlocks2 cascading `.db` v2.1 format + `39D` native **Vortex** reader/writer + `39E` native **Lance v2** & **Parquet v3** reader/writer.
  - `39F` NUMA-aware morsel scheduler & L3-local work stealing + **bounded-memory exact order statistics** (order-preserving `f64→u64` radix-bucket multi-pass pruning with row-group min/max tile skipping and IEEE-754 interval-certified rational fallback for exact out-of-core `MEDIAN`/`QUANTILE_DISC`) + `39G` async linear spill v2 & storage crash `pkg/verify` VOPR.
- **Horizon B (Platform — 5 tracks):**
  - `39H` Pure-Blood **PostgreSQL Wire Protocol v3** server (`--serve-pg :5432`: Extended Query, portals, `COPY IN/OUT` binary, SCRAM-SHA-256 + TLS 1.3, `pg_catalog` introspection).
  - `39I` Native **Python wheel** (`duckblood` DB-API 2.0 + zero-copy PyArrow/Polars/Pandas replacement scans + zero-dependency `ctypes` typed `memoryview` C-ABI path).
  - `39J` Native **Rust** (`duckblood-rs` + `arrow-rs`), **Go** (embedded C-ABI + ADBC), and **Node/Bun** (`koffi` async FFI / N-API) bindings + automated **OSS publication hygiene audit** (0 private URLs/secrets/paths).
  - `39K` Live BI compatibility CI (`psql`, `psycopg3`, `pgjdbc`, `psqlODBC`, Superset, Metabase, Grafana, Tableau traces).
  - `39L` Overnight `xtask sqlancer` daemon (**≥50k queries/night** across TLP/NoREC/DQP/CERT/PQS + `std.Tape` delta-shrinking) + **SOTA benchmark rigor** (paired within-runner medians, 95% bootstrap CIs, peak RSS, separate 1-core vs multi-core leaderboards, metered 0 ms vs 35 ms WAN RTT HTTP benchmarks, and mandatory adversarial "where we lose" audit).
- **Exit Gate:** **≥12 GB/s** single-NVMe scan; **≥2.5×** faster out-of-core TPC-H SF100 (16 GB cap); ≥92% multi-socket NUMA scaling; ≥2,000 concurrent PGWire sessions at <150 MiB RSS; 100% BI smoke matrix; 7 green overnight SQLancer runs.

---

## Wave 40 — 2-Tier Adaptive JIT, WCOJ, DBSP IVM, Arrow Flight SQL, WASM32 Browser & VOPR + Elle

*Theme: Break 2×–5× single-node superiority over DuckDB C++, launch Arrow Flight SQL & zero-install WASM32 browser analytics, and prove transactional correctness with `pkg/verify` VOPR + Elle.*

- **Horizon A (Engine — 8 tracks):**
  - `40A` Tier-1 baseline pipeline JIT (`engine/jit/tier1`, **<0.8 ms** compile latency) + `40B` async Tier-2 LLVM ORC-JIT with morsel-boundary OSR (Blood co-design).
  - `40C` Runtime cardinality feedback & mid-query plan re-optimization (dynamic join reorder & broadcast↔partitioned switch).
  - `40D` **WCOJ / Free Join** (`engine/wcoj`) for cyclic/triangle/clique queries (10×–100× over binary joins).
  - `40E` Cost-based persistent secondary indexes (covering/partial/expression ART) + `40F` **DBSP Incremental Materialized Views (`engine/ivm`)** (<5 ms refresh on 10k-row deltas).
  - `40G` Fused regex/JSON/expression JIT + `40H` TPC-H SF100 / ClickBench 100M / JOB / LSQB proof suite.
- **Horizon B (Platform — 6 tracks):**
  - `40I` Pure-Blood **Arrow Flight SQL** (`adapters/flight_sql`, gRPC + HTTP/2 streaming, prepared statements, partitioned tickets).
  - `40J` **WASM32 Browser + WASI target** (`bindings/wasm`: ≤6 MiB gzipped, SIMD128, OPFS persistent storage, HTTP Range `ObjectCache`, designed for Blood's single-threaded cooperative `Tasks` with `width() == 1` + non-blocking `try_recv`).
  - `40K` `dbt-duckblood` & `sqlmesh` adapters + `40L` `duckblood lsp` (SQL language server + interactive EXPLAIN flamegraph).
  - `40M` **VOPR + Jepsen Elle** (`sim/vopr`, `sim/elle` built on `std.tasks.Tasks.Deterministic`, `SimClock`, and `pkg/verify` `linearizable` / `Model<S, A>` verifying Snapshot Isolation / Serializable MVCC, WAL crashes, and DuckLake CAS commits).
  - `40N` **Swarm OS v2**: speculative rolling merge train + automated `xtask bench-gate` bisect/revert + `bandage audit` CI enforcement.
- **Exit Gate:** **2×–5× faster** than DuckDB 2.0.1 across TPC-H SF100, ClickBench 100M, JOB, and LSQB; ≥10 GB/s Flight SQL streaming; WASM32 <6 MiB gz running 1M-row Parquet in Chrome/Firefox/Safari; **10,000+ VOPR hours & 0 Elle anomalies**.

---

## Wave 41 — DiskANN & Hybrid Vector Search + Distributed Shuffle Prototype

*Theme: Scale vector search to 10M+ embeddings on NVMe and prove 4–16 node distributed query execution over pure-Blood QUIC/Arrow exchange.*

- **Horizon A (Multi-Modal — 5 tracks):** DiskANN Vamana SSD graph + PQ/SQ8/Binary quantization (`blood-hnsw`), pre/post/ACORN filtered ANN, Reciprocal Rank Fusion (RRF) hybrid BM25 + dense + sparse vector search, and cost-based `VECTOR_INDEX_SCAN`.
- **Horizon B (Distributed — 5 tracks):** `engine/exec/exchange_spi` pure-Blood **QUIC/HTTP3 Arrow shuffle**, Coordinator + Worker (`cluster/coord`, `cluster/worker`) stage scheduler with adaptive broadcast vs hash-partitioned exchange, **deterministic compensated partial accumulators** (`i128` / Knuth TwoSum + checksummed canonical arrival-order- and thread-count-invariant merges), dynamic stage-level fault retry, and 4–16 node TPC-H SF1000 smoke cluster.
- **Exit Gate:** **≥95% Recall@10** at **<10 ms p99** on 10M 768-d vectors (<4 GiB RAM); 16-node cluster achieves **≥12× linear scaling** on TPC-H SF1000 with **0 wrong results** under killed-worker fault injection.

---

## Wave 42 — Native Graph Analytics (`SQL:PGQ`) + Cooperative S3-FIFO Cache Ring & Elastic Autoscaling

*Theme: Make graph queries first-class SQL over CSR storage and turn a cluster's NVMe/RAM into one coherent, consistent-hashed S3-FIFO object cache.*

- **Horizon A (Graph — 4 tracks):** Compressed Sparse Row (`CSR`) columnar graph store + `SQL:PGQ` (`CREATE PROPERTY GRAPH`, `GRAPH_TABLE (MATCH ...)`, shortest-path BFS/Dijkstra, PageRank, Louvain, WCC/SCC) integrated with WCOJ.
- **Horizon B (Cloud Cluster — 5 tracks):** Rendezvous-hashed **cooperative S3-FIFO cache ring** (1-hop peer fetch over QUIC eliminating duplicate S3 GETs), locality-aware morsel routing, K8s/Nomad elastic worker autoscaling, and 16-node ClickBench 1B / TPC-H SF1000 benchmark gate.
- **Exit Gate:** **≥5× faster** than Neo4j/Kuzu on LDBC SNB SF100; **≥85% S3 GET reduction** across 16-node warm cache ring; zero query failures across live worker scale-up/scale-down.

---

## Wave 43 — Next-Gen Geospatial (3D/Z/M, H3/S2, COG Raster, Live MVT/PMTiles) + Unified Lakehouse Control Plane I

*Theme: Unify 3D vector, raster, tile serving, and geospatial lakehouse indexing alongside a pure-Blood multi-engine Catalog Server.*

- **Horizon A (Spatial — 5 tracks):**
  - Full 3D/Z/M geometry & geodesic `GEOGRAPHY` with **fail-closed explicit CRS contracts** (no silent implicit reprojection).
  - Native **H3** + **S2** hierarchical indexing.
  - **Exact Fractional COG Raster & Zonal Statistics (`ST_Raster*`, `ST_ZonalStats`, inspired by `FlorentCf/skarve`):** exact planar cell-intersection coverage with automatic rational fallback on thin/subpixel polygons + opt-in $2\times 2$ affine pullback for rotated/sheared grids; **physical-tile-grouped shared-scan batching (`cleave` pattern)** decoding each raster tile once across thousands of polygons in bounded RSS; optional **lossless hierarchical tile-summary snapshots** (`sum`/`support`/`min`/`max`/`count`, `byte_delta_v1` predictor, selectable `band` vs `row_group_v1` layouts, 16-ulp exterior+hole interior rectangle certificates for $O(1)$ interior-tile reduction and order-statistic quantile pruning).
  - Live **MVT** & **PMTiles v3** tile server (`--serve-tiles`).
  - **GeoParquet 2.0 + Iceberg v3 Geometry** native pushdown with sync `ChunkReader` row-group/page bounding-box outline pruning.
- **Horizon B (Control Plane — 5 tracks):** Pure-Blood **Unified Catalog Server (`controlplane/catalog_srv`)** speaking **Iceberg REST v2/v3**, **DuckLake REST**, and **Unity/Delta REST** simultaneously over pluggable Postgres/SQLite/Raft metadata, with atomic multi-table transactions and branch/tag zero-copy cloning.
- **Exit Gate:** Sub-15 ms p99 live MVT tile serving over 100M+ GeoParquet/COG features; unified catalog passes official Iceberg REST TCK + DuckLake REST + Delta UniForm interoperability suites.

---

## Wave 44 — In-Engine Pure-Blood AI/ML (GGUF/ONNX) & Sandboxed WASM UDFs + Delta 4.0 UniForm & Federation

*Theme: Run local embeddings, LLM/ONNX inference, and polyglot WASM UDFs inside SQL pipelines with zero Python/C++ runtime, while federating across external lakehouses and databases.*

- **Horizon A (AI & Extensibility — 5 tracks):** Pure-Blood quantized **GGUF / ONNX** tensor runtime (`blood-ml`: `AI_EMBED()`, `AI_CLASSIFY()`, `AI_EXTRACT()`, `AI_COMPLETE()` batched per vector chunk) + pure-Blood **sandboxed WASM UDF/UDAF/TVF runtime (`blood-wasm`)** with deterministic fuel & memory caps.
- **Horizon B (Federation & Ecosystem — 5 tracks):** **Delta Lake 4.0** full R/W + **UniForm** cross-metadata sync (Iceberg ↔ Delta ↔ DuckLake), live zero-copy federation pushdown (PostgreSQL, MySQL, ClickHouse, BigQuery, Snowflake), and production-ready PyPI/npm/crates.io/Go/Homebrew distribution channels.
- **Exit Gate:** Batched `AI_EMBED` + DiskANN hybrid SQL pipeline at **≥1,000 docs/sec/node** with zero external processes; WASM UDFs run untrusted Rust/C/TS code at ≥50% native speed with provable memory/fuel isolation; 100% UniForm cross-reader parity.

---

## Wave 45 — Continuous Streaming & Sub-Second OLAP HTAP Unification + Multi-Tenant Governance I

*Theme: Bridge real-time streaming ingestion (Kafka/Redpanda/CDC) directly into DBSP materialized views and lakehouse tables with sub-second freshness and enterprise RBAC/audit.*

- **Horizon A (Streaming HTAP — 5 tracks):** Pure-Blood **Kafka/Redpanda wire + Debezium/PG Logical CDC** connectors, append-only Delta/WAL micro-batch lakehouse writer with **<500 ms end-to-end query freshness**, continuous **DBSP streaming views**, and exactly-once watermark checkpoints.
- **Horizon B (Security & Governance — 4 tracks):** Row-Level Security (**RLS**), column masking, fine-grained **RBAC/ABAC** (`security/policy`), envelope encryption with KMS/Vault integration (`security/kms`, auditing/hardening TLS/crypto stack), and tamper-evident SQL audit logs.
- **Exit Gate:** **≥1M events/sec/node** ingested & queryable in <500 ms with exactly-once recovery under VOPR broker/worker crashes; 100% RLS/masking policy enforcement verified across SQL, Flight SQL, PGWire, and Catalog APIs.

---

## Wave 46 — Autonomous Physical Design & Workload-Driven Self-Tuning

*Theme: Eliminate manual database tuning — the engine continuously observes query plans and autonomously optimizes sort orders, Z-order/Hilbert clustering, compaction, stats, and materialized views.*

- **Horizon A/B Tracks (6 parallel):** Telemetry-driven `engine/autonomy` advisor; autonomous background **Hilbert/Z-order clustering & small-file compaction** for DuckLake/Iceberg/Delta; automatic **learned multi-column statistics & secondary ART index** lifecycle; automatic **DBSP materialized view** recommendation & maintenance; self-tuning memory/spill/cache ratios.
- **Exit Gate:** Autonomous optimization cuts p95 latency **≥3×** and S3 scan bytes **≥70%** on shifting TPC-H + ClickBench + Geo workloads with zero DBA intervention and bounded (<10%) background CPU budget.

---

## Wave 47 — Autonomous Hot/Warm/Cold Multi-Tier Storage & Adaptive QUIC Cloud Data Plane

*Theme: Seamless NVMe → Local Cluster Cache Ring → S3/R2/GCS/Azure object storage tiering with predictive prefetching and cross-AZ egress minimization.*

- **Horizon A/B Tracks (6 parallel):** `engine/tiering` policy engine (age/heat-based hot NVMe ↔ warm ring ↔ cold Glacier/Parquet/Vortex lifecycle), predictive sequential/partition prefetching over adaptive **QUIC** multipath streams, cross-AZ topology-aware cache routing, and zero-downtime compaction/GC across 10 TB+ tables.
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