# DuckBlood

A vectorized columnar SQL OLAP engine written **100% in [Blood](https://github.com/anomalyco/blood)** — combining DuckDB-style vectorized query execution (`DataChunk`, SIMD/SWAR kernels, morsel parallelism, Parquet/CSV/JSON/Arrow IPC), **compile-time embedded pure-Blood extensions** (Geo/GeoParquet, BM25 FTS, Apache Iceberg v2, DuckLake + PostgreSQL, AWS SigV4/S3/S3 Tables — zero dynamic `dlopen` plugins!), and a **[`pgvs3`](https://github.com/adonm/pgvs3)-inspired object caching data plane** (sharded S3-FIFO scan-resistant block cache, aligned range-chunk coalescing, singleflight `HEAD`/fill deduplication, cached Parquet footers & dictionaries, and zero-extraction archive virtual folders).

> **Status (`0.2.0`):** 13-package pure-Blood workspace (**24/24** workspace tests passing; **0** lint findings; **24/24 = 100%** built-in conformance; **88/88 = 100%** side-by-side differential conformance vs **official DuckDB v2.0.1** including bidirectional ZSTD/Snappy/Gzip Parquet, Geo/`spatial` WKB interop, DuckDB `iceberg_scan` reading DuckBlood-written Iceberg v2 Avro OCF tables, and DuckLake parity; live verified against **`floci` 2.7.0** AWS S3/S3 Tables and **PostgreSQL 19**). Compiles to a **4.36 MiB** native ELF on Linux `x86_64` linked **solely against `libc.so.6`** (**17.1× smaller** than official DuckDB v2.0.1's 74.5 MiB core binary, *with all 5 extensions embedded!*).

> **Pre-alpha note:** Blood itself is pre-1.0 (`v0.0.19`), and Blood's `std.crypto` / `pkg/tls` / `pkg/http` / `pkg/pg` stack is unaudited. Treat DuckBlood as an experimental analytical engine and object-caching benchmark platform, not a production database.

## Compile-Time Embedded Extensions (Max Performance, Smallest Binary)

Rather than shipping dynamic C-ABI extension shared libraries (`dlopen`, duplicated Arrow/Parquet/curl/OpenSSL/libpq runtimes, cold-download latency), DuckBlood compiles all 5 major DuckDB extensions directly as pure-Blood workspace packages fused with its S3-FIFO `ObjectCache` and Parquet pushdown optimizer:

| Embedded Package | Capabilities | SQL Surface |
|---|---|---|
| **`pkg/geo`** | ISO WKB/EWKB/WKT/GeoJSON, exact planar predicates, Haversine sphere distance, 4-wide `f64x4` SIMD bbox filter, flat-arena STR R-Tree (`query_bbox`, `knn`), **GeoParquet 1.1 bbox row-group & file pruning** | `ST_Point`, `ST_GeomFromText/WKB`, `ST_AsText/WKB/GeoJSON`, `ST_MakeEnvelope`, `ST_Area`, `ST_Length`, `ST_Centroid`, `ST_Distance[_Sphere]`, `ST_Intersects`, `ST_Contains`, `ST_Within`, `ST_DWithin`, `ST_X/Y/XMin/YMin/XMax/YMax/NPoints` |
| **`pkg/fts`** | Tokenization + English stopwords + Porter suffix stemming, SIMD-accelerated **`bitmap.Roaring`** postings, Okapi BM25 ranking, Zstd+Roaring portable `.dfts` segments cached in `ObjectCache` | `PRAGMA create_fts_index(...)`, `PRAGMA save_fts_index(...)`, `PRAGMA load_fts_index(...)`, `PRAGMA drop_fts_index(...)`, `fts_match_bm25(...)` TVF, `bm25_score(...)` |
| **`pkg/iceberg`** | Apache Iceberg v1/v2 `metadata.json`, pure-Blood **Avro OCF** reader & writer (null/deflate/snappy) for manifest lists & manifests, column lower/upper bounds file pruning, snapshot time travel, positional deletes | `iceberg_scan(uri [, version => N])`, `iceberg_snapshots(uri)`, `iceberg_metadata(uri)`, `COPY (...) TO '...' (FORMAT ICEBERG)` |
| **`pkg/ducklake`** + `app/pg_ducklake.blood` | Official DuckLake `ducklake_*` snapshot/table/column/data_file/delete_file/file_column_stats model, file-level stats pruning, positional delete files, time travel, serverless JSON manifest on S3/local **AND live PostgreSQL DuckLake via pure-Blood `pkg/pg`** (SCRAM-SHA-256 + TLS 1.3, zero `libpq`!) | `ATTACH 'ducklake:...' AS dl (DATA_PATH '...')`, `DETACH`, `CREATE TABLE dl.t`, `INSERT INTO dl.t`, `DELETE FROM dl.t WHERE ...`, `SELECT ... FROM dl.t AT (VERSION => N)`, `ducklake_snapshots(...)`, `ducklake_files(...)` |
| **`pkg/aws`** + `app/host_vfs.blood` | Pure-Blood **AWS SigV4** (`AWS4-HMAC-SHA256`, bit-exact verified against official AWS test vector), S3 `ListObjectsV2` XML (`glob('s3://...')`), **Amazon S3 Tables** ARN + Control Plane `GetTable` (`/get-table`) + Iceberg REST catalog, STS `session_token` | `CREATE [OR REPLACE] SECRET ... (TYPE s3, KEY_ID, SECRET, REGION, ENDPOINT, URL_STYLE, USE_SSL)`, `DROP SECRET`, `duckblood_secrets()`, `ATTACH 'arn:aws:s3tables:...' AS s3t (TYPE iceberg)`, `s3tables_scan(...)` |

## Why DuckBlood's Object Cache Beats Standard `httpfs` / LRU

Inspired directly by [`pgvs3`](https://github.com/adonm/pgvs3)'s `blockCache` and `objcache` architecture:

| Capability | Stock DuckDB `httpfs` / LRU | DuckBlood (`pkg/objcache` + `pkg/vfs`) |
|---|---|---|
| **Eviction policy** | Recency-only LRU (one big scan evicts hot Parquet footers & working set) | **16-shard cache-line-padded S3-FIFO** (Small 10% FIFO + Main 90% FIFO + Ghost ring buffer): **100% vs 0%** hot-set retention under 5× scan pollution |
| **Metadata / `HEAD` handling** | Re-`HEAD`s remote HTTP/S3 object on repeated queries (`HEAD=5` for 5 queries) | **TTL metadata + negative tombstone cache + singleflight `HEAD` dedup** (`HEAD=1` for 5 queries) |
| **Content authority & invalidation** | Mutable file handle caches | **Immutable `(uri_hash, etag_hash, block_idx)` keys** + small whole-file fast path (`block = -1`): zero stale reads, zero invalidation protocol |
| **Multi-column range reads** | Per-column requests | **Aligned chunk planner + gap-tolerant coalescer + parallel bounded pull window** (`PoolTasks`) |
| **Parquet & GeoParquet pruning** | Separate plugin boundaries | Unified **Thrift footer & dict cache** + **zone-map**, **GeoParquet 1.1 bbox**, **Iceberg Avro bounds**, and **DuckLake stats** pruning before HTTP GETs |
| **Archive virtual folders** | Not supported natively over HTTP without download & extraction | **Zero-extraction ranged SQL** inside `.zip` (Store cut-through, Deflate, Zstd method 93), `.tar`, and **Seekable Zstd `.tar.zst`/`.tzst`** (`0x8F92EAB1` jump table) |

## Measured Numbers (vs Official DuckDB v2.0.1)

Measured on Linux `x86_64` (Intel Core Ultra X7 358H, Blood `v0.0.19`, official DuckDB `v2.0.1`), 200,000-row 6-column 10-row-group Parquet dataset (**30.10 MiB**):

| Benchmark | DuckBlood (`0.2.0`, all 5 extensions embedded) | Official DuckDB (`2.0.1`) | Delta |
|---|---:|---:|---:|
| **Native binary size** | **4.36 MiB** (`libc.so.6` only) | 74.50 MiB (core only) | **17.1× smaller** |
| **Cold CLI + local selective Parquet query** (median of 5 interleaved runs, bit-exact) | **5.78 ms** | 35.89 ms | **6.20× faster** |
| **Live HTTP Range: 5 repeated selective queries (1 session)** | **17.23 ms** (`HEAD=1`, `RANGE=3`, 98.2% skipped) | 56.46 ms (`HEAD=5`, `RANGE=3`, 98.7% skipped) | **3.28× faster, 5× fewer HEADs** |
| **Live HTTP `.zip/daily/events.parquet` cut-through (0 extraction)** | **9.50 ms** (`HEAD=1`, `RANGE=6`, **97.2% skipped**) | Not natively supported | Zero extraction |
| **Live HTTP GeoParquet 1.1 bbox pruning** (50K features, 5.5 MiB) | **5.49 ms** (**96.1% origin bytes skipped**) | Requires `spatial` extension | Fused bbox pushdown |
| **Live HTTP scan-pollution resilience** (4 MiB cache + 7.8 MiB cold scan) | **0 B** extra origin I/O on post-scan hot repeat | — | Survived 1.9×-budget cold scan |
| **Geo SIMD `f64x4` bbox filter (100K boxes)** | **0.128 ms** | — | Native AVX2 `std.simd` |
| **FTS BM25 + Roaring search (5K docs, conjunctive top-10)** | **14.4 µs/query** (69K QPS) | — | Zero-copy Roaring intersection |
| **Iceberg v2 Avro OCF manifest pruning (5 snaps → 1 file)** | **0.20 ms** (pruned 4/5 files) | Requires `iceberg` + `avro` | Pure-Blood Avro OCF |
| **Hardware SIMD reduction (1M × 20)** | **`i64` 38.1 GiB/s · `f64x4` 38.6 GiB/s** | — | Native AVX2 `std.simd` |

See [`BENCHMARKS.md`](BENCHMARKS.md) for full reproduction steps, live `floci` AWS S3 + S3 Tables verification, and live PostgreSQL 19 DuckLake results.

## Quickstart

Requires **[Blood](https://github.com/anomalyco/blood)** `0.0.19+` and **Clang 16+ / LLD**:

```sh
# Fetch locked Blood packages (csv, snappy, arrow, bitmap, http, pg)
blood pkg fetch

# Verify types, 0 lint findings, and all 24 workspace tests
blood check --all-errors
blood lint pkg app
blood test

# Build the 4.36 MiB all-in-one native binary
mkdir -p .tmp && blood build duckblood.main -o .tmp/duckblood

# Run built-in conformance (24/24 = 100%) and 8 Speed-of-Light benchmarks
.tmp/duckblood --conformance
.tmp/duckblood --bench

# Run live paired benchmarks and 88-query differential conformance against official DuckDB CLI
python3 scripts/bench_vs_duckdb.py
python3 scripts/conformance_vs_duckdb.py
```

### Examples: AWS S3, Amazon S3 Tables, Iceberg v2, DuckLake (+ Postgres), GeoParquet & FTS

```sh
# 1. AWS SigV4 + S3 Tables ARN -> Iceberg v2 scan (works on real AWS or local floci)
.tmp/duckblood --stats -c "
  CREATE SECRET aws_s3 (
    TYPE s3, KEY_ID '...', SECRET '...', REGION 'us-east-1',
    ENDPOINT '127.0.0.1:14566', URL_STYLE 'path', USE_SSL false
  );
  ATTACH 'arn:aws:s3tables:us-east-1:000000000000:bucket/analytics' AS s3t (TYPE iceberg);
  SELECT count(*) AS cnt, sum(amount) AS total FROM s3t.sales.orders WHERE id >= 150;
"

# 2. DuckLake backed by live PostgreSQL (pure-Blood pkg/pg) + S3 Parquet data with time travel
.tmp/duckblood -c "
  ATTACH 'ducklake:postgres://user@127.0.0.1:5432/postgres?sslmode=disable' AS dl
         (DATA_PATH 's3://my-bucket/dl_data/');
  CREATE TABLE dl.trades (id BIGINT, sym VARCHAR, px DOUBLE);
  INSERT INTO dl.trades VALUES (1, 'BTC', 95000.0), (2, 'ETH', 3500.0), (3, 'SOL', 210.0);
  DELETE FROM dl.trades WHERE id = 2;
  SELECT 'now' AS ver, count(*) FROM dl.trades
  UNION ALL
  SELECT 'v2' AS ver, count(*) FROM dl.trades AT (VERSION => 2);
"

# 3. GeoParquet 1.1 bbox row-group pruning + spatial predicates
.tmp/duckblood --stats -c "
  SELECT count(*)
  FROM read_parquet('s3://lake/places.geoparquet')
  WHERE ST_Intersects(geom, ST_MakeEnvelope(46000.0, 46000.0, 46100.0, 46100.0));
"

# 4. Embedded BM25 Full-Text Search persisted as a Zstd+Roaring .dfts segment in ObjectCache
.tmp/duckblood -c "
  CREATE TABLE docs (id BIGINT, body VARCHAR);
  INSERT INTO docs VALUES (1, 'S3-FIFO object caching protects hot Parquet footers'),
                          (2, 'Apache Iceberg Avro manifests enable time travel');
  PRAGMA create_fts_index('docs', 'id', 'body');
  PRAGMA save_fts_index('docs', '/tmp/docs.dfts');
  SELECT d.id, f.score FROM docs d
  INNER JOIN fts_match_bm25('docs', 'cached parquet footers', top_k => 5) f ON d.id = f.doc_id
  ORDER BY f.score DESC;
"
```

## Workspace Layout (13 Packages)

| Path | Namespace | Role | External deps |
|---|---|---|---|
| `pkg/vfs` | `duckblood.vfs` | `Uri` + archive-split parser, `ByteRange`, `shareable service ObjectStore`, `ObjectStore.Memory`, ZIP32/ZIP64/TAR/Seekable-Zstd | None (`std` only) |
| `pkg/objcache` | `duckblood.objcache` | 16-shard `CachePadded` S3-FIFO block cache, LRU baseline, aligned range coalescer, singleflight dedup, TTL/tombstone & aux cache | `duckblood_vfs` |
| `pkg/vector` | `duckblood.vector` | `LogicalType`, `Value`, 2048-row `DataChunk`, packed `ValidityMask`, `SelectionVector`, `std.simd` `f64x4`/`i64` kernels | None (`std` only) |
| `pkg/format` | `duckblood.format` | Ranged Thrift TCompactProtocol Parquet reader/writer (ZSTD/Snappy/Gzip/Uncompressed, raw binary WKB/Blob, zone-map & dict cache), CSV, NDJSON, Arrow IPC | `csv`, `snappy`, `arrow` |
| `pkg/sql` | `duckblood.sql` | DuckDB-dialect SQL lexer/flat-arena Pratt parser (`FROM`-first, `::`, `* EXCLUDE`, `ATTACH`/`DETACH`, `CREATE SECRET`, `DELETE`, `AT (VERSION => N)`, `COPY`, `PRAGMA`) | None (`std` only) |
| `pkg/geo` | `duckblood.geo` | WKB/EWKB/WKT/GeoJSON, exact planar predicates, Haversine, `f64x4` SIMD bbox filter, flat-arena STR R-Tree | `duckblood_vector` |
| `pkg/fts` | `duckblood.fts` | BM25 inverted index over `bitmap.Roaring` postings, Porter stemmer, stopwords, Zstd `.dfts` cache codec | `bitmap`, `duckblood_objcache`, `duckblood_vector` |
| `pkg/aws` | `duckblood.aws` | Pure-Blood AWS SigV4 (`AWS4-HMAC-SHA256`), S3 `ListObjectsV2` XML, `S3Secret`, Amazon S3 Tables ARN & Control Plane / Iceberg REST builders | None (`std` only) |
| `pkg/iceberg` | `duckblood.iceberg` | Pure-Blood Avro OCF reader/writer, Iceberg v1/v2 `metadata.json`, manifest bounds pruning, time travel, positional deletes | `snappy`, workspace pkgs |
| `pkg/ducklake` | `duckblood.ducklake` | Official DuckLake snapshot/table/column/file/delete/stats catalog, file stats pruning, time travel, serverless JSON manifest | workspace pkgs |
| `pkg/engine` | `duckblood.engine` | Optimizer (column + zone-map + GeoParquet bbox + Iceberg/DuckLake pruning), SIMD/Geo/FTS evaluator, HashJoin/Aggregate/Window, `service HostExt` (`caps: []`) | workspace pkgs |
| `pkg/bench` | `duckblood.bench` | 24-case conformance scoreboard + 8-workload Speed-of-Light benchmark suite | workspace pkgs |
| `app/` | `duckblood` | `LiveObjectStore` (`std.sys.Fs.read_exact_at` + SigV4 `pkg/http` Range/PUT/ListObjectsV2), `LiveHostExt` (S3 Tables + pure-Blood `pkg/pg` PostgreSQL DuckLake), CLI | `http`, `pg`, workspace pkgs |

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — system invariants, S3-FIFO & coalescing design, embedded extensions architecture, and pure-Blood capability boundaries.
- [`BENCHMARKS.md`](BENCHMARKS.md) — measured Speed-of-Light, paired DuckDB v2.0.1, live `floci` AWS S3/S3 Tables, and live PostgreSQL 19 DuckLake results.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
