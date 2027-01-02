---
title: Roadmap (Waves 42–47 → 2.0 GA)
description: Verified Wave 41 baseline and the hyper-aggressive 6-wave sprint (Waves 42–47) to DuckBlood 2.0 GA.
---

## Multi-Wave Conformance & Architecture Trajectory

| Wave | Blood | All 19 Suites Pass / Total | Assert % | Runnable % | `core-sql` | `core-optimizer` | `ducklake` | LOC / Files | Timeouts / Crashes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **W28** | `0.0.24` | 5,960 / 11,769 | 86.48% | — | 4,569 / 6,156 | 244 / 482 | — | — | 4 / 0 |
| **W33** | `0.0.25` | 6,658 / 11,769 | 89.06% | 67.03% | 4,861 / 6,156 | 401 / 482 | 312 / 2,247 | — | 8 / 0 |
| **W36** | `0.0.26` | 7,447 / 11,769 | 91.51% | 73.58% | 5,265 / 6,156 | 477 / 482 | 492 / 2,247 | — | 0 / 0 |
| **W37** | `0.0.28` | 7,973 / 11,769 | 92.85% | 78.78% | 5,435 / 6,156 | 477 / 482 | 750 / 2,247 | 622K / 914 | 0 / 0 |
| **W40** | `0.0.30` | 8,143 / 11,769 | 93.66% | 80.46% | 5,482 / 6,156 | 477 / 482 | 850 / 2,247 | 476,383 / 938 | 0 / 0 |
| **W41 (`e129d24`)** | `0.0.30` | **8,191 / 11,769** *(**8,581 live**)* | **93.84%** | **80.93%** | **5,506 / 6,156** | **477 / 482** | **872 / 2,247** | **491,125 / 1,003** | **0 / 0** |

## Six-Wave Sprint to DuckBlood 2.0 GA (Waves 42–47)

- **Wave 42 — The Great Blood Unification & −155K LOC Structural Reset:** Expand `engine/derive` to 6 `DerivePlan.Items` codegen engines (`SqlKernel`, `SqlTvf`, `PlanOp`, `SqlCatalogTable`, `WireCodec`, `ServiceMock`); retire dual `engine/sql/explain/` + `sql_opt/`; detox `engine/expr` → `caps: []`; carve `engine/sql` (308K → ≤35K facade) into ~31 packages (**≥16 `caps: []`**); upgrade all 7 `blood-*` repos to `v0.0.30`; flip `blood-lint.json` `"lexicon": true` + `"cache_keys": true`; cut repo to **≤335K LOC** and release binary to **≤48 MB**.
- **Wave 43 — DuckDB 2.0 & Lakehouse Conformance Blitz:** Push `core-sql` **≥5,950/6,156**, `core-parquet` **136/136**, `httpfs` live **100%**, `ducklake` **≥1,750/2,247**, `iceberg` **≥350 default / ≥950 live**, `aws` **≥80/93**, and live PG19 harness → **≥9,300 default / ≥10,100+ live PASS (≥97% asserts, 15/19 suites 100%)**.
- **Wave 44 — Speed-of-Light Execution Engine:** Cut live `.db`/ART/spill over to swizzled `engine/buffer` (`std.sys.Uring`) + `engine/codecs` (BtrBlocks2/ALP/FSST2 compressed-domain execution); branchless AVX2/NEON `std.simd` + `blood profile --prove` + PGO; 2-tier expression bytecode VM; WCOJ; DBSP incremental views; deterministic VOPR + `pkg/verify` DPOR + Elle (**3×–8× vs DuckDB v2.0.1**, TPC-H SF10/100 & ClickBench ≤0.5× DuckDB).
- **Wave 45 — Polyglot BI & Pure-Blood Multi-Modal Analytics:** Pure-Blood Arrow Flight SQL (`pkg/grpc`), hardened PGWire v3 + ADBC 1.1; Python (PyCapsule/Polars), Go, Rust, Node, WASM32, `dbt-duckblood`; native `SQL:PGQ` (`pkg/graph`); in-SQL AI (`pkg/gguf` + DiskANN/RRF); 3D Geo/H3/S2/MVT + GPU (`pkg/gpu` + `pkg/shader`) — **zero FFI**.
- **Wave 46 — Distributed Cloud & Unified Lakehouse Control Plane:** Distributed `Exchange` + pure-Blood `ShuffleTransport` (`pkg/grpc` + Chargewire/Arrow IPC); consistent-hash S3-FIFO cache ring; unified DuckLake + Iceberg v3 + Delta 4.0 UniForm + streaming HTAP; RLS/RBAC/KMS + tenant isolation (**1 → 64 nodes >0.85 scaling**, TPC-H SF1000 / ClickBench 1B).
- **Wave 47 — Autonomous Engine, 24/7 Formal Lab & DuckBlood 2.0 GA:** Mid-query adaptive re-optimization, autonomous codec/tiering, continuous SQLancer/VOPR/DPOR/Elle + TLA+ specs, multi-arch release (`amd64`/`arm64`/`wasm32`) → **≥10,500 / 11,769 PASS (≥98% asserts, ≥95% runnable)**, **≤380K LOC**, **DuckBlood 2.0 GA**.

See root `ROADMAP.md` for the full track-by-track blueprint and exit gates.