# DuckBlood Architecture

DuckBlood translates DuckDB's vectorized columnar analytical engine — plus 6 embedded analytical & geospatial extensions (**Geo + CRS `ST_Transform`**, **GeoParquet 1.1 / `gpio` + Tier 1 GDAL/GIS drivers**, BM25 FTS, Apache Iceberg v2, DuckLake, and AWS S3/S3 Tables) — into **100% pure, zero-`unsafe` Blood (`v0.0.19`)**, paired with an object-caching and archive virtual-folder data plane modeled after [`pgvs3`](https://github.com/adonm/pgvs3).

---

## 1. Core Architectural Invariants

1. **Zero `unsafe`, zero FFI, zero dynamic extension ABI (`pkg/*`)**:
   - No raw pointers, no C/C++ bindings, no Python harnesses, no `dlopen`, no `libgdal`, `libproj`, `libgeos`, `libsqlite3`, `libcurl`, `OpenSSL`, `libpq`, or `libavro`. The final native binary links solely against `libc.so.6` + `libm.so.6` (**11.40 MiB** total).
   - Side effects flow strictly through capability-typed Blood services (`duckblood.vfs.ObjectStore`, `duckblood.engine.HostExt`, `std.sys.Clock`, `std.tasks.Tasks`). Even OGC GeoPackage (`.gpkg`) SQLite3 reading and writing via pure-Blood `bsqlite` runs strictly inside `provide { std.sys.MemFs }`, requiring zero host filesystem side effects from callers.
2. **Compile-time embedded extensions fused with the optimizer and cache**:
   - Embedding `pkg/geo`, `pkg/geoio`, `pkg/fts`, `pkg/iceberg`, `pkg/ducklake`, and `pkg/aws` directly into the workspace eliminates dynamic-plugin marshaling overhead and lets the SQL optimizer push spatial bboxes, FlatGeobuf R-Tree traversals, COG tile selections, Iceberg manifest bounds, and DuckLake column stats down into `ObjectCache` range planning *before* issuing HTTP GETs.
3. **Flat arenas and pay-for-what-you-use columnar storage**:
   - SQL AST nodes live in flat `Vec` arenas (`AstArena { exprs, queries, table_refs }`) indexed by `@derive(Copy)` `u32` handles — zero reference counting, zero pointer cycles.
   - `ColumnVector` stores typed contiguous `Vec` lanes (`ints`, `floats`, `bools`, `strs`, `blobs`) where empty `Vec`s allocate 0 heap bytes, giving direct slice access to `std.simd` kernels without enum dispatch in hot loops.
4. **Zero-authority immutable object caching (from `pgvs3`)**:
   - Every cached block is addressed by `(uri_hash, etag_hash, block_idx)` (`block_idx = -1` for small whole-file fast-path entries). Changing origin ETags cannot serve stale bytes and require no distributed invalidation protocol.
5. **Deterministic offline verification**:
   - `duckblood.vfs.ObjectStore.Memory` and `http.Client.Stub` allow tests and benchmarks to verify exact `HEAD`/`RANGE`/origin-byte counts, SigV4 signatures, S3 Tables REST responses, FlatGeobuf R-Tree & COG tile range fetches, and zero-origin-read cache hits offline without sockets.

---

## 2. `pgvs3`-Inspired Object Caching Data Plane (`pkg/objcache`)

### Sharded 16-Way S3-FIFO (`s3fifo.blood`)
- **16 independent shards** wrapped in `std.sync.CachePadded<std.sync.Mutex<S3FifoShard>>` (128-byte cache-line isolation).
- Intrusive `Vec<Slot>` FIFO queues with **Small FIFO (10%)**, **Main FIFO (90%)**, and a **Ghost ring buffer** prevent one-hit sequential scans from evicting hot Parquet footers, dictionaries, FlatGeobuf R-Trees, COG IFDs, Iceberg manifests, or FTS segments (**100% vs 0%** hot-set retention under 5× scan pollution).

