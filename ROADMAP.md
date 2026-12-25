# DuckBlood Roadmap

DuckBlood is a 100% pure-Blood vectorized SQL OLAP, geospatial (`gpio` / GDAL / GeoParquet 2.0), and object-caching (`pgvs3`-inspired S3-FIFO + NVMe) engine targeting full DuckDB SQL parity and competitive single-node & cloud-storage OLAP performance.

---

## Wave 23 (In Progress — `feat/v0.26-wave23`)

Target: **4,200+ / 6,156** upstream DuckDB SQLLogicTest files passing, **<5 timeouts**, and multi-× speedups on remaining flat OLAP microbenchmarks.

- **Track A — Storage Corrupt `.db`, WAL & RowID**: Raw DuckDB binary `.db` storage/compression segment inspection & corruption validation (`storage/compression` 103/112 near-misses), `storage/wal` replay/invalidation near-misses, storage timeouts, and monotonic `rowid` delete tracking (`runtime_in_filter_complete_build.test`).
- **Track B — Perfect Hash Join & HashAgg/Window Perf**: Direct-array & bitmap perfect hash join kernels + `PhysicalOperator` logging (`duckdb_logs_parsed`), shared `(PARTITION BY, ORDER BY)` sort across sibling window functions, and unboxed/dense `HashAgg` i64 optimization.
- **Track C — Parquet, CSV & JSON Strictness / I/O Timeouts**: High-yield near-misses in `copy/parquet` (78), `copy/csv` (61), and `json` (39) plus compressed CSV/JSON frame/block timeouts.
- **Track D — Timeout Elimination & Optimizer**: Clear remaining optimizer, CTE, Top-N, and `sql_export` timeouts plus `window_fusion_compatible.test` and zonemap/CTE/subquery near-misses.
- **Track E — List Lambdas, Aggregates & Strict Types**: List lambda struct/aggregate typing, `DECIMAL`/`HUGEINT`/`UNSIGNED`/`STRUCT`/`VARIANT` strictness, and remaining expression/type timeouts.

---

## Wave 24 — Adaptive Execution & Kernel Speed

Inspired by lessons from [`nicosuave/iceblood`](https://github.com/nicosuave/iceblood) and modern OLAP engines (DuckDB, ClickHouse, Umbra, Velox), adapted to DuckBlood's pure-Blood vectorized & S3-FIFO architecture:

1. **Toggleable Optimization Shortcuts (`--without NAME`) + Differential Equivalence Suite** *(foundation landed in `engine/core/shortcuts.blood` + `app/main.blood`)*
   - Gate every pruning, rewrite, and fast-path kernel behind `engine_core.shortcut_enabled(settings, "<name>")` (`runtime_filters`, `selvec_expr`, `case_filter`, `perfect_hash_join`, `topn_stream`, `ie_join`, `parallel_scan`, `shared_window_sort`, `late_mat`, `morsel_relay`, `top_key_filter`).
   - Add automated differential tests asserting identical query results with each shortcut enabled vs disabled (`--without`).
2. **Adaptive Stage-at-a-Time Join Planning & Scan-Embedded Runtime Filters**
   - Execute the smallest filtered dimension table first, feed its **actual surviving row count and exact key set** directly into the next table's Parquet/CSV/S3 scan as a runtime filter, drop key-only single-column dimension tables from the join when the scan applies their unique keys exactly, and choose build/probe sides from post-filter row counts.
3. **Late Materialization + Decompressed Page Cache (`ObjectCache` Tier)**
   - Evaluate selective predicates, runtime join filters, delete bitmaps, and top-N thresholds inside the scan *before* fetching/decompressing payload columns.
   - Cache decompressed Parquet pages under the existing S3-FIFO memory budget and allow idle workers to speculatively decompress upcoming pages ahead of decoders.
4. **Dynamic Mid-Flight Morsel Splitting (Work-Stealing)**
   - When fewer row groups remain than workers—or a skewed/fan-out join keeps one worker busy >2 ms while peers sit idle—split remaining row-group batches mid-flight and hand slices to idle workers.
5. **High-Value Aggregate & Top-N Rewrites**
   - **Shared `CASE` → `FILTER` aggregate rewrite**: Rewrite `agg(CASE WHEN c THEN x [ELSE NULL] END)` to `agg(x) FILTER (WHERE c)` (preserving `ELSE` non-null and fallible-`THEN` safeguards) and evaluate identical `FILTER` predicates **once per chunk** across multiple aggregates.
   - **Cross-join `TOP_KEY_FILTER` bound pushdown**: Tighten a shared running top-N key threshold across workers from post-join surviving rows and push it down through inner/left joins to the scan.
6. **Blood Kernel & Allocator Engineering Standards**
   - Annotate tiny inner-loop helpers with `@inline(always)` (since plain `@inline` is only an LLVM hint) and verify instruction counts on single-worker runs via `just profile-callgrind`.
   - Enforce zero accidental copies in execution hot paths (`if move x is .Some(v)`, `match move`, `std.mem.take`, `get_view` instead of `.clone()` or copy-binding).
   - Benchmark & adopt optional Linux `GLIBC_TUNABLES` 2 MiB THP + `top_pad=64M` / `mmap_threshold=32M` tuning for batch CLI workloads (`just perf-bench-thp`), kept off in `--serve` mode so `malloc_trim` returns RAM.
   - Use Blood `std.sim` deterministic virtual clock/network tests for S3/HTTP retry, stall, and timeout logic without wall-clock sleeps.

---

## Wave 25 — Package Decomposition, Lakehouse & Ecosystem

1. **Monolith Package Decomposition**
   - Continue extracting focused 200–800 line modules and sub-packages out of `engine/expr/expr_eval.blood`, `engine/sql/exec_opt_storage.blood`, `engine/sql/catalog_tvfs.blood`, and `engine/sql/exec_explain.blood` ("one enum, its cases, and its tests together, with thin hook lines") for faster incremental `blood test` cycles and conflict-free parallel workstreams.
2. **Deterministic Local Simulated S3 Server (`s3sim`-style)**
   - Add a repeatable local latency-injected S3/HTTP server (configurable TTFB, bandwidth, request/byte counters) alongside `app/http_range_server.blood` for cold object-storage TPC-H / GeoParquet / S3-FIFO benchmarks without external containers.
3. **Iceberg Table Maintenance & Puffin Statistics**
   - Implement Iceberg Puffin Theta-sketch NDV statistics (`compute_table_stats`) feeding join cardinality estimates, plus `CALL system.maintenance_report(...)`, `rewrite_data_files`, `rewrite_manifests`, `expire_snapshots`, `remove_orphan_files`, and `convert_equality_deletes`.
4. **Clients, Observability & Targets**
   - Native C-ABI ADBC shared library (`bindings/adbc`) alongside existing Chargewire 1.0 + Quack v3 servers, C-ABI v2, and pure-Go `database/sql` driver.
   - Structured statement/stage tracing (`engine/trace` + OpenTelemetry OTLP export) and read-only WebAssembly (`wasm32`) browser build.
