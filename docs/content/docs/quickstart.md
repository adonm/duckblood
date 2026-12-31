---
title: Quickstart
description: Build DuckBlood on Blood v0.0.28, run tests, launch the dual-protocol server, and query geospatial and lakehouse data.
---

## Prerequisites

DuckBlood pins **Blood `0.0.28`** in `workspace.blood`, **`bandage` `0.3.2`** for static analysis, **`bloody` `0.3.3`** for in-repo documentation, **`just`**, and **Clang 16+ / LLD** (or run `thorn shell` via `project.js`).

:::steps
### Fetch locked Blood packages

```sh
blood pkg fetch
```

### Run fast inner-loop tests

```sh
just test        # cohorted VM-lane fast workspace tests (BLOOD_TEST_VM=1)
just test-vm     # pure caps:[] engine leaf packages on VM
```

### Run the full static & docs finish gate

```sh
just check && just lint && just arch && just docs-check
```

### Build the native CLI binary & C-ABI shared library

```sh
just build
blood build duckblood.capi.duckblood_version --emit cdylib -o .tmp/libduckblood.so
```
:::

## Dual-Protocol Server (Chargewire 1.0 + DuckDB Quack v3)

Start a single pure-Blood HTTP/1.1 server speaking both protocols on one port:

```sh
.tmp/duckblood --serve 127.0.0.1:9494 --username chargewire --password secret --token secret
```

Connect from official **DuckDB v2.0.1**:

```sql
LOAD quack;
ATTACH 'quack:localhost:9494' AS remote (token 'secret', disable_ssl true);
SELECT * FROM remote.main.my_table;
```

Or connect from any official **Chargewire ADBC** driver (Go, Python, C, Rust, JDBC/ODBC).

## Geospatial (`gpio` & GDAL/OGR Multi-Call CLI)

:::tabs
::tab[GDAL / OGR CLI]
```sh
ln -sf "$(pwd)/.tmp/duckblood" .tmp/ogr2ogr   # BusyBox-style argv[0] dispatch
.tmp/duckblood ogr2ogr -f Parquet -t_srs EPSG:3857 -spat -125 25 -120 27.5 out.parquet /vsis3/lake/pts.fgb
.tmp/duckblood ogrinfo -so -al -json /vsizip/bundle.zip/cities.parquet
.tmp/duckblood gdalinfo -stats -json dem_cog.tif
.tmp/duckblood gdal_translate -projwin -125 50 -124 49 -outsize 50% 50% -co COMPRESS=ZSTD dem_cog.tif crop.tif
```
::tab[GeoParquet (gpio) CLI]
```sh
.tmp/duckblood geo sort hilbert input.geojson sorted.parquet
.tmp/duckblood geo check sorted.parquet
.tmp/duckblood geo inspect sorted.parquet
.tmp/duckblood geo add quadkey --zoom 10 sorted.parquet enriched.parquet
.tmp/duckblood geo partition --by quadkey --zoom 4 sorted.parquet out_hive_dir/
```
::tab[SQL Geospatial]
```sql
SELECT name, ST_Area_Spheroid(geometry) AS area_m2, ST_Geohash(geometry, 7) AS gh
FROM ST_Read('s3://bucket/parcels.fgb', bbox => ST_MakeEnvelope(-122.4, 47.5, -122.2, 47.7));
```
:::

## Lakehouse & Cloud SQL

```sql
-- AWS SigV4 + Amazon S3 Tables ARN -> Iceberg v2 scan
CREATE SECRET aws_s3 (
  TYPE s3, KEY_ID '...', SECRET '...', REGION 'us-east-1',
  ENDPOINT '127.0.0.1:14566', URL_STYLE 'path', USE_SSL false
);
ATTACH 'arn:aws:s3tables:us-east-1:000000000000:bucket/analytics' AS s3t (TYPE iceberg);
SELECT count(*) AS cnt, sum(amount) AS total FROM s3t.sales.orders WHERE id >= 150;
```

## Profiling, Benchmarks & Upstream SLT Sweeps

```sh
just bench-blood                          # blood bench (--save / --compare)
just profile-blood                        # blood profile (--lines / --alloc / --static / --against)
just ext-sweep core-optimizer,spatial,fts # pure-Blood xtask ext-sweep against baselines/slt/
just docs-dev                             # serve this Bloody docs site at http://localhost:3000/docs
```
