# DuckBlood Architecture

DuckBlood translates DuckDB's vectorized columnar analytical engine — plus its 5 most important analytical extensions (Geo/GeoParquet, BM25 FTS, Apache Iceberg v2, DuckLake, and AWS S3/S3 Tables) — into **100% pure, zero-`unsafe` Blood (`v0.0.19`)**, paired with an object-caching and archive virtual-folder data plane modeled after [`pgvs3`](https://github.com/adonm/pgvs3).

---

## 1. Core Architectural Invariants

1. **Zero `unsafe`, zero FFI, zero dynamic extension ABI (`pkg/*`)**:
   - No raw pointers, no C/C++ bindings, no `dlopen`, no `libcurl`/`OpenSSL`/`libpq`/`GEOS`/`libavro`. The final native binary links solely against `libc.so.6` (**4.36 MiB** total).
   - Side effects flow strictly through capability-typed Blood services (`duckblood.vfs.ObjectStore`, `duckblood.engine.HostExt`, `std.sys.Clock`, `std.tasks.Tasks`). Every library package under `pkg/*` has `caps: []`.
2. **Compile-time embedded extensions fused with the optimizer and cache**:
   - Embedding `pkg/geo`, `pkg/fts`, `pkg/iceberg`, `pkg/ducklake`, and `pkg/aws` directly into the workspace eliminates dynamic-plugin marshaling overhead and lets the SQL optimizer push spatial bboxes, Iceberg manifest bounds, and DuckLake column stats down into `ObjectCache` range planning *before* issuing HTTP GETs.
3. **Flat arenas and pay-for-what-you-use columnar storage**:
   - SQL AST nodes live in flat `Vec` arenas (`AstArena { exprs, queries, table_refs }`) indexed by `@derive(Copy)` `u32` handles — zero reference counting, zero pointer cycles.
   - `ColumnVector` stores typed contiguous `Vec` lanes (`ints`, `floats`, `bools`, `strs`, `blobs`) where empty `Vec`s allocate 0 heap bytes, giving direct slice access to `std.simd` kernels without enum dispatch in hot loops.
4. **Zero-authority immutable object caching (from `pgvs3`)**:
   - Every cached block is addressed by `(uri_hash, etag_hash, block_idx)` (`block_idx = -1` for small whole-file fast-path entries). Changing origin ETags cannot serve stale bytes and require no distributed invalidation protocol.
5. **Deterministic offline verification**:
   - `duckblood.vfs.ObjectStore.Memory` and `http.Client.Stub` allow tests and benchmarks to verify exact `HEAD`/`RANGE`/origin-byte counts, SigV4 signatures, S3 Tables REST responses, and zero-origin-read cache hits offline without sockets.

---

## 2. `pgvs3`-Inspired Object Caching Data Plane (`pkg/objcache`)

### Sharded 16-Way S3-FIFO (`s3fifo.blood`)
- **16 independent shards** wrapped in `std.sync.CachePadded<std.sync.Mutex<S3FifoShard>>` (128-byte cache-line isolation).
- Intrusive `Vec<Slot>` FIFO queues with **Small FIFO (10%)**, **Main FIFO (90%)**, and a **Ghost ring buffer** prevent one-hit sequential scans from evicting hot Parquet footers, dictionaries, Iceberg manifests, or FTS segments (**100% vs 0%** hot-set retention under 5× scan pollution).

### Aligned Range-Chunk Coalescing, Singleflight & Aux Cache (`coalescer.blood`, `cached_store.blood`)
- Ranged reads snap to aligned `chunk_size` blocks (default 256 KiB; `--range-chunk-kb`), skip all S3-FIFO hits, merge missing spans within `coalesce_gap_bytes = 64 KiB` (up to `4 MiB`), and execute concurrently via `std.tasks.par_map`.
- Concurrent `HEAD` and identical span fills coalesce via `Singleflight` (`std.sync.WaitFlag`).
- Auxiliary cache stores parsed Parquet Thrift footers, decoded dictionary pages, and archive Central Directories keyed by `(uri, etag, tag)`.

### Archive Virtual Folders (`pkg/vfs/archive.blood`)
- **ZIP32 / ZIP64**: tail Central Directory read + direct cut-through ranges for Store (method 0) and native `std.compress` decompression for Deflate (8) and Zstd (93).
- **TAR** and **Seekable Zstd (`.tar.zst` / `.tzst`)**: `0x8F92EAB1` skippable jump-table tail parsing to decompress only frames overlapping a requested member byte range.

---

## 3. Embedded Pure-Blood Extensions

### Geospatial & GeoParquet 1.1 (`pkg/geo`)
- **Zero-copy WKB/EWKB** + OGC WKT + RFC 7946 GeoJSON (`Point`, `LineString`, `Polygon` with holes, `Multi*`), stored canonically as `Value.Blob` (matching GeoParquet 1.1 raw `BYTE_ARRAY` columns in `pkg/format/parquet_ranged.blood`).
- **GeoParquet 1.1 bbox pushdown**: `pkg/engine/planner.blood` recognizes `ST_Intersects` / `ST_Within` / `ST_Contains` / `ST_DWithin` against `ST_MakeEnvelope` / WKT constants and rewrites them into 4 zone-map / manifest-bounds `RowGroupFilter`s (`xmax >= min_x`, `xmin <= max_x`, `ymax >= min_y`, `ymin <= max_y`) across `bbox_xmin/ymin/xmax/ymax`, `min_x/min_y/max_x/max_y`, `xmin/ymin/xmax/ymax`, and `bbox.xmin/...` columns.
- **SIMD & R-Tree**: `simd_filter_bbox` evaluates 4 bounding boxes per AVX2/NEON `std.simd.f64x4` instruction; flat-arena STR `RTree` provides O(log N) `query_bbox` and priority-queue `knn`.

