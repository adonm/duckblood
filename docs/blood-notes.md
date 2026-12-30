# Writing Blood in DuckBlood (`v0.0.26`)

Practical Blood `v0.0.26` engineering standards for DuckBlood. Always prefer live compiler truth (`blood guide <topic>`, `blood map <dir> --docs`, `blood show --docs <symbol>`) over stale summaries.

---

## 1. Architecture, Capabilities & File Hygiene

1. **Zero monoliths (`<= 1,200` LOC cap).** Keep every non-test `.blood` file `<= 1,200` lines (ideally 200–700 lines), enforced by `xtask arch-check`. Split by domain subsystem with sibling `*_tests.blood`. Never add wave-numbered filenames (`*_wNN*.blood`) or new `__MAGIC__` string keys.
2. **Design packages around capability & format boundaries.** Follow `blood guide style`: give a leaf its own `package.blood` at a capability, FFI, optional-dependency, architecture, or format/codec/driver boundary. Pure packages (`engine/types`, `engine/fts`, `engine/plan`, `engine/opt`) must keep `caps: []` and `test_caps: []`.
3. **Declare explicit `caps` on every package.** Omitting `caps` in `package.blood` grants unrestricted host access — always declare the minimum capability set (`[.Clock, .Fs, ...]`) and narrow `Dep { caps }` for every dependency.
4. **Explicit visibility & Blood lexicon.** Mark every top-level item and struct field `pub` or `priv` (never bare). Follow Blood naming (`blood guide naming`):
   - `as_*` borrows (view or `Option` from tagged value; never copy), `to_*` borrows and owns a copy, `into_*` consumes the receiver and reuses storage, `from_*` constructs/validates (never `try_from_*`).
   - Reserve `try_*` for immediate non-blocking/non-growing calls (`try_send`, `try_push`, `try_with_mutex`).
   - Use `Options`, `Config`, `Context` (not `Opts`, `Cfg`, `Ctx`); package errors stay bare (`Error`, not `*Err`); layers use `Service.Impl` (`ObjectStore.Live`, `HostExt.Fake`).
   - Avoid `util.*`/`misc.*`/`common.*` modules; fold 3+ `x_*.blood` files into `x/`.
5. **Avoid deep recursive type cycles.** Store ASTs, types, plans, and index nodes in flat `Vec` arenas indexed by `@derive(Copy)` `u32` handles (`ExprId`, `TypeId`, `PlanId`). Model exclusive states with `enum`s rather than boolean flag structs.

---

## 2. Effects, Services & Linear Resource Lifecycles

- **Capability-typed services (`needs` / `provide`).** Libraries request external capabilities via `needs { S }` on `pub shareable service` interfaces; roots (`main`, tests) wire implementations via `provide { L } { .. }`. Keep `Engine` structs free of ambient host handles.
- **Signature order:** `fn f(x: T) -> U needs { S } fails { E }` (return type first). Prefer leading-dot failure variants (`fail .NotFound`) and typed error enums; never swallow failures in silent `_ => ()` catch arms.
- **Linear handles for resources that must close/release.** Use `linear struct` + `defer` / `errdefer` for file descriptors, WAL writers, spill writers/readers, `MemoryPool` reservations, and MVCC transactions so forgetting cleanup on an early `?` is a compile error (`linear_not_consumed`).
  - Use `errdefer close(move h)` for failure-only rollback (remember `errdefer` cannot fail).
  - For collections of linear handles, use `Vec.new_linear<T>()`, `push_linear`, and `Vec.drain_with(move v) { move x => ... }`.

---

## 3. Ownership, Clone Ladder & Performance Habits (`v0.0.26`)

Measure before optimizing. Follow Blood's clone ladder: **borrow first → `move` into single-caller sinks → `.clone()`/`.to_owned()` only when two owners genuinely coexist**.

