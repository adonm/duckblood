set shell := ["bash", "-euo", "pipefail", "-c"]

export BLOOD_CC := env("BLOOD_CC", "clang")
lib_ext := if os() == "macos" { "dylib" } else { "so" }

# List available recipes
default:
    @just --list

# Fetch locked Blood packages into .blood/pkgs
fetch:
    blood pkg fetch

# Type-check and verify all Blood workspace packages
check:
    blood check --all-errors

# Run Blood lint across engine/, adapters/, app/, bindings/capi, and tools/xtask
lint:
    blood lint engine adapters app bindings/capi tools/xtask

# Auto-fix Blood lint findings across workspace packages
lint-fix:
    blood lint --fix engine adapters app bindings/capi tools/xtask

# Run bandage static analysis (dead code, architecture layers, duplication, complexity) against baseline
bandage *args:
    bandage --baseline bandage-baseline.json {{args}}

# Audit only findings introduced or worsened relative to a git base ref
bandage-audit base="origin/main" *args:
    bandage audit --base "{{base}}" {{args}}

# Refresh bandage-baseline.json after burning down legacy findings
bandage-baseline:
    bandage --save-baseline bandage-baseline.json

# Run architecture guardrails (bandage layers/boundaries + xtask arch-check LOC & import ratchet)
arch *args: xtask-build
    bandage --baseline bandage-baseline.json --fail-on error
    .tmp/xtask arch-check {{args}}

# Run full static-analysis & architecture audit (bandage diff audit + xtask arch-check)
audit base="origin/main" *args: xtask-build
    bandage audit --base "{{base}}"
    .tmp/xtask arch-check {{args}}

# Build pure-Blood developer tooling CLI into .tmp/xtask (cached via mtime staleness guard)
xtask-build:
    #!/usr/bin/env bash
    set -euo pipefail
    mkdir -p .tmp/build/dev
    output=".tmp/build/dev/xtask"
    stale=0
    if [[ ! -x .tmp/xtask ]]; then
        stale=1
    elif [[ -f workspace.blood && workspace.blood -nt .tmp/xtask ]]; then
        stale=1
    elif [[ -f package.blood && package.blood -nt .tmp/xtask ]]; then
        stale=1
    elif [[ -n "$(find tools/xtask -type f -newer .tmp/xtask -print -quit)" ]]; then
        stale=1
    fi
    if [[ "$stale" -eq 1 ]]; then
        blood build --dev duckblood_xtask.main -o "$output"
        staged=$(mktemp .tmp/.xtask.XXXXXX)
        trap 'rm -f "$staged"' EXIT
        cp -p "$output" "$staged"
        touch "$staged"
        mv -f "$staged" .tmp/xtask
    fi

# Fast inner-loop Blood tests (VM lane, single cohorted invocation; pass args to forward directly to blood test)
alias t := test
test *args:
    @if [ -z "{{args}}" ]; then BLOOD_TEST_VM=1 blood test --skip-tag slow --skip-tag conformance --skip-tag gdal-oracle --skip-tag xfail; else blood test {{args}}; fi

# Single cohorted workspace test run (includes slow & conformance; excludes gdal-oracle and xfail)
test-all *args:
    blood test --skip-tag gdal-oracle --skip-tag xfail {{args}}

# Run pure engine leaf package tests strictly on the Blood VM
test-vm *args:
    BLOOD_TEST_VM=1 blood test --engine vm engine/derive engine/types engine/plan engine/opt engine/fts adapters/arrow_abi {{args}}

# Run native Blood property-based test suites (@tag("pbt")) in VM lane
test-pbt *args:
    BLOOD_TEST_VM=1 blood test --tag pbt {{args}}

# Run tests tagged @tag("slow")
test-slow *args:
    blood test --tag slow {{args}}

# Re-run only tests that failed in the last run
test-failed *args:
    blood test --failed {{args}}

# Show the last saved Blood test report
test-last *args:
    blood test --last {{args}}

# Show the N slowest tests from a cohorted run
test-slowest n="20" *args:
    blood test --slowest {{n}} {{args}}

