# DuckBlood Benchmarks & Conformance

- **Historical microbenchmarks (Sections 1–3):** Measured on **Intel Core Ultra X7 358H** (16 cores, Linux `x86_64`) against official **DuckDB `v2.0.1 (Cyanoptera)`** and **`geoparquet-io` (`gpio`) `v1.8.0`** (preserved from `v0.3`–`v0.8` runs; Wave 37 refreshes steady-state OLAP parity via `blood bench`, `blood profile`, and `xtask bench-gate`).
- **Conformance scoreboard (Section 4):** Machine-verified **Wave 41 (`e129d24`, Blood `v0.0.30`)** results from [`baselines/wave-history.json`](baselines/wave-history.json) and [`baselines/slt/`](baselines/slt/).

## How to Reproduce (Blood `v0.0.30`)

```sh
# Build optimized native binary (separated output dirs preserve Blood warm build receipts)
just build                                       # release build (.tmp/duckblood)
blood build duckblood.main --opt 3 --lto thin -o .tmp/build/opt3-thin/duckblood

# Blood-native microbenchmarks & compiler-integrated profiling
just bench-blood                                 # blood bench (--save TAG / --compare TAG)
just profile-blood                               # blood profile (--lines / --alloc / --static / --prove / --against)

# Built-in Speed-of-Light, object-cache, and paired DuckDB/gpio harnesses
.tmp/duckblood --conformance
.tmp/duckblood --bench
.tmp/duckblood --bench-vs-duckdb
.tmp/duckblood --conformance-vs-duckdb
just bench-versus                                # pinned-core interleaved A/B + DuckDB benchmark

# Full 19-suite upstream DuckDB core & extension SLT sweep against tracked baselines
just ext-sweep all
```

---

## 1. Binary Footprint & Linking

| Binary / Stack | Size | Dynamic Libraries (`ldd`) | Included Extensions |
|---|---:|---|---|
| **DuckBlood `0.8.0`** (pure Blood) | **19.81 MiB** (`20,776,016 B`) | **`libc.so.6` + `libm.so.6` only** | Full DuckDB 2.0 SQL dialect (`MERGE INTO`, SQL:2016 `MATCH_RECOGNIZE`, `CREATE TRIGGER`, `COMMENT ON`, `ALTER SEQUENCE`, `WITH ... (COPY/MACRO)`, `SAVEPOINT`/`ROLLBACK TO`, `EXPORT`/`IMPORT DATABASE`, `COPY FROM DATABASE`, `EXPORT_STATE`/`COMBINE`/`FINALIZE`, generated columns, `CHECK` constraints, `pg_catalog`/`information_schema`/`duckdb_*`/`SQL_AUTO_COMPLETE`/`SNIFF_CSV`/`PG_TIMEZONE_NAMES`, `CHECK_PEG_PARSER`, `JSON_EXECUTE_SERIALIZED_SQL`, dynamic `ROWS`/`RANGE`/`GROUPS` window frames + `FILL`, `MARK` join, correlated subqueries, `ALTER TABLE`, `UNION`/`VARIANT` types, **official Blood `decimal` 96-bit exact base-10, `sketch` HLL/KLL/CountMin, `time` RFC 8536/9636 TZif IANA time zones, streaming/on-disk `bsqlite` + ACID WAL SQLite DuckLake catalog, and 29-export zero-`unsafe` C-ABI v2**) + all 18 embedded extensions (GeoParquet 2.0/1.1/`NONE`, GDAL/OGR CLI, Uber H3, PMTiles v3, 3D Z/M, MVT v2.1, STR R-Tree Spatial Joins, FGB/GPKG/SHP/GeoJSON/KML/GPX, Multi-Band COG, PROJ/WKT2 CRS, Delta, Iceberg v2, DuckLake, SQLite, Postgres, Excel, VSS HNSW, INET, TPC-H, Full JSON, BM25 FTS, AWS SigV4/S3 Tables, Multi-Cloud, Parquet Bloom Filters, Multi-connection Upstream DuckDB SQLLogicTest `--slt-dir`, `--serve-ipc` Go driver, Pure-Blood HTTP Range Bench/Conformance) |
| Official DuckDB `v2.0.1` | 74.50 MiB (78,117,056 B) | `libstdc++`, `libm`, `libgcc_s`, `libc` | Core binary only (`spatial`/GDAL/PROJ, `fts`, `iceberg`, `ducklake`, `aws`, `httpfs`, `postgres`, and Python/PyArrow `gpio` add >250 MiB) |

