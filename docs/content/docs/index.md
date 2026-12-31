---
title: DuckBlood
description: 100% pure-Blood vectorized SQL OLAP, geospatial, full-text, vector, and lakehouse analytical engine.
---

DuckBlood is a vectorized columnar SQL OLAP and geospatial engine written **100% in [Blood](https://github.com/anomalyco/blood)** (`v0.0.28`) — zero `unsafe`, zero C/C++ FFI, zero dynamic `dlopen` extension plugins.

It combines DuckDB-style vectorized execution (`DataChunk`, SIMD/SWAR kernels, morsel parallelism), **compile-time embedded extensions** (GeoParquet 2.0/1.1 + `gpio` CLI, Tier 1 GDAL/OGR drivers, CRS `ST_Transform`, BM25 FTS, HNSW VSS, DuckLake, Apache Iceberg v2, Delta Lake, SQLite, PostgreSQL, AWS SigV4/S3/S3 Tables, Chargewire 1.0 + DuckDB Quack v3), and a `pgvs3`-inspired **immutable S3-FIFO object-caching data plane**.

:::note[Wave 37 Verified Status]
**7,973 / 11,769 PASS (+526)** across all **19 upstream DuckDB core & extension SQLLogicTest suites** (**92.85% assertions**, **78.78% runnable**, **0 regressions**, **0 crashes**, **0 timeouts**), including **5,435 / 6,156 `core-sql` (98.12%)**, **750 / 2,247 `ducklake` (+258)**, **134 / 136 `core-parquet` (99.88%)**, and **13 of 19 suites at 100% runnable** (including `core-fuzzer` 280/280, `core-issues` 252/252, `delta` 74/74, `core-extension` 33/33). Native binary links solely against `libc.so.6` and `libm.so.6`.
:::

:::warning[Pre-Alpha Notice]
Blood itself is pre-1.0 (`v0.0.28`), and Blood's `std.crypto` / `pkg/tls` / `pkg/http` / `pkg/pg` stack is unaudited. Treat DuckBlood as an experimental analytical/geospatial engine and benchmarking platform, not a production database.
:::

## Explore the Docs

:::cards
::card[Quickstart](./quickstart.md){icon=rocket}
Install Blood v0.0.28, build DuckBlood, run the dual-protocol server, GDAL/gpio CLIs, and tests.
::card[Architecture](./architecture/index.md){icon=layers}
17-package Blood workspace, capability boundaries, flat arenas, linear lifecycles, and extraction plan.
::card[Embedded Extensions](./extensions/index.md){icon=puzzle}
Geospatial & GDAL/OGR, Lakehouse (DuckLake/Iceberg/Delta), and Chargewire + Quack protocols.
::card[Blood v0.0.28 Engineering Notes](./engineering/blood-notes.md){icon=code}
Idiomatic capabilities, services, linear handles, clone ladder, SIMD/Arena, and pkg/verify workflows.
::card[Benchmarks & Conformance](./reference/benchmarks.md){icon=list}
Verified 19-suite SLT scoreboard, Speed-of-Light numbers, and paired DuckDB v2.0.1 / gpio 1.8.0 results.
::card[Roadmap (Waves 37–50+)](./reference/roadmap.md){icon=book}
Wave 37 verified baseline, Blood v0.0.28 alignment scorecard, and the Wave 38–50+ 10× horizon.
:::
