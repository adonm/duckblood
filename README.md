# DuckBlood

A vectorized columnar SQL OLAP & geospatial engine written **100% in [Blood](https://github.com/anomalyco/blood)** — combining DuckDB-style vectorized query execution (`DataChunk`, SIMD/SWAR kernels, morsel parallelism, Parquet/CSV/JSON/Arrow IPC), **compile-time embedded pure-Blood extensions** (**GeoParquet 2.0 / 1.1 / `parquet-geo-only` + `geoparquet.io` (`gpio`) CLI**, **native GDAL/GIS Tier 1 R/W drivers**, **CRS `ST_Transform`**, BM25 FTS, Apache Iceberg v2, DuckLake + PostgreSQL, AWS SigV4/S3/S3 Tables — zero C++ and zero dynamic `dlopen` plugins!), and a **[`pgvs3`](https://github.com/adonm/pgvs3)-inspired object caching data plane** (sharded S3-FIFO scan-resistant block cache, aligned range-chunk coalescing, singleflight `HEAD`/fill deduplication, cached Parquet footers & dictionaries, and zero-extraction archive virtual folders).

> **Status (Wave 41 — `e129d24`, Blood `v0.0.30`, `bandage v0.3.2`, `bloody v0.3.3`, Thorn):** 23-package **100% pure-Blood** workspace (**491,125 LOC / 1,003 files**; `engine/{derive,types,core,runtime,fts,codecs,buffer,expr,plan,opt,sql}`, `adapters/{arrow_abi,pgwire,sqlite_ext,slt,slt_cli,bench,quack,chargewire}`, `app`, `bindings/{adbc,capi}`, `tools/xtask` + pure-Go `bindings/go` & Python DB-API `bindings/python`) with **0 unset-`caps` packages**, **10 pure `caps: []` VM-testable leaves** (`derive`, `types`, `core`, `fts`, `codecs`, `buffer`, `plan`, `opt`, `arrow_abi`, `pgwire`), and **0 raw `/tmp/` test files**, powered by Blood `v0.0.30` compile-time metaprogramming (`@deriver` `SqlRow`/`SqlOptions`/`LeCodec`, `@derive(cli.Command, std.Json, std.Enum, std.BitFlags, std.Draw)`), built-in packages (`bsqlite`, `decimal`, `sketch`, `time`, `uint`, `pg`, `http`, `csv`, `arrow`, `snappy`, `lz4`, `std.compress.brotli`, `bitmap`, `xml`, `regex`, `verify`), `blood-floci v0.6.0` strict SigV4 harness, and **8 Apache-2.0 `blood-*` ecosystem repos** — zero `unsafe`, zero C++/FFI.
>
> **Machine-Verified Wave 41 Conformance & Perf (`baselines/wave-history.json`):** **8,191 / 11,769 PASS (+48 vs Wave 40, 0 regressions)** across all **19 upstream DuckDB core & extension SLT suites** (**93.84% assertions**, **80.93% runnable**, **0 crashes**, **0 timeouts**; **8,581 / 11,769** with `--enable-local-harnesses` via `blood-floci v0.6.0` + `--iceberg-mock`). Default highlights: **5,506 / 6,156 `core-sql` (+24, 98.30% asserts, 90.01% runnable)**, **872 / 2,247 `ducklake` (+22)**, **135 / 136 `core-parquet` (99.96%)**, **112 / 1,202 `iceberg` (430 live)**, **103 / 116 `httpfs` live**, and **13 of 19 suites at 100% runnable** (`core-fuzzer` 280/280, `core-issues` 252/252, `spatial` 159/159, `core-geoparquet` 9/9, `excel` 36/36, `fts` 35/35, `vss` 17/17, `inet` 12/12, `core-optimizer` 477/477, `delta` 74/74, `core-extension` 33/33, `sqlite` 87/87, `postgres` 11/11). Also verified: **835/835** workspace tests (**133/133** pure VM tests, **39** `pkg/verify` suites, **33** `@budget` files), **161/161 (100%)** differential conformance vs DuckDB v2.0.1, **27/27** built-in conformance, **160/160** `sqlancer` (0 failures), **4/4** live Go driver tests, **23/23** (+1 optional ADBC skip) Python DB-API tests, **2.6×–5.6× faster** than DuckDB v2.0.1 across pinned-core OLAP `bench-versus` (`0.18×–0.38×`), **0** `bandage` / `arch-check` errors (**0** warnings vs refreshed baseline, **1.7%** duplication, **0** non-test files >1,200 LOC), swizzled `engine/buffer` + BtrBlocks2/ALP/FSST2 `engine/codecs`, pure-Blood PGWire v3 server (`--serve-pg`), dual-protocol **Chargewire 1.0 + DuckDB Quack v3** (`--serve`), zero-`unsafe` Arrow C Data Interface + ADBC 1.1 (`adapters/arrow_abi`, `bindings/adbc`), and C-ABI v2 `libduckblood.so`. Release binary (**64.3 MB**) links **solely against `libc.so.6` + `libm.so.6`**.

> **Pre-alpha note:** Blood itself is pre-1.0 (`v0.0.30`), and Blood's `std.crypto` / `pkg/tls` / `pkg/http` / `pkg/pg` stack is unaudited. Treat DuckBlood as an experimental analytical/geospatial engine and object-caching platform, not a production database.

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

Measured on Linux `x86_64` (Intel Core Ultra X7 358H, Blood `v0.0.25`, official DuckDB `v2.0.1`, `geoparquet-io` `gpio` `v1.8.0`):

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

See [`BENCHMARKS.md`](BENCHMARKS.md) for full reproduction steps, live `floci` AWS S3 + S3 Tables verification, and live PostgreSQL 19 DuckLake results, and [`ROADMAP.md`](ROADMAP.md) for the Wave 42–47 sprint to DuckBlood 2.0 GA.

## Quickstart

Requires **[Blood](https://github.com/anomalyco/blood)** `0.0.30` (pinned in `workspace.blood`), **`bandage` `0.3.2`**, **`just`**, and **Clang 16+ / LLD** (or run `thorn shell` via `project.js`):

```sh
# Fetch locked Blood packages
blood pkg fetch

# Fast Blood-way inner loop (VM lane for pure tests, single cohorted run)
just test                                    # pure/fast workspace tests (BLOOD_TEST_VM=1)
just test-vm                                 # pure caps:[] leaf packages on VM (--engine vm)

# Full static & architecture gate (once at end)
just check && just lint && just arch         # blood check + 0 lint findings + bandage + xtask arch-check

# Build the all-in-one native binary & C-ABI v2 shared library (isolated warm receipts under .tmp/build/)
just build                                   # release binary (.tmp/duckblood)
blood build duckblood.capi.duckblood_version --emit cdylib -o .tmp/libduckblood.so

# Blood-native microbenchmarks, profiling, and 19-suite upstream SLT sweeps
just bench-blood                             # blood bench (--save / --compare)
just profile-blood                           # blood profile (--lines / --alloc / --static / --against)
just ext-sweep core-optimizer,spatial,fts    # pure-Blood xtask ext-sweep against baselines/slt/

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

## Workspace Layout (17 Internal Blood Packages + Go Driver + 8 External Repos)

### Internal Workspace (`workspace.blood`: `engine/*`, `adapters/*`, `app`, `bindings/*`, `tools/*`)

| Path | Package | Caps | Role |
|---|---|---|---|
| `engine/derive` | `duckblood_engine_derive` | `[]` (pure) | Compile-time `@deriver` macros (`SqlRow`, `SqlOptions`, `LeCodec` → Wave 42: 6 derivers) |
| `engine/types` | `duckblood_engine_types` | `[]` (pure) | Interned `TypeArena`, `Decimal128`, `cast_rules`, `TypeCatalog`, collations |
| `engine/core` | `duckblood_engine_core` | `[]` (pure) | `ByteSize`, `CachePadded` `MemoryPool`, `MorselDispatcher`, scratch keys |
| `engine/fts` | `duckblood_engine_fts` | `[]` (pure) | Pure BM25 tokenization, stemming, stopwords, and regex query matching |
| `engine/codecs` | `duckblood_engine_codecs` | `[]` (pure) | Pure BtrBlocks2, ALP floats, FSST2 strings, SIMD compressed filters |
| `engine/buffer` | `duckblood_engine_buffer` | `[]` (pure) | Pure swizzled `BufferPool`, `VersionLock`, linear `PageRef`, `BlockDevice` service |
| `engine/plan` | `duckblood_engine_plan` | `[]` (pure) | Flat `PlanArena`, `LogicalOp`, `StatsProp`, `PhysPlan`, `encoding_ir`, `explain_render` |
| `engine/opt` | `duckblood_engine_opt` | `[]` (pure) | Pure logical optimizer passes, `OptPassId`, rewrite rules |
| `adapters/arrow_abi` | `duckblood_arrow_abi` | `[]` (pure) | Zero-`unsafe` Apache Arrow C Data / Stream Interface descriptors |
| `adapters/pgwire` | `duckblood_pgwire` | `[]` (pure) | Pure PostgreSQL v3 wire protocol codec, catalog SQL, COPY text (`--serve-pg`) |
| `engine/runtime` | `duckblood_engine_runtime` | host | Linear `ObjectSpillWriter`/`Reader`, async spill v2, verify toggles |
| `engine/expr` | `duckblood_engine_expr` | host *(W42 → `[]`)* | Vectorized/scalar expression, aggregate & window kernels, `StringViewCol`/`Decimal128Col`, TZ/ICU |
| `engine/sql` | `duckblood_engine` | host *(W42 → split)* | Binder, planner, vectorized operators, `.db`/WAL/MVCC/ART storage, catalog TVFs, lakehouse & embedded extensions |
| `adapters/sqlite_ext` | `duckblood_sqlite_ext` | host | Sole `bsqlite` boundary (`bandage.toml`), DuckDB SQLite/GeoPackage `.gpkg` integration |
| `adapters/slt` / `slt_cli` | `duckblood_slt*` | host | Pure-Blood SQLLogicTest runner, MVCC harness & thin fast-build CLI (`duckblood.slt.main`) |
| `adapters/quack` / `chargewire` | `duckblood_{quack,chargewire}` | host | Pure-Blood DuckDB Quack v3 binary & Chargewire 1.0 Arrow IPC server adapters |
| `adapters/bench` | `duckblood_bench` | host | Offline conformance scoreboard + 10-workload Speed-of-Light benchmark suite |
| `app/` | `duckblood` | host | CLI/REPL, `LiveObjectStore`, `VfsRouter`, `--serve` / `--serve-pg`, `duckblood geo` (`gpio`), GDAL/OGR multi-call CLI |
| `bindings/adbc` / `capi` (+ `go`, `python`) | `duckblood_{adbc,capi}` | host | Zero-`unsafe` ADBC 1.1 & C-ABI v2 shared libraries (`libduckblood.so`, `duckblood.h`), pure-Go & Python DB-API drivers |
| `tools/xtask` | `duckblood_xtask` | std-only host | Pure-Blood task runner (`arch-check`, `ext-sweep` + `blood-floci v0.6.0`, `sqlancer`, `bench-versus`, `verify-rolling`) |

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

Cross-repo maintenance (status, verification, and Blood toolchain bumps across all 9 repos in topological order) is automated by `just ecosystem` (`tools/xtask/ecosystem.blood`).

## Documentation

- **[`docs/`](docs/bloody.json)** — In-repo **[Bloody](https://bloodydocs.com/)** static docs site (`just docs-dev`, `just docs-check`, `just docs-build`, includes client-side search & `llms.txt`).

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — Core invariants, Wave 41 23-package Blood `v0.0.30` workspace, Wave 42 unification plan (−155K LOC, 6 `@deriver` engines), and v2 DAG.
- [`ROADMAP.md`](ROADMAP.md) — Wave 41 verified baseline and the hyper-aggressive 6-wave sprint (Waves 42–47 → DuckBlood 2.0 GA).
- [`BENCHMARKS.md`](BENCHMARKS.md) — Blood-native benchmarking/profiling workflows, paired DuckDB v2.0.1 + `gpio` 1.8.0 benchmarks, and Wave 41 19-suite conformance results.
- [`docs/content/docs/engineering/blood-notes.md`](docs/content/docs/engineering/blood-notes.md) — Blood `v0.0.30` engineering guide (capabilities, services, linear handles, `Arena`/`SoA`/`SIMD`, `pkg/verify`, and gotchas).
- [`AGENTS.md`](AGENTS.md) — contributor/agent workflow, Blood-way test/lint/arch gates, and code quality standards.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
