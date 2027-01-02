---
title: DuckBlood
description: Pure-Blood vectorized columnar SQL OLAP, geospatial (GDAL/gpio/GeoParquet), full-text, vector, and lakehouse analytical engine.
---

**DuckBlood** is a vectorized columnar SQL OLAP, geospatial, full-text (`BM25`), vector (`HNSW`), and cloud-native lakehouse engine written **100% in [Blood](https://github.com/anomalyco/blood) (`v0.0.30`)** — zero `unsafe`, zero FFI, and zero C/C++ runtime plugins.

:::note[Wave 41 Verified Status]
**8,191 / 11,769 PASS (+48 vs W40, 0 regressions)** across all **19 upstream DuckDB core & extension SQLLogicTest suites** (**93.84% assertions**, **80.93% runnable**, **0 crashes**, **0 timeouts**; **8,581 / 11,769** with `--enable-local-harnesses` via `blood-floci v0.6.0` + `--iceberg-mock`). Default highlights: **5,506 / 6,156 `core-sql` (+24, 98.30% asserts, 90.01% runnable)**, **872 / 2,247 `ducklake` (+22)**, **135 / 136 `core-parquet` (99.96%)**, **112 / 1,202 `iceberg` (430 live)**, **13 of 19 suites at 100% runnable**, **835/835** workspace tests (**133/133** pure VM, **39** `pkg/verify` suites, **33** `@budget` files), **161/161** differential conformance vs DuckDB v2.0.1, **4/4** live Go driver tests, **23/23** (+1 optional ADBC skip) Python DB-API tests, and **2.6×–5.6× faster** than DuckDB v2.0.1 across pinned-core OLAP `bench-versus` (`0.18×–0.38×`). Powered by **23** pure-Blood packages (**10** pure `caps: []` including `engine/derive`, `engine/buffer`, `engine/codecs`, and `adapters/pgwire`). Native binary (**64.3 MB**) links solely against `libc.so.6` and `libm.so.6`.
:::

## Explore the Documentation

:::cards
::card[Quickstart](./quickstart.md){icon=rocket}
Install Blood v0.0.30, build DuckBlood, run the dual-protocol & PGWire servers, GDAL/gpio CLIs, and tests.
::card[Architecture](./architecture/index.md){icon=layers}
23-package Blood workspace, Wave 42 unification plan (−155K LOC), 6 `@deriver` engines, and zero-FFI v2 DAG.
::card[Embedded Extensions](./extensions/index.md){icon=puzzle}
Geospatial & GDAL/OGR, Lakehouse (DuckLake/Iceberg/Delta), and Chargewire + Quack + PGWire protocols.
::card[Blood v0.0.30 Engineering Notes](./engineering/blood-notes.md){icon=code}
Idiomatic capabilities, services, linear handles, `@deriver` codegen, SIMD/Arena, `blood profile --prove`, and `pkg/verify`.
::card[Benchmarks & Conformance](./reference/benchmarks.md){icon=list}
Verified Wave 41 19-suite SLT scoreboard (default + live), pinned-core OLAP `bench-versus`, and paired DuckDB/gpio results.
::card[Roadmap (Waves 42–47 → 2.0 GA)](./reference/roadmap.md){icon=book}
Wave 41 verified baseline and the hyper-aggressive 6-wave sprint (Waves 42–47) to DuckBlood 2.0 GA.
:::