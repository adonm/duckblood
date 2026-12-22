# DuckBlood Architecture

DuckBlood translates DuckDB's vectorized columnar analytical engine into **100% pure, zero-`unsafe` Blood (`v0.0.19`)**, pairing it with an object-caching and archive virtual-folder data plane modeled after [`pgvs3`](https://github.com/adonm/pgvs3).

---

## 1. Core Architectural Invariants

1. **Zero `unsafe` & zero FFI across the entire engine (`pkg/*`)**:
   - No raw pointers, no C/C++ bindings, no external runtime libraries beyond `libc.so.6`.
   - Side effects flow strictly through capability-typed Blood services (`duckblood.vfs.ObjectStore`, `std.sys.Clock`, `std.tasks.Tasks`).
2. **Flat arenas and pay-for-what-you-use columnar storage**:
   - SQL AST nodes live in flat `Vec` arenas (`AstArena { exprs, queries, table_refs }`) indexed by `@derive(Copy)` `u32` handles — zero reference counting, zero pointer cycles.
   - `ColumnVector` stores typed contiguous `Vec` lanes (`ints`, `floats`, `bools`, `strs`, `blobs`) where empty `Vec`s allocate 0 heap bytes, giving direct slice access to `std.simd` kernels without enum dispatch in hot loops.
3. **Zero-authority immutable object caching (from `pgvs3`)**:
   - Every cached block is addressed by `(uri_hash, etag_hash, block_idx)` (with `block_idx = -1` for small whole-file fast-path entries).
   - Because `etag_hash` changes whenever an object is updated at origin, stale bytes can never be served and workers never need a distributed invalidation bus.
4. **Deterministic offline verification**:
   - `duckblood.vfs.ObjectStore.Memory` records exact `HEAD`, `RANGE`, `GET`, and origin byte counts, allowing tests and benchmarks to assert exact I/O savings and zero-origin-read cache hits without sockets or temp files.

---

## 2. `pgvs3`-Inspired Object Caching Data Plane (`pkg/objcache`)

### Sharded 16-Way S3-FIFO (`s3fifo.blood`)
Standard LRU caches suffer catastrophic cache thrashing when an analytical query runs a sequential scan over a large cold table alongside hot dashboards or Parquet footers.

DuckBlood implements **S3-FIFO** (`Yang et al., SOSP '23`, matching `pgvs3/internal/store/blockcache.go`):
- **16 independent shards** wrapped in `std.sync.CachePadded<std.sync.Mutex<S3FifoShard>>` (each on its own 128-byte cache line) routed by 64-bit multiplicative avalanche hashing.
- Each shard maintains intrusive `Vec<Slot>` FIFO queues (zero heap node allocations):
  - **Small FIFO (10% budget)**: absorbs one-hit sequential scan blocks and evicts them without touching the Main working set.
  - **Main FIFO (90% budget)**: retains blocks accessed at least twice (`freq > 0` on Small eviction promotes to Main; Main eviction decrements 2-bit `freq` as a second-chance clock).
  - **Ghost ring buffer**: tracks keys evicted from Small; re-accessing a ghost key promotes it straight into Main.

### Aligned Range-Chunk Coalescing & Singleflight (`coalescer.blood`, `cached_store.blood`)
- Every ranged read maps `[offset, offset + length)` onto aligned `chunk_size` blocks (default 256 KiB, configurable via `--range-chunk-kb`).
- `read_ranges_batch` takes all column-chunk byte ranges for a Parquet row group, checks S3-FIFO for every aligned block, skips every hit, and merges missing adjacent or near-adjacent blocks (within `coalesce_gap_bytes = 64 KiB`, up to `max_coalesced_fetch = 4 MiB`) into minimal contiguous Range GETs.
- Multiple missing spans execute concurrently via `std.tasks.par_map` (`PoolTasks`).
- Concurrent `HEAD` and identical span fills coalesce through a `Singleflight` table backed by `std.sync.WaitFlag`.
- Positive `ObjectMeta` (with configurable TTL) and negative `NotFound` tombstones avoid repeated origin `HEAD` round trips.

