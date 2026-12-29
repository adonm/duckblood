#!/usr/bin/env bash
set -euo pipefail

# Repo-tracked rolling native verification gate (promoted in Wave 34 Phase 0).
# Usage: scripts/verify/verify-rolling.sh <expected-rev> [existing-artifacts-dir]
scripts=$(cd -- "$(dirname -- "$0")" && pwd -P)
candidate=$(pwd -P)
upstream_root="${DUCKBLOOD_UPSTREAM_ROOT:-/tmp/opencode/w33-db-int}"
baseline_dir="${DUCKBLOOD_SLT_BASELINE_DIR:-$candidate/baselines/slt}"
expected_rev=${1:?pass the candidate revision}
test "$(git rev-parse HEAD)" = "$(git rev-parse "$expected_rev")"
test -z "$(git status --porcelain --untracked-files=no)"

# Light lane uses modest concurrency; exclusive heavy lane in blood-slot.sh boosts to BLOOD_HEAVY_JOBS=8.
export BLOOD_JOBS="${BLOOD_JOBS:-2}"
export BLOOD_THREADS="${BLOOD_THREADS:-2}"
export BLOOD_HEAVY_JOBS="${BLOOD_HEAVY_JOBS:-8}"
export BLOOD_HEAVY_THREADS="${BLOOD_HEAVY_THREADS:-8}"
export BLOOD_DAEMON=0
export GH_HOST=github.com
ulimit -c 0

out=${2:-}
if [[ -n "$out" ]]; then
    out=$(realpath -- "$out")
    [[ "$out" == "$candidate/.tmp/verify-"* && -d "$out" ]]
    test "$(cat "$out/revision.log")" = "$(git log -1 --format='%H %s')"
    test "$(cat "$out/blood-version.log")" = "$(blood --version)"
else
    out=$(mktemp -d "$candidate/.tmp/verify-$(git rev-parse --short HEAD)-XXXXXX")
    git log -1 --format='%H %s' | tee "$out/revision.log"
    blood --version | tee "$out/blood-version.log"
fi
mkdir -p .tmp/build/{dev,slt-opt1,default,opt3-thin}
printf 'Verification artifacts: %s\n' "$out"

failed=0
run() {
    local name=$1 status=0
    shift
    if [[ -s "$out/$name.exit" ]]; then
        read -r status < "$out/$name.exit"
        printf 'Completed earlier: %s (exit %s)\n' "$name" "$status"
    else
        "$@" 2>&1 | tee "$out/$name.log" || status=$?
        printf '%s\n' "$status" > "$out/$name.exit"
    fi
    if (( status != 0 )); then failed=1; fi
    return "$status"
}

build() {
    local name=$1 entry=$2 output=$3
    shift 3
    if [[ -x "$out/$name" && "$(cat "$out/$name-build.exit" 2>/dev/null || true)" = 0 ]]; then
        printf 'Using archived executable: %s\n' "$out/$name"
        return
    fi
    run "$name-build" /usr/bin/time -f 'elapsed_with_slot_sec=%e' \
        scripts/blood-slot.sh /usr/bin/time -f 'elapsed_inside_slot_sec=%e peak_rss_kib=%M' \
        blood --self-profile build "$@" "$entry" -o "$output" &&
        cp -p "$output" "$out/$name"
}

run bandage bandage --baseline bandage-baseline.json --fail-on error || true
run bandage-arch bandage arch --fail-on error || true

build xtask duckblood_xtask.main .tmp/build/dev/xtask --dev || true
build duckblood-slt duckblood.slt.main .tmp/build/slt-opt1/duckblood-slt-fast --opt 1 --lto off || true
xtask="$out/xtask"
slt="$out/duckblood-slt"
if [[ -x "$xtask" ]]; then run arch "$xtask" arch-check || true; fi

if [[ -x "$slt" && -x "$xtask" && -d "$upstream_root/.tmp/duckdb-upstream" ]]; then
    cd "$candidate"
    run sweep "$xtask" ext-sweep --suite all --bin "$slt" --timeout 30 --workers 8 --batch 16 \
        --baseline-dir "$baseline_dir" --out-dir "$out/slt" || true
    cd "$upstream_root"
    run comparisons python3 "$scripts/verify-baselines.py" "$slt" "$out/slt" \
        --baseline-dir "$baseline_dir" || true
    run optimizer-comparison python3 "$scripts/verify-baselines.py" "$slt" "$out/slt" \
        --suite core-optimizer --baseline-dir "$baseline_dir" || true
fi

cd "$candidate"
run check scripts/blood-slot.sh blood check --all-errors || true
run lint scripts/blood-slot.sh blood lint engine adapters app bindings/capi tools/xtask || true
grep -Fxq 'ok: 0 lint findings' "$out/lint.log" || failed=1

build duckblood-default duckblood.main .tmp/build/default/duckblood || true
build duckblood-opt3-thin duckblood.main .tmp/build/opt3-thin/duckblood --opt 3 --lto thin || true

if [[ -x "$out/duckblood-default" ]]; then
    run conformance "$out/duckblood-default" --conformance || true
    run conformance-vs "$out/duckblood-default" --conformance-vs-duckdb || true
    if [[ -x "$xtask" ]]; then
        run sqlancer "$xtask" sqlancer --bin "$out/duckblood-default" --seeds 32 || true
    fi
    run postgres bash "$scripts/verify-postgres.sh" "$out/duckblood-default" raw || true
fi

if [[ -x "$out/duckblood-opt3-thin" ]]; then
    run bench "$out/duckblood-opt3-thin" --bench || true
    run bench-vs-duckdb "$out/duckblood-opt3-thin" --bench-vs-duckdb || true
    baseline="${DUCKBLOOD_BENCH_BASELINE_BIN:-/tmp/opencode/w31-db-int/.tmp/duckblood-wave31-opt3-thin}"
    if [[ -x "$baseline" && -x "$xtask" && ! "$baseline" -ef "$out/duckblood-opt3-thin" ]]; then
        run bench-versus "$xtask" bench-versus --bin "$out/duckblood-opt3-thin" --base "$baseline" \
            --duckdb "$(command -v duckdb)" --cores 0-3 --threads 4 --rounds 3 --thp || true
        run bench-parity python3 "$scripts/bench-parity.py" "$out/bench-versus.log" || true
    fi
fi

if [[ -x "$xtask" ]]; then run unit-tests "$xtask" unit-tests -- --engine native || true; fi
exit "$failed"
