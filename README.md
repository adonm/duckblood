# DuckBlood

A vectorized columnar SQL OLAP & geospatial engine written **100% in [Blood](https://github.com/anomalyco/blood)** — combining DuckDB-style vectorized query execution (`DataChunk`, SIMD/SWAR kernels, morsel parallelism, Parquet/CSV/JSON/Arrow IPC), **compile-time embedded pure-Blood extensions** (**GeoParquet 2.0 / 1.1 / `parquet-geo-only` + `geoparquet.io` (`gpio`) CLI**, **native GDAL/GIS Tier 1 R/W drivers**, **CRS `ST_Transform`**, BM25 FTS, Apache Iceberg v2, DuckLake + PostgreSQL, AWS SigV4/S3/S3 Tables — zero C++ and zero dynamic `dlopen` plugins!), and a **[`pgvs3`](https://github.com/adonm/pgvs3)-inspired object caching data plane** (sharded S3-FIFO scan-resistant block cache, aligned range-chunk coalescing, singleflight `HEAD`/fill deduplication, cached Parquet footers & dictionaries, and zero-extraction archive virtual folders).

> **Status (`0.17.0`, Blood `v0.0.21`):** 26-package **100% pure-Blood** workspace powered by Blood `v0.0.21`'s official built-in packages (`bsqlite`, `decimal`, `sketch`, `time`, `pg`, `http`, `csv`, `arrow`, `snappy`, `lz4`, `bitmap`, `xml`, `regex`, `verify`) — zero Python, zero C++/FFI in `pkg/*` — featuring a **pure-Blood dual-protocol HTTP/1.1 server (`--serve`) speaking BOTH [Chargewire 1.0](https://github.com/gizmodata/chargewire) (rich Arrow IPC streams incl. `Decimal128`/`MonthDayNanoInterval`/`List`/`Struct`/`Map` + LZ4/Zstd + Flight SQL metadata + partitioned bulk ingest + async cancel/timeout) AND [DuckDB Quack v3](https://github.com/duckdb/duckdb-quack) (`BinarySerializer` V2_0_0 RPC)** on the same port, verified live end-to-end against **official `duckdb v2.0.1` (`LOAD quack; ATTACH 'quack:...'`)**, **official `libadbc_driver_chargewire.so v2.5.2` + Python ADBC (89/89 + Go 35+)**, and **official `chargewire-conformance 2.7.1`** (**138/138 executable tests = 100%** across 10 core suites incl. `test_partitioned_ingest` 14/14, `test_ingest` 23/23, `test_prepared` 16/16, `test_control` 8/8, `test_sessions` 24/24, `test_metadata` 17/17, `test_openapi` 17/17)! **354/354** workspace tests passing (incl. **16 Blood `pkg/verify` PBT + exhaustive `verify.Model` suites**); **0** lint findings; **27/27 = 100%** built-in conformance; **124/124 = 100%** built-in SQLLogicTest assertions across 8 suites; **161/161 = 100%** pure-Blood differential conformance vs **official DuckDB v2.0.1** + **`gpio` 1.8.0**; **131,114 / 140,562 (93.28%)** real assertions passing across **ALL 82 official upstream `duckdb/duckdb/test/sql/` categories (6,156 `.test` files)** — **3,563 whole upstream files passing 100%** (+77 files / **+1,005 asserts** / **-1,036 fails** over `0.16.0`, **30 TO**, **0 crashes** — including **100%** `conjunction`, `connect` & `vector_types`, **99.3%** `match_recognize` & `parallelism`, **98.7%** `trigger` (**0 TO**), **98.5%** `peg_parser`, **98.3%** `cast`, **98.1%** `settings`, **98.0%** `upsert`, **97.5%** `export` (**0 TO**), **97.3%** `window` (**0 TO**), **97.2%** `parser`, **96.6%** `explain`, **96.4%** `alter` (**0 TO**), **96.2%** `multi_file` (**0 TO**), **96.1%** `update` (**0 TO**), **95.9%** `transactions` (**0 TO**), **95.5%** `extensions`, **95.4%** `sql_export`, **95.1%** `join` (1 TO), **95.0%** `delete` (**0 TO**) & `index`, **94.9%** `constraints`, **94.5%** `function` (**0 TO**) & `optimizer`, **94.3%** `pragma` & `progress`, **94.2%** `storage`, **93.8%** `topn`, **93.5%** `aggregate` (1 TO), **93.4%** `subquery` (**0 TO**) & `merge`, **93.1%** `secrets` (**0 TO**), **92.7%** `catalog` (**0 TO**), `cte` & `prepared`, **92.6%** `json` (1 TO), **92.5%** `insert`, **92.2%** `pg_catalog`, **92.0%** `filter`, **91.8%** `order`, **91.7%** `timezone`, **91.4%** `types` (2 TO), `setops` & `serialization`, **90.3%** `returning`, **89.6%** `attach` (**0 TO**), **88.3%** `copy`, **85.2%** `logging`, **84.2%** `collate`, **83.6%** `table_function` (**0 TO**), **80.4%** `binder`, **77.2%** `sample`); live **pure-Go `CGO_ENABLED=0` `database/sql` + binary `Appender`** tests passing (4/4); **zero-`unsafe` 29-export C-ABI v2 `libduckblood.so` + `duckblood.h`** cdylib; **12 reusable Apache-2.0 standalone `blood-*` ecosystem packages** (all upgraded to Blood `v0.0.21`) published on GitHub (`blood-inet`, `blood-geo`, `blood-aws`, `blood-s3fifo`, `blood-hnsw`, `blood-bm25`, `blood-xlsx`, `blood-pmtiles`, `blood-quack-wire`, `blood-geoio`, `blood-chargewire`, `blood-sqlparser`). Compiles to a **~29 MiB** native ELF on Linux `x86_64` linked **solely against `libc.so.6` + `libm.so.6`** (**2.57× smaller** than official DuckDB v2.0.1's 74.50 MiB core binary).

