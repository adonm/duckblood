---
title: Object Cache & Archive VFS
description: pgvs3-inspired sharded S3-FIFO block cache, range coalescing, singleflight HEAD dedup, NVMe disk cache, and archive VFS.
---

Inspired directly by `pgvs3`'s `blockCache` and `objcache` architecture, DuckBlood's data plane (`s3fifo` + `app/host_vfs*`) turns remote object storage into a scan-resistant, range-coalesced analytical tier.

## Why S3-FIFO Beats Stock `httpfs` / LRU

| Capability | Stock DuckDB `httpfs` / LRU | DuckBlood (`s3fifo` + `app/host_vfs`) |
|---|---|---|
| **Eviction policy** | Recency-only LRU (one big scan evicts hot footers) | **16-shard S3-FIFO** (10% Small + 90% Main + Ghost ring): **100% vs 0%** hot-set retention under 5× scan pollution |
| **Metadata / `HEAD`** | Re-`HEAD`s remote object per query | **TTL metadata + negative tombstones + singleflight `HEAD` dedup** (`HEAD=1` for 5 queries) |
| **Content authority** | Mutable file handle caches | **Immutable `(uri_hash, etag_hash, block_idx)` keys** (`block = -1` whole-file fast path): zero stale reads |
| **Range planning** | Separate per-column / GDAL VSICURL caches | **Aligned chunk planner + gap-tolerant coalescer + parallel pull window** shared across Parquet, GeoParquet, FGB, and COG |
| **Archive folders** | Not natively ranged over HTTP | **Zero-extraction ranged SQL** inside `.zip` (Store cut-through, Deflate, Zstd, `.shp.zip`), `.tar`, and seekable `.tar.zst` |

## Cache Hierarchy

1. **In-memory 16-shard S3-FIFO block cache** (scan-resistant working set + parsed Parquet footer & dictionary cache).
2. **Optional persistent NVMe disk cache** (`--disk-cache-dir`, atomic `.tmp` + rename persistence, **0 B** origin I/O and `HEAD=0` on warm CLI restarts).
3. **Coalesced HTTP/S3/Multi-Cloud origin fetch** via Blood `pkg/http` + `tls.Tls` + `blood-aws` SigV4 (`s3://`, `hf://`, `gs://`, `az://`, `abfs://`, `r2://`).
