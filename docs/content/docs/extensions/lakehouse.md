---
title: Lakehouse, Cloud & Analytical Extensions
description: DuckLake, Apache Iceberg v2, Delta Lake, AWS S3/S3 Tables, SQLite, PostgreSQL, Excel, BM25 FTS, HNSW VSS, and INET.
---

## Lakehouse Table Formats

- **DuckLake (`ducklake`):** Multi-schema catalog backed by pure-Blood `bsqlite` (ACID WAL) or live PostgreSQL (`pkg/pg`), supporting time travel (`AT (VERSION => ...)`), positional deletes, data inlining, compaction, stats pruning, and CDF.
- **Apache Iceberg v2/v3 (`iceberg`):** Avro OCF manifest reader/writer, `COPY ... FORMAT ICEBERG` v2/v3, `iceberg_scan_tasks`, `field_id` schema evolution, v3 row lineage, partition/min-max bounds pruning, and Amazon S3 Tables ARN catalog resolution (**112 / 1,202** default, **430 / 1,202** with `--enable-local-harnesses` via `blood-floci v0.6.0` in Wave 41).
- **Delta Lake (`delta`):** `_delta_log/*.json` + Parquet checkpoints, stats pruning, time travel, and writer (**74 / 74 runnable — 100%**).

## Cloud, Federated & Analytical Extensions

- **AWS & Multi-Cloud (`aws` + `app/host_vfs`):** AWS SigV4, S3 multipart, scoped `CREATE SECRET`, `hf://`, `gs://`, `az://`/`abfs://`/`abfss://`, `r2://`.
- **SQLite3 (`adapters/sqlite_ext`):** Isolated `bsqlite` boundary (`ATTACH ... TYPE sqlite`, `sqlite_scan/tables/query`, GeoPackage `.gpkg`) — **87/87 runnable (100%)**.
- **PostgreSQL (`pkg/pg`):** Federated scanner & DuckLake metadata catalog — **11/11 runnable (100%)**.
- **Excel (`xlsx`):** Pure-Blood ZIP + `pkg/xml` (`read_xlsx`, `xlsx_sheets`, `COPY ... FORMAT XLSX`) — **36/36 (100%)**.
- **BM25 FTS (`engine/fts` + `bm25`):** Positional phrases/slop/prefix/fuzzy, Roaring bitmaps — **35/35 (100%)**.
- **VSS / HNSW (`hnsw`):** SIMD cosine/L2/IP + HNSW ANN index — **17/17 (100%)**.
- **INET/CIDR (`inet`):** IPv4/IPv6 subnet analytics — **12/12 (100%)**.