### Aligned Range-Chunk Coalescing, Adaptive Readahead, Persistent Disk Tier & Singleflight (`coalescer.blood`, `cached_store.blood`, `app/disk_cache.blood`)
- Ranged reads snap to aligned `chunk_size` blocks (default 256 KiB; `--range-chunk-kb`), skip all S3-FIFO hits, track per-URI sequential access with `pgvfs`-style exponential **adaptive readahead** (coalesced directly into the active origin Range GET), merge missing spans within `coalesce_gap_bytes = 64 KiB` (up to `4 MiB`), and execute concurrently via `std.tasks.par_map`.
- **Persistent NVMe Disk Cache Tier (`--disk-cache-dir PATH --disk-cache-mb N`)**: atomically persists immutable `(uri_hash, etag_hash, offset, length)` blocks and TTL `HEAD` metadata to local NVMe with bounded mtime eviction so fresh CLI invocations get **0 origin bytes** on warm repeats.
- Concurrent `HEAD` and identical span fills coalesce via `Singleflight` (`std.sync.WaitFlag`).
- Bounded 25% FIFO eviction prevents map-clear cliffs across `metas`, `aux_blobs` (Parquet footers & decoded dictionaries), `archive_indexes`, and `readaheads`.

### Archive Virtual Folders (`pkg/vfs/archive.blood`)
- **ZIP32 / ZIP64**: tail Central Directory read, IEEE **CRC32 verification** (`std.hash.crc32`), direct cut-through ranges for Store (method 0), and native `std.compress` decompression for Deflate (8) and Zstd (93). Powers both zero-extraction `.zip/events.parquet` AND zero-extraction `.shp.zip` ESRI Shapefiles!
- **TAR** (USTAR + **POSIX PAX `'x'`** + **GNU LongName `'L'`**) and **Seekable Zstd (`.tar.zst` / `.tzst`)** (`0x8F92EAB1` jump table + **non-seekable streaming fallback** cached in S3-FIFO).

---

## 3. Embedded Pure-Blood Extensions

### Geospatial Core, Indexing & CRS Transforms (`pkg/geo`)
- **Zero-copy WKB/EWKB** + OGC WKT + RFC 7946 GeoJSON (`Point`, `LineString`, `Polygon` with holes, `Multi*`), stored canonically as `Value.Blob`.
- **Spatial Indexing & Geodesic Math (`indexing.blood`)**: 16-bit FlatGeobuf Hilbert (`hilbert_xy_u16`), 62-bit order-31 Hilbert (`hilbert_encode_2d`), Bing Quadkey (`zoom 1..23`), Base32 Geohash (`precision 1..12`), Sort-Tile-Recursive (`str_order_indices`), WGS84 ellipsoid `st_area_spheroid` ($m^2$) / `st_perimeter_spheroid` ($m$), and row-group `spatial_clustering_score`.
- **Core CRS Reprojection (`crs.blood`)**: Pure-Blood analytical WGS84 ellipsoid projections (`EPSG:4326`/`OGC:CRS84`/`EPSG:4269`, Web Mercator `EPSG:3857`, WGS84 UTM North/South `EPSG:32601–32760` via Krüger series, NAD83/WGS84 CONUS Albers `EPSG:5070`, ETRS89/WGS84 LAEA Europe `EPSG:3035`) with PROJJSON emitters and **`<= 0.3 mm`** agreement against official C++ PROJ.
- **SIMD & R-Tree**: `simd_filter_bbox` evaluates 4 bounding boxes per AVX2/NEON `std.simd.f64x4` instruction; flat-arena STR `RTree` provides O(log N) `query_bbox` and priority-queue `knn`.

### GeoParquet 2.0 / 1.1 / `parquet-geo-only` (`gpio`) & Tier 1 GDAL/GIS Drivers (`pkg/geoio` + `app/geo_cli.blood`)
- **GeoParquet 2.0 / 1.1 / `parquet-geo-only` (`geoparquet.blood` + `pkg/format`):**
  - **GeoParquet 2.0 (default):** Emits Apache Parquet native `SchemaElement.logicalType` (Thrift field `10` → union field `17` `GeometryType` or field `18` `GeographyType` with PROJJSON `crs` & `SPHERICAL` edge algorithm), per-row-group `ColumnMetaData.geospatial_statistics` (Thrift field `17` → `BoundingBox` `xmin,xmax,ymin,ymax` + `geospatial_types` ISO WKB codes), and `"geo"` Thrift KV metadata (`version: "2.0.0"`), with zero redundant `bbox` column bloat. Passes real `gpio check all` (**35/35** `GEOMETRY` + **40/40** `GEOGRAPHY` + Hilbert spatial order verdict) and is natively recognized by DuckDB 2.0.1 (`GeometryType`/`GeographyType` + `geo_bbox`/`geo_types`).
  - **`parquet-geo-only`:** Native Parquet `GEOMETRY`/`GEOGRAPHY` + `GeospatialStatistics` without `"geo"` KV metadata (**6/6** `gpio check all`).
  - **GeoParquet 1.1:** `"geo"` v1.1.0 KV metadata + nested `OPTIONAL group bbox { REQUIRED double xmin, ymin, xmax, ymax }` covering struct.
  - **Unified Pruning (`pkg/engine/planner.blood` + `pkg/format/parquet_ranged.blood`):** Both `WHERE ST_Intersects(geom, ST_MakeEnvelope(...))` and `ST_Read(..., bbox => ...)` push native `geo_bbox` filters into `GeospatialStatistics` (2.0 / `parquet-geo-only`) AND 4-column `bbox.*` zone-map filters (1.1) before fetching data pages from `ObjectCache`.