- **Zero-copy borrowing:**
  - Use `m.get_view(k)` and `v.get_view(i)` / `v[i]` instead of `m.get(k)` / `v.get(i)` (which clone on hit).
  - Use `std.text.split_views` (`Vec<view str>`) instead of `s.split(...)` when parsing temporary tokens.
  - Move out of struct fields with `std.mem.take(mut x.buf)`, `std.mem.replace(mut x.slot, move v)`, `match move x`, or `Vec.take` / `Vec.replace`.
  - Reuse scratch buffers across rows/morsels with `.clear()` / `.truncate(0)` + `Vec.with_capacity` / `v.reserve(spare)`.
  - Take `let b: [u8] = s` once before byte loops (repeated `s.byte(i)` on an owned `str` re-checks storage on every call).
  - Use `std.bytes.Bytes` (`push_bytes(d[a..b])`, `write_spare`) for hot serialization — avoid byte-by-byte pushes.
- **Arena scratch allocation:** Use `provide { std.mem.Arena } { .. }` for scoped per-statement, parser, EXPLAIN, or morsel temporary buffers whose slices never escape the scope.
- **Autovectorization & SIMD:**
  - Pre-size outputs and write through `mut [T]` slices in tight loops (`Vec.push` per row inhibits LLVM autovectorization).
  - Use `@inline(always)` on tiny inner-loop helpers and `@cold` on slow/error paths (never both on one function).
  - Use `std.simd.*.load_slice` / `store_slice`; on `x86-64-v3`, prefer two `u8x32` with `boolx32.bitmask()` over `u8x64`.
  - Use `@overflow(wrap)` strictly on hashing/SIMD/bit-twiddling functions; keep default checked arithmetic everywhere else.
  - Document every tuned SIMD/SWAR/compressed kernel file with Blood's 3-line header immediately above `namespace`:
    ```blood
    // Kernel: <operation and technique>
    // Reference: <path/to/tests.blood#scalar_ref_fn>
    // Test: <path/to/tests.blood#exact test title comparing both>
    ```
- **Data layout & multicore hygiene:**
  - Use `@derive(std.SoA)` where columnar struct-of-arrays layout beats AoS cache lines.
  - Pad contended cross-thread atomics (`MorselDispatcher`, `MemoryPool`, cache counters) with `std.sync.CachePadded<T>` or `@align(128)`.
  - Parallelize CPU work with `std.tasks.par_for_chunks_mut` / `par_map_dynamic` over `PoolTasks` (let `BLOOD_THREADS` govern width; never hardcode thread counts).
- **Native I/O & kernel probes:**
  - Use `std.sys.Uring.open` on Linux with `std.sys.Poll` fallback; check optional kernel capabilities via `std.sys.caps_snapshot()` rather than OS version strings.
  - Use `std.os.SyncMode.Stable` for durable WAL/checkpoint flushes (`.Ordered` where ordering suffices) and `std.sys.Fs.mmap_ro_fd` vs `mmap_shm_ro_fd` appropriately.
- **Blood-native benchmarking & profiling:**
  - Microbenchmarks: write `pub fn bench_<name>(mut b: std.perf.Bencher) -> u64` (no `needs`/`fails`) and gate regressions with `blood bench --save <tag>` / `--compare <tag>`.
  - Allocation/copy invariants: guard hot paths with private `@budget(max_heap_allocs: 0, max_buffer_copies: 0)` test wrappers (put `@budget` on test wrappers, not production functions, since it disables inlining).
  - Profiling: prefer Blood's native profiler (`blood profile ENTRY --lines`, `--alloc`, `--heap-live`, `--static`, `--prove`, `--fn SUBSTR --asm`, `--against CMD`, `--save/--compare`) before falling back to `valgrind callgrind`.
  - Release builds: use `--opt 3 --lto thin` (and `--pgo generate` → `--pgo use=merged.profdata` for parity benchmarking); keep build profiles separated under `.tmp/build/{dev,default,opt3-thin,slt-dev,slt-opt1}` so warm receipts persist.

