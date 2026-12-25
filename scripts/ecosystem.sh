#!/usr/bin/env bash
# Cross-repo maintenance for the DuckBlood pure-Blood ecosystem
# (5 standalone leaf primitives + 3 consolidated monorepos + duckblood)
# in strict topological dependency order.

set -euo pipefail

DEV_ROOT="${BLOOD_DEV_ROOT:-/var/home/adonm/dev}"
BLOOD_JOBS="${BLOOD_JOBS:-4}"
MEM_MAX="${BLOOD_MEM_MAX:-16G}"

# Strict topological order: leaves -> monorepos -> duckblood
REPOS=(
    blood-inet
    blood-aws
    blood-hnsw
    blood-bm25
    blood-xlsx
    blood-sql
    blood-data
    blood-geo
    duckblood
)

# App test files that currently exceed 16G emit RSS (upstream Blood #3265);
# verified via `blood check` + `blood lint` and skipped in 16G `blood test`
# unless DUCKBLOOD_INCLUDE_HEAVY_TESTS=1.
HEAVY_APP_TESTS=(
    "app/app_gdal_tests.blood"
    "app/app_local_vfs_tests.blood"
)

usage() {
    cat <<'EOF'
Usage: scripts/ecosystem.sh <command> [args...]

Commands:
  status                            Show git branch, latest tag, commits ahead, and dirty count
  verify                            Run blood check, blood lint, and blood test across all 9 repos
  bump-toolchain <ver> [--dry-run]  Update BLOOD_VERSION in workflows/Dockerfile and re-lock/fetch

Environment:
  BLOOD_DEV_ROOT                 Parent directory of the 9 repos (default: /var/home/adonm/dev)
  BLOOD_JOBS                     Parallel test workers for blood test (default: 4)
  BLOOD_MEM_MAX                  systemd-run MemoryMax cap (default: 16G)
  DUCKBLOOD_INCLUDE_HEAVY_TESTS  Set to 1 to also run >16G emit-RSS app tests in verify
EOF
}

has_systemd_user_scope() {
    command -v systemd-run >/dev/null 2>&1 \
        && [[ -n "${XDG_RUNTIME_DIR:-}" && -S "${XDG_RUNTIME_DIR}/systemd/private" ]]
}

run_blood() {
    if has_systemd_user_scope; then
        systemd-run --user --scope -q -p "MemoryMax=${MEM_MAX}" -p MemorySwapMax=0 -- "$@"
    else
        "$@"
    fi
}

is_heavy_test() {
    local rel="$1"
    local h
    for h in "${HEAVY_APP_TESTS[@]}"; do
        if [[ "$rel" == "$h" ]]; then
            return 0
        fi
    done
    return 1
}

cmd_status() {
    printf "%-14s %-22s %-12s %6s %6s\n" "REPO" "BRANCH" "LATEST_TAG" "AHEAD" "DIRTY"
    printf "%-14s %-22s %-12s %6s %6s\n" "--------------" "----------------------" "------------" "------" "------"

    local repo dir branch tag ahead dirty
    for repo in "${REPOS[@]}"; do
        dir="${DEV_ROOT}/${repo}"
        if [[ ! -d "${dir}/.git" ]]; then
            printf "%-14s %-22s %-12s %6s %6s\n" "$repo" "MISSING" "-" "-" "-"
            continue
        fi
        branch="$(git -C "$dir" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "?")"
        tag="$(git -C "$dir" describe --tags --abbrev=0 2>/dev/null || echo "-")"
        if [[ "$tag" != "-" ]]; then
            ahead="$(git -C "$dir" rev-list --count "${tag}..HEAD" 2>/dev/null || echo "?")"
        else
            ahead="-"
        fi
        dirty="$(git -C "$dir" status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
        printf "%-14s %-22s %-12s %6s %6s\n" "$repo" "$branch" "$tag" "$ahead" "$dirty"
    done
}

verify_duckblood_tests() {
    local dir="$1"
    local -a test_files=()
    local f rel

    while IFS= read -r f; do
        test_files+=("$f")
    done < <(
        cd "$dir" && find engine adapters bindings/capi app -maxdepth 3 -name '*_tests.blood' | sort
    )

    for rel in "${test_files[@]}"; do
        if [[ "${DUCKBLOOD_INCLUDE_HEAVY_TESTS:-0}" != "1" ]] && is_heavy_test "$rel"; then
            echo "  [skip] ${rel} (upstream Blood #3265 >16G emit RSS; checked & linted)"
            continue
        fi
        if [[ "$rel" == "app/proto_server_tests.blood" ]]; then
            local tname
            while IFS= read -r tname; do
                echo "  [test] ${rel} -k \"${tname}\""
                (cd "$dir" && BLOOD_JOBS="$BLOOD_JOBS" run_blood blood test "$rel" -k "$tname")
            done < <(
                sed -n 's/^test "\([^"]*\)" {/\1/p' "${dir}/${rel}"
            )
            continue
        fi
        echo "  [test] ${rel}"
        (cd "$dir" && BLOOD_JOBS="$BLOOD_JOBS" run_blood blood test "$rel")
    done
}

