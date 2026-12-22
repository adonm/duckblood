# DuckBlood Benchmarks

Measured on **Intel Core Ultra X7 358H** (16 cores, Linux `x86_64`), **Blood `0.0.19`**, and official **DuckDB `v2.0.1 (Cyanoptera)`**.

## How to Reproduce

```sh
# Built-in Speed-of-Light & Object-Cache benchmarks (zero external dependencies)
mkdir -p .tmp && blood build duckblood.main -o .tmp/duckblood
.tmp/duckblood --conformance
.tmp/duckblood --bench

# Live paired differential & HTTP/1.1 Range benchmark against official DuckDB CLI
python3 scripts/bench_vs_duckdb.py
```

---

## 1. Binary Footprint & Linking

| Binary | Size | Dynamic Libraries (`ldd`) |
|---|---:|---|
| **DuckBlood `0.1.0`** (pure Blood) | **3.27 MiB** (3,427,416 B) | **`libc.so.6` only** |
| Official DuckDB `v2.0.1` | 74.50 MiB (78,117,056 B) | `libstdc++`, `libm`, `libgcc_s`, `libc` |

DuckBlood's native binary is **22.8× smaller** with zero C++ runtime dependency.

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
| **DuckBlood `0.1.0`** (`std.sys.Fs.read_exact_at` + zone-map & col pruning) | **5.83 ms** | **5.82×** |
| Official DuckDB `v2.0.1` | 33.95 ms | 1.00× |

### B. Live HTTP/1.1 Range Server — 5 Repeated Selective Queries (1 Session)

| Engine | Session Time | HTTP `HEAD` | HTTP `Range` | Origin Bytes | Skipped |
|---|---:|---:|---:|---:|---:|
| **DuckBlood `0.1.0`** (S3-FIFO + 64 KiB aligned coalescer + TTL metadata + footer cache) | **18.06 ms** | **1** | **3** | 547.7 KiB | **98.2%** |
| Official DuckDB `v2.0.1` (`httpfs` + `external_file_cache`) | 65.88 ms | 5 | 3 | 407.7 KiB | 98.7% |

Key takeaway: DuckBlood serves the 5-query HTTP session **3.65× faster** with **5× fewer `HEAD` round trips** (1 vs 5) because `ObjectCache` caches object metadata (with TTL + ETag validation) and parsed Parquet Thrift footers across queries. Aligned 64 KiB block rounding trades ~140 KiB of over-read on cold fills for shared aligned block reuse across overlapping queries.

### C. Live HTTP Archive Virtual Folder (`.zip/daily/events.parquet`, Zero Extraction)

```sql
SELECT group_id, count(*) AS cnt, sum(amount) AS total
FROM read_parquet('s3://lake/lake.zip/daily/events.parquet')
WHERE id >= 180000
GROUP BY group_id ORDER BY group_id LIMIT 5
```

| Engine | Latency | HTTP `HEAD` | HTTP `Range` | Origin Bytes | Skipped |
|---|---:|---:|---:|---:|---:|
| **DuckBlood `0.1.0`** | **9.56 ms** | **1** | **6** | **867.8 KiB / 30,819.8 KiB** | **97.2%** |
| Official DuckDB `v2.0.1` | — | — | — | Requires full download & extract | — |

### D. Live HTTP Scan-Pollution Resilience (4 MiB S3-FIFO Cache + 7.8 MiB Cold Scan)

Workload inside a single session with `--cache-mb 4 --range-chunk-kb 64`:
1. Run selective hot Parquet query twice (promotes hot blocks to S3-FIFO Main queue).
2. Run a 100% full-table scan over a separate **7.8 MiB** cold Parquet file (**1.9× cache budget**).
3. Re-run the hot selective Parquet query.

- **Measured post-scan extra origin bytes transferred**: **`0 B`** (total session **58.36 ms**).
- Hot Parquet blocks and footers survived a 1.9×-budget cold full-table scan completely intact in S3-FIFO's Main queue.

---

## 3. Built-In Speed-of-Light & Object-Cache Benchmarks (`.tmp/duckblood --bench`)

| Workload | Measured Result | Notes |
|---|---|---|
| **1. Scan-Pollution Hot-Set Retention** | **S3-FIFO 100.0% vs LRU 0.0%** | 40 hot blocks + 5× sequential scan (40 vs 0 survived) |
| **2. SIMD Columnar Reduction (`1M × 20`)** | **`i64` 41.5 GiB/s · `f64x4` 39.3–49.9 GiB/s** | Unrolled `@overflow(wrap)` `i64` + AVX2 `std.simd.f64x4` |
| **3. Ranged Parquet Cold Selective Query** | **145 KiB / 3,537 KiB (95.9% saved) in 0.61 ms** | Pruned 7/8 RGs, projected 3/5 cols, 2 coalesced ranges |
| **4. Ranged Parquet Warm S3-FIFO Repeat** | **0 B origin I/O · 0.34 ms/query** | Cached Thrift footer + S3-FIFO aligned blocks (5/5) |
| **5. Archive Virtual Folder (`.zip/parquet`)** | **385 KiB / 3,537 KiB (89.1% skipped) in 0.61 ms** | Zero extraction: tail CD + cut-through ranges |
