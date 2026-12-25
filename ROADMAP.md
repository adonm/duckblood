# DuckBlood Roadmap

DuckBlood is a 100% pure-Blood vectorized SQL OLAP, geospatial (`gpio` / GDAL / GeoParquet 2.0), and object-caching (`pgvs3`-inspired S3-FIFO + NVMe) engine targeting full DuckDB SQL parity and competitive single-node & cloud-storage OLAP performance.

---

## Wave 23 (Completed — `0.26.0`, `feat/v0.26-wave23`)

Achieved **4,222 / 6,156** upstream DuckDB SQLLogicTest files passing (**+245 files**, **0 regressions**, **0 crashes**), **135,816 / 141,553 (95.95%)** assertions (+1,217), **8 timeouts** (down from 23; full sweep 151.5s → **118.9s**), and paired 5-round THP speedups of **1.48×** Window (`ROW_NUMBER` + running `SUM`), **1.47×** high-cardinality `i64` `HashAgg`, **1.22×** Top-N `ORDER BY LIMIT`, and **1.11×** selective `HashJoin`:

- **Track A — Storage Corrupt `.db`, WAL & RowID** (`storage_w23.blood`): DuckDB binary `.db` header/metadata/compression segment & `NumericStats` bounds corruption validator, WAL replay/invalidation & clean restart checkpoint-on-close handling, and monotonic `rowid` delete tracking.
- **Track B — Perfect Hash Join & HashAgg/Window Perf**: Direct-array & bitmap perfect hash join kernels + `PhysicalOperator` logging (`duckdb_logs_parsed`), CSR shared-sort window fast path, and unboxed dense `HashAgg` `i64` open-addressing kernel.
- **Track C — Parquet, CSV & JSON Strictness / I/O Timeouts**: +48 passing files across `copy/parquet`, `copy/csv`, and `json`, plus parallel compressed CSV/JSON frame/block scanning.
- **Track D — Timeout Elimination & Optimizer** (`opt_w23.blood`): Expression-key hash join, vectorized temporal projections, `QUALIFY` Top-K & window fusion, filter pushdown, recursive CTE early limits, and optimizer conformance.
- **Track E — List Lambdas, Aggregates & Strict Types** (`types_w23.blood`): +52 passing files covering list lambda struct/aggregate typing, `DECIMAL`/`HUGEINT`/`UNSIGNED`/`STRUCT`/`VARIANT` strictness, pure-const cast type preservation, and iterative expression depth guarding.
- **Toolchain & Hygiene**: Upgraded to Blood `0.0.23`, fixed Parquet NaN bounds pruning override (`exec.blood`), and added file-targeted per-package test runner (`scripts/unit-tests.sh`).

---

## Wave 24 — Core Speed, Adaptive Execution & Adversarial Correctness (`feat/v0.27-wave24`)

