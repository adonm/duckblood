---
title: Benchmarks & Conformance
description: Wave 36 19-suite upstream DuckDB SQLLogicTest scoreboard and paired DuckDB v2.0.1 / gpio 1.8.0 benchmarks.
---

## Wave 36 Upstream SQLLogicTest Scoreboard

Machine-verified from `baselines/wave-history.json` and `baselines/slt/*.json`: **7,447 / 11,769 PASS** (**91.51% assertions**, **73.58% runnable**, **0 crashes**, **0 timeouts**, **0 regressions vs Wave 35**).

| Suite | Pass / Total | Skip | Fail | Timeout | Assert % | Runnable % | Delta vs W35 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `core-geoparquet` | **9 / 9** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `spatial` | **159 / 159** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `excel` | **36 / 36** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `fts` | **35 / 35** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `vss` | **17 / 17** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `inet` | **12 / 12** | 0 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `core-optimizer` | **477 / 482** | 5 | 0 | 0 | 100.00% | **100.00%** | +5 |
| `sqlite` | **87 / 136** | 49 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `postgres` | **11 / 239** | 228 | 0 | 0 | 100.00% | **100.00%** | +0 |
| `delta` | **73 / 118** | 44 | 1 | 0 | 99.96% | 98.65% | +9 |
| `core-parquet` | **127 / 136** | 0 | 9 | 0 | 94.99% | 93.38% | +9 |
| `core-issues` | **232 / 252** | 0 | 20 | 0 | 97.42% | 92.06% | +7 |
| `core-fuzzer` | **254 / 280** | 0 | 26 | 0 | 96.23% | 90.71% | +6 |
| `core-sql` | **5,265 / 6,156** | 39 | 852 | 0 | 97.80% | 86.07% | +205 |
| `core-extension` | **23 / 44** | 11 | 10 | 0 | 75.55% | 69.70% | +0 |
| `aws` | **20 / 93** | 51 | 22 | 0 | 61.45% | 47.62% | +0 |
| `httpfs` | **34 / 116** | 43 | 39 | 0 | 84.09% | 46.58% | +1 |
| `iceberg` | **84 / 1,202** | 960 | 158 | 0 | 76.47% | 34.71% | +12 |
| `ducklake` | **492 / 2,247** | 218 | 1,537 | 0 | 80.83% | 24.25% | +172 |
| **ALL 19 SUITES** | **7,447 / 11,769** | **1,648** | **2,674** | **0** | **91.51%** | **73.58%** | **+426** |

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