DuckBlood's single all-in-one static binary is **6.5× smaller** than DuckDB's core binary alone (and >30× smaller than DuckDB + `spatial` + GDAL + `gpio`), with zero C++ runtime, zero Python, zero `libgdal`, zero `libproj`, and zero `libsqlite3`.

---

## 2. Live Paired Benchmarks vs Official DuckDB v2.0.1 & `gpio` 1.8.0

Dataset (Sections A–D): **200,000 rows, 6 columns, 10 row groups** (`events.parquet`, **30.10 MiB**, written by DuckDB 2.0.1) plus `lake.zip` wrapping `daily/events.parquet` with ZIP Store (**30.10 MiB**). Every query verifies bit-exact identical output.

### A. Local Parquet Cold CLI Startup + Selective Query (5 Interleaved Rounds)

```sql
SELECT group_id, count(*) AS cnt, sum(amount) AS total
FROM read_parquet('events.parquet')
WHERE id >= 180000
GROUP BY group_id ORDER BY group_id LIMIT 5
```

| Engine | Median Latency | Speedup |
|---|---:|---:|
| **DuckBlood `0.3.0`** (`std.sys.Fs.read_exact_at` + zone-map & col pruning) | **5.74 ms** | **6.02×** |
| Official DuckDB `v2.0.1` | 34.57 ms | 1.00× |

### B. Live HTTP/1.1 Range Server — 5 Repeated Selective Queries (1 Session)

| Engine | Session Time | HTTP `HEAD` | HTTP `Range` | Origin Bytes | Skipped |
|---|---:|---:|---:|---:|---:|
| **DuckBlood `0.3.0`** (S3-FIFO + 64 KiB aligned coalescer + TTL metadata + footer cache) | **17.84 ms** | **1** | **3** | 547.7 KiB | **98.2%** |
| Official DuckDB `v2.0.1` (`httpfs` + `external_file_cache`) | 59.22 ms | 5 | 3 | 407.7 KiB | 98.7% |

DuckBlood completes the 5-query HTTP session **3.32× faster** with **5× fewer `HEAD` round trips** (1 vs 5).

### C. Live HTTP Archive Virtual Folder (`.zip/daily/events.parquet`, Zero Extraction)

| Engine | Latency | HTTP `HEAD` | HTTP `Range` | Origin Bytes | Skipped |
|---|---:|---:|---:|---:|---:|
| **DuckBlood `0.3.0`** | **9.67 ms** | **1** | **6** | **867.8 KiB / 30,819.8 KiB** | **97.2%** |
| Official DuckDB `v2.0.1` | — | — | — | Requires full download & extract | — |

### D. Live HTTP Scan-Pollution Resilience (4 MiB S3-FIFO Cache + 7.8 MiB Cold Scan)

- **Measured post-scan extra origin bytes transferred**: **`0 B`** (total session **60.57 ms**) — hot Parquet blocks survived a **1.9×-budget** cold full-table scan in the S3-FIFO Main queue.

### E. Tier 1 Geospatial I/O Benchmarks vs `gpio` 1.8.0 & DuckDB 2.0.1 `spatial` (GDAL C++)

