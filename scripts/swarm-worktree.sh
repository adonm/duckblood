#!/usr/bin/env bash
# Create or remove isolated git worktrees for parallel swarming.
# Blood v0.0.23+ stores packages in the shared user cache (<cache>/v1/pkgs/),
# so worktrees require no per-worktree .blood/pkgs copy.
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
CMD="${1:-}"
shift || true

case "$CMD" in
    add)
        BRANCH="${1:?usage: swarm-worktree.sh add <branch> <dest-dir> [base-ref]}"
        DEST="${2:?usage: swarm-worktree.sh add <branch> <dest-dir> [base-ref]}"
        BASE="${3:-HEAD}"
        rm -rf "$DEST"
        git -C "$ROOT" worktree prune
        if git -C "$ROOT" show-ref --verify --quiet "refs/heads/${BRANCH}"; then
            git -C "$ROOT" branch -D "$BRANCH" >/dev/null
        fi
        git -C "$ROOT" worktree add -b "$BRANCH" "$DEST" "$BASE"
        echo "ok: worktree ${DEST} on branch ${BRANCH} (from ${BASE})"
        ;;
    rm)
        DEST="${1:?usage: swarm-worktree.sh rm <dest-dir> [branch]}"
        BRANCH="${2:-}"
        git -C "$ROOT" worktree remove --force "$DEST" 2>/dev/null || rm -rf "$DEST"
        git -C "$ROOT" worktree prune
        if [[ -n "$BRANCH" ]] && git -C "$ROOT" show-ref --verify --quiet "refs/heads/${BRANCH}"; then
            git -C "$ROOT" branch -D "$BRANCH" >/dev/null || true
        fi
        echo "ok: removed worktree ${DEST}"
        ;;
    *)
        echo "usage: scripts/swarm-worktree.sh {add <branch> <dest> [base] | rm <dest> [branch]}" >&2
        exit 2
        ;;
esac