### Parquet-Aware Auxiliary Cache & Pushdown (`pkg/format/parquet_ranged.blood`)
1. **Ranged footer open**: checks `ObjectCache.get_aux(uri, etag, "parquet:footer")` first; on miss, fetches only the tail `min(size, 16 KiB)` bytes (or exact footer length if larger) to decode Thrift `FileMetaData` without downloading the file.
2. **Zone-map row-group pruning**: `pkg/engine/planner.blood` extracts conjunctive `WHERE` predicates (`=`, `!=`, `<`, `<=`, `>`, `>=`, `BETWEEN`) and prunes row groups whose `Statistics` (`min_value`/`max_value`) cannot match before fetching any data pages.
3. **Column projection pruning**: reads only column chunks referenced by `SELECT`/`WHERE`/`GROUP BY`/`HAVING`/`ORDER BY`.
4. **Decoded dictionary caching**: `DICTIONARY_PAGE` payloads are cached in `ObjectCache` per `(uri, etag, rg_idx, col_idx)` so repeat queries skip dictionary decompression.

### Archive Virtual Folders (`pkg/vfs/archive.blood`)
Following `pgvs3`'s virtual-folder design, URIs containing `.zip/<member>`, `.tar/<member>`, `.tar.zst/<member>`, or `.tzst/<member>` resolve transparently:
- **ZIP32 / ZIP64**: reads only the archive tail (256 KiB) to parse and cache the Central Directory. `Store` (method 0) members cut through directly to byte ranges inside the outer archive's S3-FIFO block cache with zero decompression or extraction; `Deflate` (method 8) and `Zstd` (method 93) decompress natively via `std.compress`.
- **TAR**: walks 512-byte headers via ranged reads and cuts through directly to member byte offsets.
- **Seekable Zstd (`.tar.zst` / `.tzst`)**: parses the `0x8F92EAB1` skippable jump table at the archive tail and decompresses only the compressed frames covering a requested member byte range.

---

## 3. Vectorized Execution Pipeline (`pkg/vector`, `pkg/sql`, `pkg/engine`)

- **Vectorized batches**: `STANDARD_VECTOR_SIZE = 2048` rows per `DataChunk`, keeping active columns inside L1 CPU cache.
- **SIMD & unrolled kernels**: `std.simd.f64x4` (`load_slice`, `add`, `mul`, `min`, `max`, `reduce_add`) for floating-point reductions and arithmetic; 4-way unrolled `@overflow(wrap)` `i64` reductions; zero-materialization `SelectionVector` filtering (`filter_i64_to_sel`, `filter_f64_to_sel`).
- **Parallel morsel execution**: `std.tasks.par_map` over `PoolTasks` parallelizes multi-span range fetches and multi-chunk `WHERE` filtering.
- **SQL operators**:
  - Vectorized `HashJoin` (`INNER`, `LEFT`, `RIGHT`, `FULL`, `CROSS`, `SEMI`, `ANTI`)
  - Vectorized `HashAggregate` (SIMD global fast-path + multi-key hash group-by, `COUNT(DISTINCT)`, `STRING_AGG`, `HAVING`)
  - Partitioned & ordered `Window` functions (`ROW_NUMBER`, `RANK`, `DENSE_RANK`, `SUM/AVG/COUNT OVER`)
  - `WITH` CTEs, `UNION`/`INTERSECT`/`EXCEPT`, `DISTINCT`, `ORDER BY NULLS FIRST/LAST`, `LIMIT`/`OFFSET`
  - DDL/DML (`CREATE [OR REPLACE] TABLE/VIEW`, `DROP`, `INSERT`), `COPY TO` (Parquet/CSV/JSON/Arrow), `EXPLAIN [ANALYZE]`, `DESCRIBE`, `SHOW TABLES`, `PRAGMA`, and `duckblood_cache_stats()`.
