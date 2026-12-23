# DuckBlood Benchmarks

Measured on **Intel Core Ultra X7 358H** (16 cores, Linux `x86_64`), **Blood `0.0.19`**, official **DuckDB `v2.0.1 (Cyanoptera)`**, and **`geoparquet-io` (`gpio`) `v1.8.0`**.

## How to Reproduce

```sh
# Build the all-in-one 11.40 MiB binary (GeoParquet 2.0/1.1 + GDAL/OGR CLI + MVT + R-Tree Joins + CRS + FTS + Iceberg v2 + DuckLake + Postgres + AWS S3/S3 Tables + NVMe Disk Cache + Pure-Blood HTTP Range Bench/Conformance)
mkdir -p .tmp && blood build duckblood.main -o .tmp/duckblood
.tmp/duckblood --conformance
.tmp/duckblood --bench

# 100% Pure-Blood paired benchmarks (with built-in HTTP/1.1 Range server) & 134-test differential conformance vs DuckDB 2.0.1 + gpio 1.8.0
.tmp/duckblood --bench-vs-duckdb
.tmp/duckblood --conformance-vs-duckdb
```

---

## 1. Binary Footprint & Linking

| Binary / Stack | Size | Dynamic Libraries (`ldd`) | Included Extensions |
|---|---:|---|---|
| **DuckBlood `0.6.0`** (pure Blood) | **~14 MiB** | **`libc.so.6` + `libm.so.6` only** | Full DuckDB 2.0 SQL dialect (structs/maps/lists/comprehensions/lambdas/UFCS/COLUMNS/LATERAL/`USING KEY`/`ON CONFLICT`/`RETURNING`/`GROUPING SETS`/`DISTINCT ON`/`BEGIN`/`ROLLBACK`/sequences/enums/memory spill) + all 18 embedded extensions (GeoParquet 2.0/1.1/`NONE`, GDAL/OGR CLI, Uber H3, PMTiles v3, 3D Z/M, MVT v2.1, STR R-Tree Spatial Joins, FGB/GPKG/SHP/GeoJSON/KML/GPX, Multi-Band COG, PROJ/WKT2 CRS, Delta, Iceberg v2, DuckLake, SQLite, Postgres, Excel, VSS HNSW, INET, TPC-H, Full JSON, BM25 FTS, AWS SigV4/S3 Tables, Multi-Cloud, Parquet Bloom Filters, Upstream DuckDB SQLLogicTest `--slt-dir`, `--serve-ipc` Go driver, Pure-Blood HTTP Range Bench/Conformance) |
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

## 4. Differential Conformance & Live Service Verification

- **Pure-Blood Differential Conformance (`.tmp/duckblood --conformance-vs-duckdb`)**: **161/161 (100.0%)** against official **DuckDB v2.0.1** (`spatial`/GDAL/PROJ, `iceberg`, `ducklake`) and **`gpio` 1.8.0** (including Parquet Split Block Bloom Filters verified by DuckDB `parquet_metadata()`, `GEOPARQUET_VERSION 'NONE'`, `EPSG:6933`/`2154`/`3413` vs PROJ, 21 PACE `ST_*` + 3D Z, `ARG_MIN`/`MEDIAN`/`STDDEV`/`FSUM`, window frames `ROWS BETWEEN`, `ASOF JOIN`, `PIVOT`, macros, `SET VARIABLE`, multi-file `read_parquet([...], union_by_name=true)`, Delta Lake, Excel XLSX, SQLite, H3, VSS HNSW, INET, TPC-H, RGB COG `gdalwarp`, and `-batch -list -noheader`).
- **SQLLogicTest (`.tmp/duckblood --slt`)**: **124/124 (100.0%)** across 8 built-in DuckDB SQL suites.
- **Official Upstream `duckdb/duckdb/test/sql/` Validation (`.tmp/duckblood --slt-dir <duckdb>/test/sql/<cat>`)**: **6,077 / 9,886 assertions (61.5%)** across **570 official `.test` files** in 19 categories (**137 whole upstream files passing 100%**, **0 crashes/segfaults/traps**):

| Official `duckdb/test/sql/` Category | Whole Files Passed | Assertions Passed | Assertion % | Runtime |
|---|---:|---:|---:|---:|
| `conjunction` | **3 / 3** | 45 / 45 | **100.0%** | 51 ms |
| `delete` | 9 / 22 | 385 / 444 | **86.7%** | 10.4 s |
| `upsert` (`ON CONFLICT` / `INSERT OR REPLACE`) | **23 / 49** | 560 / 653 | **85.8%** | 101 ms |
| `returning` | 3 / 7 | 232 / 277 | **83.8%** | 48 ms |
| `select` | 4 / 9 | 88 / 106 | **83.0%** | 1 ms |
| `limit` | 1 / 6 | 32 / 39 | **82.1%** | 484 ms |
| `insert` (incl. 1M-row `INSERT OR REPLACE`) | 6 / 14 | 164 / 201 | **81.6%** | 2.1 s |
| `filter` | 11 / 29 | 467 / 590 | **79.2%** | 1.9 s |
| `setops` (`UNION`/`INTERSECT`/`EXCEPT` + `ALL`/`BY NAME`) | **15 / 30** | 438 / 582 | **75.3%** | 87 ms |
| `ordinality` | 0 / 2 | 18 / 26 | **69.2%** | 1 ms |
| `keywords` | 0 / 2 | 22 / 32 | **68.8%** | 0 ms |
| `projection` (`COLUMNS(*)`, `* RENAME`, lateral aliases) | 4 / 19 | 238 / 362 | **65.7%** | 102 ms |
| `binder` | 10 / 44 | 308 / 484 | **63.6%** | 8 ms |
| `topn` | 3 / 30 | 432 / 679 | **63.6%** | 9.3 s |
| `error` | 8 / 23 | 129 / 220 | **58.6%** | 9 ms |
| `pivot` | 1 / 42 | 214 / 380 | **56.3%** | 8 ms |
| `json` (all 171 upstream JSON tests) | **22 / 169** | 1,524 / 2,998 | **50.8%** | 6.4 s |
| `cast` | 7 / 54 | 721 / 1,601 | **45.0%** | 54 ms |
| `sample` (`USING SAMPLE` / `TABLESAMPLE`) | 7 / 16 | 60 / 167 | **35.9%** | 2.2 s |
| **19-Category Total** | **137 / 570** | **6,077 / 9,886** | **61.5%** | — |
- **Pure-Go Driver (`bindings/go`)**: **4/4 Go test suites passing** (`CGO_ENABLED=0`, live `database/sql` + PACE-compatible binary `Appender` + 100ms context cancellation against `.tmp/duckblood --serve-ipc`).
- **AWS S3 & Amazon S3 Tables (`floci/floci:2.7.0`, SigV4 `AWS4-HMAC-SHA256`)**: End-to-end `CREATE SECRET` → S3 Parquet R/W → `glob('s3://...')` → Iceberg v2 2-snapshot write → `aws s3tables update-table-metadata-location` → `ATTACH 'arn:aws:s3tables:...' AS s3t (TYPE iceberg)` → `SELECT ... FROM s3t.sales.orders WHERE id >= 150` (**`10.27 ms`, `RGs 1/2`, `4 KiB` origin I/O**).
- **PostgreSQL 19 DuckLake (`pkg/pg` + `floci` S3)**: Two-process persistence verified across fresh sessions (`CREATE TABLE`, `INSERT`, positional `DELETE`, `AT (VERSION => 2)` time travel).