| Workload (Paired CLI, Median of 3–5 runs) | DuckBlood `0.3.0` (Pure Blood) | Reference Engine | Speedup |
|---|---:|---:|---:|
| **GeoParquet 1.1 Hilbert Sort + Nested BBox + ZSTD (50K pts)** | **52.2 ms** | 421.6 ms (`gpio 1.8.0 sort hilbert`) | **8.08× faster** |
| **GeoParquet 1.1 Best-Practices Check (50K pts)** | **1.7 ms** | 207.6 ms (`gpio 1.8.0 check all`) | **121.0× faster** |
| **FlatGeobuf v3 Hilbert R-Tree BBox Query (50K pts → 450 hits)** | **12.0 ms** | 72.5 ms (DuckDB `spatial` / GDAL C++) | **6.05× faster** |
| **FlatGeobuf v3 Live HTTP Range R-Tree Query (50K pts, 8.1 MiB)** | **12.9 ms · 2,176 KiB / 8,138 KiB (73.3% skipped)** | — | Ranged Hilbert R-Tree over `ObjectCache` |
| **OGC GeoPackage (`.gpkg`) Write (5K pts, pure-Blood `bsqlite`)** | **40.9 ms** | 82.3 ms (DuckDB `FORMAT GDAL 'GPKG'`) | **2.01× faster** |
| **ESRI Shapefile (`.shp+.shx+.dbf+.prj`) Write (20K pts)** | **14.4 ms** | 150.6 ms (DuckDB `FORMAT GDAL 'ESRI Shapefile'`) | **10.47× faster** |
| **GeoParquet 1.1 Live HTTP BBox Pruning (50K pts, 5.5 MiB)** | **6.17 ms · 222.4 KiB / 5,662 KiB (96.1% skipped)** | Requires `spatial` extension | Row-group bbox stats pushdown |

### F. CRS `ST_Transform` Accuracy vs Official DuckDB `spatial` (C++ PROJ)

| Transformation | Sample Point | `|dx|` vs PROJ | `|dy|` vs PROJ |
|---|---|---:|---:|
| `EPSG:4326` → `EPSG:3857` (Web Mercator) | Seattle (`-122.3321, 47.6062`) | **`0.0000 m`** | **`0.0000 m`** |
| `EPSG:4326` → `EPSG:32610` (WGS84 UTM 10N) | Seattle (`-122.3321, 47.6062`) | **`0.0000 m`** | **`0.0003 m`** |
| `EPSG:4326` → `EPSG:32756` (WGS84 UTM 56S) | Sydney (`151.2093, -33.8688`) | **`0.0000 m`** | **`0.0001 m`** |
| `EPSG:4326` → `EPSG:5070` (CONUS Albers) | Seattle & NYC | **`0.0000 m`** | **`0.0000 m`** |
| `EPSG:4326` → `EPSG:3035` (LAEA Europe) | Paris & Berlin | **`0.0000 m`** | **`0.0000 m`** |

---

## 3. Built-In Speed-of-Light & Object-Cache Benchmarks (`.tmp/duckblood --bench`)

| Workload | Measured Result | Notes |
|---|---|---|
| **1. Scan-Pollution Hot-Set Retention** | **S3-FIFO 100.0% vs LRU 0.0%** | 40 hot blocks + 5× sequential scan (40 vs 0 survived) |
| **2. SIMD Columnar Reduction (`1M × 20`)** | **`i64` 42.5 GiB/s · `f64x4` 40.8 GiB/s** | Unrolled `@overflow(wrap)` `i64` + AVX2 `std.simd.f64x4` |
| **3. Ranged Parquet Cold Selective Query** | **146 KiB / 3,538 KiB (95.8% saved) in 0.65 ms** | Pruned 7/8 RGs, projected 3/5 cols, 2 coalesced ranges |
| **4. Ranged Parquet Warm S3-FIFO Repeat** | **0 B origin I/O · 0.35 ms/query** | Cached Thrift footer + S3-FIFO aligned blocks (5/5) |
| **5. Archive Virtual Folder (`.zip/parquet`)** | **387 KiB / 3,539 KiB (89.1% skipped) in 0.45 ms** | Zero extraction: tail CD + cut-through ranges |
| **6. Geo SIMD `f64x4` BBox Filter (100K boxes)** | **0.079 ms** (286 matches) | 4-wide AVX2/NEON `std.simd.f64x4` predicate |
| **7. FTS BM25 + Roaring Search (5K docs)** | **9.56 µs/query** · build **4.48 ms** | Conjunctive `bitmap.Roaring` intersection + BM25 top-10 |
| **8. Iceberg v2 Manifest Bounds Pruning (5 snaps)** | **0.15 ms** (pruned 4/5 files) | Avro OCF bounds skipped 80% of Parquet files before GET |
| **9. GeoParquet 1.1 Hilbert Sort + Ranged Prune (4K pts)** | **write 2.70 ms · query 0.21 ms (pruned 3/4 RGs)** | Hilbert curve + nested bbox covering + ZSTD via S3-FIFO |
| **10. FlatGeobuf v3 Hilbert R-Tree Ranged BBox (4K pts)** | **write 1.93 ms · query 0.29 ms (192 KiB read)** | Zero C++: Packed Hilbert R-Tree ranged fetch via `ObjectCache` |

