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

# Run all Blood unit, object-cache, Parquet, SQL, and HTTP Range tests
alias t := test
test *args:
    blood test {{args}}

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

# Run paired OLAP microbenchmarks against baseline binary
perf-bench base=".tmp/duckblood-w23-base" cand=".tmp/duckblood-slt" filter="":
    PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/perf-bench.py --base "{{base}}" --cand "{{cand}}" --filter "{{filter}}"

# Run paired OLAP microbenchmarks with Linux glibc 2 MiB THP + large heap tunables
perf-bench-thp base=".tmp/duckblood-w23-base" cand=".tmp/duckblood-slt" filter="":
    GLIBC_TUNABLES="glibc.malloc.hugetlb=1:glibc.malloc.top_pad=67108864:glibc.malloc.mmap_threshold=33554432" \
      PATH="$PATH:/usr/bin:/usr/local/bin:/opt/homebrew/bin" python3 scripts/perf-bench.py --base "{{base}}" --cand "{{cand}}" --filter "{{filter}}"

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
