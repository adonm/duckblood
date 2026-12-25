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

# Run Blood lint across engine/, adapters/, app/, and bindings/capi
lint:
    blood lint engine adapters app bindings/capi

# Auto-fix Blood lint findings across workspace packages
lint-fix:
    blood lint --fix engine adapters app bindings/capi

# Run all Blood unit, object-cache, Parquet, SQL, and HTTP Range tests (file-targeted via unit-tests.sh)
alias t := test
test *args:
    @if [ -z "{{args}}" ]; then scripts/unit-tests.sh; else scripts/blood-slot.sh blood test {{args}}; fi

# Run unit tests filtered by package or filename substring (e.g. just test-pkg engine/core)
test-pkg pkg:
    scripts/unit-tests.sh --pkg "{{pkg}}"

test-filter substr:
    scripts/unit-tests.sh --filter "{{substr}}"

# Build native Blood CLI binary into .tmp/duckblood and print its size
alias b := build
build:
    mkdir -p .tmp
    blood build duckblood.main -o .tmp/duckblood
    ls -lh .tmp/duckblood

# Build SQLLogicTest runner binary into .tmp/duckblood-slt
build-slt:
    mkdir -p .tmp
    blood build duckblood.slt.main -o .tmp/duckblood-slt
    ls -lh .tmp/duckblood-slt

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
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/bench_vs_duckdb.py

# Run built-in SQL + object-cache conformance suite
conformance: build
    .tmp/duckblood --conformance

# Run upstream DuckDB SLT sweep for specific categories (e.g. just slt-cat storage/compression,index/art)
slt-cat cats baseline=".tmp/w23-baseline.json":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/slt-sweep.py --cat "{{cats}}" --baseline "{{baseline}}"

# Run full 6,156-file upstream DuckDB SLT sweep
slt-sweep out=".tmp/slt-sweep.json" baseline=".tmp/w23-baseline.json":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/slt-sweep.py --out "{{out}}" --baseline "{{baseline}}"

# Run paired OLAP microbenchmarks against baseline binary (optionally pinned via cores="0-3")
perf-bench base=".tmp/duckblood-w23-base" cand=".tmp/duckblood-slt" filter="" cores="":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/perf-bench.py --base "{{base}}" --cand "{{cand}}" --filter "{{filter}}" --cores "{{cores}}"

# Run paired OLAP microbenchmarks with Linux glibc 2 MiB THP + large heap tunables
perf-bench-thp base=".tmp/duckblood-w23-base" cand=".tmp/duckblood-slt" filter="" cores="":
    GLIBC_TUNABLES="glibc.malloc.hugetlb=1:glibc.malloc.top_pad=67108864:glibc.malloc.mmap_threshold=33554432" \
      PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/perf-bench.py --base "{{base}}" --cand "{{cand}}" --filter "{{filter}}" --cores "{{cores}}"

# Run pinned-core A/B + DuckDB benchmark with exact result verification
bench-versus bin=".tmp/duckblood" base="" cores="0-3" threads="4" rounds="3":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/bench-versus.py --bin "{{bin}}" --base "{{base}}" --cores "{{cores}}" --threads "{{threads}}" --rounds "{{rounds}}" --thp

# Run large-scale differential correctness suite against DuckDB (default 300k rows)
diff-large rows="300000" bin=".tmp/duckblood" extra="":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/diff-large.py --bin "{{bin}}" --rows "{{rows}}" {{extra}}

# Run hostile damaged-file fuzzer (Parquet, CSV, JSON)
fuzz-damage cases="120" seed="42" bin=".tmp/duckblood":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/fuzz-damage.py --bin "{{bin}}" --cases "{{cases}}" --seed "{{seed}}"

# Run live file replacement / rename / symlink cache-invalidation test
test-replaced bin=".tmp/duckblood":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/test-replaced.py --bin "{{bin}}"

# Profile a SQL script or SLT file under valgrind callgrind (instruction count regression hunting)
profile-callgrind file bin=".tmp/duckblood-slt" out=".tmp/callgrind.out":
    mkdir -p .tmp
    PATH="$PATH:/usr/bin:/usr/local/bin" valgrind --tool=callgrind --callgrind-out-file="{{out}}" "{{bin}}" "{{file}}"
    callgrind_annotate --auto=no "{{out}}" | head -n 45

# Full local verification gate (check + lint + test + build + conformance + bench)
verify: check lint test build conformance bench

# Install plain git hooks from .githooks/
hooks:
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" git config core.hooksPath .githooks
    chmod +x .githooks/pre-commit
    @echo "ok: git core.hooksPath -> .githooks"
