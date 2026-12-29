# Writing Blood in DuckBlood

Practical engineering standards and Blood `0.0.23` notes synthesized from DuckBlood, `pauldix/blood_sql`, and `nicosuave/iceblood`.

## Architecture & File Size Rules

1. **Keep new files under ~1,500 lines** (ideally 200–800 lines). Put one subsystem (its types, kernels, and unit tests in a sibling `*_tests.blood` file) together with minimal hook lines into `exec.blood` / `expr_eval.blood` so parallel workstreams never conflict and incremental `blood test` stays fast.
2. **Avoid deep recursive type cycles.** Prefer flat arena/ID handles (like `ExprId`, `PlanId`) instead of nesting large enums inside each other; this prevents type-checker blowups and `view_escapes` errors.
3. **Use cohorted single-invocation `blood test`** via `just test` (VM lane, skips `slow`/`conformance`/`gdal-oracle`/`xfail`) or `just test-all` (full workspace). Let Blood's native RAM-aware parallelism and cohorting handle scheduling; use `just test-failed` / `just test-slowest` / `.tmp/xtask unit-tests --serial` only when bisecting.

## Performance Habits

- **Copy only on purpose.** Parameters borrow by default. Prefer `if move x is .Some(v)`, `match move x`, `std.mem.take(mut x.list)`, `std.mem.replace`, `m.get_view(k)`, and `v[i]` / `v[a..b]` over `.clone()`.
- **Pre-size & write through `mut [T]` slices in tight loops.** Calling `Vec.push` in a per-row loop inhibits LLVM autovectorization (~5× slower than pre-sizing and writing through a mutable slice).
- **Annotate tiny inner-loop helpers `@inline(always)`.** Plain `@inline` is only an LLVM hint and can silently regress into a function call after unrelated edits.
- **Avoid expanding scalars to full vectors.** Represent expression results as a zero-copy `Datum` (`Scalar | Column | InputRef`) where feasible so constant operands stay O(1).
- **Use `@overflow(wrap)` only in hashing/SIMD/bit-twiddling kernels.** Keep checked arithmetic everywhere else.
- **Verify single-threaded instruction counts** with `just profile-callgrind <file.test>` and wall-clock speedups with pinned-core `just perf-bench` / `just bench-versus`.

## Correctness & Testing Habits

- **Every optimization shortcut gets a `--without NAME` toggle.** Gate fast paths via `engine_core.shortcut_enabled(settings, "<name>")` and add differential equivalence tests proving identical output with the shortcut off.
- **Never trust hash/tag equality alone.** Run hash joins, `HashAgg`, and `DISTINCT` under `SET duckblood_weak_hash_tags = true` (4-bit tags / 16 buckets) to force constant collisions.
- **Test at scale against DuckDB.** Run `just diff-large` (>100k–3M rows) alongside upstream SLT; hash-collision and memory-spill bugs rarely appear on 10-row SLT tables.
- **Prefer `std.sim` over wall-clock `sleep`** for retry, timeout, and network-stall tests.
- **Drop failures only with a comment explaining why it is safe.** Otherwise propagate errors; never swallow errors that silently return fewer rows.

## Blood `0.0.23` Traps That Compile or Refuse

| Pitfall | Fix |
|---|---|
| `(-1i64).to_u64()` never traps (wraps silently) | Check sign before converting integers read from files or SQL. |
| `if c.items is .Some(list) { list.push(x) }` mutates a copy | Use `std.mem.take` or match with `move`, mutate, and store back. |
| `f(p, g(mut p))` may evaluate `g` before `p` is read | Bind `let r = g(mut p)` on the line before calling `f`. |
| `"$a.b"` interpolates `a` followed by literal `.b` | Write `"${a.b}"`. |
| `priv fn Type.method` is only dot-callable in its own file | Use a free `priv fn` for package-wide private helpers. |
| `Map`/`Set` are not randomized against DoS | Use `std.SecureMap` for untrusted external keys. |
| `unverified BIR proof (index bounds)` in release builds | Bind `let x = v[i]` once instead of re-indexing across branches, or move indexing into a small helper. |
| `view_escapes` on large enum payload | Match at the use site or clone the small sub-field. |
| `linear_not_consumed` at an `assert` | Open/close linear values in the test body and lend via `mut` to helpers. |
