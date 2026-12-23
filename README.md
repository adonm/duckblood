# DuckBlood

A vectorized columnar SQL OLAP & geospatial engine written **100% in [Blood](https://github.com/anomalyco/blood)** — combining DuckDB-style vectorized query execution (`DataChunk`, SIMD/SWAR kernels, morsel parallelism, Parquet/CSV/JSON/Arrow IPC), **compile-time embedded pure-Blood extensions** (**GeoParquet 2.0 / 1.1 / `parquet-geo-only` + `geoparquet.io` (`gpio`) CLI**, **native GDAL/GIS Tier 1 R/W drivers**, **CRS `ST_Transform`**, BM25 FTS, Apache Iceberg v2, DuckLake + PostgreSQL, AWS SigV4/S3/S3 Tables — zero C++ and zero dynamic `dlopen` plugins!), and a **[`pgvs3`](https://github.com/adonm/pgvs3)-inspired object caching data plane** (sharded S3-FIFO scan-resistant block cache, aligned range-chunk coalescing, singleflight `HEAD`/fill deduplication, cached Parquet footers & dictionaries, and zero-extraction archive virtual folders).

> **Status (`0.3.0`):** 14-package pure-Blood workspace (**27/27** workspace tests passing; **0** lint findings; **27/27 = 100%** built-in conformance; **112/112 = 100%** side-by-side differential conformance vs **official DuckDB v2.0.1** + **`gpio` 1.8.0** including `gpio check all` **35/35** GeoParquet 2.0, **40/40** GeoParquet 2.0 `GEOGRAPHY`, **6/6** `parquet-geo-only` + Hilbert spatial-order verdicts, bidirectional GeoParquet 2.0 / 1.1 / FlatGeobuf / GeoPackage / Shapefile / GeoJSON interop with DuckDB `spatial` (GDAL), sub-millimeter `ST_Transform` parity vs PROJ, DuckDB `iceberg_scan` reading DuckBlood-written Iceberg v2 Avro OCF tables, and DuckLake parity; live verified against **`floci` 2.7.0** AWS S3/S3 Tables and **PostgreSQL 19**). Compiles to a **9.67 MiB** native ELF on Linux `x86_64` linked **solely against `libc.so.6` + `libm.so.6`** (**7.7× smaller** than official DuckDB v2.0.1's 74.5 MiB core binary, *with all 6 embedded extensions including pure-Blood SQLite3 GeoPackage & GDAL Tier 1 drivers!*).

> **Pre-alpha note:** Blood itself is pre-1.0 (`v0.0.19`), and Blood's `std.crypto` / `pkg/tls` / `pkg/http` / `pkg/pg` stack is unaudited. Treat DuckBlood as an experimental analytical/geospatial engine and object-caching benchmark platform, not a production database.

## Compile-Time Embedded Extensions (Max Performance, Smallest Binary)

Rather than shipping dynamic C-ABI extension shared libraries (`dlopen`, duplicated Arrow/Parquet/GDAL/PROJ/GEOS/SQLite/curl/OpenSSL/libpq runtimes, cold-download latency), DuckBlood compiles all 6 major extensions directly as pure-Blood workspace packages fused with its S3-FIFO `ObjectCache` and ranged pushdown optimizer:

| Embedded Package | Capabilities | SQL & CLI Surface |
|---|---|---|
| **`pkg/geo`** | ISO WKB/EWKB/WKT/GeoJSON, exact planar predicates, Haversine & geodesic `ST_Area_Spheroid`/`ST_Perimeter_Spheroid`, 4-wide `f64x4` SIMD bbox filter, flat-arena STR R-Tree (`query_bbox`, `knn`), **Hilbert / Quadkey / Geohash / STR** spatial indexing, pure-Blood **CRS `ST_Transform`** (`EPSG:4326`/`CRS84`/`4269`, Web Mercator `3857`, WGS84 UTM N/S `32601–32760`, CONUS Albers `5070`, LAEA Europe `3035` — `<= 0.3 mm` vs PROJ) | `ST_Point`, `ST_GeomFromText/WKB`, `ST_AsText/WKB/GeoJSON`, `ST_MakeEnvelope`, `ST_Transform`, `ST_Hilbert`, `ST_Quadkey`, `ST_Geohash`, `ST_Area[_Spheroid]`, `ST_Perimeter_Spheroid`, `ST_Length`, `ST_Centroid`, `ST_Distance[_Sphere]`, `ST_Intersects/Contains/Within/DWithin`, `ST_X/Y/XMin/YMin/XMax/YMax/NPoints` |
| **`pkg/geoio`** + `app/geo_cli.blood` | **GeoParquet 2.0 / 1.1 / `parquet-geo-only`** writer/inspector/checker (Apache Parquet native `LogicalType.GEOMETRY`/`GEOGRAPHY` + per-row-group `GeospatialStatistics` `BoundingBox` & `geospatial_types` pruning + `"geo"` v2.0.0/v1.1.0 KV metadata, optional 1.1 nested `bbox` struct, Hilbert/Quadkey/STR spatial sorting, ZSTD, PROJJSON CRS — passes `gpio check all` 35/35 & 40/40!), **FlatGeobuf v3 (`.fgb`)** ranged Hilbert R-Tree reader & writer, **OGC GeoPackage (`.gpkg`)** via pure-Blood `bsqlite` inside `MemFs` (zero `libsqlite3`), **ESRI Shapefile** (`.shp+.shx+.dbf+.prj` + zero-extraction `.shp.zip`), **GeoJSON / GeoJSONSeq**, **KML 2.2 / GPX 1.1** (`xml`), **Cloud-Optimized GeoTIFF (COG / `.tif`)** ranged tiled reader & writer (ZSTD/Deflate) | `ST_Read(uri [, layer, bbox])`, `geoparquet_meta(uri)`, `geoparquet_check(uri)`, `gpkg_layers(uri)`, `read_geotiff(uri [, bbox])`, `geotiff_meta(uri)`, `COPY ... TO '...' (FORMAT GEOPARQUET [VERSION '2.0'\|'1.1'\|'parquet-geo-only', GEOGRAPHY bool]\|FLATGEOBUF\|GEOPACKAGE\|SHAPEFILE\|GEOJSON\|GEOJSONSEQ\|KML\|GPX)`, **`duckblood geo <inspect\|check\|sort\|add\|extract\|convert\|partition> [--geoparquet-version 2.0\|1.1\|parquet-geo-only] [--geography]`** |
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
| **Multi-column & spatial range reads** | Per-column / GDAL VSICURL separate caches | **Aligned chunk planner + gap-tolerant coalescer + parallel pull window** shared across **Parquet**, **GeoParquet 1.1**, **FlatGeobuf R-Tree**, and **COG GeoTIFF tiles** |
| **Archive virtual folders** | Not supported natively over HTTP without download & extraction | **Zero-extraction ranged SQL** inside `.zip` (Store cut-through, Deflate, Zstd method 93, `.shp.zip`), `.tar`, and **Seekable Zstd `.tar.zst`/`.tzst`** (`0x8F92EAB1` jump table) |

## Measured Numbers (vs Official DuckDB v2.0.1 & `gpio` 1.8.0)

Measured on Linux `x86_64` (Intel Core Ultra X7 358H, Blood `v0.0.19`, official DuckDB `v2.0.1`, `geoparquet-io` `gpio` `v1.8.0`):

| Benchmark | DuckBlood (`0.3.0`, all 6 extensions embedded) | Reference Engine | Delta |
|---|---:|---:|---:|
| **Native binary size** | **9.67 MiB** (`libc` + `libm` only) | 74.50 MiB (`duckdb` core only; >300 MiB w/ `spatial`+GDAL+`gpio`) | **7.7× smaller** |
| **Cold CLI + local selective Parquet query** (200K rows, 30.1 MiB, median of 5) | **5.74 ms** | 34.57 ms (DuckDB 2.0.1) | **6.02× faster** |
| **Live HTTP Range: 5 repeated selective Parquet queries** (1 session) | **17.84 ms** (`HEAD=1`, 98.2% skipped) | 59.22 ms (`HEAD=5`, 98.7% skipped) | **3.32× faster, 5× fewer HEADs** |
| **Live HTTP `.zip/daily/events.parquet` cut-through (0 extraction)** | **9.67 ms** (`HEAD=1`, **97.2% skipped**) | Not natively supported | Zero extraction |
| **GeoParquet 1.1 Hilbert Sort + Nested BBox + ZSTD (50K pts)** | **52.2 ms** | 421.6 ms (`gpio 1.8.0 sort hilbert`) | **8.08× faster** |
| **GeoParquet 1.1 Best-Practices Check (50K pts)** | **1.7 ms** | 207.6 ms (`gpio 1.8.0 check all`) | **121.0× faster** |
| **FlatGeobuf v3 Hilbert R-Tree BBox Query (50K pts → 450 hits)** | **12.0 ms** (HTTP: **12.9 ms**, **73.3% skipped**) | 72.5 ms (DuckDB `spatial` / GDAL C++) | **6.05× faster** |
| **OGC GeoPackage (`.gpkg`) Write (5K pts, pure-Blood `bsqlite`)** | **40.9 ms** | 82.3 ms (DuckDB `FORMAT GDAL 'GPKG'`) | **2.01× faster** |
| **ESRI Shapefile (`.shp+.shx+.dbf+.prj`) Write (20K pts)** | **14.4 ms** | 150.6 ms (DuckDB `FORMAT GDAL 'ESRI Shapefile'`) | **10.47× faster** |
| **Live HTTP GeoParquet 1.1 bbox pruning** (50K features, 5.5 MiB) | **6.17 ms** (**96.1% origin bytes skipped**) | Requires `spatial` extension | Fused bbox pushdown |
| **Geo SIMD `f64x4` bbox filter (100K boxes)** | **0.079 ms** | — | Native AVX2 `std.simd` |
| **FTS BM25 + Roaring search (5K docs, conjunctive top-10)** | **9.56 µs/query** (104K QPS) | — | Zero-copy Roaring intersection |
| **Hardware SIMD reduction (1M × 20)** | **`i64` 42.5 GiB/s · `f64x4` 40.8 GiB/s** | — | Native AVX2 `std.simd` |

See [`BENCHMARKS.md`](BENCHMARKS.md) for full reproduction steps, live `floci` AWS S3 + S3 Tables verification, and live PostgreSQL 19 DuckLake results.

## Quickstart

Requires **[Blood](https://github.com/anomalyco/blood)** `0.0.19+` and **Clang 16+ / LLD**:

```sh
# Fetch locked Blood packages (csv, snappy, arrow, bitmap, http, pg, bsqlite, xml)
blood pkg fetch

# Verify types, 0 lint findings, and all 27 workspace tests
blood check --all-errors
blood lint pkg app
blood test

# Build the 9.67 MiB all-in-one native binary
mkdir -p .tmp && blood build duckblood.main -o .tmp/duckblood

# Run built-in conformance (27/27 = 100%) and 10 Speed-of-Light benchmarks
.tmp/duckblood --conformance
.tmp/duckblood --bench

# Run live paired benchmarks and 106-test differential conformance vs DuckDB 2.0.1 + gpio 1.8.0
python3 scripts/bench_vs_duckdb.py
python3 scripts/conformance_vs_duckdb.py
```

### Examples: `duckblood geo` (`gpio` + `ogr2ogr` Parity), GIS SQL, AWS S3 Tables, Iceberg v2 & DuckLake

```sh
# 1. `geoparquet.io` (`gpio`) + `ogr2ogr` CLI workflow — zero Python, zero GDAL C++!
.tmp/duckblood geo sort hilbert input.geojson sorted.parquet
.tmp/duckblood geo check sorted.parquet
.tmp/duckblood geo inspect sorted.parquet
.tmp/duckblood geo add quadkey --zoom 10 sorted.parquet enriched.parquet
.tmp/duckblood geo convert --dst-crs EPSG:3857 sorted.parquet web_mercator.fgb
.tmp/duckblood geo extract --bbox -125,45,-120,49 web_mercator.fgb pnw.gpkg
.tmp/duckblood geo partition --by quadkey --zoom 4 sorted.parquet out_hive_dir/

# 2. Multi-format SQL geospatial queries (auto-detects FGB, GPKG, SHP, .shp.zip, GeoJSON, KML, GPX, COG)
.tmp/duckblood --stats -c "
  SELECT name, ST_Area_Spheroid(geometry) AS area_m2, ST_Geohash(geometry, 7) AS gh
  FROM ST_Read('s3://bucket/parcels.fgb', bbox => ST_MakeEnvelope(-122.4, 47.5, -122.2, 47.7));
"
.tmp/duckblood -c "SELECT * FROM gpkg_layers('cities.gpkg');"
.tmp/duckblood -c "SELECT count(*), avg(value) FROM read_geotiff('dem_cog.tif', bbox => ST_MakeEnvelope(-122.0, 47.6, -121.6, 48.0));"

# 3. AWS SigV4 + S3 Tables ARN -> Iceberg v2 scan (works on real AWS or local floci)
.tmp/duckblood --stats -c "
  CREATE SECRET aws_s3 (
    TYPE s3, KEY_ID '...', SECRET '...', REGION 'us-east-1',
    ENDPOINT '127.0.0.1:14566', URL_STYLE 'path', USE_SSL false
  );
  ATTACH 'arn:aws:s3tables:us-east-1:000000000000:bucket/analytics' AS s3t (TYPE iceberg);
  SELECT count(*) AS cnt, sum(amount) AS total FROM s3t.sales.orders WHERE id >= 150;
"

# 4. DuckLake backed by live PostgreSQL (pure-Blood pkg/pg) + S3 Parquet data with time travel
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
```

## Workspace Layout (14 Packages)

| Path | Namespace | Role | External deps |
|---|---|---|---|
| `pkg/vfs` | `duckblood.vfs` | `Uri` + archive-split parser, `ByteRange`, `shareable service ObjectStore`, `ObjectStore.Memory`, ZIP32/ZIP64/TAR/Seekable-Zstd | None (`std` only) |
| `pkg/objcache` | `duckblood.objcache` | 16-shard `CachePadded` S3-FIFO block cache, LRU baseline, aligned range coalescer, singleflight dedup, TTL/tombstone & aux cache | `duckblood_vfs` |
| `pkg/vector` | `duckblood.vector` | `LogicalType`, `Value`, 2048-row `DataChunk`, packed `ValidityMask`, `SelectionVector`, `std.simd` `f64x4`/`i64` kernels | None (`std` only) |
| `pkg/format` | `duckblood.format` | Ranged Thrift TCompactProtocol Parquet reader/writer (ZSTD/Snappy/Gzip/Uncompressed, KV metadata, nested `bbox` structs, V1/V2 def levels, zone-map & dict cache), CSV, NDJSON, Arrow IPC | `csv`, `snappy`, `arrow` |
| `pkg/sql` | `duckblood.sql` | DuckDB-dialect SQL lexer/flat-arena Pratt parser (`FROM`-first, `::`, `* EXCLUDE`, `ATTACH`/`DETACH`, `CREATE SECRET`, `DELETE`, `AT (VERSION => N)`, `COPY` options, `PRAGMA`) | None (`std` only) |
| `pkg/geo` | `duckblood.geo` | WKB/EWKB/WKT/GeoJSON, exact planar predicates, Haversine & spheroid area/perimeter, `f64x4` SIMD bbox filter, STR R-Tree, Hilbert/Quadkey/Geohash/STR indexing, pure-Blood CRS `ST_Transform` | `duckblood_vector` |
| `pkg/geoio` | `duckblood.geoio` | GeoParquet 1.1 (`gpio` write/inspect/check), FlatGeobuf v3 (ranged Hilbert R-Tree), OGC GeoPackage (`bsqlite` MemFs), ESRI Shapefile (+ `.shp.zip`), GeoJSON/GeoJSONSeq, KML 2.2/GPX 1.1 (`xml`), COG GeoTIFF (ranged ZSTD/Deflate tiles) | `bsqlite`, `xml`, workspace pkgs |
| `pkg/fts` | `duckblood.fts` | BM25 inverted index over `bitmap.Roaring` postings, Porter stemmer, stopwords, Zstd `.dfts` cache codec | `bitmap`, `duckblood_objcache`, `duckblood_vector` |
| `pkg/aws` | `duckblood.aws` | Pure-Blood AWS SigV4 (`AWS4-HMAC-SHA256`), S3 `ListObjectsV2` XML, `S3Secret`, Amazon S3 Tables ARN & Control Plane / Iceberg REST builders | None (`std` only) |
| `pkg/iceberg` | `duckblood.iceberg` | Pure-Blood Avro OCF reader/writer, Iceberg v1/v2 `metadata.json`, manifest bounds pruning, time travel, positional deletes | `snappy`, workspace pkgs |
| `pkg/ducklake` | `duckblood.ducklake` | Official DuckLake snapshot/table/column/file/delete/stats catalog, file stats pruning, time travel, serverless JSON manifest | workspace pkgs |
| `pkg/engine` | `duckblood.engine` | Optimizer (column + zone-map + GeoParquet bbox + Iceberg/DuckLake pruning), SIMD/Geo/FTS evaluator, `ST_Read` & GIS TVFs, multi-format `COPY TO`, HashJoin/Aggregate/Window, `service HostExt` | workspace pkgs |
| `pkg/bench` | `duckblood.bench` | 27-case conformance scoreboard + 10-workload Speed-of-Light benchmark suite | workspace pkgs |
| `app/` | `duckblood` | `LiveObjectStore` (`std.sys.Fs.read_exact_at` + SigV4 `pkg/http` Range/PUT/ListObjectsV2), `LiveHostExt` (S3 Tables + `pkg/pg` PostgreSQL DuckLake), SQL CLI & `duckblood geo` (`gpio`) CLI | `http`, `pg`, workspace pkgs |

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — system invariants, S3-FIFO & coalescing design, embedded extensions & Tier 1 GIS drivers architecture, and pure-Blood capability boundaries.
- [`BENCHMARKS.md`](BENCHMARKS.md) — measured Speed-of-Light, paired DuckDB v2.0.1 + `gpio` 1.8.0 benchmarks, live `floci` AWS S3/S3 Tables, and live PostgreSQL 19 DuckLake results.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