> **Pre-alpha note:** Blood itself is pre-1.0 (`v0.0.21`), and Blood's `std.crypto` / `pkg/tls` / `pkg/http` / `pkg/pg` stack is unaudited. Treat DuckBlood as an experimental analytical/geospatial engine and object-caching benchmark platform, not a production database.

## Compile-Time Embedded Extensions (Max Performance, Smallest Binary)

Rather than shipping dynamic C-ABI extension shared libraries (`dlopen`, duplicated Arrow/Parquet/GDAL/PROJ/GEOS/SQLite/curl/OpenSSL/libpq runtimes, cold-download latency), DuckBlood compiles all 6 major extensions directly as pure-Blood workspace packages fused with its S3-FIFO `ObjectCache` and ranged pushdown optimizer:

| Embedded Package | Capabilities | SQL & CLI Surface |
|---|---|---|
| **`pkg/geo`** | ISO WKB/EWKB/WKT/GeoJSON (**2D + 3D `Z`/`M`**), exact planar & topological predicates (`ST_Intersects/Contains/ContainsProperly/Covers/CoveredBy/Within/Touches/Equals/DWithin`), **STR R-Tree Spatial Joins**, constructive & affine ops (`ST_Simplify`, `ST_Buffer`, `ST_ConvexHull`, `ST_Clip`, `ST_Intersection`, `ST_Union`, `ST_Difference`, `ST_MinimumRotatedRectangle`, `ST_PointOnSurface`, `ST_Translate/Scale/Rotate`, `ST_RemoveRepeatedPoints`, `ST_CollectionExtract`, `ST_Dump`, `ST_Force2D`, 3-arg `ST_MakeValid`), **Mapbox Vector Tiles v2.1**, **Uber H3** (`h3_*` 20-face icosahedral index), **CRS `ST_Transform`** (`EPSG:4326/3857/6933/2154/3978/27700/2157/3413/3031/5070/3035`, 120 UTM zones, **LCC 2SP / Custom TM / Polar Stereo / EASE-Grid 2.0 / 7-param Helmert / PROJ & WKT2 parser**) | Full `ST_*` + `H3_*` SQL surface |
| **`pkg/geoio`** + `app/geo_cli.blood` + `app/gdal_cli.blood` | **GeoParquet 2.0 / 1.1 / `parquet-geo-only` / `NONE`** (native `GEOMETRY`/`GEOGRAPHY`, `GeospatialStatistics`, Bloom filters), **FlatGeobuf v3** ranged Hilbert R-Tree, **OGC GeoPackage** (`bsqlite`), **ESRI Shapefile** (+ `.shp.zip`), **GeoJSON / GeoJSONSeq**, **KML / GPX**, **Multi-Band RGB/RGBA & Typed COG GeoTIFF** (auto pyramid overviews, Bilinear/Cubic/Average resampling, CRS warp), **full GDAL/OGR CLI** (`ogr2ogr`, `ogrinfo`, `gdalinfo`, `gdal_translate`, `gdalwarp`, `gdaladdo`, GDAL 3.11+ `gdal`, `/vsi*`, BusyBox `argv[0]` symlinks) | `ST_Read`, `geoparquet_meta/check`, `gpkg_layers`, `read_geotiff`, `geotiff_meta`, `duckblood geo ...`, `duckblood ogr2ogr\|ogrinfo\|gdalinfo\|gdal_translate\|gdalwarp\|gdaladdo\|gdal ...` |
| **`pkg/pmtiles`** | **PMTiles v3** ranged HTTP/S3 tile archive R/W (>90% origin bytes skipped via Hilbert IDs + leaf directories) & **MBTiles 1.3** (`bsqlite` in `MemFs`) | `pmtiles_meta`, `pmtiles_tile`, `mbtiles_meta`, `mbtiles_tile` |
| **`pkg/delta`**, **`pkg/iceberg`**, **`pkg/ducklake`** | **Delta Lake** (`_delta_log/*.json` + Parquet checkpoints + stats pruning + time travel + writer), **Apache Iceberg v2** (Avro OCF + `field_id` evolution + bounds pruning), **Multi-Schema DuckLake** (+ CDF + live PostgreSQL `pkg/pg`) | `delta_scan/history`, `iceberg_scan/snapshots/metadata`, `ATTACH 'ducklake:...'`, `COPY ... FORMAT DELTA\|ICEBERG` |
| **`pkg/sqlite_ext`**, **`pkg/excel`**, **`app/pg_ducklake.blood`** | **SQLite3 scanner/writer** (`bsqlite`), **PostgreSQL federated query/scanner** (`pkg/pg`), **Excel `.xlsx` reader/writer** (pure-Blood ZIP + `pkg/xml`), **full JSON extension** (`json_valid/exists/type/keys/array_length/structure/object/array/merge_patch/strip_nulls/each` + JSON Pointer) | `ATTACH ... TYPE sqlite\|postgres`, `sqlite_scan/tables/query`, `postgres_query`, `read_xlsx`, `xlsx_sheets`, `COPY ... FORMAT XLSX`, `json_*` |
| **`pkg/fts`**, **`pkg/vss`**, **`pkg/inet`**, **`pkg/tpch`** | **BM25 + Roaring FTS** (positional phrases/slop/prefix/fuzzy, `.dfts` v2), **VSS** (SIMD `f32x4` cosine/L2/IP + **HNSW ANN index**), **INET/CIDR** IPv4/IPv6 analytics, **TPC-H `dbgen`** (all 8 tables + Q1–Q19) | `PRAGMA create_fts_index`, `PRAGMA create_hnsw_index`, `hnsw_search`, `array_cosine_similarity`, `inet_contains`, `PRAGMA tpch(sf)` |
| **`pkg/aws`** + **`pkg/cloud`** + **`app/host_vfs.blood`** | **AWS SigV4** + S3 Multipart + Scoped Secrets + S3 Tables, **Multi-Cloud URIs** (`hf://` Hugging Face, `gs://` GCS, `az://`/`abfs://`/`abfss://`, `r2://`), **NVMe Disk Cache** | `CREATE SECRET`, `ATTACH 'arn:aws:s3tables:...'`, `read_parquet('hf://...')`, `--disk-cache-dir` |
| **`pkg/chargewire`** + **`pkg/quack`** + `app/proto_server.blood` | **Dual-Protocol Pure-Blood Server (`--serve`)** speaking **Chargewire 1.0** (HTTP/1.1 + Arrow IPC streams `None`/`LZ4_FRAME`/`ZSTD` + Flight SQL metadata + single/multipart bulk ingest + prepared statements + sessions/txs) **AND** **DuckDB Quack v3** (`POST /quack`, DuckDB v2.0.1 `BinarySerializer` V2_0_0 RPC, `ATTACH` catalog, `FETCH` pagination, `SEND_DATA` bulk upload) simultaneously on one port — zero CGO/protobuf/gRPC, works directly with official `duckdb v2.0.1` (`LOAD quack`), official `adbc-driver-chargewire` (Go/Python/C), and `chargewire-conformance` | `duckblood --serve 127.0.0.1:9494 --username chargewire --password secret`, `ATTACH 'quack:localhost:9494'`, `adbc_driver_chargewire` |
| **`bindings/go`** + **`bindings/capi`** + **`pkg/slt`** | **Pure-Go `CGO_ENABLED=0` `database/sql` driver + PACE-compatible binary `Appender`** (`--serve-ipc`), **C-ABI `libduckblood.so` + `duckblood.h`** (`cdylib`), **Full Upstream DuckDB SQLLogicTest Runner** (`--slt`, `--slt-dir` with nested `loop`/`foreach`, `require`, `restart`, `<REGEX>:`, `<FILE>:`, query labels, RFC 1321 MD5 hashes, JSON & failure-cluster scoreboards) | `sql.Open("duckblood", ...)`, `NewAppenderFromConn`, `duckblood_eval_sql_json`, `duckblood --slt-dir <duckdb>/test/sql` |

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

