#!/usr/bin/env bash
# Serialized, memory-capped runner for Blood compiler/test invocations so
# parallel agents and worktrees never contend on emit RSS or CPU.
set -euo pipefail

LOCK_FILE="${BLOOD_LOCK_FILE:-/tmp/blood-build.lock}"
MEM_MAX="${BLOOD_MEM_MAX:-16G}"

has_systemd_user_scope() {
    command -v systemd-run >/dev/null 2>&1 \
        && [[ -n "${XDG_RUNTIME_DIR:-}" && -S "${XDG_RUNTIME_DIR}/systemd/private" ]]
}

if has_systemd_user_scope; then
    exec flock -x "$LOCK_FILE" \
        systemd-run --user --scope -q -p "MemoryMax=${MEM_MAX}" -p MemorySwapMax=0 -- "$@"
else
    exec flock -x "$LOCK_FILE" "$@"
fi
