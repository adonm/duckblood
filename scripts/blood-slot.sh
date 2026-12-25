#!/usr/bin/env bash
# Smart memory-capped runner for Blood commands:
# - Lightweight `check` / `lint` / `pkg` commands run concurrently (capped at 6G)
#   so parallel agents never block behind multi-minute codegen/test runs.
# - Heavy `test` / `build` commands serialize via flock (capped at 16G) so
#   concurrent native codegen never OOMs the host.
set -euo pipefail

export PATH="${PATH}:/usr/bin:/bin"
LOCK_FILE="${BLOOD_LOCK_FILE:-/tmp/blood-build.lock}"
HEAVY_MEM_MAX="${BLOOD_MEM_MAX:-16G}"
LIGHT_MEM_MAX="${BLOOD_LIGHT_MEM_MAX:-6G}"

is_heavy=1
for arg in "$@"; do
    case "$arg" in
        check|lint|pkg)
            is_heavy=0
            break
            ;;
        test|build)
            is_heavy=1
            break
            ;;
    esac
done

has_systemd_user_scope() {
    command -v systemd-run >/dev/null 2>&1 \
        && [[ -n "${XDG_RUNTIME_DIR:-}" && -S "${XDG_RUNTIME_DIR}/systemd/private" ]]
}

if [[ "$is_heavy" -eq 0 ]]; then
    if has_systemd_user_scope; then
        exec systemd-run --user --scope -q -p "MemoryMax=${LIGHT_MEM_MAX}" -p MemorySwapMax=0 -- "$@"
    else
        exec "$@"
    fi
fi

if has_systemd_user_scope; then
    exec flock -x "$LOCK_FILE" \
        systemd-run --user --scope -q -p "MemoryMax=${HEAVY_MEM_MAX}" -p MemorySwapMax=0 -- "$@"
else
    exec flock -x "$LOCK_FILE" "$@"
fi
