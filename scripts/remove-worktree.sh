#!/usr/bin/env bash
# Remove repos/<name>/worktrees/<worktree> and optionally delete its branch.
#
# Usage:
#   scripts/remove-worktree.sh <name> <worktree> [--delete-branch] [--force]
#
#   --delete-branch  also delete the local branch (only if merged, unless --force)
#   --force          remove even with uncommitted changes / force-delete branch
set -euo pipefail

die() { echo "error: $*" >&2; exit 1; }

WORKSPACE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

name="" worktree="" delete_branch=0 force=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --delete-branch) delete_branch=1; shift ;;
    --force) force=1; shift ;;
    -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) die "unknown option: $1" ;;
    *)
      if [[ -z "$name" ]]; then name="$1"
      elif [[ -z "$worktree" ]]; then worktree="$1"
      else die "unexpected argument: $1"; fi
      shift ;;
  esac
done
[[ -n "$name" && -n "$worktree" ]] || die "usage: remove-worktree.sh <name> <worktree> [--delete-branch] [--force]"

main_dir="$WORKSPACE/repos/$name"
wt_dir="$main_dir/worktrees/$worktree"
[[ -d "$wt_dir" ]] || die "no such worktree: $wt_dir"

branch="$(git -C "$wt_dir" branch --show-current)"

if (( force )); then
  git -C "$main_dir" worktree remove --force "$wt_dir"
else
  git -C "$main_dir" worktree remove "$wt_dir"
fi
echo "Removed $wt_dir" >&2

if (( delete_branch )) && [[ -n "$branch" ]]; then
  if (( force )); then
    git -C "$main_dir" branch -D "$branch"
  else
    git -C "$main_dir" branch -d "$branch"
  fi
fi
