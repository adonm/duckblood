---
title: Compile-Time Embedded Extensions
description: Zero-dlopen pure-Blood extensions fused with DuckBlood's optimizer, catalog, and S3-FIFO ObjectCache.
---

Rather than shipping dynamic C-ABI extension shared libraries (`dlopen`, duplicated GDAL/PROJ/GEOS/SQLite/curl/OpenSSL/libpq runtimes), DuckBlood compiles every major extension directly as pure-Blood workspace or ecosystem packages.

:::cards
::card[Geospatial, GeoParquet & GDAL/OGR](./geospatial.md){icon=globe}
ST_* & H3_* SQL, GeoParquet 2.0/1.1 + gpio CLI, FlatGeobuf/GPKG/Shapefile/COG, and full GDAL/OGR multi-call CLI.
::card[Lakehouse, Cloud & Federated Engines](./lakehouse.md){icon=database}
DuckLake (SQLite/PostgreSQL), Apache Iceberg v2, Delta Lake, AWS SigV4/S3 Tables, SQLite, Excel, FTS & HNSW.
::card[Wire Protocols, Go & C-ABI](./protocols.md){icon=terminal}
Dual-protocol Chargewire 1.0 + DuckDB Quack v3 server, pure-Go CGO_ENABLED=0 driver, and zero-unsafe C-ABI v2.
:::
