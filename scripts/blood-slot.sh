#!/usr/bin/env bash
# Three-tier memory-capped runner for Blood commands:
# - Tier 0 (Light: check/lint/pkg/meta): concurrent, MemoryMax=6G, no lock.
# - Tier 1 (Medium: xtask builds, --engine vm, leaf packages): up to 2 concurrent
#   slots (/tmp/blood-medium-slot-{0,1}.lock), MemoryMax=4G — never blocks behind
#   16G full-engine builds.
# - Tier 2 (Heavy: full-engine native build/test): single exclusive flock
#   (/tmp/blood-build.lock), MemoryMax=16G, boosted to BLOOD_HEAVY_JOBS=8 /
#   BLOOD_HEAVY_THREADS=8 inside the exclusive slot so one build finishes 2-3x
#   faster instead of holding the lock at 2 threads.
set -euo pipefail

export PATH="${PATH}:/usr/bin:/bin"
LOCK_FILE="${BLOOD_LOCK_FILE:-/tmp/blood-build.lock}"
HEAVY_MEM_MAX="${BLOOD_MEM_MAX:-16G}"
MEDIUM_MEM_MAX="${BLOOD_MEDIUM_MEM_MAX:-4G}"
LIGHT_MEM_MAX="${BLOOD_LIGHT_MEM_MAX:-6G}"
HEAVY_JOBS="${BLOOD_HEAVY_JOBS:-8}"
HEAVY_THREADS="${BLOOD_HEAVY_THREADS:-8}"

# Classify command tier: 0=light, 1=medium, 2=heavy
tier=2
verb=""
is_vm=0
is_small_target=0

for arg in "$@"; do
    case "$arg" in
        check|lint|pkg|map|show|guide|--version|-V|--help|-h)
            if [[ -z "$verb" ]]; then
                verb="$arg"
                tier=0
            fi
            ;;
        test|build|run|bench)
            if [[ -z "$verb" ]]; then
                verb="$arg"
                tier=2
            fi
            ;;
        vm|--engine=vm)
            is_vm=1
            ;;
        *duckblood_xtask*|*tools/xtask*|*engine/types*|*engine/core*|*engine/fts*|*engine/runtime*|*adapters/bench*|*adapters/sqlite_ext*)
            is_small_target=1
            ;;
    esac
done

if [[ "$tier" -eq 2 && ( "$is_vm" -eq 1 || "$is_small_target" -eq 1 ) ]]; then
    tier=1
fi

has_systemd_user_scope() {
    command -v systemd-run >/dev/null 2>&1 \
        && [[ -n "${XDG_RUNTIME_DIR:-}" && -S "${XDG_RUNTIME_DIR}/systemd/private" ]]
}

run_scoped() {
    local mem_max="$1"
    shift
    if has_systemd_user_scope; then
        exec systemd-run --user --scope -q -p "MemoryMax=${mem_max}" -p MemorySwapMax=0 -- "$@"
    else
        exec "$@"
    fi
}

# Tier 0: Light — unlocked concurrent execution
if [[ "$tier" -eq 0 ]]; then
    run_scoped "$LIGHT_MEM_MAX" "$@"
fi

# Tier 1: Medium — 2 concurrent slots so xtask & leaf tests never stall on 16G builds
if [[ "$tier" -eq 1 ]]; then
    slot_lock="/tmp/blood-medium-slot-$(( $ % 2 )).lock"
    for candidate in /tmp/blood-medium-slot-0.lock /tmp/blood-medium-slot-1.lock; do
        if flock -n "$candidate" true 2>/dev/null; then
            slot_lock="$candidate"
            break
        fi
    done
    exec 9>"$slot_lock"
    flock -x 9
    run_scoped "$MEDIUM_MEM_MAX" "$@"
fi

# Tier 2: Heavy — exclusive lock with wait-time telemetry and full exclusive-slot parallelism
wait_start=$SECONDS
exec 9>"$LOCK_FILE"
flock -x 9
waited=$(( SECONDS - wait_start ))
if (( waited >= 1 )); then
    printf 'blood-slot: waited %ss for %s\n' "$waited" "$LOCK_FILE" >&2
fi

if [[ "${BLOOD_SLOT_KEEP_JOBS:-0}" != "1" ]]; then
    export BLOOD_JOBS="$HEAVY_JOBS"
    export BLOOD_THREADS="$HEAVY_THREADS"
fi

run_scoped "$HEAVY_MEM_MAX" "$@"
