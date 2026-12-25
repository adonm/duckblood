#!/usr/bin/env bash
# File-targeted per-package Blood unit test runner.
# Runs each *_tests.blood file individually through scripts/blood-slot.sh so
# Blood v0.0.23 never OOMs trying to evaluate all 36 workspace test files in one pass.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

FILTER=""
PKG=""
TIMEOUT_MS="${BLOOD_TEST_TIMEOUT_MS:-180000}"
FAIL_FAST=0
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --pkg)
            PKG="${2:?missing package dir}"
            shift 2
            ;;
        --filter)
            FILTER="${2:?missing filter substring}"
            shift 2
            ;;
        --timeout-ms)
            TIMEOUT_MS="${2:?missing timeout ms}"
            shift 2
            ;;
        --fail-fast)
            FAIL_FAST=1
            shift
            ;;
        -h|--help)
            cat <<'EOF'
Usage: scripts/unit-tests.sh [--pkg DIR] [--filter SUBSTR] [--timeout-ms MS] [--fail-fast] [-- extra blood test args...]

Examples:
  scripts/unit-tests.sh
  scripts/unit-tests.sh --pkg engine/core
  scripts/unit-tests.sh --filter shortcuts
EOF
            exit 0
            ;;
        --)
            shift
            EXTRA_ARGS+=("$@")
            break
            ;;
        *)
            EXTRA_ARGS+=("$1")
            shift
            ;;
    esac
done

SEARCH_ROOT="${PKG:-.}"
mapfile -t TEST_FILES < <(
    find "$SEARCH_ROOT" -maxdepth 3 -name '*_tests.blood' \
        ! -path './.git/*' ! -path './.tmp/*' ! -path './.blood/*' \
        | sed 's|^\./||' | sort
)

if [[ -n "$FILTER" ]]; then
    FILTERED=()
    for f in "${TEST_FILES[@]}"; do
        if [[ "$f" == *"$FILTER"* ]]; then
            FILTERED+=("$f")
        fi
    done
    TEST_FILES=("${FILTERED[@]}")
fi

if [[ ${#TEST_FILES[@]} -eq 0 ]]; then
    echo "no test files matched (pkg='${PKG}', filter='${FILTER}')" >&2
    exit 2
fi

PASSED=0
FAILED=0
FAILED_FILES=()
START_ALL=$SECONDS

for f in "${TEST_FILES[@]}"; do
    t0=$SECONDS
    printf '[test] %-44s ' "$f"
    if out=$(BLOOD_TEST_TIMEOUT_MS="$TIMEOUT_MS" \
        "$ROOT/scripts/blood-slot.sh" blood test "$f" "${EXTRA_ARGS[@]}" 2>&1); then
        dt=$((SECONDS - t0))
        summary=$(printf '%s\n' "$out" | grep -E '^ok ' | tail -n 1 || echo "ok")
        printf 'PASS (%ds) %s\n' "$dt" "$summary"
        PASSED=$((PASSED + 1))
    else
        dt=$((SECONDS - t0))
        printf 'FAIL (%ds)\n' "$dt"
        printf '%s\n' "$out" | tail -n 30
        FAILED=$((FAILED + 1))
        FAILED_FILES+=("$f")
        if [[ "$FAIL_FAST" -eq 1 ]]; then
            break
        fi
    fi
done

TOTAL_DT=$((SECONDS - START_ALL))
echo "----------------------------------------------------------------"
echo "unit-tests: ${PASSED} passed, ${FAILED} failed (${#TEST_FILES[@]} files, ${TOTAL_DT}s)"
if [[ "$FAILED" -gt 0 ]]; then
    printf 'failed files:\n'
    printf '  - %s\n' "${FAILED_FILES[@]}"
    exit 1
fi
