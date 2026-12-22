# DuckBlood

A vectorized columnar SQL OLAP engine written **100% in [Blood](https://github.com/anomalyco/blood)** — combining DuckDB-style vectorized query execution (`DataChunk`, SIMD/SWAR kernels, morsel parallelism, Parquet/CSV/JSON/Arrow IPC) with a **[`pgvs3`](https://github.com/adonm/pgvs3)-inspired object caching data plane** (sharded S3-FIFO scan-resistant block cache, aligned range-chunk coalescing, singleflight `HEAD`/fill deduplication, cached Parquet footers & dictionaries, and zero-extraction archive virtual folders).

> **Status (`0.1.0`):** 8-package pure-Blood workspace (**15/15** tests passing; **0** lint findings; **17/17 = 100%** built-in conformance; **bit-exact** bidirectional ZSTD/Snappy Parquet interoperability verified against official **DuckDB v2.0.1**). Compiles to a **3.27 MiB** native ELF on Linux `x86_64` linked **solely against `libc.so.6`** (**22.8× smaller** than official DuckDB v2.0.1's 74.5 MiB binary).

> **Pre-alpha note:** Blood itself is pre-1.0 (`v0.0.19`), and Blood's `pkg/tls` / `pkg/http` stack is unaudited. Treat DuckBlood as an experimental analytical engine and object-caching benchmark platform, not a production database.

## Why DuckBlood's Object Cache Beats Standard `httpfs` / LRU

Inspired directly by [`pgvs3`](https://github.com/adonm/pgvs3)'s `blockCache` and `objcache` architecture:

| Capability | Stock DuckDB `httpfs` / LRU | DuckBlood (`pkg/objcache` + `pkg/vfs`) |
|---|---|---|
| **Eviction policy** | Recency-only LRU (one big scan evicts hot Parquet footers & working set) | **16-shard cache-line-padded S3-FIFO** (Small 10% FIFO + Main 90% FIFO + Ghost ring buffer): **100% vs 0%** hot-set retention under 5× scan pollution |
| **Metadata / `HEAD` handling** | Re-`HEAD`s remote HTTP/S3 object on repeated queries (`HEAD=5` for 5 queries) | **TTL metadata + negative tombstone cache + singleflight `HEAD` dedup** (`HEAD=1` for 5 queries) |
| **Content authority & invalidation** | Mutable file handle caches | **Immutable `(uri_hash, etag_hash, block_idx)` keys** + small whole-file fast path (`block = -1`): zero stale reads, zero invalidation protocol |
| **Multi-column range reads** | Per-column requests | **Aligned chunk planner + gap-tolerant coalescer + parallel bounded pull window** (`PoolTasks`) |
| **Parquet-aware caching** | Raw byte buffers | Dedicated **Parquet Thrift footer & decoded dictionary page cache** + **zone-map row-group pruning** + **column projection pruning** |
| **Archive virtual folders** | Not supported natively over HTTP without download & extraction | **Zero-extraction ranged SQL** inside `.zip` (Store cut-through, Deflate, Zstd method 93), `.tar`, and **Seekable Zstd `.tar.zst`/`.tzst`** (`0x8F92EAB1` jump table) |

## Measured Numbers (vs Official DuckDB v2.0.1)

Measured on Linux `x86_64` (Blood `v0.0.19`, Clang/LLD, official DuckDB `v2.0.1`), 200,000-row 6-column 10-row-group Parquet dataset (**30.10 MiB**):

| Benchmark | DuckBlood (`0.1.0`) | Official DuckDB (`2.0.1`) | Delta |
|---|---:|---:|---:|
| **Native binary size** | **3.27 MiB** (`libc.so.6` only) | 74.50 MiB | **22.8× smaller** |
| **Cold CLI + local selective Parquet query** (median of 5 interleaved runs, bit-exact) | **5.83 ms** | 33.95 ms | **5.82× faster** |
| **Live HTTP Range: 5 repeated selective queries (1 session)** | **18.06 ms** (`HEAD=1`, `RANGE=3`, 98.2% skipped) | 65.88 ms (`HEAD=5`, `RANGE=3`, 98.7% skipped) | **3.65× faster, 5× fewer HEADs** |
| **Live HTTP `.zip/daily/events.parquet` cut-through (0 extraction)** | **9.56 ms** (`HEAD=1`, `RANGE=6`, **97.2% skipped**) | Not natively supported | Zero extraction |
| **Live HTTP scan-pollution resilience** (4 MiB cache + 7.8 MiB cold scan) | **0 B** extra origin I/O on post-scan hot repeat | — | Survived 1.9×-budget cold scan |
| **Scan-pollution hot-set retention** (40 hot blocks + 5× sequential scan) | **100.0% (40/40)** (S3-FIFO) | 0.0% (0/40) (LRU baseline) | Scan-resistant |
| **Hardware SIMD reduction (1M × 20)** | **`i64` 41.5–42.5 GiB/s · `f64x4` 39.3–49.9 GiB/s** | — | Native AVX2 `std.simd` |

See [`BENCHMARKS.md`](BENCHMARKS.md) for full reproduction commands and post-scan live HTTP verification.

## Architecture

Every engine package under `pkg/*` is **100% pure, zero-`unsafe`, zero-FFI Blood**. Side effects flow explicitly through capability-typed Blood `service`/`layer`/`needs`/`fails` boundaries:

```text
  app/host_vfs.blood  (std.sys.Fs positional pread + pkg/http S3/HTTP Range client)
         │  provides shareable `service duckblood.vfs.ObjectStore`
         ▼
  pkg/objcache        16-shard CachePadded S3-FIFO + aligned range coalescer
                      + singleflight HEAD/fill + TTL/tombstone + footer/dict aux cache
                      + ZIP / TAR / Seekable Zstd (.tar.zst) archive virtual folders
         │
         ▼
  pkg/format          Ranged Parquet reader/writer (Thrift TCompactProtocol, ZSTD/Snappy/Gzip,
                      zone-map pruning, column pruning) + CSV (`pkg/csv`) + NDJSON (`std.json.Cursor`) + Arrow IPC (`pkg/arrow`)
         │
         ▼
  pkg/vector          2048-row DataChunk, packed 64-bit ValidityMask, SelectionVector,
                      hardware AVX2/NEON `std.simd` kernels & vectorized column hashing
         │
         ▼
  pkg/sql + engine    DuckDB-dialect SQL lexer/flat-arena Pratt parser, pushdown/pruning
                      optimizer, vectorized HashJoin / HashAggregate / Window / CTE / DDL / COPY / EXPLAIN
         │
         ▼
  app/                DuckDB-style Unicode box/CSV/JSON/Markdown CLI & `--s3-endpoint` (pgvs3 compatible)
```

## Quickstart

Requires **[Blood](https://github.com/anomalyco/blood)** `0.0.19+` and **Clang 16+ / LLD**:

```sh
# Fetch locked Blood packages (csv, snappy, arrow, http)
blood pkg fetch

# Verify types, 0 lint findings, and all tests
blood check --all-errors
blood lint pkg app
blood test

# Build the 3.3 MiB native binary
mkdir -p .tmp && blood build duckblood.main -o .tmp/duckblood

# Run built-in conformance (17/17 = 100%) and Speed-of-Light benchmarks
.tmp/duckblood --conformance
.tmp/duckblood --bench

# Run live paired benchmarks against official DuckDB CLI (if installed)
python3 scripts/bench_vs_duckdb.py
```

### Query local Parquet, S3/`pgvs3`, and Archive Virtual Folders

```sh
# Write a ZSTD Parquet file and query it with zone-map + column pruning
.tmp/duckblood --stats -c "
  COPY (
    SELECT range AS id, range % 100 AS group_id, (range * 1.5)::DOUBLE AS amount
    FROM range(100000)
  ) TO '/tmp/events.parquet' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 10000);

  SELECT group_id, count(*) AS cnt, sum(amount) AS total
  FROM read_parquet('/tmp/events.parquet')
  WHERE id >= 90000
  GROUP BY group_id
  ORDER BY group_id
  LIMIT 5;
"

# Query directly against a pgvs3 gateway (http://127.0.0.1:8014)
.tmp/duckblood --s3-endpoint 127.0.0.1:8014 --cache-mb 256 --range-chunk-kb 256 --stats -c "
  SELECT group_id, count(*) AS rows
  FROM read_parquet('s3://lake/events.parquet')
  GROUP BY group_id ORDER BY group_id LIMIT 5;
"

# Query Parquet/CSV directly inside a .zip, .tar, or seekable .tar.zst with zero extraction
.tmp/duckblood --s3-endpoint 127.0.0.1:8014 -c "
  SELECT count(*) FROM read_parquet('s3://lake/batch.zip/events/part-0.parquet');
  SELECT * FROM duckblood_cache_stats();
"
```

## Workspace Layout

| Path | Namespace | Role | External deps |
|---|---|---|---|
| `pkg/vfs` | `duckblood.vfs` | `Uri` + archive-split parser, `ByteRange`, `shareable service ObjectStore`, `ObjectStore.Memory`, ZIP32/ZIP64/TAR/Seekable-Zstd parsers & builders | None (`std` only) |
| `pkg/objcache` | `duckblood.objcache` | 16-shard `CachePadded` S3-FIFO block cache, LRU benchmark baseline, aligned range coalescer, singleflight dedup, TTL/tombstone metadata & archive-index cache | `duckblood_vfs` |
| `pkg/vector` | `duckblood.vector` | `LogicalType`, `Value`, 2048-row `DataChunk`, packed `ValidityMask`, `SelectionVector`, `std.simd` `f64x4`/unrolled `i64` kernels, vectorized column hashing | None (`std` only) |
| `pkg/format` | `duckblood.format` | Ranged Thrift TCompactProtocol Parquet reader & writer (ZSTD/Snappy/Gzip/Uncompressed, zone-map & dict cache), CSV, NDJSON/JSON (`std.json.Cursor`), Arrow IPC | `csv`, `snappy`, `arrow` |
| `pkg/sql` | `duckblood.sql` | DuckDB-dialect SQL lexer, flat `AstArena` (`ExprId`/`QueryId`/`TableRefId`), Pratt parser (`FROM`-first, `::` casts, `* EXCLUDE`, CTEs, windows, `COPY TO`, `EXPLAIN`) | None (`std` only) |
| `pkg/engine` | `duckblood.engine` | Catalog, projection & zone-map predicate pushdown optimizer, SIMD expression evaluator, HashJoin, HashAggregate, Window, SetOp, DDL/DML, `duckblood_cache_stats()` | workspace pkgs |
| `pkg/bench` | `duckblood.bench` | 17-case built-in conformance scoreboard + 5-workload Speed-of-Light & S3-FIFO benchmark suite | workspace pkgs |
| `app/` | `duckblood` | `LiveObjectStore` (`std.sys.Fs.read_exact_at` + `pkg/http` Range/HEAD/PUT), Unicode box/CSV/JSON/MD formatter, CLI & stdin script runner | `http` + workspace pkgs |

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — system invariants, S3-FIFO & coalescing design, Parquet pushdown, archive virtual folders, and execution pipeline.
- [`BENCHMARKS.md`](BENCHMARKS.md) — measured Speed-of-Light and paired DuckDB v2.0.1 benchmark methodology and results.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