| Benchmark | DuckBlood (`0.4.0`, all 6 extensions embedded) | Reference Engine | Delta |
|---|---:|---:|---:|
| **Native binary size** | **11.40 MiB** (`libc` + `libm` only) | 74.50 MiB (`duckdb` core only; >300 MiB w/ `spatial`+GDAL+`gpio`) | **6.5× smaller** |
| **STR R-Tree Spatial Join (2K pts × 500 polygons)** | **4.1 ms** | 71.5 ms (DuckDB 2.0.1 `spatial`) | **17.50× faster** |
| **Persistent NVMe Disk Cache (`--disk-cache-dir`, 2nd fresh CLI run)** | **5.7 ms (`0 B` origin I/O, `HEAD=0`)** | 7.6 ms cold (`547.7 KiB`) | **100% offline warm hit** |
| **Cold CLI + local selective Parquet query** (200K rows, 30.1 MiB, median of 5) | **5.95 ms** | 33.99 ms (DuckDB 2.0.1) | **5.71× faster** |
| **Live HTTP Range: 5 repeated selective Parquet queries** (1 session) | **16.81 ms** (`HEAD=1`, 98.2% skipped) | 52.26 ms (`HEAD=5`, 98.7% skipped) | **3.11× faster, 5× fewer HEADs** |
| **Live HTTP `.zip/daily/events.parquet` cut-through (0 extraction)** | **7.89 ms** (`HEAD=1`, **97.2% skipped**) | Not natively supported | Zero extraction |
| **GeoParquet 2.0 Hilbert Sort + ZSTD (50K pts)** | **51.0 ms** | 327.5 ms (`gpio 1.8.0 sort hilbert`) | **6.43× faster** |
| **GeoParquet 2.0 Best-Practices Check (50K pts)** | **1.4 ms** | 222.4 ms (`gpio 1.8.0 check all`) | **155.9× faster** |
| **FlatGeobuf v3 Hilbert R-Tree BBox Query (50K pts → 450 hits)** | **12.8 ms** (HTTP: **13.3 ms**, **67.0% skipped**) | 77.8 ms (DuckDB `spatial` / GDAL C++) | **6.10× faster** |
| **OGC GeoPackage (`.gpkg`) Write (5K pts, pure-Blood `bsqlite`)** | **42.1 ms** | 79.0 ms (DuckDB `FORMAT GDAL 'GPKG'`) | **1.88× faster** |
| **ESRI Shapefile (`.shp+.shx+.dbf+.prj`) Write (20K pts)** | **13.1 ms** | 156.4 ms (DuckDB `FORMAT GDAL 'ESRI Shapefile'`) | **11.98× faster** |
| **`ogr2ogr` `/vsis3/` FGB → EPSG:3857 GeoParquet 2.0** | **13.5 ms** (**67.0% origin bytes skipped**) | — | Zero C++ GDAL/PROJ |
| **`gdal_translate` COG crop + 50% resample (`ZSTD`) / `gdalinfo -stats`** | **1.2 ms** / **1.1 ms** | — | Ranged COG tiles over `ObjectCache` |
| **Live HTTP GeoParquet bbox pruning** (50K features, 5.5 MiB) | **5.03 ms** (**96.1% origin bytes skipped**) | Requires `spatial` extension | Fused bbox pushdown |
| **Geo SIMD `f64x4` bbox filter (100K boxes)** | **0.145 ms** | — | Native AVX2 `std.simd` |
| **FTS BM25 + Roaring search (5K docs, conjunctive top-10)** | **13.78 µs/query** (72.5K QPS) | — | Positional + Roaring intersection |
| **Hardware SIMD reduction (1M × 20)** | **`i64` 35.3 GiB/s · `f64x4` 36.5 GiB/s** | — | Native AVX2 `std.simd` |

