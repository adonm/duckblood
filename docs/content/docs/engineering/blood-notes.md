---
title: Blood v0.0.28 Engineering Notes
description: Capabilities, services, linear lifecycles, ownership clone ladder, SIMD/Arena/SoA primitives, pkg/verify, and traps for DuckBlood.
---

Working rules for writing, reviewing, profiling, and verifying DuckBlood on **Blood `v0.0.28`** (`#de7e0ab5`) + **`bandage v0.3.2`**. Always verify unfamiliar stdlib/package signatures against live code via `blood map --sig '<pattern>'`, `blood show --docs <sym>`, and `blood guide <topic>`.

## 1. Capabilities, Packages & API Hygiene

- **Explicit least-privilege `caps` on every `package.blood`:** Never omit `caps:` (omission grants unrestricted host authority). Keep pure algorithmic packages (`engine/types`, `engine/fts`, `engine/plan`, `engine/opt`, and pure codecs/parsers) at `caps: []` and `test_caps: []` so they run hermetically under `blood test --engine vm`.
- **Blood `0.0.27+` explicit `tls.Tls` & `crypto.Crypto`:** Networking (`http`, `pg`) declares `needs { tls.Tls }` (and `needs { crypto.Crypto }` for SCRAM auth). Wire `tls.Unaudited` / `crypto.Unaudited` (pure Blood, zero FFI) at `main`, or `tls.Disabled` for plaintext-only tests. Root `Grant` entries in `workspace.blood` must declare `source: .Blood` or `source: .Git { ... }`.
- **One package per namespace, split along real boundaries:** Prefer splitting oversized packages at capability, FFI, optional-dependency, or codec/driver boundaries rather than keeping multi-hundred-kLOC monoliths.
- **Explicit visibility everywhere:** Write `pub` on exported items and `pub struct` fields, `priv` on internal items and fields. Never leave new items bare.
- **Blood lexicon & naming discipline** (`blood guide naming`, `"lexicon": true`):
  - `as_*` borrows, `to_*` owns/copies, `into_*` consumes, `from_*` validates/constructs, `is_*`/`has_*` predicates.
  - Prefer `Options`, `Config`, `Context`, `Control`, `Error` over abbreviated `Opts`/`Cfg`/`Ctx`/`Ctrl`/`Err` (flagged under `"lexicon": true` in Blood `0.0.28`).
  - Use `@derive(Copy)` on plain value types, `enum` for state machines, and avoid multi-`bool` flag parameters.

## 2. Services, Layers & Linear Resource Lifecycles

- **Effects are typed in `needs { ... }`, never hidden globals:**
  - Prefer `pub shareable service` interfaces for swappable subsystems (`s3fifo.ObjectStore`, `HostExt`, `IcebergRestHost`, `ProtoRouter`, `CatalogConn`, `SecretStore`, `VfsRouter`, `WalStore`).
  - Name concrete implementations `Service.Impl` (`ObjectStore.Live`, `HostExt.Live`, `HostExt.Fake`) and compose layers at `main` or `test` roots with `provide { ... }`.
  - Keep `needs` lists lean: avoid taking `std.sys.Host` inside libraries; request only the narrow capability needed.
- **Linear handles + `defer` / `errdefer`:**
  - Make resource-owning structs `linear struct` (`SpillWriter`, `SpillReader`, `SqliteCatalogHandle`, `MemoryReservation`, `TxGuard`, `WalWriter`) so forgetting cleanup on an early `?` is a compile error (`linear_not_consumed`).
  - Use `errdefer close(move h)` for failure-only rollback (remember `errdefer` cannot fail).
  - For collections of linear handles, use `Vec.new_linear<T>()`, `push_linear`, and `Vec.drain_with(move v) { move x => ... }`.

## 3. Ownership, Clone Ladder & Performance Habits

Measure before optimizing. Follow Blood's clone ladder: **borrow first → `move` into single-caller sinks → `.clone()`/`.to_owned()` only when two owners genuinely coexist**.

- **Zero-copy borrowing:**
  - Use `m.get_view(k)` and `v.get_view(i)` / `v[i]` instead of `m.get(k)` / `v.get(i)` (which clone on hit).
  - Use `std.text.split_views` (`Vec<view str>`) instead of `s.split(...)` when parsing temporary tokens.
  - Move out of struct fields with `std.mem.take(mut x.buf)`, `std.mem.replace(mut x.slot, move v)`, `match move x`, or `Vec.take` / `Vec.replace`.
  - Reuse scratch buffers across rows/morsels with `.clear()` / `.truncate(0)` + `Vec.with_capacity` / `v.reserve(spare)`.
  - Bind `let b: [u8] = s` once before byte loops (repeated `s.byte(i)` re-checks storage each iteration).
  - Use `std.bytes.Bytes` (`push_bytes(d[a..b])`, `write_spare`) for hot serialization.
- **Arena scratch allocation:** Use `provide { std.mem.Arena } { .. }` for scoped per-statement, parser, EXPLAIN, or morsel temporary buffers whose slices never escape the scope.
- **Autovectorization & SIMD:**
  - Pre-size outputs and write through `mut [T]` slices in tight loops (`Vec.push` per row inhibits LLVM autovectorization).
  - Use `@inline(always)` on tiny inner-loop helpers and `@cold` on slow/error paths (never both on one function).
  - Use `std.simd.*.load_slice` / `store_slice`; on `x86-64-v3`, prefer two `u8x32` with `boolx32.bitmask()` over `u8x64`.
  - Use `@overflow(wrap)` strictly on hashing/SIMD/bit-twiddling functions.
  - Document every tuned SIMD/SWAR/compressed kernel file with Blood's 3-line header immediately above `namespace`:

```blood
// Kernel: <operation and technique>
// Reference: <path/to/tests.blood#scalar_ref_fn>
// Test: <path/to/tests.blood#exact test title comparing both>
```

- **Data layout & multicore hygiene:** Use `@derive(std.SoA)` for columnar operator state, pad contended cross-thread atomics with `std.sync.CachePadded<T>` or `@align(128)`, and parallelize CPU work via `std.tasks.par_for_chunks_mut` / `par_map_dynamic` over `PoolTasks`.
- **Native I/O & kernel probes:** Use `std.sys.Uring.open` on Linux with `std.sys.Poll` fallback, check kernel features via `std.sys.caps_snapshot()`, and use `std.os.SyncMode.Stable` for durable WAL/checkpoint flushes.

## 4. Blood `v0.0.28` Traps & Gotchas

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
| `SimClock` / `Tasks.Deterministic` run inline natively | Run virtual-time and fiber-race tests with `blood test --engine vm`. |
| `catch` guards cannot mutate, move, `defer`, `fail`, or call `needs` | Keep pattern guards pure read-only expressions. |
| `linear_not_consumed` at an `assert` or early return | Open/close linear values with `defer` in the test/fn body and lend via `mut` to helpers. |
| `bsqlite` requires `.Random` in Blood `0.0.27+` | Grant `.Random` on `bsqlite` edges and call `Database.seed_random` before SQL `random()`. |
