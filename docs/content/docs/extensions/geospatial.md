---
title: Geospatial, GeoParquet & GDAL/OGR
description: Pure-Blood spatial SQL, CRS ST_Transform, GeoParquet 2.0/1.1, gpio CLI, Tier 1 GIS drivers, COG GeoTIFF, and GDAL/OGR CLI.
---

## Spatial SQL (`geo`)

- **Formats:** ISO WKB/EWKB, WKT, GeoJSON (**2D + 3D `Z`/`M`**).
- **Predicates & Joins:** Exact planar/topological predicates (`ST_Intersects`, `ST_Contains`, `ST_ContainsProperly`, `ST_Covers`, `ST_CoveredBy`, `ST_Within`, `ST_Touches`, `ST_Equals`, `ST_DWithin`) + **STR R-Tree Spatial Joins** (**17.5× faster** than DuckDB 2.0.1 `spatial` in paired benchmarks).
- **Constructive & Affine Ops:** `ST_Simplify`, `ST_Buffer`, `ST_ConvexHull`, `ST_Clip`, `ST_Intersection`, `ST_Union`, `ST_Difference`, `ST_MinimumRotatedRectangle`, `ST_PointOnSurface`, `ST_Translate/Scale/Rotate`, `ST_MakeValid`, `ST_Dump`, `ST_Force2D`.
- **Tiles & Indexing:** Mapbox Vector Tiles v2.1 (`ST_AsMVT`), **Uber H3** (`h3_*`), **PMTiles v3** & **MBTiles 1.3** (`pmtiles_meta/tile`, `mbtiles_meta/tile`).
- **CRS `ST_Transform`:** `EPSG:4326/3857/6933/2154/3978/27700/2157/3413/3031/5070/3035`, 120 UTM zones, LCC 2SP, Transverse Mercator, Polar Stereographic, EASE-Grid 2.0, 7-param Helmert, PROJ & WKT2 parser.

## Tier 1 GIS Drivers (`geoio`) & CLIs

- **Vector & Raster:** GeoParquet 2.0 / 1.1 / `parquet-geo-only` / `NONE` (native `GEOMETRY`/`GEOGRAPHY`, `GeospatialStatistics`, Bloom filters), FlatGeobuf v3 ranged Hilbert R-Tree, OGC GeoPackage (`bsqlite`), ESRI Shapefile (+ `.shp.zip`), GeoJSON / GeoJSONSeq, KML, GPX, and Multi-Band RGB/RGBA & Typed COG GeoTIFF (pyramids, resampling, CRS warp).
- **`duckblood geo` (`gpio` CLI):** `sort hilbert`, `check`, `inspect`, `add quadkey`, `convert`, `extract`, `partition`.
- **GDAL/OGR Multi-Call CLI:** `ogr2ogr`, `ogrinfo`, `gdalinfo`, `gdal_translate`, `gdalwarp`, `gdaladdo`, GDAL 3.11+ unified `gdal`, `/vsi*`, and BusyBox `argv[0]` symlink dispatch.