# Run unit tests scoped to a package or directory
test-pkg pkg *args:
    BLOOD_TEST_VM=1 blood test "{{pkg}}" --skip-tag gdal-oracle --skip-tag xfail {{args}}

# Run unit tests filtered by filename substring via xtask
test-filter substr *args: xtask-build
    .tmp/xtask unit-tests --vm --filter "{{substr}}" {{args}}

# Run native Blood microbenchmarks (supports --save / --compare)
bench-blood *args:
    blood bench {{args}}

# Run native Blood profiler (supports --alloc / --against / --save / --compare)
profile-blood *args:
    blood profile {{args}}

# Build native Blood CLI binary into .tmp/duckblood and print its size
alias b := build
build: (_build-app "default")

# Build optimized native Blood CLI binary (--opt 3 --lto thin) into .tmp/duckblood
build-opt: (_build-app "opt3-thin" "--opt 3 --lto thin")

# Blood keys its finished-build receipt on the output path. Keep each profile's
# output stable under .tmp/build/{dev,default,opt3-thin,slt-dev,slt-opt1} and
# stage a separate copy at the usual CLI path.
_build-app profile flags="":
    #!/usr/bin/env bash
    set -euo pipefail
    output=".tmp/build/{{profile}}/duckblood"
    mkdir -p "$(dirname "$output")"
    blood build duckblood.main {{flags}} -o "$output"
    staged=$(mktemp .tmp/.duckblood.XXXXXX)
    trap 'rm -f "$staged"' EXIT
    cp -p "$output" "$staged"
    mv -f "$staged" .tmp/duckblood
    ls -lh .tmp/duckblood

_build-slt profile bin_name flags="":
    #!/usr/bin/env bash
    set -euo pipefail
    output=".tmp/build/{{profile}}/{{bin_name}}"
    mkdir -p "$(dirname "$output")"
    blood build duckblood.slt.main {{flags}} -o "$output"
    staged=$(mktemp ".tmp/.{{bin_name}}.XXXXXX")
    trap 'rm -f "$staged"' EXIT
    cp -p "$output" "$staged"
    mv -f "$staged" ".tmp/{{bin_name}}"
    ls -lh ".tmp/{{bin_name}}"

