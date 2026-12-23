# DuckBlood Benchmarks

Measured on **Intel Core Ultra X7 358H** (16 cores, Linux `x86_64`), **Blood `0.0.19`**, and official **DuckDB `v2.0.1 (Cyanoptera)`**.

## How to Reproduce

```sh
# Build the all-in-one 4.36 MiB binary (Geo + FTS + Iceberg v2 + DuckLake + Postgres + AWS S3/S3 Tables)
mkdir -p .tmp && blood build duckblood.main -o .tmp/duckblood
.tmp/duckblood --conformance
.tmp/duckblood --bench

# Live paired differential & HTTP/1.1 Range benchmark against official DuckDB CLI
python3 scripts/bench_vs_duckdb.py
```

---

## 1. Binary Footprint & Linking

| Binary | Size | Dynamic Libraries (`ldd`) | Included Extensions |
|---|---:|---|---|
| **DuckBlood `0.2.0`** (pure Blood) | **4.36 MiB** (4,570,456 B) | **`libc.so.6` only** | Geo/GeoParquet, BM25 FTS, Iceberg v2 + Avro OCF, DuckLake + PostgreSQL (`pkg/pg`), AWS SigV4/S3/S3 Tables, S3-FIFO + ZIP/TAR/tar.zst |
| Official DuckDB `v2.0.1` | 74.50 MiB (78,117,056 B) | `libstdc++`, `libm`, `libgcc_s`, `libc` | Core binary only (`spatial`, `fts`, `iceberg`, `ducklake`, `aws`, `httpfs`, `postgres` download separately) |

DuckBlood's single all-in-one static binary is **17.1× smaller** than DuckDB's core binary alone, with zero C++ runtime and zero external shared libraries beyond `libc.so.6`.

---

## 2. Live Paired Benchmarks vs Official DuckDB v2.0.1

Dataset: **200,000 rows, 6 columns, 10 row groups** (`events.parquet`, **30.10 MiB**, written by DuckDB 2.0.1) plus `lake.zip` wrapping `daily/events.parquet` with ZIP Store (**30.10 MiB**). Every query verifies bit-exact identical CSV output between DuckBlood and DuckDB 2.0.1.

### A. Local Parquet Cold CLI Startup + Selective Query (5 Interleaved Rounds)

```sql
SELECT group_id, count(*) AS cnt, sum(amount) AS total
FROM read_parquet('events.parquet')
WHERE id >= 180000
GROUP BY group_id ORDER BY group_id LIMIT 5
```

| Engine | Median Latency | Speedup |
|---|---:|---:|
| **DuckBlood `0.2.0`** (`std.sys.Fs.read_exact_at` + zone-map & col pruning) | **5.78 ms** | **6.20×** |
| Official DuckDB `v2.0.1` | 35.89 ms | 1.00× |

### B. Live HTTP/1.1 Range Server — 5 Repeated Selective Queries (1 Session)

| Engine | Session Time | HTTP `HEAD` | HTTP `Range` | Origin Bytes | Skipped |
|---|---:|---:|---:|---:|---:|
| **DuckBlood `0.2.0`** (S3-FIFO + 64 KiB aligned coalescer + TTL metadata + footer cache) | **17.23 ms** | **1** | **3** | 547.7 KiB | **98.2%** |
| Official DuckDB `v2.0.1` (`httpfs` + `external_file_cache`) | 56.46 ms | 5 | 3 | 407.7 KiB | 98.7% |

DuckBlood completes the 5-query HTTP session **3.28× faster** with **5× fewer `HEAD` round trips** (1 vs 5).

### C. Live HTTP Archive Virtual Folder (`.zip/daily/events.parquet`, Zero Extraction)

| Engine | Latency | HTTP `HEAD` | HTTP `Range` | Origin Bytes | Skipped |
|---|---:|---:|---:|---:|---:|
| **DuckBlood `0.2.0`** | **9.50 ms** | **1** | **6** | **867.8 KiB / 30,819.8 KiB** | **97.2%** |
| Official DuckDB `v2.0.1` | — | — | — | Requires full download & extract | — |

### D. Live HTTP Scan-Pollution Resilience (4 MiB S3-FIFO Cache + 7.8 MiB Cold Scan)

Workload inside one session with `--cache-mb 4 --range-chunk-kb 64`:
1. Run selective hot Parquet query twice (promotes hot blocks to S3-FIFO Main queue).
2. Run a 100% full-table scan over a separate **7.8 MiB** cold Parquet file (**1.9× cache budget**).
3. Re-run the hot selective Parquet query.

