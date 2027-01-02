# DuckBlood

Pure-Blood (`v0.0.30`), zero-`unsafe`, zero-FFI vectorized columnar SQL OLAP, geospatial, full-text (`BM25`), vector (`HNSW`), and lakehouse analytical engine with an immutable object-caching data plane.

## Route

- **Architecture & package DAG:** [ARCHITECTURE.md](ARCHITECTURE.md), [bandage.toml](bandage.toml)
- **Roadmap & active wave tracks:** [ROADMAP.md](ROADMAP.md)
- **Benchmarks & baselines:** [BENCHMARKS.md](BENCHMARKS.md), `baselines/`
- **In-repo docs site ([Bloody](https://bloodydocs.com/)):** [docs/](docs/bloody.json) (`just docs-check`, `just docs-build`, `just docs-dev`)
- **Blood engineering notes:** [docs/content/docs/engineering/blood-notes.md](docs/content/docs/engineering/blood-notes.md)
- **Lint config:** [blood-lint.json](blood-lint.json)
- **Workspace tasks & recipes:** [justfile](justfile), `tools/xtask/`
- **Live symbol & doc lookup:** query live code with `blood map <dir> --docs`, `blood map --sig '<pattern>'`, and `blood show --docs <symbol>` — never copy symbol inventories into markdown.

## Architecture & Boundaries

- **100% pure Blood:** zero `unsafe`, zero FFI, zero C/C++ dynamic library creep (`ldd .tmp/duckblood` links only `libc` and `libm`). All host side effects flow through capability-typed Blood services (`ObjectStore`, `CatalogConn`, `HostExt`, `std.sys.*`, `std.tasks`, `std.sim`).
- **Top-down acyclic DAG (`bandage.toml` + `xtask arch-check`):**
  - `engine/derive` -> `engine/{types,core,fts,codecs,buffer}` -> `engine/runtime` -> `engine/{expr,plan,opt}` -> `engine/sql`
  - `adapters/{arrow_abi,pgwire,sqlite_ext,slt,slt_cli,bench,quack,chargewire}` -> `app` (`duckblood`)
  - `bindings/{adbc,capi,go,python}` and `tools/xtask` (`duckblood_xtask`, depends only on Blood `std`)
- **Pure-Blood tooling:** write developer, benchmark, and verification tooling in `tools/xtask` (Blood `std` only), not new `.sh` or `.py` scripts. Keep `.github/workflows/*.yml` thin. (`scripts/pack-oci.sh` is the sole OCI tar-packing helper invoked by `thorn/image.js`.)
- **Native Blood scheduling & warm build receipts:** invoke `blood` directly so `~/.blood/bin/blood` and Blood's RAM-aware parallelism (`BLOOD_JOBS`, `BLOOD_THREADS`) manage concurrency natively — no shell lock wrappers or arbitrary job caps. Keep build profile outputs separated under `.tmp/build/{dev,default,opt3-thin,slt-dev,slt-opt1}` so finished-build receipts stay warm.

## Blood-Way Testing Workflow

Iterate directly with single-invocation cohorted `blood test`; run `blood check`, `blood lint`, and `bandage` once at the end.

```sh
# Fast inner loop (VM lane for pure tests, single cohorted run)
just test                                    # BLOOD_TEST_VM=1 blood test --skip-tag slow --skip-tag conformance --skip-tag gdal-oracle --skip-tag xfail
blood test path/to/file.blood                # sibling *_tests.blood + 1-hop callers
blood test --all-reaching path/to/file.blood # widen transitive test impact
just test-vm                                 # pure engine leaf packages on VM (--engine vm)
just test-pbt                                # BLOOD_TEST_VM=1 blood test --tag pbt
just test-failed                             # blood test --failed (rerun only failures)
just test-last                               # blood test --last (inspect last report)
just test-slowest                            # blood test --slowest 20 (find bottlenecks)

# Broader suites & finish gate (once at end)
just test-slow                               # blood test --tag slow
just test-all                                # blood test --skip-tag gdal-oracle --skip-tag xfail
just check && just lint                      # blood check --all-errors + 0 lint findings
just arch                                    # bandage baseline + xtask arch-check
just bandage-audit origin/main               # diff-only static analysis audit
```

### Verification & Performance Standards

- **Hermetic test layers:** inject `std.sys.MemFs`, `std.sys.Clock.Test`, `std.sys.Env.Test`, `std.sys.Stdio.Capture`, and `std.r#test.TempDir` — never write raw `/tmp/` files in tests.
- **Property, model & differential verification:** use `pkg/verify` (`verify.property`, `verify.compare`, `verify.spec` / `Model<S, A>`) and `std.Tape` for stateful invariants and shrunk counterexamples. Tag long tests `@tag("slow")`.
- **Measure before optimizing:** benchmark with `just bench-blood` (`blood bench --save` / `--compare`) and profile with `just profile-blood` (`blood profile --alloc` / `--against` / `--save` / `--compare`). Guard hot paths with private `@budget(max_heap_allocs: ..., max_buffer_copies: ...)` test wrappers.
- **Correctness toggles:** gate optimization shortcuts behind `--without <name>` (`engine_core.shortcut_enabled`) with differential equivalence tests, and stress hash joins/aggregates under `SET duckblood_weak_hash_tags = true`.

## Code Quality & Hygiene Standards

- **Zero monoliths:** keep every new/modified non-test `.blood` file `<= 1,200` LOC (ratcheted by `xtask arch-check`; legacy files may shrink, never grow). Split by domain subsystem with sibling `*_tests.blood`.
- **Low complexity & zero dead code:** keep every function at cognitive complexity `<= 25` (`bandage.toml`), zero dead/unused/`test-only-definition` findings, and zero copy-paste duplication.
- **Zero wave-suffix filenames:** never add `*_wNN*.blood` or `wNN_*.blood` files; name files by domain responsibility.
- **Zero magic keys or protocol smuggling:** never introduce magic `__[A-Z0-9_]+__` string-literal keys or in-band protocol-smuggling strings (`xtask arch-check` ratchets these to zero). Model state with typed structs, enums, and linear types.
- **Explicit visibility & zero `unsafe`:** write `pub` on exported items and `pub struct` fields, `priv` on hidden items and fields; never leave new items bare. Clone heap values explicitly with `.clone()` only when ownership requires it; never silently swallow errors.
- **Blood `v0.0.30` alignment:** declare explicit least-privilege `caps` on every `package.blood` (keep pure leaves `caps: []`); name service layers `Service.Impl`; release resource handles via `linear struct` + `defer`/`errdefer`; use `provide { std.mem.Arena }` for scoped scratch and `CachePadded<T>` on contended atomics; document tuned SIMD/SWAR kernels with 3-line `// Kernel:` / `// Reference:` / `// Test:` headers; follow Blood lexicon naming (`as_*` borrows, `to_*` owns, `into_*` consumes, `from_*` validates, `Options`/`Config`/`Context`).
- **Doc freshness:** keep `AGENTS.md` `<= 8 KiB`, zero `file:line` references, and zero broken links. Update `///` comments and CLI `--help` text in the same commit as behavior changes.
