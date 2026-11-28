#!/usr/bin/env python3
"""Promote commits from the local working branch of this workspace repo to a PR branch.

The workspace checkout always stays on the working branch (default: rtran-working),
one commit per change. To get changes onto the remote, cherry-pick the ones
we're sure of into a worktree under repos/workspace/worktrees/<name>, then push
and open a PR from there.

Usage:
  scripts/promote.py list
      Commits on the working branch that aren't on origin/main yet.
  scripts/promote.py start <worktree-name> <commit>...
      Create/update repos/<repo>/worktrees/<worktree-name> (branch <worktree-name>
      from origin/main) and cherry-pick the commits into it in working-branch
      order. Commits already in that branch are skipped. Prints the worktree path.
  scripts/promote.py sync
      Fetch origin and rebase the working branch onto origin/main. Commits that
      merged upstream drop out automatically, leaving only unpromoted work.

Options:
  --working-branch NAME   working branch (default: rtran-working)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
DEFAULT_WORKING_BRANCH = "rtran-working"
UPSTREAM = "origin/main"


def git(*args: str, cwd: Path = WORKSPACE, check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args], cwd=cwd, text=True, capture_output=True
    )
    if check and result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"error: git {' '.join(args)} failed")
    return result.stdout.strip()


def die(msg: str) -> None:
    raise SystemExit(f"error: {msg}")


def unpromoted(base: str, branch: str, cwd: Path = WORKSPACE) -> list[str]:
    """SHAs on `branch` with no patch-equivalent on `base`, oldest first."""
    out = git("cherry", base, branch, cwd=cwd)
    return [line[2:] for line in out.splitlines() if line.startswith("+ ")]


def cmd_list(args: argparse.Namespace) -> None:
    git("fetch", "--quiet", "origin")
    shas = unpromoted(UPSTREAM, args.working_branch)
    if not shas:
        print(f"Nothing to promote: {args.working_branch} matches {UPSTREAM}.")
        return
    for sha in shas:
        print(git("log", "-1", "--format=%h %s", sha))


def cmd_start(args: argparse.Namespace) -> None:
    wb = args.working_branch
    # Resolve the requested commits and order them as they appear on the working branch.
    wanted = {git("rev-parse", "--verify", f"{c}^{{commit}}") for c in args.commits}
    order = git("rev-list", "--reverse", f"{UPSTREAM}..{wb}").splitlines()
    missing = wanted - set(order)
    if missing:
        die(f"not on {wb} (or already in {UPSTREAM}): {', '.join(sorted(m[:9] for m in missing))}")
    picks = [sha for sha in order if sha in wanted]

    # Create or reuse the worktree through the standard checkout script.
    url = git("remote", "get-url", "origin")
    proc = subprocess.run(
        [str(WORKSPACE / "scripts" / "checkout-repo.sh"), url, args.name],
        cwd=WORKSPACE, text=True, stdout=subprocess.PIPE,
    )
    if proc.returncode != 0:
        die("checkout-repo.sh failed")
    wt = Path(proc.stdout.strip().splitlines()[-1])

    if git("status", "--porcelain", cwd=wt):
        die(f"{wt} has uncommitted changes; resolve them first")

    # Bring the working branch's objects into the clone.
    git("fetch", "--quiet", str(WORKSPACE), f"refs/heads/{wb}", cwd=wt)

    # Skip anything already in the PR branch (e.g. re-running to add more commits).
    head = git("rev-parse", "HEAD", cwd=wt)
    already = {line[2:] for line in git("cherry", head, "FETCH_HEAD", cwd=wt).splitlines()
               if line.startswith("- ")}
    for sha in picks:
        subject = git("log", "-1", "--format=%h %s", sha)
        if sha in already:
            print(f"skip (already applied): {subject}", file=sys.stderr)
            continue
        result = subprocess.run(
            ["git", "cherry-pick", sha], cwd=wt, text=True, capture_output=True
        )
        if result.returncode != 0:
            sys.stderr.write(result.stdout + result.stderr)
            die(f"cherry-pick of {subject} conflicted in {wt}; resolve there, then "
                "`git cherry-pick --continue` and re-run to pick the rest")
        print(f"picked: {subject}", file=sys.stderr)

    print(wt)


def cmd_sync(args: argparse.Namespace) -> None:
    wb = args.working_branch
    if git("branch", "--show-current") != wb:
        die(f"workspace is not on {wb}")
    if git("status", "--porcelain", "--untracked-files=no"):
        die("workspace has uncommitted changes; commit or stash first")
    git("fetch", "--quiet", "origin")
    before = int(git("rev-list", "--count", f"{UPSTREAM}..{wb}"))
    result = subprocess.run(["git", "rebase", UPSTREAM], cwd=WORKSPACE, text=True,
                            capture_output=True)
    if result.returncode != 0:
        sys.stderr.write(result.stdout + result.stderr)
        die("rebase stopped on a conflict; resolve it, then `git rebase --continue`")
    after = int(git("rev-list", "--count", f"{UPSTREAM}..{wb}"))
    print(f"{wb} rebased onto {UPSTREAM}: {before - after} commit(s) now upstream, "
          f"{after} still unpromoted.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--working-branch", default=DEFAULT_WORKING_BRANCH)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(func=cmd_list)
    start = sub.add_parser("start")
    start.add_argument("name", help="worktree and branch name")
    start.add_argument("commits", nargs="+", help="commits from the working branch")
    start.set_defaults(func=cmd_start)
    sub.add_parser("sync").set_defaults(func=cmd_sync)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