See [`BENCHMARKS.md`](BENCHMARKS.md) for full reproduction steps, live `floci` AWS S3 + S3 Tables verification, and live PostgreSQL 19 DuckLake results.

## Quickstart

Requires **[Blood](https://github.com/anomalyco/blood)** `0.0.21+` and **Clang 16+ / LLD**:

```sh
# Fetch locked Blood packages (csv, snappy, arrow, bitmap, http, pg, bsqlite, xml, lz4, regex)
blood pkg fetch

# Verify types, 0 lint findings, and workspace tests
blood check --all-errors
blood lint engine adapters app bindings/capi
blood test

# Build the ~26 MiB all-in-one native binary & C-ABI v2 shared library
mkdir -p .tmp && blood build duckblood.main -o .tmp/duckblood
blood build duckblood.capi.duckblood_version --emit cdylib -o .tmp/libduckblood.so

# Run the dual-protocol Chargewire 1.0 + DuckDB Quack v3 server!
.tmp/duckblood --serve 127.0.0.1:9494 --username chargewire --password secret --token secret
# Then connect with official DuckDB v2.0.1 (`LOAD quack; ATTACH 'quack:localhost:9494' AS r (token 'secret', disable_ssl true);`)
# OR any official Chargewire ADBC client (Go, Python, Rust, JS/TS, JDBC/ODBC)!

# Run offline conformance (27/27), built-in SQLLogicTest (124/124), and upstream DuckDB test/sql/ runner!
.tmp/duckblood --conformance
.tmp/duckblood --slt
.tmp/duckblood --slt-dir /path/to/duckdb/test/sql/select --slt-verbose
.tmp/duckblood --slt-dir /path/to/duckdb/test/sql/upsert --slt-json
.tmp/duckblood --bench

# Run 100% pure-Blood paired benchmarks & 161-test differential conformance vs DuckDB 2.0.1 + gpio 1.8.0
.tmp/duckblood --bench-vs-duckdb
.tmp/duckblood --conformance-vs-duckdb

# Run pure-Go (CGO_ENABLED=0) database/sql driver + binary Appender tests live against .tmp/duckblood
(cd bindings/go && DUCKBLOOD_BIN="$(pwd)/../../.tmp/duckblood" CGO_ENABLED=0 go test -v ./...)
```

### Examples: GDAL + `ogr2ogr` CLI, `duckblood geo` (`gpio`), GIS SQL, AWS S3 Tables, Iceberg v2 & DuckLake

```sh
# 0. Drop-in GDAL + ogr2ogr / ogrinfo / gdalinfo / gdal_translate & GDAL 3.11+ `gdal` unified CLI (subcommands OR symlinks!)
ln -sf "$(pwd)/.tmp/duckblood" .tmp/ogr2ogr   # BusyBox-style argv[0] multi-call symlink dispatch!
.tmp/duckblood ogr2ogr -f Parquet -t_srs EPSG:3857 -spat -125 25 -120 27.5 -where "pop > 100000" out.parquet /vsis3/lake/pts.fgb
.tmp/duckblood ogrinfo -so -al -json /vsizip/bundle.zip/cities.parquet
.tmp/duckblood gdalinfo -stats -json dem_cog.tif
.tmp/duckblood gdal_translate -projwin -125 50 -124 49 -outsize 50% 50% -co COMPRESS=ZSTD dem_cog.tif crop.tif
.tmp/duckblood gdal vector filter --bbox -130,35,-70,50 input.parquet us.geojson
.tmp/duckblood gdal info --json dem_cog.tif

# 1. `geoparquet.io` (`gpio`) CLI workflow — zero Python, zero GDAL C++!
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

## Workspace Layout (10 Internal Packages + 8 External Ecosystem Repos)

### Internal Workspace (`workspace.blood`: `engine/*`, `adapters/*`, `app`, `bindings/*`)

| Path | Package | Namespace | Role |
|---|---|---|---|
| `engine/core` | `duckblood_engine_core` | `engine_core` | Engine types, error hierarchy, settings metadata, spill manager, geoio bridge |
| `engine/expr` | `duckblood_engine_expr` | `engine_expr` | Scalar/aggregate/window expression evaluators, strict SQL types, timezone/date math, extended built-ins |
| `engine/sql` | `duckblood_engine` | `duckblood.engine` | Optimizer, planner, catalog, TVFs, vectorized operators (HashJoin, STR R-Tree Spatial Join, HashAggregate, Window, `MATCH_RECOGNIZE`, `MERGE`/triggers), `service HostExt` |
| `adapters/quack` | `duckblood_quack` | `duckblood.quack` | DuckDB Quack v3 RPC protocol adapter over `duckblood_engine` |
| `adapters/chargewire` | `duckblood_chargewire` | `duckblood.chargewire` | Chargewire 1.0 HTTP/Arrow IPC SQL & ADBC server adapter over `duckblood_engine` |
| `adapters/slt` | `duckblood_slt` | `duckblood.slt` | Upstream DuckDB SQLLogicTest runner wired to `duckblood_engine` |
| `adapters/sqlite_ext` | `duckblood_sqlite_ext` | `duckblood.sqlite_ext` | Pure-Blood SQLite3 (`bsqlite`) table scanner & writer extension |
| `adapters/bench` | `duckblood_bench` | `duckblood.bench` | 27-case conformance scoreboard + 10-workload Speed-of-Light benchmark suite |
| `app/` | `duckblood` | `duckblood` | `LiveObjectStore` (`std.sys.Fs` + SigV4 `pkg/http` + NVMe `disk_cache.blood`), `LiveHostExt` (S3 Tables + `pkg/pg` PostgreSQL DuckLake), dual-protocol `--serve`, SQL CLI, `duckblood geo` (`gpio`) CLI, GDAL/OGR multi-call CLI (`gdal_cli.blood`), HTTP/1.1 Range server, paired benchmarks & conformance harnesses |
| `bindings/capi` | `duckblood_capi` | `duckblood.capi` | Zero-`unsafe` C-ABI v2 shared library (`libduckblood.so` + `duckblood.h`) |

### External Pure-Blood Ecosystem (3 Monorepos + 5 Standalone Leaf Primitives)

| Repository | Packages | Role |
|---|---|---|
| **[`adonm/blood-data`](https://github.com/adonm/blood-data)** (`v0.1.0`) | `s3fifo`, `columnar`, `formats`, `iceberg`, `delta`, `ducklake`, `tpch`, `slt` | S3-FIFO object cache + archive VFS, columnar `DataChunk`/SIMD vectors, Parquet/CSV/JSON/Arrow IPC codecs, Iceberg v2, Delta Lake, DuckLake, TPC-H `dbgen`, SQLLogicTest parser |
| **[`adonm/blood-geo`](https://github.com/adonm/blood-geo)** (`v0.3.0`) | `geo`, `geoio`, `pmtiles` | WKB/WKT/GeoJSON/MVT/H3/CRS `ST_Transform`/STR R-Tree, GeoParquet 2.0/1.1 + FlatGeobuf/GPKG/Shapefile/COG GeoTIFF, PMTiles v3 & MBTiles 1.3 |
| **[`adonm/blood-sql`](https://github.com/adonm/blood-sql)** (`v0.1.0`) | `sqlparser`, `quack_wire`, `chargewire` | DuckDB-dialect SQL lexer/flat-arena Pratt parser, DuckDB Quack v3 binary wire codec, Chargewire 1.0 protocol state machine |
| **[`adonm/blood-inet`](https://github.com/adonm/blood-inet)** (`v0.2.0`) | `inet` | IPv4/IPv6 CIDR & subnet math |
| **[`adonm/blood-aws`](https://github.com/adonm/blood-aws)** (`v0.2.1`) | `aws` | AWS SigV4, S3 XML/multipart, Amazon S3 Tables ARN & REST builders |
| **[`adonm/blood-hnsw`](https://github.com/adonm/blood-hnsw)** (`v0.2.2`) | `hnsw` | HNSW approximate nearest-neighbor vector search |
| **[`adonm/blood-bm25`](https://github.com/adonm/blood-bm25)** (`v0.2.0`) | `bm25` | BM25 + Roaring bitmap full-text search index |
| **[`adonm/blood-xlsx`](https://github.com/adonm/blood-xlsx)** (`v0.2.0`) | `xlsx` | Pure-Blood Excel `.xlsx` reader & writer |

Cross-repo maintenance (status, verification, and Blood toolchain bumps across all 9 repos in topological order) is automated by [`scripts/ecosystem.sh`](scripts/ecosystem.sh).

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — system invariants, S3-FIFO & coalescing design, embedded extensions & Tier 1 GIS drivers architecture, and pure-Blood capability boundaries.
- [`BENCHMARKS.md`](BENCHMARKS.md) — measured Speed-of-Light, paired DuckDB v2.0.1 + `gpio` 1.8.0 benchmarks, live `floci` AWS S3/S3 Tables, and live PostgreSQL 19 DuckLake results.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