cmd_verify() {
    local repo dir
    local -a lint_args=()

    for repo in "${REPOS[@]}"; do
        dir="${DEV_ROOT}/${repo}"
        if [[ ! -d "$dir" ]]; then
            echo "ERROR: missing repo directory: ${dir}" >&2
            exit 1
        fi
        echo "==> [${repo}] check + lint + test"
        (cd "$dir" && run_blood blood check --all-errors)

        case "$repo" in
            duckblood)
                lint_args=(engine adapters app bindings/capi)
                ;;
            blood-sql|blood-data|blood-geo)
                lint_args=(pkg)
                ;;
            *)
                lint_args=("${repo#blood-}")
                ;;
        esac
        (cd "$dir" && run_blood blood lint "${lint_args[@]}")

        if [[ "$repo" == "duckblood" ]]; then
            verify_duckblood_tests "$dir"
        else
            (cd "$dir" && BLOOD_JOBS="$BLOOD_JOBS" run_blood blood test)
        fi
    done
    echo "ok: all ${#REPOS[@]} ecosystem repos verified"
}

cmd_bump_toolchain() {
    local ver=""
    local dry_run=0
    local arg

    for arg in "$@"; do
        case "$arg" in
            --dry-run|-n)
                dry_run=1
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            -*)
                echo "ERROR: unknown option: ${arg}" >&2
                usage >&2
                exit 2
                ;;
            *)
                if [[ -n "$ver" ]]; then
                    echo "ERROR: unexpected extra argument: ${arg}" >&2
                    usage >&2
                    exit 2
                fi
                ver="${arg#v}"
                ;;
        esac
    done

    if [[ -z "$ver" ]]; then
        echo "ERROR: bump-toolchain requires <ver> (e.g. 0.0.22)" >&2
        usage >&2
        exit 2
    fi
    if [[ ! "$ver" =~ ^[0-9]+\.[0-9]+\.[0-9]+([.-][0-9A-Za-z._-]+)?$ ]]; then
        echo "ERROR: invalid version '${ver}' (expected semver like 0.0.22)" >&2
        exit 2
    fi

    local repo dir wf df
    for repo in "${REPOS[@]}"; do
        dir="${DEV_ROOT}/${repo}"
        if [[ ! -d "$dir" ]]; then
            echo "ERROR: missing repo directory: ${dir}" >&2
            exit 1
        fi
        echo "==> [${repo}] bump Blood toolchain -> ${ver}$([[ "$dry_run" -eq 1 ]] && echo " (dry-run)")"

        shopt -s nullglob
        for wf in "${dir}"/.github/workflows/*.yml "${dir}"/.github/workflows/*.yaml; do
            if grep -q 'BLOOD_VERSION:' "$wf"; then
                if [[ "$dry_run" -eq 1 ]]; then
                    echo "  [dry-run] update BLOOD_VERSION -> \"${ver}\" in ${wf}"
                else
                    sed -i -E "s|(BLOOD_VERSION:[[:space:]]*)\"[^\"]+\"|\1\"${ver}\"|" "$wf"
                    echo "  updated ${wf}"
                fi
            fi
        done
        shopt -u nullglob

        df="${dir}/Dockerfile"
        if [[ -f "$df" ]] && grep -qE '^ARG BLOOD_VERSION=' "$df"; then
            if [[ "$dry_run" -eq 1 ]]; then
                echo "  [dry-run] update ARG BLOOD_VERSION=${ver} in ${df}"
            else
                sed -i -E "s|^(ARG BLOOD_VERSION=).*|\1${ver}|" "$df"
                echo "  updated ${df}"
            fi
        fi

        local tb="${dir}/thorn/blood.js"
        if [[ -f "$tb" ]] && grep -qE '^const version = ' "$tb"; then
            if [[ "$dry_run" -eq 1 ]]; then
                echo "  [dry-run] update const version = \"${ver}\" in ${tb} && thorn lock"
            else
                sed -i -E "s|^(const version = )\"[^\"]+\"|\1\"${ver}\"|" "$tb"
                echo "  updated ${tb}"
                if command -v thorn >/dev/null 2>&1 && [[ -f "${dir}/project.js" ]]; then
                    (cd "$dir" && thorn lock)
                    echo "  updated ${dir}/thorn.lock"
                fi
            fi
        fi

        if [[ "$dry_run" -eq 1 ]]; then
            echo "  [dry-run] (cd ${dir} && blood pkg update && blood pkg lock && blood pkg fetch)"
        else
            (
                cd "$dir"
                run_blood blood pkg update
                run_blood blood pkg lock
                run_blood blood pkg fetch
            )
        fi
    done
    echo "ok: toolchain bump -> ${ver} complete$([[ "$dry_run" -eq 1 ]] && echo " (dry-run)")"
}

main() {
    if [[ $# -lt 1 ]]; then
        usage >&2
        exit 2
    fi
    local subcmd="$1"
    shift
    case "$subcmd" in
        status)
            cmd_status "$@"
            ;;
        verify)
            cmd_verify "$@"
            ;;
        bump-toolchain)
            cmd_bump_toolchain "$@"
            ;;
        -h|--help|help)
            usage
            ;;
        *)
            echo "ERROR: unknown command '${subcmd}'" >&2
            usage >&2
            exit 2
            ;;
    esac
}

main "$@"
