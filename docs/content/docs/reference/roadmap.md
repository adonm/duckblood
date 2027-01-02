---
title: Roadmap (Waves 40–50+)
description: Multi-wave conformance trajectory, Wave 40 verified baseline, Blood v0.0.30 alignment scorecard, and the Wave 41–50+ 10× horizon.
---

## Multi-Wave Conformance Trajectory

| Wave | Blood | All 19 Suites Pass / Total | Assert % | Runnable % | `core-sql` | `core-optimizer` | `ducklake` | Timeouts | Crashes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **W28** | `0.0.24` | 5,960 / 11,769 | 86.48% | — | 4,569 / 6,156 | 244 / 482 | — | 4 | 0 |
| **W30** | `0.0.25` | 6,273 / 11,769 | 87.25% | — | 4,728 / 6,156 | — | — | 2 | 0 |
| **W33** | `0.0.25` | 6,658 / 11,769 | 89.06% | 67.03% | 4,861 / 6,156 | 401 / 482 | 312 / 2,247 | 8 | 0 |
| **W35** | `0.0.26` | 7,021 / 11,769 | 90.34% | 69.37% | 5,060 / 6,156 | 472 / 482 | 320 / 2,247 | 1 | 0 |
| **W36** | `0.0.26` | 7,447 / 11,769 | 91.51% | 73.58% | 5,265 / 6,156 | 477 / 482 | 492 / 2,247 | 0 | 0 |
| **W37** | `0.0.28` | 7,973 / 11,769 | 92.85% | 78.78% | 5,435 / 6,156 | 477 / 482 | 750 / 2,247 | 0 | 0 |
| **W38** | `0.0.28` | 8,142 / 11,769 *(8,531 live)* | 93.66% | 80.45% | 5,482 / 6,156 | 477 / 482 | 849 / 2,247 | 0 | 0 |
| **W39** | `0.0.28` | 8,143 / 11,769 | 93.66% | 80.46% | 5,482 / 6,156 | 477 / 482 | 850 / 2,247 | 0 | 0 |
| **W40** | `0.0.30` | **8,143 / 11,769** | **93.66%** | **80.46%** | **5,482 / 6,156** | **477 / 482** | **850 / 2,247** | **0** | **0** |

## Completed Wave 38 Highlights & Next Priorities

- **37A / 37B — DuckLake:** Branching, REST, migrations, stats, inlining, compaction, partitioning (**≥1,250 / 2,247**).
- **37C / 37D — Core SQL:** Copy/Parquet/CSV, SQL export, attach, logging, optimizer/parser/agg/list/CTE/struct (**≥5,700 / 6,156**).
- **37E — Iceberg, Parquet/Variant, Delta, Fuzzer & Issues:** Iceberg **≥200**, Parquet **≥134/136**, Delta **74/74 runnable**, Fuzzer **≥272/280**, Issues **≥245/252**.
- **37F — Harness & Skip Burn-Down:** Enable `--iceberg-mock`, `--enable-s3sim`, `--live-pg`, and local DuckLake REST in standard `ext-sweep` (skips **1,648 → ≤1,000**).
- **37G — Blood `v0.0.28` Capability, Service, Linear & Hygiene Alignment:** Explicit `caps` on every package (**0 unset**), `engine/core` detox to `caps: []`, linear handles + `errdefer`, **0** raw `/tmp/` tests, **0** `bandage v0.3.2` errors / unused exports / duplicate functions.
- **37H — Blood-Native Perf Primitives, `blood bench`/`profile` & `pkg/verify` Models:** `provide { std.mem.Arena }`, `@derive(std.SoA)`, `std.sync.CachePadded<T>`, `std.simd` + 3-line `// Kernel:` headers, `std.sys.Uring` + `caps_snapshot()`, and `verify.spec` / `linearizable` suites.

## 10× Horizon (Waves 38–50+)

- **Waves 38–39:** Single-node 2×–5× over DuckDB 2.x (compressed execution, branchless SIMD, `io_uring` swizzled buffer pool, 2-tier JIT, WCOJ, DBSP IVM, VOPR + Elle).
- **Waves 40–41:** Polyglot & BI ecosystem (Arrow C-ABI, ADBC 1.1, PGWire v3, Flight SQL, Python/Rust/Node/WASM32, dbt/SQLMesh).
- **Waves 42–44:** Distributed 64-node cloud execution (TPC-H SF10000 / ClickBench 1B), unified lakehouse control plane, and multi-modal AI/vector/graph/3D-geo/WASM UDFs.
- **Waves 45–50:** Streaming HTAP, RLS/RBAC/KMS, autonomous physical design & multi-tier storage, hybrid GPU offload, TLA+ formal verification, 20-agent Swarm OS, and DuckBlood 2.0 GA.

See root `ROADMAP.md` for the complete wave-by-wave blueprint.