# Build PGO-optimized native Blood CLI binary (instrument -> --bench -> llvm-profdata merge -> use)
build-pgo:
    mkdir -p .tmp/pgo
    rm -rf .tmp/pgo && mkdir -p .tmp/pgo
    blood build duckblood.main -o .tmp/duckblood-pgo-gen --opt 3 --lto thin --pgo generate=.tmp/pgo
    LLVM_PROFILE_FILE=".tmp/pgo/duckblood.%p.profraw" .tmp/duckblood-pgo-gen --bench
    llvm-profdata merge -o .tmp/pgo/duckblood.profdata .tmp/pgo/*.profraw
    blood build duckblood.main -o .tmp/duckblood --opt 3 --lto thin --pgo use=.tmp/pgo/duckblood.profdata
    ls -lh .tmp/duckblood

# Build SQLLogicTest runner binary into .tmp/duckblood-slt
build-slt: (_build-slt "default" "duckblood-slt")

# Build fast dev SQLLogicTest runner binary (--opt 1 --lto off) into .tmp/duckblood-slt-fast
build-slt-fast: (_build-slt "slt-opt1" "duckblood-slt-fast" "--opt 1 --lto off")

# Build unoptimized dev SQLLogicTest runner binary (--opt 0 --lto off) into .tmp/duckblood-slt-dev
build-slt-dev: (_build-slt "slt-dev" "duckblood-slt-dev" "--opt 0 --lto off")

# Run one SQLLogicTest with the unoptimized native runner for fast edit/replay cycles
slt-test file *args: build-slt-dev
    .tmp/duckblood-slt-dev --slt "{{file}}" --slt-verbose {{args}}

# Build C-ABI shared library and emit .tmp/duckblood.h
build-capi:
    mkdir -p .tmp
    blood build duckblood_capi --emit cdylib --rt-prefix duckblood \
      --emit-header .tmp/duckblood.h \
      -o .tmp/libduckblood.{{lib_ext}}
    ls -lh .tmp/libduckblood.{{lib_ext}}

# Build C-ABI shared library and run Go database/sql driver tests
test-go: build-capi
    cd bindings/go && \
      CC="${BLOOD_CC}" \
      CGO_LDFLAGS="-L$(pwd)/../../.tmp -Wl,-rpath,$(pwd)/../../.tmp -lduckblood" \
      CGO_CFLAGS="-I$(pwd)/../capi" \
      go test -v ./...

# Pack built linux-amd64 binaries + Thorn glibc/CA base layer into an OCI tarball (no Dockerfile)
image tag="duckblood:local" out=".tmp/duckblood-image.tar" bin=".tmp/duckblood" lib=".tmp/libduckblood.so":
    scripts/pack-oci.sh \
      --bin "{{bin}}" \
      --lib "{{lib}}" \
      --header bindings/capi/duckblood.h \
      --base "$(duckblood-oci-base)" \
      --tag "{{tag}}" \
      -o "{{out}}"
    crane validate --tarball "{{out}}"
    ls -lh "{{out}}"

# Run built-in Speed-of-Light and object-cache benchmarks
bench: build
    .tmp/duckblood --bench

# Run live paired differential & HTTP Range benchmark against official DuckDB
bench-duckdb: build
    .tmp/duckblood --bench-vs-duckdb

# Run built-in SQL + object-cache conformance suite
conformance: build
    .tmp/duckblood --conformance

# Manage isolated git worktrees (add / rm / list)
worktree *args: xtask-build
    .tmp/xtask worktree {{args}}

# Run upstream DuckDB SLT sweep for specific categories (e.g. just slt-cat storage/compression,index/art)
slt-cat cats baseline=".tmp/w23-baseline.json": xtask-build
    .tmp/xtask slt-sweep --cat "{{cats}}" --baseline "{{baseline}}"

# Run full upstream DuckDB SLT sweep (batched workers)
slt-sweep out=".tmp/slt-sweep.json" baseline=".tmp/w25-final.json" *args: xtask-build
    .tmp/xtask slt-sweep --out "{{out}}" --baseline "{{baseline}}" {{args}}

# Run fast dev SLT sweep using --opt 1 --lto off binary and batched workers
slt-sweep-fast out=".tmp/slt-sweep-fast.json" baseline=".tmp/w25-final.json" *args: xtask-build build-slt-fast
    .tmp/xtask slt-sweep --bin .tmp/duckblood-slt-fast --batch 16 --timeout 8 --out "{{out}}" --baseline "{{baseline}}" {{args}}

# Re-run ONLY files that failed/timed-out/crashed in the given baseline JSON
slt-failed baseline=".tmp/w25-final.json" *args: xtask-build build-slt-fast
    .tmp/xtask slt-sweep --bin .tmp/duckblood-slt-fast --batch 16 --failed-only --baseline "{{baseline}}" {{args}}

# Fuzz pure Blood std.Tape property tests in the VM with automatic shrinking
fuzz-pbt dur="15s" *args:
    blood test engine/expr/pbt_types_geo_tests.blood --fuzz {{dur}} {{args}}

# Fetch official DuckDB extension test suites & GDAL conformance fixtures
fetch-upstreams *args: xtask-build
    .tmp/xtask fetch-upstreams {{args}}

# Run DuckDB extension & extra core SLT suites (e.g. just ext-sweep spatial,iceberg,ducklake or all)
ext-sweep suites="extensions" *args: xtask-build
    .tmp/xtask ext-sweep --suite "{{suites}}" {{args}}

# Run native Blood GDAL CLI, raster/vector & frozen EPSG conformance tests (zero-regression gate)
test-gdal *args:
    blood test app/gdal_conformance_support_tests.blood app/gdal_vector_conformance_tests.blood app/gdal_raster_conformance_tests.blood app/gdal_unified_crs_conformance_tests.blood --skip-tag gdal-oracle --skip-tag xfail {{args}}

# Run known-open GDAL conformance gaps (@tag("xfail")) to track swarm fixes
test-gdal-xfail *args:
    blood test app/gdal_vector_conformance_tests.blood app/gdal_raster_conformance_tests.blood app/gdal_unified_crs_conformance_tests.blood --tag xfail {{args}}

# Run GDAL conformance side-by-side against containerized GDAL 3.14 (ghcr.io/osgeo/gdal)
test-gdal-oracle *args:
    blood test app/gdal_vector_conformance_tests.blood app/gdal_raster_conformance_tests.blood --tag gdal-oracle {{args}}

# Run paired OLAP microbenchmarks against baseline binary (optionally pinned via cores="0-3")
perf-bench base=".tmp/duckblood-w23-base" cand=".tmp/duckblood-slt" filter="" cores="": xtask-build
    .tmp/xtask perf-bench --base "{{base}}" --cand "{{cand}}" --filter "{{filter}}" --cores "{{cores}}"

# Run paired OLAP microbenchmarks with Linux glibc 2 MiB THP + large heap tunables
perf-bench-thp base=".tmp/duckblood-w23-base" cand=".tmp/duckblood-slt" filter="" cores="": xtask-build
    .tmp/xtask perf-bench --base "{{base}}" --cand "{{cand}}" --filter "{{filter}}" --cores "{{cores}}" --thp

# Run pinned-core A/B + DuckDB benchmark with exact result verification
bench-versus bin=".tmp/duckblood" base="" cores="0-3" threads="4" rounds="3": xtask-build
    .tmp/xtask bench-versus --bin "{{bin}}" --base "{{base}}" --cores "{{cores}}" --threads "{{threads}}" --rounds "{{rounds}}" --thp

# Compare candidate SLT JSON reports against tracked baselines
verify-baselines *args: xtask-build
    .tmp/xtask verify-baselines {{args}}

# Validate bench-versus parity and regression table
bench-parity *args: xtask-build
    .tmp/xtask bench-parity {{args}}

# Run rolling native verification gate for a revision
verify-rolling *args: xtask-build
    .tmp/xtask verify-rolling {{args}}

# Run live ephemeral PostgreSQL parity & SLT verification
verify-postgres *args: xtask-build
    .tmp/xtask verify-postgres {{args}}

# Cross-repo ecosystem maintenance (status / verify / bump-toolchain)
ecosystem *args: xtask-build
    .tmp/xtask ecosystem {{args}}

# Run large-scale differential correctness suite against DuckDB (default 300k rows)
diff-large rows="300000" bin=".tmp/duckblood" extra="": xtask-build
    .tmp/xtask diff-large --bin "{{bin}}" --rows "{{rows}}" {{extra}}

# Run hostile damaged-file fuzzer (Parquet, CSV, JSON)
fuzz-damage cases="120" seed="42" bin=".tmp/duckblood": xtask-build
    .tmp/xtask fuzz-damage --bin "{{bin}}" --cases "{{cases}}" --seed "{{seed}}"

# Run live file replacement / rename / symlink cache-invalidation test
test-replaced bin=".tmp/duckblood": xtask-build
    .tmp/xtask test-replaced --bin "{{bin}}"

# Profile a SQL script or SLT file under valgrind callgrind (instruction count regression hunting)
profile-callgrind file bin=".tmp/duckblood-slt" out=".tmp/callgrind.out":
    mkdir -p .tmp
    PATH="$PATH:/usr/bin:/usr/local/bin" valgrind --tool=callgrind --callgrind-out-file="{{out}}" "{{bin}}" "{{file}}"
    callgrind_annotate --auto=no "{{out}}" | head -n 45

# Full local verification gate (check + lint + test + arch + build + conformance + bench)
verify: check lint test-all arch build conformance bench

# Install plain git hooks from .githooks/
hooks:
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" git config core.hooksPath .githooks
    chmod +x .githooks/pre-commit
    @echo "ok: git core.hooksPath -> .githooks"

# Check in-repo Bloody docs site (strict: broken links, components, settings)
docs-check:
    cd docs && bloody check --strict

# Build static Bloody docs site into docs/out/ (HTML + client search + llms.txt)
docs-build:
    cd docs && bloody build --strict

# Serve Bloody docs site locally with live reload (http://localhost:3000/docs)
docs-dev:
    cd docs && bloody dev