---

### G. v0.4 Persistent NVMe Disk Cache, STR R-Tree Spatial Joins & GDAL/OGR CLI (`.tmp/duckblood --bench-vs-duckdb`)

| Workload | DuckBlood `0.4.0` (Pure Blood) | Reference Engine | Delta |
|---|---:|---:|---:|
| **STR R-Tree Spatial Join (2,000 pts × 500 polygons, `ST_Intersects`)** | **4.1 ms** | 71.5 ms (DuckDB 2.0.1 `spatial`) | **17.50× faster** |
| **Persistent NVMe Disk Cache (`--disk-cache-dir`) Cold HTTP CLI Run** | **7.6 ms** (`HEAD=1, RANGE=3, 547.7 KiB`) | — | Populates immutable `(uri, etag, range)` blocks on disk |
| **Persistent NVMe Disk Cache Warm 2nd Fresh CLI Process** | **5.7 ms** (`HEAD=0, RANGE=0, 0 B origin`) | — | **100% offline disk-tier hit across processes** |
| **`ogr2ogr` `/vsis3/` FGB → EPSG:3857 GeoParquet 2.0 (`-spat -t_srs`)** | **13.5 ms** (`2,688 KiB`, **67.0% skipped**) | — | Hilbert R-Tree Range GETs over `ObjectCache` |
| **`ogrinfo -so -al` GeoParquet 2.0** | **1.4 ms** | — | Zero C++ GDAL |
| **`gdal_translate` COG `-projwin` + `-outsize 50% 50%` (`ZSTD`)** | **1.2 ms** | — | Ranged COG tile fetch + pure-Blood ZSTD re-encode |
| **`gdalinfo -stats` COG GeoTIFF** | **1.1 ms** | — | Exact min/max/mean/stddev skipping `GDAL_NODATA` |

---

## 4. Conformance & Live Service Verification (Wave 41 — `e129d24`)

- **All 19 Upstream DuckDB Core & Extension SLT Suites (`just ext-sweep`, Blood `v0.0.30`):** **8,191 / 11,769 PASS (+48 vs Wave 40: `core-sql` +24, `ducklake` +22, `iceberg` +2)** (**93.84% assertions**, **80.93% runnable**, **13 of 19 suites at 100% runnable**, **0 crashes**, **0 timeouts**, **0 regressions**). With local harnesses (`--enable-local-harnesses`, powered by **`blood-floci v0.6.0`** strict SigV4 + `--iceberg-mock`): **8,581 / 11,769 PASS** — `iceberg` **430/1,202** (467 skip, 88.4% asserts), `httpfs` **103/116** (5 skip, 99.6% asserts), `aws` **53/93** (36 skip, 87.0% asserts). Source of truth: [`baselines/wave-history.json`](baselines/wave-history.json) and [`baselines/slt/*.json`](baselines/slt/).
- **Wave 41 Pinned-Core OLAP Perf (`xtask bench-versus`, 5 rounds, cores 0–3, 4 threads, THP, `e129d24` vs DuckDB v2.0.1):** **8/8 result parity** and **2.6×–5.6× faster than DuckDB v2.0.1** (`0.18×–0.38×`, release binary **64.3 MB** linking `libc.so.6` + `libm.so.6` only): `agg_i64_low_card_500k` **19.6 ms** (0.38× DuckDB), `agg_i64_high_card_300k` **12.2 ms** (0.23×), `agg_i64_runs_500k` **12.3 ms** (0.27×), `agg_case_filter_500k` **12.9 ms** (0.26×), `join_i64_200kx50k` **10.9 ms** (0.21×), `join_selective_400kx5k` **7.7 ms** (0.18×), `topn_i64_500k` **13.0 ms** (0.29×), `window_200k` **12.7 ms** (0.20×).
- **Track 37H OLAP Perf (`xtask bench-gate`, warm ABBA, SF=1, 4 threads, cores 0–3, `605729a`):** **14/14 faster** vs Wave 36 base (`tpch_q1` **4.45×**, `tpch_q3` **21.76×**, `tpch_q6` **7.16×**, `tpch_q12` **16.28×**, `cb_str_groupby` **1.74×**, `cb_str_filter_topn` **5.14×** [0.99× DuckDB], `cb_count_distinct` **6.86×** [0.61× DuckDB], H2O **1.24×–1.70×**, Parquet **1.18×–1.63×**, TPC-H RSS **−800 MiB**).

