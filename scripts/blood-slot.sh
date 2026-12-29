#!/usr/bin/env bash
# Three-tier memory-capped runner for Blood commands:
# - Tier 0 (Light: check/lint/pkg/meta/--help/--list): concurrent, MemoryMax=6G, no lock.
# - Tier 1 (Medium: xtask builds, --engine vm, leaf packages): up to 2 concurrent
#   slots (/tmp/blood-medium-slot-{0,1}.lock), MemoryMax=4G — never blocks behind
#   16G full-engine builds.
# - Tier 2 (Heavy: full-engine native build/test): BLOOD_HEAVY_SLOTS concurrent
#   slots (default 2: /tmp/blood-build.lock, /tmp/blood-build-1.lock), MemoryMax=16G,
#   with boosted BLOOD_HEAVY_JOBS / BLOOD_HEAVY_THREADS inside the heavy slot.
set -euo pipefail

export PATH="${PATH}:/usr/bin:/bin"

usage() {
    cat <<'EOF'
Usage: scripts/blood-slot.sh <command> [args...]
       scripts/blood-slot.sh --help | --list

Runs a Blood command under tiered memory caps and flock concurrency slots.
Environment:
  BLOOD_DB              Explicit store path (auto-loaded from .tmp/blood-db.path if unset)
  BLOOD_LIBLLVM         Passed through to Blood when set
  BLOOD_JOBSERVER_SLOTS Passed through to Blood when set
  BLOOD_HEAVY_SLOTS     Number of Tier 2 heavy slots (default: 2; 1 if BLOOD_LOCK_FILE is set)
  BLOOD_MEDIUM_SLOTS    Number of Tier 1 medium slots (default: 2)
  BLOOD_LOCK_FILE       Base lock path for Tier 2 (default: /tmp/blood-build.lock)
  BLOOD_MEM_MAX         Tier 2 MemoryMax (default: 16G)
  BLOOD_MEDIUM_MEM_MAX  Tier 1 MemoryMax (default: 4G)
  BLOOD_LIGHT_MEM_MAX   Tier 0 MemoryMax (default: 6G)
  BLOOD_HEAVY_JOBS      BLOOD_JOBS inside Tier 2 (default: 8 for 1 slot, 4 for 2+ slots)
  BLOOD_HEAVY_THREADS   BLOOD_THREADS inside Tier 2 (default: 8 for 1 slot, 4 for 2+ slots)
  BLOOD_SLOT_KEEP_JOBS  Set to 1 to avoid overriding BLOOD_JOBS / BLOOD_THREADS in Tier 2
EOF
}

if [[ $# -eq 0 ]]; then
    usage >&2
    exit 2
fi

case "$1" in
    -h|--help)
        usage
        exit 0
        ;;
    --list)
        printf 'tier 0 (light):  unlocked, MemoryMax=%s (check/lint/pkg/meta/--help/--list)\n' "${BLOOD_LIGHT_MEM_MAX:-6G}"
        printf 'tier 1 (medium): %s slots, MemoryMax=%s (xtask, --engine vm, leaf packages)\n' "${BLOOD_MEDIUM_SLOTS:-2}" "${BLOOD_MEDIUM_MEM_MAX:-4G}"
        printf 'tier 2 (heavy):  %s slots, MemoryMax=%s (full-engine native build/test)\n' "${BLOOD_HEAVY_SLOTS:-2}" "${BLOOD_MEM_MAX:-16G}"
        exit 0
        ;;
esac

# Auto-load seeded worktree Blood store if BLOOD_DB is unset.
if [[ -z "${BLOOD_DB:-}" ]]; then
    repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
    for db_path_file in ".tmp/blood-db.path" "${repo_root}/.tmp/blood-db.path"; do
        if [[ -f "$db_path_file" ]] \
            && IFS= read -r seeded_db < "$db_path_file" \
            && [[ -n "$seeded_db" && -d "$seeded_db" ]]; then
            export BLOOD_DB="$seeded_db"
            break
        fi
    done
fi

# Preserve compiler/jobserver passthrough variables explicitly when provided.
if [[ -n "${BLOOD_LIBLLVM:-}" ]]; then
    export BLOOD_LIBLLVM
fi
if [[ -n "${BLOOD_JOBSERVER_SLOTS:-}" ]]; then
    export BLOOD_JOBSERVER_SLOTS
fi

LOCK_FILE="${BLOOD_LOCK_FILE:-/tmp/blood-build.lock}"
HEAVY_MEM_MAX="${BLOOD_MEM_MAX:-16G}"
MEDIUM_MEM_MAX="${BLOOD_MEDIUM_MEM_MAX:-4G}"
LIGHT_MEM_MAX="${BLOOD_LIGHT_MEM_MAX:-6G}"
MEDIUM_SLOTS="${BLOOD_MEDIUM_SLOTS:-2}"
if [[ -n "${BLOOD_HEAVY_SLOTS:-}" ]]; then
    HEAVY_SLOTS="$BLOOD_HEAVY_SLOTS"
