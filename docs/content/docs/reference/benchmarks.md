---
title: Benchmarks & Conformance
description: Wave 37 19-suite upstream DuckDB SQLLogicTest scoreboard and paired DuckDB v2.0.1 / gpio 1.8.0 benchmarks.
---

## Wave 37 Upstream SQLLogicTest Scoreboard

Machine-verified from `baselines/wave-history.json` and `baselines/slt/*.json`: **7,973 / 11,769 PASS** (**92.85% assertions**, **78.78% runnable**, **13 of 19 suites at 100% runnable**, **0 crashes**, **0 timeouts**, **0 regressions vs Wave 36**).

| Suite | Pass / Total | Skip | Fail | Timeout | Assert % | Runnable % | Delta vs W36 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `core-geoparquet` | **9 / 9** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `spatial` | **159 / 159** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `excel` | **36 / 36** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `fts` | **35 / 35** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `vss` | **17 / 17** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `inet` | **12 / 12** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-fuzzer` | **280 / 280** | 0 | 0 | 0 | 100.00% | **100.00%** | +26 |
| `core-issues` | **252 / 252** | 0 | 0 | 0 | 100.00% | **100.00%** | +20 |
| `core-optimizer` | **477 / 482** | 5 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `delta` | **74 / 118** | 44 | 0 | 0 | 100.00% | **100.00%** | +1 |
| `core-extension` | **33 / 44** | 11 | 0 | 0 | 100.00% | **100.00%** | +10 |
| `sqlite` | **87 / 136** | 49 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `postgres` | **11 / 239** | 228 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-parquet` | **134 / 136** | 0 | 2 | 0 | 99.88% | 98.53% | +7 |
| `aws` | **39 / 93** | 51 | 3 | 0 | 84.61% | 92.86% | +19 |
| `core-sql` | **5,435 / 6,156** | 39 | 682 | 0 | 98.12% | 88.85% | +170 |
| `httpfs` | **45 / 116** | 43 | 28 | 0 | 90.06% | 61.64% | +11 |
| `ducklake` | **750 / 2,247** | 218 | 1,279 | 0 | 83.68% | 36.96% | +258 |
| `iceberg` | **88 / 1,202** | 960 | 154 | 0 | 77.57% | 36.36% | +4 |
| **ALL 19 SUITES** | **7,973 / 11,769** | **1,648** | **2,148** | **0** | **92.85%** | **78.78%** | **+526** |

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