| Suite | Pass / Total | Skip | Fail | Timeout | Assert % | Runnable % | Delta vs W40 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `core-geoparquet` | **9 / 9** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `spatial` | **159 / 159** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `excel` | **36 / 36** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `fts` | **35 / 35** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `vss` | **17 / 17** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `inet` | **12 / 12** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-fuzzer` | **280 / 280** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-issues` | **252 / 252** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-optimizer` | **477 / 482** | 5 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `delta` | **74 / 118** | 44 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-extension` | **33 / 44** | 11 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `sqlite` | **87 / 136** | 49 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `postgres` | **11 / 239** | 228 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-parquet` | **135 / 136** | 0 | 1 | 0 | 99.96% | 99.26% | +0 |
| `aws` | **39 / 93** *(53 live)* | 51 | 3 | 0 | 84.61% | 92.86% | +0 |
| `core-sql` | **5,506 / 6,156** | 39 | 611 | 0 | **98.30%** | **90.01%** | **+24** |
| `httpfs` | **45 / 116** *(103 live)* | 43 | 28 | 0 | 90.06% | 61.64% | +0 |
| `ducklake` | **872 / 2,247** | 218 | 1,157 | 0 | 85.96% | 42.98% | **+22** |
| `iceberg` | **112 / 1,202** *(430 live)* | 960 | 130 | 0 | 82.00% | 46.28% | **+2** |
| **ALL 19 SUITES** | **8,191 / 11,769** *(8,581 live)* | **1,648** | **1,930** | **0** | **93.84%** | **80.93%** | **+48** |

- **Workspace & Binding Tests:** **835/835** native workspace tests, **133/133** pure VM tests, **39** `pkg/verify` suites, **33** `@budget` files, **4/4** live Go driver tests (`CGO_ENABLED=0`), and **23/23** (+1 optional ADBC skip) Python DB-API tests.
- **Pure-Blood Differential Conformance (`.tmp/duckblood --conformance-vs-duckdb`):** **161/161 (100.0%)** against official **DuckDB v2.0.1** (`spatial`/GDAL/PROJ, `iceberg`, `ducklake`) and **`gpio` 1.8.0**.
- **Built-In Conformance & SQLancer:** **27/27 (100.0%)** built-in conformance and **160/160 (32 seeds, 0 failures)** `xtask sqlancer`.
- **AWS S3 & Amazon S3 Tables (`floci`, SigV4 `AWS4-HMAC-SHA256`):** End-to-end `CREATE SECRET` → S3 Parquet R/W → `glob('s3://...')` → Iceberg v2 2-snapshot write → `ATTACH 'arn:aws:s3tables:...' AS s3t (TYPE iceberg)` → selective query (**`10.27 ms`, `RGs 1/2`, `4 KiB` origin I/O**).
- **PostgreSQL 19 DuckLake (`pkg/pg` + `floci` S3):** Two-process persistence verified across fresh sessions (`CREATE TABLE`, `INSERT`, positional `DELETE`, `AT (VERSION => 2)` time travel).