- **FlatGeobuf v3 (`flatgeobuf.blood`)**: Pure-Blood zero-runtime FlatBuffers decoder & encoder for FlatGeobuf v3.x (`fgb\x03fgb\x01`) with Packed Hilbert R-Tree (`node_size = 16`). On bbox queries (`ST_Read('...fgb', bbox => ...)`), fetches ONLY the header, overlapping R-Tree nodes, and matching feature byte ranges via `ObjectCache` — skipping >73% of remote HTTP file bytes.
- **OGC GeoPackage 1.3 (`geopackage.blood`)**: Uses Blood's pure-Blood SQLite3 engine (`bsqlite`) strictly inside `provide { std.sys.MemFs }` to read (`open_memory`), inspect (`gpkg_layers`), and write spec-compliant `.gpkg` databases (`gpkg_spatial_ref_sys`, `gpkg_contents`, `gpkg_geometry_columns`, GPB binary envelope+WKB codec, header `application_id = "GPKG"` / `user_version = 10301`).
- **ESRI Shapefile (`shapefile.blood`)**: Full `.shp` + `.shx` + `.dbf` (dBASE III/IV) + `.prj` reader & writer (with ESRI clockwise/counter-clockwise ring winding classification) plus zero-extraction `.shp.zip` reading through `ObjectCache.load_archive_index`.
- **GeoJSON / GeoJSONSeq (`geojson.blood`) & KML 2.2 / GPX 1.1 (`kml_gpx.blood`)**: Streaming `std.json.Cursor` and `xml.Scanner` readers & writers with bbox pushdown.
- **Cloud-Optimized GeoTIFF (`geotiff.blood`)**: Classic TIFF (42) and BigTIFF (43) IFD parser & COG writer (IFD placed before tile data, Deflate/ZSTD/Uncompressed, horizontal differencing predictor). Computes intersecting tiles from `ModelPixelScaleTag`/`ModelTiepointTag` and issues a single `ObjectCache.read_ranges_batch` call for matching tiles only.
- **`duckblood geo` & GDAL/OGR CLI (`app/geo_cli.blood`, `app/gdal_cli.blood`)**: Built-in `gpio` (`inspect`, `check`, `sort`, `add`, `process`, `extract`, `convert`, `partition`) AND full GDAL/OGR CLI surface (`ogr2ogr`, `ogrinfo`, `gdalinfo`, `gdal_translate`, modern GDAL 3.11+ `gdal info|convert|vector|raster`), with GDAL `/vsicurl/`, `/vsis3/`, `/vsizip/`, `/vsitar/` (including chained archive-over-S3/HTTP) path normalization and BusyBox-style `argv[0]` symlink dispatch (`std.os.argv0_bytes()`) over the exact same DuckBlood `Engine` and S3-FIFO + NVMe `ObjectCache`.
- **Pure-Blood Paired Benchmark & Differential Conformance Harnesses (`app/http_range_server.blood`, `app/bench_vs.blood`, `app/conformance_vs.blood`)**: Instrumented multi-worker pure-Blood HTTP/1.1 Range server (`std.sys.Net` + `std.tasks` + `Channel<std.os.Fd>` + atomic byte/op counters) driving `--bench-vs-duckdb` and 134-test `--conformance-vs-duckdb` directly from the `duckblood` binary with zero Python.

### Full-Text Search (`pkg/fts`)
- Lowercase ASCII/UTF-8 tokenizer, English stopword filter, and Porter suffix stemmer.
- Postings stored in Blood's **`bitmap.Roaring`** (`intersection_many` SIMD conjunctive queries) paired with compact term-frequency tables and Okapi BM25 (`k1 = 1.2`, `b = 0.75`) scoring.
- Portable Zstd-compressed `"DFTZ"` / `"DFTS"` segment codec persists and reloads indexes straight through `ObjectCache`.

