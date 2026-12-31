---
title: Testing, Profiling & Governance
description: Cohorted blood test workflow, hermetic layers, pkg/verify, blood bench/profile, bandage v0.3.2, and xtask arch-check.
---

## Cohorted Testing Workflow

Invoke `blood` directly so Blood's RAM-aware parallelism (`BLOOD_JOBS`, `BLOOD_THREADS`) manages concurrency natively. Keep build profile outputs separated under `.tmp/build/{dev,default,opt3-thin,slt-dev,slt-opt1}` so warm receipts persist.

```sh
# Inner loop (fast, single cohorted run)
just test                                    # BLOOD_TEST_VM=1 fast workspace tests
blood test path/to/file.blood                # sibling *_tests.blood + 1-hop callers
blood test --all-reaching path/to/file.blood # widen transitive test impact
just test-vm                                 # pure caps:[] leaf packages on VM
just test-failed                             # rerun only failures
just test-slowest                            # find slow tests

# Finish gate (once at end)
just check && just lint && just arch && just docs-check
just bandage-audit origin/main
```

## Hermetic Tests & `pkg/verify`

- **Never write raw `/tmp/` paths in tests:** Inject `std.sys.MemFs`, `std.sys.Clock.Test`, `std.sys.Env.Test`, `std.sys.Stdio.Capture`, and linear `std.r#test.TempDir` (`defer TempDir.close(move td)`).
- **Deterministic concurrency:** Test timeouts, retries, cache races, and WAL/MVCC interleavings under `blood test --engine vm` with `std.tasks.Tasks.Deterministic` + `std.tasks.SimClock`.
- **`pkg/verify`:** Use `verify.property` / `verify.compare` (`--fuzz`, `--replay`), `verify.spec<M, S, A>` (`Model<S, A>` with `explore`, `liveness`, `conform`, `linearizable`), and `verify.breaks` for mutation testing.
- **Correctness toggles:** Gate every optimization shortcut behind `engine_core.shortcut_enabled(settings, "<name>")` (`--without <name>`) and stress hash operators with `SET duckblood_weak_hash_tags = true`.

## Benchmarking & Profiling

- Write microbenchmarks as `pub fn bench_<name>(mut b: std.perf.Bencher) -> u64` and gate with `blood bench --save <tag>` / `--compare <tag>`.
- Guard zero-allocation/zero-copy invariants on private test wrappers with `@budget(max_heap_allocs: 0, max_buffer_copies: 0)` (never on production functions, as `@budget` disables inlining).
- Profile with `blood profile ENTRY --lines`, `--alloc`, `--heap-live`, `--static`, `--prove`, `--fn SUBSTR --asm`, and `--against CMD`.

## Automated Architecture Gates

- **`bandage v0.3.2` (`bandage.toml`):** Enforces `package-cycle`, `boundary-violation`, `unused-dependency`, `unlisted-dependency`, `unused-function`, and `unused-type` as hard **errors**; enforces cognitive complexity `<= 25` and isolates `bsqlite` strictly to `adapters/sqlite_ext`.
- **`xtask arch-check`:** Enforces `<= 1,200` LOC per non-test `.blood` file (**0 legacy monoliths**), forbids wave-numbered filenames (`*_wNN*.blood`), forbids Postgres protocol-smuggling literals, and ratchets legacy `__MAGIC__` settings keys.
