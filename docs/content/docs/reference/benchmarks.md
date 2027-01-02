---
title: Benchmarks & Conformance
description: Wave 41 19-suite upstream DuckDB SQLLogicTest scoreboard, pinned-core OLAP bench-versus, and paired DuckDB v2.0.1 / gpio 1.8.0 benchmarks.
---

## Wave 41 Upstream SQLLogicTest Scoreboard (`e129d24`)

Machine-verified from `baselines/wave-history.json` and `baselines/slt/*.json` (commit `e129d24` / banked `8c6af81`, Blood `v0.0.30`): **8,191 / 11,769 PASS (+48 vs Wave 40)** (**93.84% assertions**, **80.93% runnable**, **13 of 19 suites at 100% runnable**, **0 crashes**, **0 timeouts**, **0 regressions**). With local harnesses (`--enable-local-harnesses`, powered by **`blood-floci v0.6.0`** strict SigV4 + `--iceberg-mock`): **8,581 / 11,769 PASS** (`iceberg` **430/1,202**, `httpfs` **103/116**, `aws` **53/93**).

| Suite | Pass / Total | Skip | Fail | Timeout | Assert % | Runnable % | Delta vs W40 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `core-geoparquet` | **9 / 9** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `spatial` | **159 / 159** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `excel` | **36 / 36** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `fts` | **35 / 35** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `vss` | **17 / 17** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `inet` | **12 / 12** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-fuzzer` | **280 / 280** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-issues` | **252 / 252** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-optimizer` | **477 / 482** | 5 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `delta` | **74 / 118** | 44 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-extension` | **33 / 44** | 11 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `sqlite` | **87 / 136** | 49 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `postgres` | **11 / 239** | 228 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-parquet` | **135 / 136** | 0 | 1 | 0 | 99.96% | 99.26% | +0 |
| `aws` | **39 / 93** *(53 live)* | 51 | 3 | 0 | 84.61% | 92.86% | +0 |
| `core-sql` | **5,506 / 6,156** | 39 | 611 | 0 | **98.30%** | **90.01%** | **+24** |
| `httpfs` | **45 / 116** *(103 live)* | 43 | 28 | 0 | 90.06% | 61.64% | +0 |
| `ducklake` | **872 / 2,247** | 218 | 1,157 | 0 | 85.96% | 42.98% | **+22** |
| `iceberg` | **112 / 1,202** *(430 live)* | 960 | 130 | 0 | 82.00% | 46.28% | **+2** |
| **ALL 19 SUITES** | **8,191 / 11,769** *(8,581 live)* | **1,648** | **1,930** | **0** | **93.84%** | **80.93%** | **+48** |

## Wave 41 Pinned-Core OLAP Perf (`xtask bench-versus`, 5 rounds, 4 threads, cores 0–3, THP)

| Query | Wave 41 (`e129d24`) | DuckDB v2.0.1 | Ratio vs DuckDB | Check |
|---|---:|---:|---:|---|
| `agg_i64_low_card_500k` | **19.6 ms** | 51.5 ms | **0.38×** (2.6× faster) | OK |
| `agg_i64_high_card_300k` | **12.2 ms** | 52.5 ms | **0.23×** (4.3× faster) | OK |
| `agg_i64_runs_500k` | **12.3 ms** | 44.9 ms | **0.27×** (3.7× faster) | OK |
| `agg_case_filter_500k` | **12.9 ms** | 49.1 ms | **0.26×** (3.8× faster) | OK |
| `join_i64_200kx50k` | **10.9 ms** | 51.0 ms | **0.21×** (4.7× faster) | OK |
| `join_selective_400kx5k` | **7.7 ms** | 42.4 ms | **0.18×** (5.5× faster) | OK |
| `topn_i64_500k` | **13.0 ms** | 45.3 ms | **0.29×** (3.5× faster) | OK |
| `window_200k` | **12.7 ms** | 64.7 ms | **0.20×** (5.1× faster) | OK |

- **Tests & Conformance:** **835/835** workspace tests (**133/133** pure VM, **39** `pkg/verify` suites, **33** `@budget` files), **161/161 (100%)** differential conformance vs DuckDB v2.0.1, **27/27** built-in conformance, **160/160** SQLancer (32 seeds), **4/4** live Go driver tests, **23/23** (+1 optional ADBC skip) Python DB-API tests.
- **Release Binary:** **64.3 MB** (`64,302,504 B`, `--opt 3 --lto thin`), linking solely against `libc.so.6` + `libm.so.6`.

## Selected Paired Benchmarks vs DuckDB v2.0.1 & `gpio` 1.8.0

| Benchmark | DuckBlood | Rival | Speedup |
|---|---:|---:|---|
| **Warm Parquet selective query (cached NVMe/S3-FIFO)** | **0.30 ms (`0 B`, `HEAD=0`)** | 7.6 ms cold (547.7 KiB) | **100% offline warm hit** |
| **Cold CLI + selective Parquet (200K rows)** | **5.95 ms** | 33.99 ms (DuckDB 2.0.1) | **5.71× faster** |
| **Live HTTP Range: 5 repeated Parquet queries** | **16.81 ms (`HEAD=1`, 98.2% skipped)** | 52.26 ms (`HEAD=5`) | **3.11× faster, 5× fewer HEADs** |
| **GeoParquet 2.0 Hilbert Sort + ZSTD (50K pts)** | **51.0 ms** | 327.5 ms (`gpio 1.8.0`) | **6.43× faster** |
| **GeoParquet 2.0 Best-Practices Check (50K pts)** | **1.4 ms** | 222.4 ms (`gpio 1.8.0`) | **155.9× faster** |
| **FTS BM25 + Roaring (5K docs, top-10)** | **13.78 µs/query (72.5K QPS)** | — | Positional + Roaring |
| **Hardware SIMD reduction (1M × 20)** | **`i64` 35.3 · `f64x4` 36.5 GiB/s** | — | Native AVX2 `std.simd` |

See root `BENCHMARKS.md` for full reproduction commands and historical details.