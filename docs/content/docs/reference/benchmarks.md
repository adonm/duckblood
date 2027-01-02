---
title: Benchmarks & Conformance
description: Wave 40 19-suite upstream DuckDB SQLLogicTest scoreboard, pinned-core OLAP bench-versus, and paired DuckDB v2.0.1 / gpio 1.8.0 benchmarks.
---

## Wave 40 Upstream SQLLogicTest Scoreboard

Machine-verified from `baselines/wave-history.json` and `baselines/slt/*.json` (commit `422559f`, Blood `v0.0.30`): **8,143 / 11,769 PASS (+7 net assertions vs Wave 39)** (**93.66% assertions**, **80.46% runnable**, **13 of 19 suites at 100% runnable**, **0 crashes**, **0 timeouts**, **0 regressions**). With local harnesses (`--enable-local-harnesses`): **8,531+ / 11,769 PASS** (`iceberg` **427/1,202**, `httpfs` **103/116**, `aws` **53/93**).

| Suite | Pass / Total | Skip | Fail | Timeout | Assert % | Runnable % | Delta vs W37 |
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
| `core-parquet` | **135 / 136** | 0 | 1 | 0 | 99.96% | 99.26% | +1 |
| `aws` | **39 / 93** *(53 live)* | 51 | 3 | 0 | 84.61% | 92.86% | +0 *(+14 live)* |
| `core-sql` | **5,482 / 6,156** | 39 | 635 | 0 | 98.18% | 89.62% | +47 |
| `httpfs` | **45 / 116** *(103 live)* | 43 | 28 | 0 | 90.06% | 61.64% | +0 *(+58 live)* |
| `ducklake` | **850 / 2,247** | 218 | 1,179 | 0 | 85.60% | 41.89% | +100 *(+4 asserts W40)* |
| `iceberg` | **110 / 1,202** *(427 live)* | 960 | 132 | 0 | 81.89% | 45.45% | +22 *(+339 live)* |
| **ALL 19 SUITES** | **8,143 / 11,769** *(8,531+ live)* | **1,648** | **1,978** | **0** | **93.66%** | **80.46%** | **+170** *(+7 asserts W40)* |

## Wave 40 Pinned-Core OLAP Perf (`xtask bench-versus`, 15 rounds, 4 threads, cores 0–3)

| Query | Wave 40 (`422559f`) | Wave 39 Base | vs W39 | DuckDB v2.0.1 | vs DuckDB |
|---|---:|---:|---:|---:|---:|
| `agg_i64_low_card_500k` | **15.5 ms** | 17.1 ms | **1.10×** | 43.6 ms | **2.8× faster** (0.36×) |
| `agg_i64_high_card_300k` | **12.6 ms** | 12.9 ms | **1.03×** | 65.7 ms | **5.2× faster** (0.19×) |
| `agg_i64_runs_500k` | **15.3 ms** | 16.5 ms | **1.08×** | 55.6 ms | **3.6× faster** (0.27×) |
| `agg_case_filter_500k` | **17.0 ms** | 17.2 ms | **1.01×** | 52.6 ms | **3.1× faster** (0.32×) |
| `join_i64_200kx50k` | **11.8 ms** | 15.3 ms | **1.30×** | 58.8 ms | **5.0× faster** (0.20×) |
| `join_selective_400kx5k` | **9.6 ms** | 9.2 ms | 0.95× | 41.5 ms | **4.3× faster** (0.23×) |
| `topn_i64_500k` | **14.9 ms** | 14.5 ms | 0.97× | 46.9 ms | **3.1× faster** (0.32×) |
| `window_200k` | **13.2 ms** | 15.1 ms | **1.14×** | 82.6 ms | **6.3× faster** (0.16×) |

## Highlighted Paired Numbers (vs DuckDB v2.0.1 & `gpio` 1.8.0)

| Benchmark | DuckBlood | Reference Engine | Delta |
|---|---:|---:|---:|
| **STR R-Tree Spatial Join (2K pts × 500 polys)** | **4.1 ms** | 71.5 ms (DuckDB 2.0.1 `spatial`) | **17.5× faster** |
| **Persistent NVMe Disk Cache (2nd fresh CLI run)** | **5.7 ms (0 B origin, `HEAD=0`)** | 7.6 ms cold (547.7 KiB) | **100% offline warm hit** |
| **Cold CLI + selective Parquet (200K rows)** | **5.95 ms** | 33.99 ms (DuckDB 2.0.1) | **5.71× faster** |
| **Live HTTP Range: 5 repeated Parquet queries** | **16.81 ms (`HEAD=1`, 98.2% skipped)** | 52.26 ms (`HEAD=5`) | **3.11× faster, 5× fewer HEADs** |
| **GeoParquet 2.0 Hilbert Sort + ZSTD (50K pts)** | **51.0 ms** | 327.5 ms (`gpio 1.8.0`) | **6.43× faster** |
| **GeoParquet 2.0 Best-Practices Check (50K pts)** | **1.4 ms** | 222.4 ms (`gpio 1.8.0`) | **155.9× faster** |
| **FTS BM25 + Roaring (5K docs, top-10)** | **13.78 µs/query (72.5K QPS)** | — | Positional + Roaring |
| **Hardware SIMD reduction (1M × 20)** | **`i64` 35.3 · `f64x4` 36.5 GiB/s** | — | Native AVX2 `std.simd` |

See root `BENCHMARKS.md` for full reproduction commands and historical details.