Synthesizes the highest-leverage architecture, correctness, and performance lessons from peer pure-Blood SQL engines ([`pauldix/blood_sql`](https://pauldix.github.io/blood_sql/), [`nicosuave/iceblood`](https://github.com/nicosuave/iceblood), [`ParableTyler/datatransfusion`](https://github.com/ParableTyler/datatransfusion) + [`bloodyarrow`](https://github.com/ParableTyler/bloodyarrow)) and DuckDB/ClickHouse/Velox/Umbra:

### Track A — Toggleable Shortcuts, Adversarial Correctness & Fuzzing
1. **Complete `--without NAME` Gating & Differential Equivalence Suite** (`engine/core/shortcuts.blood`, `engine/sql/shortcuts_diff_tests.blood`)
   - Gate every pruning, rewrite, and fast-path kernel behind `engine_core.shortcut_enabled(settings, "<name>")`: `runtime_filters`, `selvec_expr`, `case_filter`, `perfect_hash_join`, `topn_stream`, `ie_join`, `parallel_scan`, `shared_window_sort`, `late_mat`, `morsel_relay`, `top_key_filter`, `dense_agg`, `radix_sort`, `key_runs`.
   - Require bit-identical results with every shortcut individually disabled (`--without NAME`) and `--without all`.
2. **Weak Hash-Tag Adversarial Mode (`SET duckblood_weak_hash_tags = true` / `--weak-hash-tags`)**
   - Truncates hash-table tags/buckets to 4 bits (16 buckets) so collisions happen constantly, verifying no hash join, hash aggregate, or `DISTINCT` ever mistakes a hash/tag match for key equality.
3. **Large-Scale Differential Testing vs DuckDB (`scripts/diff-large.py`)**
   - Multi-hundred-thousand to 3M-row randomized queries comparing DuckBlood vs DuckDB across joins, `GROUP BY`, `DISTINCT`, `UNION`, recursive CTEs, decimals, IEEE-754 floats (`-0.0`, `NaN`), and sorted multi-input merges.
4. **Hostile / Damaged File Fuzzing & Live File Replacement (`scripts/fuzz-damage.py`, `scripts/test-replaced.py`)**
   - Mutate Parquet/CSV/JSON/DuckDB files (bit flips, truncations, extreme metadata counts) and assert clean SQL errors (never trap/OOM/hang).
   - Replace/rename files externally between queries in one session to verify cached footers/stats never return stale or mixed-version results.
5. **Deterministic `std.sim` Fault Tests & Cache/WAL Invariant Property Tests**
   - Test S3/HTTP retries, stalls, and timeouts with Blood's virtual clock/network (zero sleeps), plus exact byte-accounting and eviction invariants for the S3-FIFO + decompressed page cache.

### Track B — Adaptive Stage Execution, Scan-Embedded Filters & Late Materialization
1. **Adaptive Stage-at-a-Time Join Planning & Scan-Embedded Runtime Filters**
   - Execute the smallest filtered dimension table first, feed its **actual surviving row count and exact key set** directly into downstream table/Parquet/CSV scans as a runtime filter, drop key-only unique dimension tables when the scan applies their exact keys, and pick build/probe sides from post-filter counts.
2. **Cross-Join `TOP_KEY_FILTER` Running Bound Pushdown**
   - Maintain a shared top-N key bound updated from post-join surviving rows and push it down through inner/left joins to the scan (preserving tie semantics, `NULLS FIRST`/`LAST`, and total order).
3. **Late Materialization, Dictionary-Code Filtering & Decompressed Page Cache**
   - Evaluate selective predicates, runtime join filters, delete bitmaps, and top-N thresholds before materializing payload columns.
   - Evaluate predicates on dictionary-encoded strings once per dictionary entry instead of per row.
   - Add a decompressed Parquet page cache tier coordinated under the S3-FIFO memory budget.

### Track C — High-Throughput Execution Kernels (Agg, Join, Sort, Morsel Work-Stealing)
1. **Shared `CASE` → `FILTER` Aggregate Rewrite**
   - Rewrite `agg(CASE WHEN c THEN x [ELSE NULL] END)` to `agg(x) FILTER (WHERE c)` (preserving non-null `ELSE` and fallible-`THEN` safeguards) and evaluate identical `FILTER` clauses **once per chunk** across sibling aggregates.
2. **Unified Adaptive HashAgg (`key_runs` + Cardinality Pre-Sizing + Single-Row Fast Path)**
   - Collapse adjacent equal-key runs (`key_runs`) before probing the hash table.
   - Estimate cardinality growth to pre-size hash tables and switch early to partitioned aggregation on low repeat rates; fast-path unique-hash single-row groups.
3. **Row-Major Build-Side Join Payload Packing & Sample-Partitioned 64-Bit Radix Sort**
   - Pack narrow build-side payloads row-major for high-fanout hash joins (1 cache miss per match instead of 1 per column).
   - Implement sample-partitioned 64-bit prefix radix sort (`ORDER BY` on `i64`/timestamps/short strings) so workers sort disjoint ranges with zero final merge.
4. **Dynamic Mid-Flight Morsel Splitting (Work-Stealing)**
   - Split remaining row-group/table batches mid-flight and hand slices to idle workers when fewer row groups remain than workers or skewed work keeps one worker busy while peers idle.

### Track D — Blood Kernel Hygiene, `Datum`/Slice Autovectorization, Memory Pool & Benchmarking
1. **Zero-Copy Hot Paths & Slice Autovectorization (`docs/blood-notes.md`)**
   - Pre-size output `Vec` buffers and write through `mut [T]` slices (avoiding per-row `push` in tight loops), annotate tiny inner-loop helpers `@inline(always)`, eliminate accidental `.clone()` / copy-bindings, and use zero-copy `Datum` (`Scalar | Column | Input(i)`) representations in vectorized expression eval.
2. **Unified `MemoryPool` Governor**
   - Coordinate S3-FIFO block cache, decompressed page cache, and operator budgets (`HashAgg`, `HashJoin`, `Sort`, `Window`) under `memory_limit`: shrink caches first under pressure, then spill operators cleanly to temp disk.
3. **Batch CLI THP Tuning & Pinned-Core A/B Benchmarks**
   - Add optional Linux `GLIBC_TUNABLES` 2 MiB THP + `top_pad=64M` / `mmap_threshold=32M` helper for batch CLI runs (off in `--serve` mode so `malloc_trim` releases RAM).
   - Upgrade `scripts/perf-bench.py` with `taskset` core pinning, and add `scripts/bench-versus.py` for multi-round pinned-core A/B + DuckDB comparisons (time, CPU time, peak RSS, and result verification).

### Track E — Maintainability, Monolith Decomposition & Local `s3sim`
1. **File-Targeted Test Runner & Engineering Standards**
   - `scripts/unit-tests.sh` wired into `just test` (eliminates Blood `0.0.23` workspace-wide OOM) and `docs/blood-notes.md` (<1,500-line file rule, flat type graphs, compiler workarounds).
2. **Monolith Decomposition & Canonical `PhysicalPlan` Unification**
   - Begin extracting focused <1,500-line modules out of the largest mega-files (`expr_eval.blood` 21.6k, `exec_explain.blood` 18.1k, `dml_ext.blood` 17.7k, `catalog_tvfs.blood` 15.9k, `builtins_ext.blood` 15.2k, `strict_types.blood` 14.8k, `exec_opt_storage.blood` 14.2k, `exec.blood` 14.1k) and route `EXPLAIN` through canonical physical plan metadata to eliminate explain/execution drift.
3. **Deterministic Local Simulated S3 Server (`s3sim` mode)**
   - Extend `app/http_range_server.blood` with configurable TTFB latency, bandwidth throttling, and per-run request/byte counters for repeatable cold object-storage benchmarks without external containers.

---

## Wave 25 — Full Package DAG, Lakehouse Maintenance & Ecosystem

1. **Full Layered Package Split (`col -> expr -> plan -> opt -> phys -> exec -> engine`)**
   - Complete splitting `engine/sql` and `engine/expr` into strict DAG packages with every file <1,500 lines and zero recursive `Plan`/`Expr` type cycles, making `blood check`/`blood test` fast and incremental.
2. **Iceberg Table Maintenance & Puffin Statistics**
   - Implement Iceberg Puffin Theta-sketch NDV statistics (`compute_table_stats`) feeding join cardinality estimates, plus `CALL system.maintenance_report(...)`, `rewrite_data_files`, `rewrite_manifests`, `expire_snapshots`, `remove_orphan_files`, and `convert_equality_deletes`.
3. **Clients, Observability & Targets**
   - Native C-ABI ADBC shared library (`bindings/adbc`) alongside Chargewire 1.0 + Quack v3 servers, C-ABI v2, and pure-Go `database/sql` driver.
   - Structured statement/stage tracing (`engine/trace` + OpenTelemetry OTLP export) and read-only WebAssembly (`wasm32`) browser build.