---

## 4. Testing, Simulation & Verification Workflow

- **Cohorted inner loop:** Invoke `blood` directly (no shell lock wrappers) via `just test` (`BLOOD_TEST_VM=1`), `blood test path/to/file.blood` (sibling `*_tests.blood` + 1-hop callers), `--all-reaching`, `--failed`, `--last`, and `--slowest 20`. Run `just check && just lint && just arch` once at the end.
- **Hermetic test layers (never write raw `/tmp/`):** Inject `std.sys.MemFs`, `std.sys.Clock.Test`, `std.sys.Env.Test`, `std.sys.Stdio.Capture`, and linear `std.r#test.TempDir` (`defer TempDir.close(move td)`).
- **Deterministic concurrency & time:** Test timeouts, retries, cache races, and WAL/MVCC interleavings under `blood test --engine vm` using `std.tasks.Tasks.Deterministic` + `std.tasks.SimClock` (note: natively, `SimClock` stays at zero and deterministic forks run inline — always run virtual-time tests on `--engine vm`).
- **`pkg/verify` beyond basic properties:**
  - `verify.property` / `verify.compare` for randomized & differential shrinking (`--fuzz 15s`, `--replay bt1_...`, `--trace`).
  - `verify.spec<M, S, A>` (`Model<S, A>`) with `explore`, `liveness`, `conform` (`Sut<S, A>`), and `linearizable` for stateful protocols (MVCC, ART, S3-FIFO, `MemoryPool`, WAL recovery).
  - `verify.breaks` / `verify.assert_all_break` for mutation testing critical invariants.
- **Correctness stress toggles:** Gate every optimization shortcut behind `engine_core.shortcut_enabled(settings, "<name>")` (`--without <name>`) with differential tests; stress hash operators under `SET duckblood_weak_hash_tags = true`; verify large inputs with `just diff-large` and `just sqlancer`; run native sanitizer checks (`--guard`, `--asan`, `--tsan`) when debugging subtle native bugs.

---

## 5. Blood `v0.0.26` Traps & Gotchas

| Pitfall | Fix |
|---|---|
| `(-1i64).to_u64()` never traps (wraps silently) | Validate sign/range before converting integers read from files or SQL. |
| `m.get(k)` and `v.get(i)` clone on hit | Use `m.get_view(k)` / `v.get_view(i)` / `v[i]` when a borrow suffices. |
| `if c.items is .Some(list) { list.push(x) }` mutates a copy | Use `std.mem.take`, `match move`, or `Vec.take`, mutate, and store back. |
| `s.byte(i)` in a loop re-checks string storage each iteration | Bind `let b: [u8] = s` once before the loop. |
| `f(p, g(mut p))` may evaluate `g` before `p` is read | Bind `let r = g(mut p)` on the line before calling `f`. |
| `"$a.b"` interpolates `a` followed by literal `.b` | Write `"${a.b}"`. |
| `priv fn Type.method` is only dot-callable in its own file | Use a package-private free `priv fn` for sibling-file helpers. |
| `Map`/`Set` are not DoS-randomized | Use `std.SecureMap` for untrusted external/HTTP/SQL keys. |
| `SimClock` / `Tasks.Deterministic` behave inline on native builds | Run virtual-time and fiber-race tests with `blood test --engine vm`. |
| `catch` guards cannot mutate, move, `defer`, `fail`, or call `needs` | Keep pattern guards pure read-only expressions (`invalid_pattern_guard`). |
| `unverified BIR proof (index bounds)` in release builds | Bind `let x = v[i]` once instead of re-indexing across branches, or use a small helper. |
| `linear_not_consumed` at an `assert` or early return | Open/close linear values with `defer` in the test/fn body and lend via `mut` to helpers. |
| WASM32 tasks run cooperatively (`width() == 1`) | Never rely on another task waking `Channel.recv` on `wasm32`; design single-threaded fallback or `try_recv`. |