### Apache Iceberg v2 (`pkg/iceberg`)
- **Pure-Blood Avro OCF** (`avro.blood`): parses `"Obj\x01"` headers, dynamic Avro JSON schemas, zigzag varints, and null/deflate/snappy blocks — and writes spec-compliant Avro OCF manifest lists (`snap-*.avro`) and manifests (`*-m0.avro`) with Iceberg header metadata + Parquet `field_id`s readable directly by official DuckDB `iceberg_scan`.
- Evaluates Iceberg binary-encoded `lower_bounds` / `upper_bounds` per column to prune entire Parquet data files before issuing HTTP GETs, applies positional delete files, and supports snapshot time travel (`iceberg_scan(..., version => snap_id)`).

### DuckLake (`pkg/ducklake` + `app/pg_ducklake.blood`)
- Models official DuckLake `ducklake_*` tables across both serverless JSON catalogs on any `ObjectStore` and live PostgreSQL catalogs (`ducklake:postgres://...`) via pure-Blood **`pkg/pg`** (SCRAM-SHA-256 + TLS 1.3, zero `libpq`).
- Supports `CREATE TABLE`, `INSERT`, `DELETE` (positional delete files), file-level min/max stats pruning, and `AT (VERSION => N)` time travel.

### AWS SigV4, S3 & Amazon S3 Tables (`pkg/aws` + `app/host_vfs.blood`)
- Pure-Blood `AWS4-HMAC-SHA256` supporting static credentials, temporary STS `x-amz-security-token`, path-style & virtual-hosted S3 URLs, `CREATE SECRET`, S3 `ListObjectsV2` XML, and Amazon S3 Tables Control Plane `GET /get-table` resolution into `pkg/iceberg`.

---

## 4. Vectorized Execution Pipeline (`pkg/vector`, `pkg/sql`, `pkg/engine`)

- `STANDARD_VECTOR_SIZE = 2048` rows per `DataChunk`, hardware `std.simd.f64x4` and unrolled `i64` kernels, zero-materialization `SelectionVector` filtering, and `std.tasks.par_map` morsel parallelism.
- **Vectorized Execution Pipeline (`pkg/vector`, `pkg/sql`, `pkg/engine`)**:
  - `STANDARD_VECTOR_SIZE = 2048` rows per `DataChunk`, hardware `std.simd.f64x4` and unrolled `i64` kernels, zero-materialization `SelectionVector` filtering, and `std.tasks.par_map` morsel parallelism.
  - Operators: vectorized `HashJoin` + **STR R-Tree Spatial Join** (`INNER`, `LEFT`, `RIGHT`, `FULL`, `CROSS`, `SEMI`, `ANTI` on `ST_Intersects`/`Contains`/`Within`/`DWithin`/`&&`), `HashAggregate` (SIMD global fast path + hash group-by + per-aggregate **`FILTER (WHERE ...)`** + `ST_Extent_Agg`/`ST_Collect`/`ST_AsMVT` + `COUNT(DISTINCT)` + `STRING_AGG` + `HAVING`), partitioned `Window` functions (`ROW_NUMBER`/`RANK`/`DENSE_RANK`/`LAG`/`LEAD`/`FIRST_VALUE`/`LAST_VALUE`/`NTILE`/`SUM`/`COUNT`/`AVG`) + **`QUALIFY`**, **`WITH [RECURSIVE]`** CTEs, scalar & `IN`/`NOT IN` subqueries, `IS [NOT] DISTINCT FROM`, `UNION`/`INTERSECT`/`EXCEPT`, `UPDATE`, `ALTER TABLE (ADD/DROP/RENAME)`, `SHA256`, `REGEXP_MATCHES`/`EXTRACT`/`REPLACE` (`pkg/regex`), JSON `->`/`->>`/`JSON_EXTRACT`/`TO_JSON`, `DATE_TRUNC`/`DATE_PART`/`DATE_DIFF`/`EPOCH`, Parquet `LZ4_RAW`/`RLE_DICTIONARY`/`BYTE_STREAM_SPLIT`/`DELTA_LENGTH_BYTE_ARRAY`/`DELTA_BYTE_ARRAY` + nested `LIST`/`MAP` repetition levels, multi-schema PG DuckLake + `ducklake_table_changes`, Iceberg `field_id` schema evolution, and COG LZW + pyramid overview IFDs.