elif [[ -n "${BLOOD_LOCK_FILE:-}" ]]; then
    HEAVY_SLOTS=1
else
    HEAVY_SLOTS=2
fi
if ! [[ "$MEDIUM_SLOTS" =~ ^[1-9][0-9]*$ ]]; then MEDIUM_SLOTS=2; fi
if ! [[ "$HEAVY_SLOTS" =~ ^[1-9][0-9]*$ ]]; then HEAVY_SLOTS=2; fi

if (( HEAVY_SLOTS == 1 )); then
    default_heavy_jobs=8
else
    default_heavy_jobs=4
fi
HEAVY_JOBS="${BLOOD_HEAVY_JOBS:-$default_heavy_jobs}"
HEAVY_THREADS="${BLOOD_HEAVY_THREADS:-$default_heavy_jobs}"

# Classify command tier: 0=light, 1=medium, 2=heavy
tier=2
verb=""
is_vm=0
if [[ "${BLOOD_TEST_VM:-0}" == "1" ]]; then
    is_vm=1
fi
is_small_target=0
is_meta_flag=0
past_double_dash=0

for arg in "$@"; do
    if [[ "$past_double_dash" -eq 0 && "$arg" == "--" ]]; then
        past_double_dash=1
        continue
    fi
    if [[ "$past_double_dash" -eq 0 ]]; then
        case "$arg" in
            --help|-h|--version|-V|--list)
                is_meta_flag=1
                ;;
            check|lint|pkg|map|show|guide)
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
    fi
done

if [[ "$is_meta_flag" -eq 1 ]]; then
    tier=0
elif [[ "$tier" -eq 2 && ( "$is_vm" -eq 1 || "$is_small_target" -eq 1 ) ]]; then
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
        local unit="blood-slot-${tier}-$$-${RANDOM:-0}"
        exec systemd-run --user --scope -q -u "$unit" -p "MemoryMax=${mem_max}" -p MemorySwapMax=0 -- "$@"
    else
        exec "$@"
    fi
}

SELECTED_LOCK=""
acquire_slot_lock() {
    local kind="$1" count="$2"
    if ! command -v flock >/dev/null 2>&1; then
        SELECTED_LOCK=""
        return 0
    fi
    local acquired=0 i candidate
    for (( i = 0; i < count; i++ )); do
        if [[ "$kind" == "heavy" ]]; then
            if (( i == 0 )); then
                candidate="$LOCK_FILE"
            else
                candidate="${LOCK_FILE%.lock}-${i}.lock"
            fi
        else
            candidate="/tmp/blood-${kind}-slot-${i}.lock"
        fi
        exec 9>"$candidate"
        if flock -n -x 9; then
            SELECTED_LOCK="$candidate"
            acquired=1
            break
        fi
    done
    if (( acquired == 0 )); then
        local idx=$(( $$ % count ))
        if [[ "$kind" == "heavy" ]]; then
            if (( idx == 0 )); then
                candidate="$LOCK_FILE"
            else
                candidate="${LOCK_FILE%.lock}-${idx}.lock"
            fi
        else
            candidate="/tmp/blood-${kind}-slot-${idx}.lock"
        fi
        SELECTED_LOCK="$candidate"
        exec 9>"$candidate"
        flock -x 9
    fi
}

# Tier 0: Light — unlocked concurrent execution
if [[ "$tier" -eq 0 ]]; then
    run_scoped "$LIGHT_MEM_MAX" "$@"
fi

# Tier 1: Medium — concurrent slots so xtask & leaf tests never stall on 16G builds
if [[ "$tier" -eq 1 ]]; then
    acquire_slot_lock "medium" "$MEDIUM_SLOTS"
    run_scoped "$MEDIUM_MEM_MAX" "$@"
fi

# Tier 2: Heavy — bounded heavy slots with wait-time telemetry and tuned parallelism
wait_start=$SECONDS
acquire_slot_lock "heavy" "$HEAVY_SLOTS"
waited=$(( SECONDS - wait_start ))
if (( waited >= 1 )) && [[ -n "$SELECTED_LOCK" ]]; then
    printf 'blood-slot: waited %ss for %s\n' "$waited" "$SELECTED_LOCK" >&2
fi

if [[ "${BLOOD_SLOT_KEEP_JOBS:-0}" != "1" ]]; then
    export BLOOD_JOBS="$HEAVY_JOBS"
    export BLOOD_THREADS="$HEAVY_THREADS"
fi

run_scoped "$HEAVY_MEM_MAX" "$@"