- **Measured post-scan extra origin bytes transferred**: **`0 B`** (total session **60.31 ms**).

### E. Embedded Pure-Blood Extensions over Live HTTP & Local Disk

| Workload | Measured Result | Notes |
|---|---|---|
| **GeoParquet 1.1 HTTP bbox pruning** (50K features, 5.53 MiB) | **5.49 ms · 220.5 KiB / 5,660.5 KiB (96.1% skipped)** | `ST_Intersects(geom, ST_MakeEnvelope(...))` pushed into row-group bbox stats before HTTP GET |
| **Iceberg v2 Avro OCF write (2 snaps) + pruned scan** | **write 3.34 ms · scan 1.39 ms** | Pure-Blood Avro OCF manifests + ZSTD Parquet + bounds pruning |
| **DuckLake ATTACH + CREATE + INSERT + DELETE + `AT (VERSION => 2)`** | **1.31 ms** | Positional delete file + snapshot time travel |

---

## 3. Built-In Speed-of-Light & Object-Cache Benchmarks (`.tmp/duckblood --bench`)

| Workload | Measured Result | Notes |
|---|---|---|
| **1. Scan-Pollution Hot-Set Retention** | **S3-FIFO 100.0% vs LRU 0.0%** | 40 hot blocks + 5× sequential scan (40 vs 0 survived) |
| **2. SIMD Columnar Reduction (`1M × 20`)** | **`i64` 38.1 GiB/s · `f64x4` 38.6 GiB/s** | Unrolled `@overflow(wrap)` `i64` + AVX2 `std.simd.f64x4` |
| **3. Ranged Parquet Cold Selective Query** | **145 KiB / 3,537 KiB (95.9% saved) in 0.79 ms** | Pruned 7/8 RGs, projected 3/5 cols, 2 coalesced ranges |
| **4. Ranged Parquet Warm S3-FIFO Repeat** | **0 B origin I/O · 0.55 ms/query** | Cached Thrift footer + S3-FIFO aligned blocks (5/5) |
| **5. Archive Virtual Folder (`.zip/parquet`)** | **385 KiB / 3,537 KiB (89.1% skipped) in 0.69 ms** | Zero extraction: tail CD + cut-through ranges |
| **6. Geo SIMD `f64x4` BBox Filter (100K boxes)** | **0.128 ms** (286 matches) | 4-wide AVX2/NEON `std.simd.f64x4` predicate |
| **7. FTS BM25 + Roaring Search (5K docs)** | **14.4 µs/query** · build **5.64 ms** | Conjunctive `bitmap.Roaring` intersection + BM25 top-10 |
| **8. Iceberg v2 Manifest Bounds Pruning (5 snaps)** | **0.20 ms** (pruned 4/5 files) | Avro OCF bounds skipped 80% of Parquet files before GET |

---

## 4. Live Real-Service Integration Verification (`floci 2.7.0` + `PostgreSQL 19`)

Verified end-to-end with the compiled `.tmp/duckblood` binary against real local services (no mocks):
- **AWS S3 (`floci/floci:2.7.0`, SigV4 `AWS4-HMAC-SHA256`)**: `CREATE SECRET` → `COPY ... TO 's3://duckblood-test/events.parquet'` → ranged ZSTD Parquet selective query (`1000` rows, `5249250.0`) → `glob('s3://duckblood-test/')` (`ListObjectsV2` XML).
- **Amazon S3 Tables (`floci/floci:2.7.0` + `aws s3tables`)**: `COPY ... TO 's3://.../ice_orders' (FORMAT ICEBERG)` (2 snapshots) → `aws s3tables update-table-metadata-location` → `ATTACH 'arn:aws:s3tables:us-east-1:000000000000:bucket/analytics' AS s3t (TYPE iceberg)` → `SELECT count(*), sum(amount) FROM s3t.sales.orders WHERE id >= 150` → **`50, 87250.0` in `10.27 ms` (`RGs 1/2`, `4 KiB` origin I/O)**.
- **PostgreSQL 19 DuckLake (`pkg/pg` + `floci` S3)**: Process 1 bootstrapped official `ducklake_*` tables in PostgreSQL 19, created `pgdl.trades`, inserted 3 rows to S3, and wrote a positional delete for `id = 2`; a fresh Process 2 re-attached `ducklake:postgres://...` and returned `current = (2, 95210.0)` and `AT (VERSION => 2) = (3, 98710.0)`.
