#!/usr/bin/env bash
# Clone a repo into repos/<name> (main branch only) and optionally create a
# worktree at repos/<name>/worktrees/<worktree> for making changes.
#
# Usage:
#   scripts/checkout-repo.sh <repo> [worktree-name] [--branch <branch>] [--base <ref>]
#
#   <repo>           owner/name, an https/ssh git URL, or a local path
#   worktree-name    if given, create (or reuse) repos/<name>/worktrees/<worktree-name>
#   --branch <b>     branch to use in the worktree (default: worktree-name)
#   --base <ref>     ref to branch from when creating a new branch
#                    (default: origin/<default-branch>)
#
# Behaviour:
#   - If repos/<name> does not exist, it is cloned. If it exists, it is fetched
#     and fast-forwarded on its default branch. It is never used for edits.
#   - worktrees/ is added to the clone's .git/info/exclude so it never shows up
#     as untracked in the main checkout.
#   - If <branch> already exists locally or on origin, the worktree checks it
#     out (tracking origin). Otherwise a new branch is created from --base.
#   - Prints the worktree path (or main path) as the last line of output.
set -euo pipefail

die() { echo "error: $*" >&2; exit 1; }

WORKSPACE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPOS_DIR="$WORKSPACE/repos"

repo="" worktree="" branch="" base=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --branch) branch="${2:?--branch needs a value}"; shift 2 ;;
    --base)   base="${2:?--base needs a value}"; shift 2 ;;
    -h|--help) sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) die "unknown option: $1" ;;
    *)
      if [[ -z "$repo" ]]; then repo="$1"
      elif [[ -z "$worktree" ]]; then worktree="$1"
      else die "unexpected argument: $1"; fi
      shift ;;
  esac
done
[[ -n "$repo" ]] || die "missing <repo> (try --help)"

# Resolve clone URL and local directory name.
if [[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ && ! -e "$repo" ]]; then
  url="https://github.com/$repo.git"
  name="${repo#*/}"
else
  url="$repo"
  name="$(basename "${repo%/}")"
fi
name="${name%.git}"
main_dir="$REPOS_DIR/$name"

# 1. Main checkout: clone or update.
if [[ ! -d "$main_dir/.git" ]]; then
  [[ -e "$main_dir" ]] && die "$main_dir exists but is not a git repo"
  echo "Cloning $url -> repos/$name" >&2
  if [[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ && ! -e "$repo" ]] && command -v gh >/dev/null; then
    gh repo clone "$repo" "$main_dir" >&2
  else
    git clone "$url" "$main_dir" >&2
  fi
else
  echo "Updating repos/$name" >&2
  git -C "$main_dir" fetch --prune origin >&2
fi

git -C "$main_dir" remote set-head origin --auto >/dev/null 2>&1 || true
default_branch="$(git -C "$main_dir" symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || true)"
default_branch="${default_branch#origin/}"
[[ -n "$default_branch" ]] || default_branch="main"

# Keep worktrees/ out of the main checkout's status.
exclude="$main_dir/.git/info/exclude"
mkdir -p "$(dirname "$exclude")"
grep -qxF '/worktrees/' "$exclude" 2>/dev/null || echo '/worktrees/' >> "$exclude"

# Keep the main checkout on the default branch and current with origin.
current="$(git -C "$main_dir" symbolic-ref --short HEAD 2>/dev/null || echo DETACHED)"
if [[ "$current" != "$default_branch" ]]; then
  echo "warning: repos/$name is on '$current', expected '$default_branch'; leaving it alone" >&2
elif [[ -n "$(git -C "$main_dir" status --porcelain)" ]]; then
  echo "warning: repos/$name has uncommitted changes; not fast-forwarding" >&2
else
  git -C "$main_dir" merge --ff-only --quiet "origin/$default_branch" >&2 \
    || echo "warning: could not fast-forward $default_branch" >&2
fi

if [[ -z "$worktree" ]]; then
  echo "$main_dir"
  exit 0
fi

# 2. Worktree.
[[ "$worktree" =~ ^[A-Za-z0-9_.-]+$ ]] || die "worktree name must be [A-Za-z0-9_.-]: $worktree"
branch="${branch:-$worktree}"
wt_dir="$main_dir/worktrees/$worktree"

if [[ -e "$wt_dir" ]]; then
  git -C "$wt_dir" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
    || die "$wt_dir exists but is not a worktree"
  echo "Worktree already exists (branch: $(git -C "$wt_dir" branch --show-current))" >&2
  echo "$wt_dir"
  exit 0
fi

git -C "$main_dir" worktree prune
if git -C "$main_dir" show-ref --verify --quiet "refs/heads/$branch"; then
  echo "Creating worktree on existing local branch $branch" >&2
  git -C "$main_dir" worktree add "$wt_dir" "$branch" >&2
elif git -C "$main_dir" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
  echo "Creating worktree tracking origin/$branch" >&2
  git -C "$main_dir" worktree add --track -b "$branch" "$wt_dir" "origin/$branch" >&2
else
  base="${base:-origin/$default_branch}"
  echo "Creating worktree with new branch $branch from $base" >&2
  git -C "$main_dir" worktree add --no-track -b "$branch" "$wt_dir" "$base" >&2
fi

echo "$wt_dir"