### Full-Text Search (`pkg/fts`)
- Lowercase ASCII/UTF-8 tokenizer, English stopword filter, and Porter suffix stemmer.
- Postings stored in Blood's **`bitmap.Roaring`** (`intersection_many` SIMD conjunctive queries) paired with compact term-frequency tables and Okapi BM25 (`k1 = 1.2`, `b = 0.75`) scoring.
- Portable Zstd-compressed `"DFTZ"` / `"DFTS"` segment codec persists and reloads indexes straight through `ObjectCache` (`PRAGMA save_fts_index` / `load_fts_index`).

### Apache Iceberg v2 (`pkg/iceberg`)
- **Pure-Blood Avro OCF** (`avro.blood`): parses `"Obj\x01"` headers, dynamic Avro JSON schemas (records, unions, arrays, maps, fixed, logical types), zigzag varints, and null/deflate/snappy blocks — and writes valid Avro OCF manifest lists (`snap-*.avro`) and manifests (`*-m0.avro`).
- **Metadata & Pruning** (`metadata.blood`): parses Iceberg v1/v2 `metadata.json` (`version-hint.text` discovery), evaluates Iceberg binary-encoded `lower_bounds` / `upper_bounds` per column to prune entire Parquet data files before issuing HTTP GETs, applies positional delete Parquet files (`file_path`, `pos`), and supports snapshot time travel (`iceberg_scan(..., version => snap_id)`) and appends (`COPY (...) TO '...' (FORMAT ICEBERG)`).

### DuckLake (`pkg/ducklake` + `app/pg_ducklake.blood`)
- Models official DuckLake tables (`ducklake_metadata`, `ducklake_snapshot`, `ducklake_schema`, `ducklake_table`, `ducklake_column`, `ducklake_data_file`, `ducklake_delete_file`, `ducklake_file_column_stats`).
- Supports two catalog backends seamlessly through the same SQL syntax (`ATTACH 'ducklake:...' AS dl (DATA_PATH '...')`):
  1. **Serverless JSON catalog** stored on any `ObjectStore` (S3, `pgvs3`, local filesystem).
  2. **Live PostgreSQL catalog** (`ducklake:postgres://...`) implemented via Blood's 100% pure-Blood **`pkg/pg`** (SCRAM-SHA-256 + TLS 1.3, zero `libpq`), loading and transactionally syncing all `ducklake_*` rows.
- Supports `CREATE TABLE`, `INSERT`, `DELETE` (writes Parquet positional delete files without rewriting data files), file-level min/max stats pruning, and `AT (VERSION => N)` time travel.

### AWS SigV4, S3 & Amazon S3 Tables (`pkg/aws` + `app/host_vfs.blood`)
- Pure-Blood `AWS4-HMAC-SHA256` (`std.crypto.sha256` / `std.crypto.hmac_sha256`) supporting static credentials, temporary STS `x-amz-security-token`, path-style and virtual-hosted S3 URLs, and runtime updates via SQL `CREATE SECRET`.
- `LiveObjectStore` automatically signs S3 `HEAD`, ranged `GET`, `PUT`, and `ListObjectsV2` (`?list-type=2&prefix=...`) XML listing requests when credentials are present, and stays unsigned for public buckets (`overturemaps-us-west-2`, `pgvs3`).
- `LiveHostExt` resolves Amazon S3 Tables ARNs (`arn:aws:s3tables:<region>:<account>:bucket/<name>`) via SigV4-signed `GET /get-table?name=...&namespace=...&tableBucketARN=...` (`service = "s3tables"`, supporting both AWS endpoints and local `floci` endpoints) and feeds the returned `metadataLocation` straight into `pkg/iceberg`.

---

## 4. Vectorized Execution Pipeline (`pkg/vector`, `pkg/sql`, `pkg/engine`)

- `STANDARD_VECTOR_SIZE = 2048` rows per `DataChunk`, hardware `std.simd.f64x4` and unrolled `i64` kernels, zero-materialization `SelectionVector` filtering, and `std.tasks.par_map` morsel parallelism.
- Operators: vectorized `HashJoin` (`INNER`, `LEFT`, `RIGHT`, `FULL`, `CROSS`, `SEMI`, `ANTI`), `HashAggregate` (SIMD global fast path + hash group-by + `COUNT(DISTINCT)` + `STRING_AGG` + `HAVING`), partitioned `Window` functions, `WITH` CTEs, `UNION`/`INTERSECT`/`EXCEPT`, `DISTINCT`, `ORDER BY NULLS FIRST/LAST`, `LIMIT`/`OFFSET`, DDL/DML (`CREATE`, `DROP`, `INSERT`, `DELETE`), `ATTACH`/`DETACH`, `CREATE/DROP SECRET`, `COPY TO` (Parquet/CSV/JSON/Arrow/Iceberg), `EXPLAIN [ANALYZE]`, `DESCRIBE`, `SHOW TABLES`, and `PRAGMA`.
